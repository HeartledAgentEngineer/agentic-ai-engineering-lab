"""Ein PDF auf Zuruf ergänzen: Notiz, Formularfeld, anderes PDF anhängen (Issue #851, Teil 2).

Wie bei den Seiten gelten feste Regeln statt Sprachmodell. Ein Satz ist genau ein Auftrag, die Vorschau zeigt ihn vollständig.
"""
import io
import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.pdf_aendern import _ORDNUNG, _ZAHLEN, PdfAenderungFehler, _oeffnen

MAX_SEITEN = 100
_SEITE = r"(?:seite (?P<nr>\w+)|(?:die |der )?(?P<ord>\w+?)[nrs]? seite)"
_NOTIZ = [re.compile(m, re.IGNORECASE) for m in (
    rf"(?:schreibe?|setze?|mache?)(?: bitte)?(?: mir)? auf {_SEITE} (?:die |eine |als )?notiz:? (?P<text>.+)",
    rf"(?:(?:schreibe?|setze?|mache?)(?: bitte)?(?: mir)? )?(?:die |eine )?notiz auf {_SEITE}:? (?P<text>.+)",
    rf"notiere?(?: bitte)?(?: mir)? auf {_SEITE}:? (?P<text>.+)")]
_FELD = [re.compile(m, re.IGNORECASE) for m in (
    r"(?:trage?|schreibe?)(?: bitte)? (?:ins|im|in das|in dem) (?:formular)?feld (?P<rest>.+?)(?: ein)?",
    r"(?:setze?|fülle?)(?: bitte)? (?:das )?(?:formular)?feld (?P<rest>.+? (?:auf|mit) .+?)(?: aus)?")]
_KREUZ = re.compile(r"kreuze?(?: bitte)? (?:das )?(?:feld |kästchen )?(?P<rest>.+?) an", re.IGNORECASE)
_ANHANG = re.compile(r"(?:hänge?|füge?)(?: bitte)?(?: noch)? (?:das |die )?pdf (?P<was>.+?)(?: (?P<wo>hinten|am ende|vorne?|am anfang))? "
                     r"(?:an|hinzu)", re.IGNORECASE)
# Ein zweiter Auftrag darf nie still als Feldwert oder Notiztext enden.
_ZWEITER = re.compile(r"\b(?:und|dann|danach|sowie)\b(?:(?=.*\b(?:lösch|entfern|dreh|rotier|verschieb|behalt|trag|schreib|setz|füll|häng|füg|notier)"
                      r"\w*)(?=.*\b(?:seiten?|(?:formular)?feld|kästchen|pdf)\b)|(?=.*\bkreuze?\b))", re.IGNORECASE)


def zerlegen(satz: str) -> Optional[Dict[str, Any]]:
    """Der Auftrag in Teilen oder None, wenn der Satz keine Ergänzung ist."""
    s = re.sub(r"^(?:hey )?(?:paul|orbi)[, ]+", "", " ".join(satz.split()), flags=re.IGNORECASE)
    for muster in _NOTIZ:
        if m := muster.fullmatch(s):
            nr, wort = (m["nr"] or "").lower(), (m["ord"] or "").lower()
            seite = int(nr) if nr.isascii() and nr.isdigit() else _ZAHLEN.get(nr) or _ORDNUNG.get(wort) or (-1 if wort == "letzte" else None)
            if seite is None:
                return None
            return {"art": "notiz", "seite": seite, "text": m["text"].strip()}
    s = s.rstrip(".!? ")
    for muster, setzen in zip(_FELD, (False, True)):
        if m := muster.fullmatch(s):
            return {"art": "feld", "rest": m["rest"].strip(), "setzen": setzen}
    if m := _KREUZ.fullmatch(s):
        return {"art": "kreuz", "rest": m["rest"].strip()}
    if m := _ANHANG.fullmatch(s):
        begriff = m["was"].strip(" \"„“”")
        if begriff:
            return {"art": "anhang", "begriff": begriff, "vorn": (m["wo"] or "").lower() in ("vorn", "vorne", "am anfang")}
    return None


def zweites_pdf(begriff: str, original: int, wert: Dict[str, Any]) -> Dict[str, Any]:
    """Genau ein passendes PDF oder eine Rückfrage. Geraten wird nie."""
    treffer = [t for t in wert["treffer"] if t["fileid"] != original]
    genau = [t for t in treffer if t["genau"]]
    if wert.get("erster") or (wert.get("laeuft") and not treffer):
        raise PdfAenderungFehler("Ich lese deine Cloud-Ordner noch ein. Bitte in ein paar Minuten noch einmal.")
    if len(genau) == 1 or len(treffer) == 1:
        return (genau or treffer)[0]
    if not treffer:
        raise PdfAenderungFehler(f"Ein PDF zu „{begriff}“ finde ich in der Cloud nicht.")
    namen = ", ".join(f"„{t['name']}“ in {t['ordner'] or 'Hauptordner'}" for t in (genau or treffer)[:4])
    raise PdfAenderungFehler(f"Mehrere PDFs passen: {namen}. Nenne den Namen bitte genauer.")


def _flach(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold().replace("_", " ")))


def _felder(leser: Any) -> Dict[str, Any]:
    return {n: f for n, f in (leser.get_fields() or {}).items() if f.get("/FT") in ("/Tx", "/Btn")}


def _feld(leser: Any, rest: str, art: str, setzen: bool = False) -> Tuple[str, str, str]:
    """(Feldname im PDF, Bezeichnung, neuer Wert). Der längste passende Feldname gewinnt, Gleichstand ist eine Rückfrage."""
    typ = "/Btn" if art == "kreuz" else "/Tx"
    felder = {n: f for n, f in _felder(leser).items() if f.get("/FT") == typ}
    if not felder:
        raise PdfAenderungFehler("Dieses PDF hat kein ankreuzbares Feld." if art == "kreuz" else "Dieses PDF hat kein ausfüllbares Textfeld.")
    passend: List[Tuple[int, str, str, int]] = []
    for name, f in felder.items():
        for titel in {name, name.rsplit(".", 1)[-1], str(f.get("/TU") or "")}:
            woerter = _flach(titel).split()
            m = re.match(r"\W*" + r"[\W_]+".join(map(re.escape, woerter)) + r"(?!\w)", rest, re.IGNORECASE) if woerter else None
            if m:
                passend.append((len(woerter), name, titel, m.end()))
    if passend:
        laenge = max(p[0] for p in passend)
        beste = [p for p in passend if p[0] == laenge]
        if len({p[1] for p in beste}) == 1:
            _, name, titel, ende = beste[0]
            wert = rest[ende:].strip(" :„“\"")          # Vorzeichen, Klammern und Paragrafen gehören zum Wert
            if setzen:
                wert = re.sub(r"^(?:auf|mit)\b", "", wert, flags=re.IGNORECASE).strip(" :„“\"")
            if art == "kreuz":
                zustaende = [z for z in felder[name].get("/_States_", []) if z != "/Off"]
                if wert or len(zustaende) != 1:
                    raise PdfAenderungFehler("Dieses Feld kann ich nicht eindeutig ankreuzen.")
                return name, titel, str(zustaende[0])
            if not wert:
                raise PdfAenderungFehler(f"Was soll im Feld „{titel}“ stehen?")
            return name, titel, wert
        raise PdfAenderungFehler(f"Mehrere Felder heißen „{beste[0][2]}“, das kann ich nicht auseinanderhalten.")
    namen = ", ".join(f"„{str(f.get('/TU') or n)}“" for n, f in list(felder.items())[:8])
    raise PdfAenderungFehler(f"Dieses Feld gibt es nicht. Vorhanden: {namen}.")


def ergaenzen(daten: bytes, auftrag: Dict[str, Any], zweites: "Tuple[Dict[str, Any], bytes] | None" = None) -> Tuple[Dict[str, Any], bytes]:
    """(Vorschau, neue Fassung). Beides entsteht im selben Schritt, damit die Vorschau genau das zeigt, was gespeichert wird."""
    if _ZWEITER.search(str(auftrag.get("text") or auftrag.get("rest") or auftrag.get("begriff"))):
        raise PdfAenderungFehler("Das klingt nach zwei Aufträgen. Bitte einen nach dem anderen.")
    leser = _oeffnen(daten)
    from pypdf import PdfWriter
    from pypdf.annotations import Text

    anzahl, hinweise, art = len(leser.pages), [], auftrag["art"]
    formular = leser.trailer["/Root"].get("/AcroForm")
    if formular is not None and (formular.get_object().get("/SigFlags") or 0):
        hinweise.append("Das PDF ist digital unterschrieben. Für die neue Fassung gilt die Unterschrift nicht.")
    name, wert, nachher = "", "", anzahl
    try:
        schreiber = PdfWriter(clone_from=leser)
        if art == "notiz":
            nr = anzahl if auftrag["seite"] == -1 else auftrag["seite"]
            if not 1 <= nr <= anzahl:
                raise PdfAenderungFehler(f"Das PDF hat nur {anzahl} Seite{'n' if anzahl != 1 else ''}." if nr else "Welche Seite meinst du?")
            feld = schreiber.pages[nr - 1].cropbox
            links, oben = float(feld.left) + 20, float(feld.top) - 20
            schreiber.add_annotation(nr - 1, Text(rect=(links, oben - 24, links + 24, oben), text=auftrag["text"]))
            schritt = f"Notiz auf Seite {nr}: „{auftrag['text']}“"
            hinweise.append("Die Notiz steht als kleines Symbol oben links auf der Seite, zum Antippen im PDF-Programm.")
        elif art in ("feld", "kreuz"):
            name, titel, wert = _feld(leser, auftrag["rest"], art, auftrag.get("setzen", False))
            alt = str(_felder(leser)[name].get("/V") or "")
            schreiber.update_page_form_field_values(None, {name: wert}, auto_regenerate=True)
            schritt = f"Feld „{titel}“ angekreuzt" if art == "kreuz" else f"Feld „{titel}“: „{wert}“" + (f" statt „{alt}“" if alt else "")
            if alt == wert:
                raise PdfAenderungFehler("Das steht dort schon.")
        else:
            assert zweites is not None
            treffer, daten2 = zweites
            anderes = _oeffnen(daten2)
            nachher = anzahl + len(anderes.pages)
            if nachher > MAX_SEITEN:
                raise PdfAenderungFehler(f"Zusammen wären das {nachher} Seiten, höchstens {MAX_SEITEN} gehen.")
            if anderes.trailer["/Root"].get("/AcroForm") is not None:
                hinweise.append("Ausfüllbare Felder des anderen PDFs können in der neuen Fassung fehlen.")
            schreiber.merge(0 if auftrag["vorn"] else anzahl, anderes, import_outline=False)
            schritt = (f"„{treffer['name']}“ aus {treffer['ordner'] or 'Hauptordner'} {'vorn' if auftrag['vorn'] else 'hinten'} angefügt, "
                       f"{len(anderes.pages)} Seite{'n' if len(anderes.pages) != 1 else ''}")
        ziel = io.BytesIO()
        schreiber.write(ziel)
        neu = ziel.getvalue()
        pruefung = _oeffnen(neu)
        fertig = len(pruefung.pages) == nachher and (not name or str((pruefung.get_fields() or {})[name].get("/V")) == wert)
    except PdfAenderungFehler:
        raise
    except Exception:
        raise PdfAenderungFehler("Die neue Fassung ließ sich nicht erzeugen. Das Original ist unverändert.") from None
    if not fertig:
        raise PdfAenderungFehler("Die neue Fassung ist unvollständig und wurde nicht gespeichert. Das Original ist unverändert.")
    return {"schritte": [schritt], "folge": [(n, 0) for n in range(1, anzahl + 1)], "vorher": anzahl, "nachher": nachher,
            "hinweise": hinweise}, neu
