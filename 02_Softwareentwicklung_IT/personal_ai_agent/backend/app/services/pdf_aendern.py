"""Seiten eines PDFs auf Zuruf drehen, löschen, behalten und verschieben (Issue #851).

Feste Regeln statt Sprachmodell: Der Inhalt bleibt auf dem Gerät. Jedes Wort des Satzes muss verstanden sein. „Lösche auf Seite 3
den Namen“ darf nie die ganze Seite 3 löschen. Seitenzahlen meinen immer das Original, auch bei mehreren Schritten in einem Satz.
"""
import io
import re
from typing import Any, Dict, List, Tuple

HINWEIS_PAKET = "Zum Ändern fehlt auf diesem Gerät das Paket pypdf. Einmal in Termux eingeben: pip install pypdf"
BEISPIEL = "Zum Beispiel: „Dreh Seite 2 nach rechts“, „Lösche Seite 3 bis 5“ oder „Verschiebe Seite 4 an den Anfang“."


class PdfAenderungFehler(Exception):
    """Text für den Nutzer."""


_ZAHLEN = {w: n for n, w in enumerate("eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split(), 1)}
_ORDNUNG = {w: n for n, w in enumerate("erste zweite dritte vierte fünfte sechste siebte achte neunte zehnte".split(), 1)}
_VERB = re.compile(
    r"\b(?:(?P<drehen>drehen?|drehe?|rotiere?n?)|(?P<loeschen>löschen?|lösch|entfernen?|entfern)"
    r"|(?P<behalten>behalten?|behalt)|(?P<verschieben>verschieben?|verschieb))\b")
_GRAD = re.compile(r"\b(?:um )?(90|180|270) grad\b")
_RICHTUNG = [(re.compile(r"\b(?:gegen den uhrzeigersinn|(?:nach )?links(?: herum)?)\b"), 270),
             (re.compile(r"\b(?:im uhrzeigersinn|(?:nach )?rechts(?: herum)?)\b"), 90),
             (re.compile(r"\bauf den kopf\b"), 180)]
_ZIEL = re.compile(r"\b(?:(?P<anfang>an den anfang|(?:ganz )?nach vorne?)|(?P<ende>ans ende|an das ende|(?:ganz )?nach hinten)"
                   r"|(?P<lage>vor|hinter|nach) (?:die )?seite (?P<nr>\d+))\b")
_SEITEN = re.compile(r"\bseiten? (\d+(?:(?: bis |-| und |, ?)(?:seite )?\d+)*)")
_FUELL = {"bitte", "mal", "mir", "die", "den", "das", "dem", "pdf", "und", "dann", "danach", "noch", "auch", "nur", "kannst", "könntest",
          "du", "jetzt", "paul", "orbi", "hey", "ey", "wieder", "im", "in", "raus"}


def _glatt(satz: str) -> str:
    s = " ".join(satz.lower().replace("°", " grad").split()).rstrip(".!? ")
    s = re.sub(r"\b(" + "|".join(_ORDNUNG) + r")[nrs]? seite\b", lambda m: f"seite {_ORDNUNG[m[1]]}", s)
    s = re.sub(r"\b(\d+)\. seite\b", r"seite \1", s)
    return re.sub(r"(?<=seite |eiten |. bis |. und )(" + "|".join(_ZAHLEN) + r")\b", lambda m: str(_ZAHLEN[m[1]]), s)


def _teile(s: str) -> List[Tuple[str, str]]:
    """Satz in (Art, Rest) zerlegen: „lösche Seite 3 und dreh …“ beginnt mit dem Verb, „Seite 3 löschen und …“ endet damit."""
    verben = list(_VERB.finditer(s))
    if not verben or len(verben) > 8:
        raise PdfAenderungFehler("Das habe ich nicht verstanden. " + BEISPIEL)
    am_ende = verben[0].group().endswith("en") and verben[0].start() > s.find("seite") >= 0
    grenzen = [0] + [v.end() for v in verben[:-1]] + [len(s)] if am_ende else [0] + [v.start() for v in verben[1:]] + [len(s)]
    teile = []
    for v, von, bis in zip(verben, grenzen, grenzen[1:]):
        teile.append((str(v.lastgroup), s[von:v.start()] + " " + s[v.end():bis]))
    return teile


def _seiten(rest: str, anzahl: int) -> Tuple[List[int], str]:
    rest = re.sub(r"\bletzten? seite\b", f"seite {anzahl}", rest)
    if re.search(r"\balle seiten\b", rest):
        return list(range(1, anzahl + 1)), re.sub(r"\balle seiten\b", " ", rest)
    gewaehlt: List[int] = []
    for m in _SEITEN.finditer(rest):
        for stueck in re.split(r" und |, ?", m[1].replace("seite ", "")):
            von, *bis = [int(z) for z in re.split(r" bis |-", stueck)]
            if len(bis) > 1 or (bis and bis[0] < von):
                raise PdfAenderungFehler("Diesen Seitenbereich habe ich nicht verstanden. " + BEISPIEL)
            if max([von, *bis]) > anzahl:
                raise PdfAenderungFehler(f"Das PDF hat nur {anzahl} Seite{'n' if anzahl != 1 else ''}.")
            gewaehlt += range(von, (bis[0] if bis else von) + 1)
    if not gewaehlt or min(gewaehlt) < 1:
        raise PdfAenderungFehler("Welche Seite meinst du? " + BEISPIEL)
    return sorted(set(gewaehlt)), _SEITEN.sub(" ", rest)


def _nenne(seiten: List[int]) -> str:
    bloecke: List[List[int]] = []
    for n in seiten:
        if bloecke and n == bloecke[-1][-1] + 1:
            bloecke[-1].append(n)
        else:
            bloecke.append([n])
    text = ", ".join(str(b[0]) if len(b) == 1 else f"{b[0]} bis {b[-1]}" for b in bloecke)
    return ("Seite " if len(seiten) == 1 else "Seiten ") + text


def plan(satz: str, anzahl: int) -> Dict[str, Any]:
    """Neue Seitenfolge als ``[(Originalseite, Drehung)]`` und die Schritte in Worten."""
    folge, schritte = [(n, 0) for n in range(1, anzahl + 1)], []
    for art, rest in _teile(_glatt(satz)):
        grad, ziel = None, None
        if art == "drehen":
            if len(re.findall(_SEITEN.pattern + r"|\bletzten? seite\b", rest)) > 1:       # „Seite 1 nach rechts und Seite 2 um 180 Grad“
                raise PdfAenderungFehler("Nenne bitte jede Drehung einzeln, zum Beispiel: Dreh Seite 1 nach rechts und dreh Seite 2 nach links.")
            if m := _GRAD.search(rest):
                grad, rest = int(m[1]), _GRAD.sub(" ", rest)
            richtungen = [(muster, wert) for muster, wert in _RICHTUNG if muster.search(rest)]
            if len(richtungen) > 1 or (not richtungen and grad in (None, 90)):
                raise PdfAenderungFehler("In welche Richtung soll ich drehen: nach rechts, nach links oder auf den Kopf?")
            if richtungen:
                muster, wert = richtungen[0]
                rest = muster.sub(" ", rest)
                grad = wert if grad in (None, 90) else (-grad if wert == 270 else grad) % 360
        elif art == "verschieben":
            ziel = _ZIEL.search(rest)
            if not ziel:
                raise PdfAenderungFehler("Wohin soll die Seite? Zum Beispiel an den Anfang, ans Ende oder hinter Seite 2.")
            rest = rest[:ziel.start()] + " " + rest[ziel.end():]
        seiten, rest = _seiten(rest, anzahl)
        fremd = [w for w in re.findall(r"\w+", rest) if w not in _FUELL]
        if fremd:
            raise PdfAenderungFehler(f"„{fremd[0]}“ habe ich nicht verstanden. Ich kann ganze Seiten ändern, keinen Text. " + BEISPIEL)
        da = {n for n, _ in folge}
        if weg := [n for n in seiten if n not in da]:
            raise PdfAenderungFehler(f"{_nenne(weg)} fällt in diesem Auftrag schon weg.")
        if art == "drehen":
            folge = [(n, (g + (grad or 0)) % 360 if n in seiten else g) for n, g in folge]
            schritte.append(f"{_nenne(seiten)}: {({90: 'nach rechts', 180: 'auf den Kopf', 270: 'nach links'})[grad or 0]} gedreht")
        elif art in ("loeschen", "behalten"):
            weg = [n for n, _ in folge if (n in seiten) == (art == "loeschen")]
            folge = [e for e in folge if e[0] not in weg]
            if not folge:
                raise PdfAenderungFehler("Dann bliebe keine Seite übrig.")
            if weg:
                schritte.append(f"{_nenne(sorted(weg))}: weggelassen")
        elif ziel:
            nr = int(ziel["nr"]) if ziel["nr"] else None
            bewegt, bleibt = [e for e in folge if e[0] in seiten], [e for e in folge if e[0] not in seiten]
            if nr is not None and nr not in {n for n, _ in bleibt}:
                raise PdfAenderungFehler(f"Seite {nr} ist als Ziel nicht vorhanden.")
            stelle = 0 if ziel["anfang"] else len(bleibt) if ziel["ende"] else \
                [n for n, _ in bleibt].index(nr or 0) + (0 if ziel["lage"] == "vor" else 1)
            folge = bleibt[:stelle] + bewegt + bleibt[stelle:]
            wohin = "an den Anfang" if ziel["anfang"] else "ans Ende" if ziel["ende"] else \
                f"{'vor' if ziel['lage'] == 'vor' else 'hinter'} Seite {nr}"
            schritte.append(f"{_nenne(seiten)}: {wohin} verschoben")
    if folge == [(n, 0) for n in range(1, anzahl + 1)]:
        raise PdfAenderungFehler("Damit würde sich nichts ändern.")
    return {"folge": folge, "schritte": schritte}


def ist_auftrag(satz: str) -> bool:
    """Für die Spracherkennung: Ist der ganze Satz ein Seitenauftrag? Die echte Seitenzahl steht erst beim PDF fest."""
    if len(satz) > 200 or not re.search(r"\bseiten?\b", satz, re.IGNORECASE):
        return False
    try:
        plan(satz, 100)
        return True
    except PdfAenderungFehler:
        return False


def _oeffnen(daten: bytes) -> Any:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise PdfAenderungFehler(HINWEIS_PAKET) from None
    try:
        leser = PdfReader(io.BytesIO(daten))
        if not leser.is_encrypted:
            len(leser.pages)
            return leser
    except Exception:
        raise PdfAenderungFehler("Dieses PDF lässt sich nicht ändern, die Datei ist beschädigt.") from None
    raise PdfAenderungFehler("Dieses PDF ist geschützt und lässt sich nicht ändern.")


def vorschau(daten: bytes, satz: str) -> Dict[str, Any]:
    leser = _oeffnen(daten)
    ergebnis = plan(satz, len(leser.pages))
    katalog, hinweise = leser.trailer["/Root"], []
    umgebaut = [n for n, _ in ergebnis["folge"]] != list(range(1, len(leser.pages) + 1))
    formular = katalog.get("/AcroForm")
    if formular is not None and (formular.get_object().get("/SigFlags") or 0):
        hinweise.append("Das PDF ist digital unterschrieben. Für die neue Fassung gilt die Unterschrift nicht.")
    if umgebaut and ("/Outlines" in katalog or formular is not None):
        hinweise.append("Lesezeichen und ausfüllbare Felder können in der neuen Fassung fehlen.")
    return {**ergebnis, "vorher": len(leser.pages), "hinweise": hinweise}


def aendern(daten: bytes, satz: str) -> bytes:
    """Neue Fassung als Bytes. ``daten`` bleibt unberührt."""
    leser = _oeffnen(daten)
    from pypdf import PdfWriter

    folge = plan(satz, len(leser.pages))["folge"]
    try:
        if [n for n, _ in folge] == list(range(1, len(leser.pages) + 1)):
            schreiber = PdfWriter(clone_from=leser)          # nur gedreht: Lesezeichen und Felder bleiben erhalten
        else:
            schreiber = PdfWriter()
            for n, _ in folge:
                schreiber.add_page(leser.pages[n - 1])
        for seite, (_, grad) in zip(schreiber.pages, folge):
            if grad:
                seite.rotate(grad)
        ziel = io.BytesIO()
        schreiber.write(ziel)
        neu = ziel.getvalue()
        fertig = len(_oeffnen(neu).pages)
    except PdfAenderungFehler:
        raise
    except Exception:
        raise PdfAenderungFehler("Die neue Fassung ließ sich nicht erzeugen. Das Original ist unverändert.") from None
    if fertig != len(folge):
        raise PdfAenderungFehler("Die neue Fassung ist unvollständig und wurde nicht gespeichert. Das Original ist unverändert.")
    return neu
