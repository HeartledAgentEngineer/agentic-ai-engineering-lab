"""Alltagsprotokoll S8: Auswertung fürs Chat-Werkzeug ``alltag_abfragen`` (rein, ohne Modell, 03.11.2026).

Das Ergebnis eines Werkzeugs geht als Text an das Sprachmodell (OpenRouter ZDR). Deshalb:

* ``originalworte`` (der eigene Satz) geht **nie** hinaus.
* Freitexte (Tätigkeit, eigene Gefühlsworte) nur geschwärzt: jeder bekannte Name wird zu
  „[Name]“ und nicht zurückübersetzt. Ohne lesbare Namensliste fallen die Freitexte ganz weg
  (fail-closed, wie die Glättung).
* Gefühle aus der festen Liste (``GRUNDGEFUEHLE``), Stimmung, Anspannung und Zeiten sind keine
  Namen und gehen unverändert hinaus.

Dazu die Verknüpfung mit dem Schlaf der Uhr: Stimmung und Anspannung nach den kürzeren und
nach den längeren Nächten (Teilung am Median). Nur ein Zusammenhang, keine Bewertung.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from app.services.alltag_rechnen import auswerten, block_zeile, dauer_text, nacht_zeile, schlafbloecke
from app.services.alltag_speicher import zeit_lesen
from app.services.alltag_struktur import GRUNDGEFUEHLE, STIMMUNG

Schwaerzer = Callable[[str], str]

STIMMUNG_WORT = dict(STIMMUNG)
MIN_TAGE_VERGLEICH = 4
_KUERZEL_NAME = re.compile(r"\[PERSON_\d+\]")
_KUERZEL_KONTAKT = re.compile(r"\[(EMAIL|PHONE)_\d+\]")


def schwaerzer(namen: Optional[Iterable[str]]) -> Optional[Schwaerzer]:
    """Text → Text mit „[Name]“ statt jedes bekannten Namens; ``None`` ohne Namensliste."""
    liste = [n for n in (namen or []) if isinstance(n, str) and n.strip()]
    if not liste:
        return None
    from app.services.pii_shield import schild_aus_namen

    schild = schild_aus_namen(liste)
    return lambda text: _KUERZEL_KONTAKT.sub("[Kontakt]", _KUERZEL_NAME.sub("[Name]", schild.encode(text or "")))


def _zahl(wert: Any, unten: float, oben: float) -> Optional[float]:
    if isinstance(wert, (int, float)) and not isinstance(wert, bool) and unten <= wert <= oben:
        return float(wert)
    return None


def _komma(wert: float) -> str:
    return f"{wert:.1f}".replace(".", ",")


def _datum_de(iso: str) -> str:
    j, m, t = iso.split("-")
    return f"{t}.{m}.{j}"


def _gefuehl_liste(e: Dict[str, Any]) -> List[Any]:
    """Gefühle nur als Liste — ein Text würde sonst in Buchstaben zerfallen."""
    roh = e.get("gefuehle")
    return roh if isinstance(roh, list) else []


def _gefuehle(e: Dict[str, Any], schwaerzen: Optional[Schwaerzer]) -> List[str]:
    erg = []
    for g in _gefuehl_liste(e):
        if not isinstance(g, str) or not g.strip():
            continue
        if g in GRUNDGEFUEHLE:
            erg.append(g)
        elif schwaerzen is not None:
            erg.append(schwaerzen(g.strip()))
    return erg


def stunden_zeile(e: Dict[str, Any], schwaerzen: Optional[Schwaerzer]) -> str:
    """„03.11. 14:40–15:40 · Tätigkeit · Stimmung gut (4) · Anspannung 30 · Gefühle“."""
    von, bis = zeit_lesen(e.get("von")), zeit_lesen(e.get("bis"))
    kopf = von.strftime("%d.%m. %H:%M") if von else "?"
    if bis:
        kopf += "–" + bis.strftime("%H:%M")
    teile = [kopf]
    taetigkeit = str(e.get("aktivitaet") or "").strip()
    if taetigkeit and schwaerzen is not None:
        teile.append(schwaerzen(taetigkeit))
    essen = str(e.get("essen") or "").strip()
    if essen:
        teile.append("🍽 " + (schwaerzen(essen) if schwaerzen is not None else essen))
    stimmung = _zahl(e.get("stimmung"), 1, 5)
    if stimmung is not None:
        teile.append(f"Stimmung {STIMMUNG_WORT.get(int(stimmung), '')} ({int(stimmung)})")
    anspannung = _zahl(e.get("anspannung"), 0, 100)
    if anspannung is not None:
        teile.append(f"Anspannung {int(anspannung)}")
    gefuehle = _gefuehle(e, schwaerzen)
    if gefuehle:
        teile.append(", ".join(gefuehle))
    return " · ".join(teile)


def _tag(e: Dict[str, Any]) -> Optional[str]:
    zeit = zeit_lesen(e.get("von") or e.get("bis"))
    return zeit.date().isoformat() if zeit else None


def _schnitt(werte: List[float]) -> Optional[float]:
    return round(sum(werte) / len(werte), 1) if werte else None


def tag_kennzahlen(stunden: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Je Tag: Anzahl Einträge, Schnitt von Stimmung/Anspannung, häufigste Grundgefühle."""
    roh: Dict[str, Dict[str, Any]] = {}
    for e in stunden or []:
        tag = _tag(e) if isinstance(e, dict) else None
        if not tag:
            continue
        t = roh.setdefault(tag, {"eintraege": 0, "stimmung": [], "anspannung": [], "gefuehle": Counter(),
                                 "mahlzeiten": 0})
        t["eintraege"] += 1
        if str(e.get("essen") or "").strip():
            t["mahlzeiten"] += 1
        for feld, unten, oben in (("stimmung", 1, 5), ("anspannung", 0, 100)):
            wert = _zahl(e.get(feld), unten, oben)
            if wert is not None:
                t[feld].append(wert)
        t["gefuehle"].update(g for g in _gefuehl_liste(e) if isinstance(g, str) and g in GRUNDGEFUEHLE)
    return {tag: {"eintraege": t["eintraege"], "stimmung": _schnitt(t["stimmung"]),
                  "anspannung": _schnitt(t["anspannung"]), "gefuehle": t["gefuehle"].most_common(3),
                  "gefuehle_alle": set(t["gefuehle"]), "mahlzeiten": t["mahlzeiten"]}
            for tag, t in sorted(roh.items())}


def _tageszeile(tag: str, k: Dict[str, Any]) -> str:
    teile = [f"{_datum_de(tag)}: {k['eintraege']} Eintrag" + ("" if k["eintraege"] == 1 else "e")]
    if k["stimmung"] is not None:
        teile.append(f"Stimmung im Schnitt {_komma(k['stimmung'])}")
    if k["anspannung"] is not None:
        teile.append(f"Anspannung {round(k['anspannung'])}")
    if k["gefuehle"]:
        teile.append("oft " + ", ".join(g for g, _ in k["gefuehle"]))
    if k.get("mahlzeiten"):
        teile.append(f"{k['mahlzeiten']} Mahlzeit" + ("" if k["mahlzeiten"] == 1 else "en"))
    return " · ".join(teile)


def _ohne_doppelte(naechte: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Abwaertskompatibler Hilfsaufruf: delegiert an schlafbloecke."""
    return schlafbloecke(naechte)


def _nacht_und_tag(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]],
                   nur_mit_phasen: bool = False) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """(Nacht, Tageskennzahlen) für jeden Tag mit Stimmung; die Nacht zählt zum Tag des Aufwachens.

    Mehrere Abschnitte zum selben Tag (unterbrochene Nacht) werden zu einer Nacht zusammengezählt;
    doppelt gemeldete (überlappende) Sitzungen zählen nur einmal.
    """
    nacht = {tag: n for tag, n in _naechte_je_tag(naechte).items() if n["phasen_bekannt"] or not nur_mit_phasen}
    return [(nacht[tag], k) for tag, k in tag_kennzahlen(stunden).items()
            if tag in nacht and k["stimmung"] is not None]


NACHT_BEGINN_SPAETESTENS = 12  # Uhr am Tag des Aufwachens
NACHT_ABEND_FRUEHESTENS = 18  # ab dieser Uhrzeit ist ein Block am Vortag der Anfang der nächsten Nacht


def _beginn(block: Dict[str, Any]) -> datetime:
    """Beginn des Blocks (Ortszeit) aus Tag des Aufwachens, Aufwachzeit und Dauer."""
    ende = datetime.fromisoformat(f"{block['nacht_zum']}T{block['aufwachen']}")
    return ende - timedelta(minutes=block.get("dauer_min") or 0)


def _nacht_tag(block: Dict[str, Any]) -> Optional[Tuple[str, bool]]:
    """(Tag der Nacht, nur Abendteil?) für einen Block ohne Nickerchen, oder None (Tagschlaf).

    Beginn vor 12 Uhr am Tag des Aufwachens: Nacht zu diesem Tag. Beginn ab 18 Uhr am selben Tag
    (endet also vor Mitternacht): Anfang der Nacht zum Folgetag.
    """
    beginn = _beginn(block)
    if beginn < datetime.fromisoformat(f"{block['nacht_zum']}T{NACHT_BEGINN_SPAETESTENS:02d}:00"):
        return block["nacht_zum"], False
    if beginn.hour >= NACHT_ABEND_FRUEHESTENS:
        return (date.fromisoformat(block["nacht_zum"]) + timedelta(days=1)).isoformat(), True
    return None


def _nacht_verbinden(erst: Dict[str, Any], dann: Dict[str, Any]) -> Dict[str, Any]:
    """Zwei Teile einer geteilten Nacht (Lücke über 3 Std.) zu einer Nacht; die Lücke ist eine Wachphase."""
    luecke = (int(dann["einschlafen"][:2]) * 60 + int(dann["einschlafen"][3:5])
              - int(erst["aufwachen"][:2]) * 60 - int(erst["aufwachen"][3:5])) % (24 * 60)
    summe = {f: (erst.get(f) or 0) + (dann.get(f) or 0)
             for f in ("schlaf_min", "rem_min", "tief_min", "leicht_min", "phasen_summe",
                       "wach_min_lueckenhaft", "ohne_phase_min")}
    return dict(dann, **summe,
                einschlafen=erst["einschlafen"],
                dauer_min=(erst.get("dauer_min") or 0) + luecke + (dann.get("dauer_min") or 0),
                wach_min=(erst.get("wach_min") or 0) + luecke + (dann.get("wach_min") or 0),
                wach_phasen=(erst.get("wach_phasen") or 0) + 1 + (dann.get("wach_phasen") or 0),
                phasen_bekannt=bool(erst.get("phasen_bekannt") and dann.get("phasen_bekannt")),
                **{f: list(erst.get(f) or []) + list(dann.get(f) or [])
                   for f in ("abschnitte", "wachphasen", "phasen")})


def _naechte_je_tag(naechte: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Eine Nacht je Tag des Aufwachens via alltag_rechnen.schlafbloecke (ohne Nickerchen).

    Zur Nacht zum Tag D zählen Blöcke, die vor D 12:00 beginnen, und Blöcke, die am Vortag ab
    18 Uhr beginnen und vor Mitternacht enden. Mehrere Teile (geteilte Nacht) werden in
    Beginn-Reihenfolge verbunden. Ein Abendschlaf ohne Morgenteil ist keine Nacht, und ein
    Abendschlaf am Tag D ersetzt die Nacht zum D nicht.
    """
    teile: Dict[str, List[Tuple[datetime, bool, Dict[str, Any]]]] = {}
    for b in schlafbloecke(naechte):
        zuordnung = None if b.get("nickerchen") else _nacht_tag(b)
        if zuordnung is not None:
            tag, abend = zuordnung
            teile.setdefault(tag, []).append((_beginn(b), abend, b))
    je_tag: Dict[str, Dict[str, Any]] = {}
    for tag in sorted(teile):
        liste = sorted(teile[tag], key=lambda t: t[0])
        if all(abend for _, abend, _ in liste):
            continue
        nacht = liste[0][2]
        for _, _, b in liste[1:]:
            nacht = _nacht_verbinden(nacht, b)
        je_tag[tag] = nacht
    return je_tag


def verknuepfung_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> str:
    """Stimmung/Anspannung nach kürzeren und längeren Nächten (Nacht zählt zum Tag des Aufwachens)."""
    paare: List[Tuple[int, Dict[str, Any]]] = sorted(
        ((n["schlaf_min"], k) for n, k in _nacht_und_tag(naechte, stunden)), key=lambda p: p[0])
    if len(paare) < MIN_TAGE_VERGLEICH:
        return (f"Schlaf und Stimmung: Zu wenige Tage mit beidem für einen Vergleich "
                f"({len(paare)} von mindestens {MIN_TAGE_VERGLEICH}).")
    haelfte = len(paare) // 2
    kurz, lang = paare[:haelfte], paare[-haelfte:]

    def schnitt(gruppe: List[Tuple[int, Dict[str, Any]]], feld: str) -> Optional[float]:
        return _schnitt([k[feld] for _, k in gruppe if k[feld] is not None])

    text = (f"Schlaf und Stimmung ({len(paare)} Tage): Nach den kürzeren Nächten "
            f"(bis {dauer_text(kurz[-1][0])}) lag die Stimmung im Schnitt bei "
            f"{_komma(schnitt(kurz, 'stimmung'))}, nach den längeren bei {_komma(schnitt(lang, 'stimmung'))}.")
    a_kurz, a_lang = schnitt(kurz, "anspannung"), schnitt(lang, "anspannung")
    if a_kurz is not None and a_lang is not None:
        text += f" Anspannung im Schnitt {round(a_kurz)} gegenüber {round(a_lang)}."
    return text + " Nur ein Zusammenhang über wenige Tage, kein Beweis."


# ── S10: Tageszeiten und Schlafqualität (nur Zahlen, kein Freitext) ─────────

TAGESZEITEN = (("morgens", range(5, 12)), ("nachmittags", range(12, 17)),
               ("abends", range(17, 22)), ("nachts", (22, 23, 0, 1, 2, 3, 4)))
MIN_EINTRAEGE_TAGESZEIT = 4


def _mittel(werte: List[float]) -> float:
    """Schnitt einer nicht leeren Liste, eine Nachkommastelle."""
    return round(sum(werte) / len(werte), 1)


def tageszeit_text(stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Stimmung und Anspannung je Tageszeit (Beginn des Eintrags, Ortszeit) — ``None`` bei zu wenig."""
    werte: Dict[str, Dict[str, List[float]]] = {name: {"stimmung": [], "anspannung": []} for name, _ in TAGESZEITEN}
    for e in stunden or []:
        von = zeit_lesen(e.get("von")) if isinstance(e, dict) else None
        if von is None:
            continue
        stimmung = _zahl(e.get("stimmung"), 1, 5)
        if stimmung is None:
            continue
        name = next(n for n, stunden_ in TAGESZEITEN if von.hour in stunden_)
        werte[name]["stimmung"].append(stimmung)
        anspannung = _zahl(e.get("anspannung"), 0, 100)
        if anspannung is not None:
            werte[name]["anspannung"].append(anspannung)
    belegt = [(n, w) for n, w in werte.items() if w["stimmung"]]
    if sum(len(w["stimmung"]) for _, w in belegt) < MIN_EINTRAEGE_TAGESZEIT or len(belegt) < 2:
        return None
    text = "Tageszeiten, Stimmung im Schnitt (Einträge): " + " · ".join(
        f"{n} {_komma(_mittel(w['stimmung']))} ({len(w['stimmung'])})" for n, w in belegt) + "."
    spannung = [f"{n} {round(_mittel(w['anspannung']))}" for n, w in belegt if w["anspannung"]]
    if spannung:
        text += " Anspannung: " + " · ".join(spannung) + "."
    return text


def schlafqualitaet_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Stimmung nach Tiefschlaf (Teilung am Median) und nach Nächten mit/ohne Aufwachen.

    Nur Nächte, für die die Uhr Schlafphasen geliefert hat. ``None``, wenn nichts zu vergleichen ist.
    """
    paare = sorted(_nacht_und_tag(naechte, stunden, nur_mit_phasen=True), key=lambda p: p[0]["tief_min"])
    saetze: List[str] = []
    if len(paare) >= MIN_TAGE_VERGLEICH:
        haelfte = len(paare) // 2
        wenig, viel = paare[:haelfte], paare[-haelfte:]
        saetze.append(
            f"Tiefschlaf und Stimmung ({len(paare)} Tage): Nach den Nächten mit weniger Tiefschlaf "
            f"(bis {dauer_text(wenig[-1][0]['tief_min'])}) lag die Stimmung im Schnitt bei "
            f"{_komma(_mittel([k['stimmung'] for _, k in wenig]))}, nach denen mit mehr bei "
            f"{_komma(_mittel([k['stimmung'] for _, k in viel]))}.")
    ruhig = [k["stimmung"] for n, k in paare if n["wach_phasen"] == 0]
    unruhig = [k["stimmung"] for n, k in paare if n["wach_phasen"] > 0]
    if len(ruhig) >= 2 and len(unruhig) >= 2:
        saetze.append(f"Ohne nächtliches Aufwachen ({len(ruhig)} Nächte) Stimmung im Schnitt "
                      f"{_komma(_mittel(ruhig))}, mit Aufwachen ({len(unruhig)} Nächte) "
                      f"{_komma(_mittel(unruhig))}.")
    if not saetze:
        return None
    return " ".join(saetze) + " Nur ein Zusammenhang, kein Beweis."


# ── S11: Wochentage und Gefühle nach Schlaf (nur Zahlen und Grundgefühle) ───

WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MIN_TAGE_WOCHENTAG = 2


def wochentag_text(stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Stimmung je Wochentag (Schnitt der Tagesschnitte), nur Wochentage mit mindestens zwei Tagen."""
    je_wochentag: Dict[int, List[float]] = {}
    for tag, k in tag_kennzahlen(stunden).items():
        if k["stimmung"] is not None:
            je_wochentag.setdefault(date.fromisoformat(tag).weekday(), []).append(k["stimmung"])
    belegt = [(WOCHENTAGE[w], werte) for w, werte in sorted(je_wochentag.items())
              if len(werte) >= MIN_TAGE_WOCHENTAG]
    if len(belegt) < 2:
        return None
    return "Wochentage, Stimmung im Schnitt (Tage): " + " · ".join(
        f"{n} {_komma(_mittel(w))} ({len(w)})" for n, w in belegt) + "."


def gefuehle_nach_schlaf_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """An wie vielen Tagen nach den kürzeren bzw. längeren Nächten (Median) welches Grundgefühl vorkam."""
    paare = sorted(_nacht_und_tag(naechte, stunden), key=lambda p: p[0]["schlaf_min"])
    if len(paare) < MIN_TAGE_VERGLEICH:
        return None
    haelfte = len(paare) // 2
    kurz, lang = paare[:haelfte], paare[-haelfte:]
    belegt = []
    for g in GRUNDGEFUEHLE:
        nach_kurz = sum(g in k["gefuehle_alle"] for _, k in kurz)
        nach_lang = sum(g in k["gefuehle_alle"] for _, k in lang)
        if nach_kurz or nach_lang:
            belegt.append(f"{g} {nach_kurz} / {nach_lang}")
    if not belegt:
        return None
    return (f"Gefühle nach kürzeren / längeren Nächten (Tage mit dem Gefühl, je {haelfte} Tage): "
            + " · ".join(belegt) + ". Nur ein Zusammenhang, kein Beweis.")


# ── S12: Einschlafzeit und Stimmung ─────────────────────────────────────────

def _abend_minuten(uhrzeit: str) -> int:
    """„HH:MM“ → Minuten ab 12 Uhr mittags, damit 00:30 nach 23:00 kommt."""
    std, minute = (int(x) for x in uhrzeit.split(":"))
    return (std * 60 + minute - 12 * 60) % (24 * 60)


def einschlafzeit_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Stimmung/Anspannung nach früherem und späterem Einschlafen (Teilung am Median)."""
    paare = sorted(_nacht_und_tag(naechte, stunden), key=lambda p: _abend_minuten(p[0]["einschlafen"]))
    if len(paare) < MIN_TAGE_VERGLEICH:
        return None
    haelfte = len(paare) // 2
    frueh, spaet = paare[:haelfte], paare[-haelfte:]

    def schnitt(gruppe: List[Tuple[Dict[str, Any], Dict[str, Any]]], feld: str) -> Optional[float]:
        return _schnitt([k[feld] for _, k in gruppe if k[feld] is not None])

    text = (f"Einschlafzeit und Stimmung ({len(paare)} Tage): Nach früherem Einschlafen "
            f"(bis {frueh[-1][0]['einschlafen']}) lag die Stimmung im Schnitt bei "
            f"{_komma(schnitt(frueh, 'stimmung'))}, nach späterem bei {_komma(schnitt(spaet, 'stimmung'))}.")
    a_frueh, a_spaet = schnitt(frueh, "anspannung"), schnitt(spaet, "anspannung")
    if a_frueh is not None and a_spaet is not None:
        text += f" Anspannung im Schnitt {round(a_frueh)} gegenüber {round(a_spaet)}."
    return text + " Nur ein Zusammenhang, kein Beweis."


# ── Nickerchen und die Nacht danach (10.11.2026) ────────────────────────────

MIN_TAGE_NICKERCHEN = 3


def _uhrzeit_aus_abend_minuten(minuten: float) -> str:
    """Gegenstück zu ``_abend_minuten``: Minuten ab 12 Uhr mittags → „HH:MM“."""
    gesamt = (int(round(minuten)) + 12 * 60) % (24 * 60)
    return f"{gesamt // 60:02d}:{gesamt % 60:02d}"


def nickerchen_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]],
                    fenster: Optional[List[str]] = None) -> Optional[str]:
    """Nickerchen im Zeitraum, die Nacht danach und die Stimmung des Tages, verglichen mit
    Tagen ohne Nickerchen. Ein Nickerchen zählt zum Tag, an dem es endet. ``None`` ohne Nickerchen.

    ``fenster`` (Tage JJJJ-MM-TT) begrenzt Nickerchen und Vergleichstage, z. B. auf die Woche,
    wenn mehr Nächte übergeben werden. Die Nacht danach darf außerhalb liegen.
    """
    im_fenster = (lambda tag: True) if fenster is None else set(fenster).__contains__
    bloecke = schlafbloecke(naechte)
    nicker = [b for b in bloecke if b.get("nickerchen") and im_fenster(b["nacht_zum"])]
    if not nicker:
        return None
    nacht = _naechte_je_tag(naechte)
    nicker_tage = {b["nacht_zum"] for b in nicker}
    # Ein Tag gilt als erfasst, wenn die Uhr an ihm eine Nacht oder ein Nickerchen kennt.
    tage = {tag for tag in set(nacht) | nicker_tage if im_fenster(tag)}
    # dauer_text endet auf „Min.“ oder „Std.“ und bringt den Satzpunkt schon mit.
    text = (f"Nickerchen: {len(nicker)} im Zeitraum, im Schnitt "
            f"{dauer_text(round(_mittel([b['schlaf_min'] for b in nicker])))}").rstrip(".") + "."

    danach: Dict[bool, List[Dict[str, Any]]] = {True: [], False: []}
    for tag in tage:
        folgende = nacht.get((date.fromisoformat(tag) + timedelta(days=1)).isoformat())
        if folgende:
            danach[tag in nicker_tage].append(folgende)
    kennzahlen = tag_kennzahlen(stunden)
    stimmung: Dict[bool, List[float]] = {True: [], False: []}
    for tag in tage:
        wert = kennzahlen.get(tag, {}).get("stimmung")
        if wert is not None:
            stimmung[tag in nicker_tage].append(wert)

    def genug(gruppen: Dict[bool, list]) -> bool:
        return all(len(g) >= MIN_TAGE_NICKERCHEN for g in gruppen.values())

    teile: List[str] = []
    if genug(danach):
        def nacht_schnitt(gruppe: List[Dict[str, Any]]) -> Tuple[str, str]:
            return (dauer_text(round(_mittel([n["schlaf_min"] for n in gruppe]))),
                    _uhrzeit_aus_abend_minuten(_mittel([_abend_minuten(n["einschlafen"]) for n in gruppe])))
        mit_dauer, mit_uhr = nacht_schnitt(danach[True])
        ohne_dauer, ohne_uhr = nacht_schnitt(danach[False])
        teile.append(f"Nacht nach einem Nickerchen im Schnitt {mit_dauer}, eingeschlafen um {mit_uhr} "
                     f"({len(danach[True])} Nächte); nach Tagen ohne {ohne_dauer}, um {ohne_uhr} "
                     f"({len(danach[False])} Nächte).")
    if genug(stimmung):
        teile.append(f"Stimmung an Tagen mit Nickerchen im Schnitt {_komma(_mittel(stimmung[True]))} "
                     f"({len(stimmung[True])} Tage), sonst {_komma(_mittel(stimmung[False]))} "
                     f"({len(stimmung[False])} Tage).")
    if not teile:
        return (text + " Für einen Vergleich mit Tagen ohne Nickerchen zu wenige Tage "
                f"(mindestens {MIN_TAGE_NICKERCHEN} je Gruppe).")
    return " ".join([text] + teile + ["Nur ein Zusammenhang, kein Beweis."])


# ── Anspannung am Abend und die Nacht danach (10.11.2026) ───────────────────

ABEND_STUNDEN = dict(TAGESZEITEN)["abends"]


def abendanspannung_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Dauer und Einschlafzeit der Nacht nach ruhigeren und angespannteren Abenden (Teilung am
    Median der Abend-Anspannung). Abend wie bei den Tageszeiten: Beginn des Eintrags 17–21 Uhr.
    ``None`` bei weniger als ``MIN_TAGE_VERGLEICH`` Abenden mit einer Nacht danach.
    """
    abend: Dict[str, List[float]] = {}
    for e in stunden or []:
        von = zeit_lesen(e.get("von")) if isinstance(e, dict) else None
        wert = _zahl(e.get("anspannung"), 0, 100) if von else None
        if von is not None and wert is not None and von.hour in ABEND_STUNDEN:
            abend.setdefault(von.date().isoformat(), []).append(wert)
    nacht = _naechte_je_tag(naechte)
    paare: List[Tuple[float, Dict[str, Any]]] = []
    for tag, werte in abend.items():
        folgende = nacht.get((date.fromisoformat(tag) + timedelta(days=1)).isoformat())
        if folgende:
            paare.append((_mittel(werte), folgende))
    if len(paare) < MIN_TAGE_VERGLEICH:
        return None
    paare.sort(key=lambda p: p[0])
    haelfte = len(paare) // 2
    ruhig, angespannt = paare[:haelfte], paare[-haelfte:]

    def nacht_schnitt(gruppe: List[Tuple[float, Dict[str, Any]]]) -> Tuple[str, str]:
        return (dauer_text(round(_mittel([n["schlaf_min"] for _, n in gruppe]))),
                _uhrzeit_aus_abend_minuten(_mittel([_abend_minuten(n["einschlafen"]) for _, n in gruppe])))

    r_dauer, r_uhr = nacht_schnitt(ruhig)
    a_dauer, a_uhr = nacht_schnitt(angespannt)
    return (f"Anspannung am Abend und die Nacht danach ({len(paare)} Abende): Nach ruhigeren Abenden "
            f"(Anspannung bis {round(ruhig[-1][0])}) dauerte die Nacht im Schnitt {r_dauer}, eingeschlafen "
            f"um {r_uhr}; nach angespannteren {a_dauer}, um {a_uhr}. Nur ein Zusammenhang, kein Beweis.")


# ── Schlafrhythmus: Regelmäßigkeit und Wochenende (10.11.2026) ──────────────

MIN_NAECHTE_RHYTHMUS = 4
MIN_WOCHENENDE, MIN_WOCHENTAGE = 2, 3
TAG_MIN = 24 * 60


def _lage(uhrzeiten: List[str]) -> Tuple[str, int, str, str]:
    """Schnitt, mittlere Abweichung in Minuten, früheste und späteste Uhrzeit.

    Uhrzeiten liegen auf einem Kreis. Ohne festen Bezugspunkt wird der Kreis in der größten Lücke
    zwischen den tatsächlichen Zeiten aufgeschnitten und erst dann gemittelt. So kippt weder 00:30
    neben 23:00 noch ein Aufwachen um 18:40 neben 08:00 den Schnitt (Hermes-Einwand 10.11.2026).
    """
    werte = sorted((int(u[:2]) * 60 + int(u[3:5]), u) for u in uhrzeiten)
    # Lücke hinter jedem Wert; hinter dem letzten geht es über Mitternacht zum ersten.
    luecken = [werte[i + 1][0] - werte[i][0] for i in range(len(werte) - 1)]
    luecken.append(werte[0][0] + TAG_MIN - werte[-1][0])
    beginn = werte[(luecken.index(max(luecken)) + 1) % len(werte)][0]
    verschoben = sorted(((m - beginn) % TAG_MIN, u) for m, u in werte)
    schnitt = sum(m for m, _ in verschoben) / len(verschoben)
    abweichung = round(sum(abs(m - schnitt) for m, _ in verschoben) / len(verschoben))
    mitte = (round(schnitt) + beginn) % TAG_MIN
    return f"{mitte // 60:02d}:{mitte % 60:02d}", abweichung, verschoben[0][1], verschoben[-1][1]


def schlafrhythmus_text(naechte: List[Dict[str, Any]], tage: Optional[Iterable[str]] = None) -> Optional[str]:
    """Wie regelmäßig Einschlafen und Aufwachen sind; dazu Wochenende (Nächte zum Samstag und
    Sonntag) gegen Wochentage, wenn beide genug Nächte haben. Nickerchen zählen nicht.
    ``tage`` begrenzt auf diese Tage des Aufwachens. ``None`` unter ``MIN_NAECHTE_RHYTHMUS`` Nächten.
    """
    erlaubt = set(tage) if tage is not None else None
    liste = [n for tag, n in sorted(_naechte_je_tag(naechte).items()) if erlaubt is None or tag in erlaubt]
    if len(liste) < MIN_NAECHTE_RHYTHMUS:
        return None
    e_schnitt, e_abw, e_frueh, e_spaet = _lage([n["einschlafen"] for n in liste])
    a_schnitt, a_abw, a_frueh, a_spaet = _lage([n["aufwachen"] for n in liste])
    text = (f"Schlafrhythmus ({len(liste)} Nächte): eingeschlafen im Schnitt um {e_schnitt}, meist ± {e_abw} Min. "
            f"(frühestens {e_frueh}, spätestens {e_spaet}); aufgewacht um {a_schnitt}, meist ± {a_abw} Min. "
            f"(frühestens {a_frueh}, spätestens {a_spaet}).")
    wochenende = [n for n in liste if date.fromisoformat(n["nacht_zum"]).weekday() >= 5]
    unter_der_woche = [n for n in liste if date.fromisoformat(n["nacht_zum"]).weekday() < 5]
    if len(wochenende) >= MIN_WOCHENENDE and len(unter_der_woche) >= MIN_WOCHENTAGE:
        def schnitt(gruppe: List[Dict[str, Any]], feld: str) -> str:
            return _lage([n[feld] for n in gruppe])[0]
        text += (f" Am Wochenende eingeschlafen um {schnitt(wochenende, 'einschlafen')} und aufgewacht "
                 f"um {schnitt(wochenende, 'aufwachen')}, unter der Woche um "
                 f"{schnitt(unter_der_woche, 'einschlafen')} und {schnitt(unter_der_woche, 'aufwachen')}.")
    return text


# ── Schlafdauer je Wochentag (16.11.2026) ───────────────────────────────────

WOCHENTAG_SCHLAF_ETWA_MIN = 10  # kleinere Spanne gilt als „kaum Unterschied“


def _wochentage_nennen(namen: List[str]) -> str:
    if len(namen) == 1:
        return f"in der Nacht zum {namen[0]}"
    return f"in den Nächten zum {', '.join(namen[:-1])} und {namen[-1]}"


def schlafdauer_wochentag_text(naechte: List[Dict[str, Any]]) -> Optional[str]:
    """Schlafdauer im Schnitt je Wochentag der Nacht (Tag des Aufwachens), dazu die kürzeste und
    die längste. Nur Wochentage mit mindestens ``MIN_TAGE_WOCHENTAG`` Nächten; ``None``, wenn
    weniger als zwei Wochentage so belegt sind. Nickerchen zählen nicht.
    """
    je_wochentag: Dict[int, List[float]] = {}
    for tag, n in _naechte_je_tag(naechte).items():
        je_wochentag.setdefault(date.fromisoformat(tag).weekday(), []).append(n["schlaf_min"])
    belegt = [(WOCHENTAGE[w], round(_mittel(werte)), len(werte)) for w, werte in sorted(je_wochentag.items())
              if len(werte) >= MIN_TAGE_WOCHENTAG]
    if len(belegt) < 2:
        return None
    anzahl = sum(n for _, _, n in belegt)
    text = (f"Schlafdauer je Wochentag ({anzahl} Nächte; Nacht zum Wochentag, Schnitt, in Klammern die Nächte): "
            + " · ".join(f"{name} {dauer_text(schnitt)} ({n})" for name, schnitt, n in belegt) + ".")
    kurz, lang = min(s for _, s, _ in belegt), max(s for _, s, _ in belegt)
    if lang - kurz < WOCHENTAG_SCHLAF_ETWA_MIN:
        return text + " Kaum Unterschied zwischen den Wochentagen."
    return (text + f" Am kürzesten {_wochentage_nennen([w for w, s, _ in belegt if s == kurz])}, "
            f"am längsten {_wochentage_nennen([w for w, s, _ in belegt if s == lang])}.")


# ── Regelmäßig eingeschlafen und Stimmung (11.11.2026) ──────────────────────

UEBLICH_TOLERANZ_MIN = 60
MIN_TAGE_JE_GRUPPE_REGEL = 3


def regelmaessigkeit_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Stimmung (und Anspannung) am Tag nach Nächten nahe der üblichen Einschlafzeit gegen Tage
    nach Nächten mit mehr als ``UEBLICH_TOLERANZ_MIN`` Abweichung – früher wie später.

    Die übliche Zeit ist der Kreis-Schnitt (``_lage``) der verglichenen Nächte. ``None`` unter
    ``MIN_TAGE_VERGLEICH`` Tagen oder wenn eine Gruppe weniger als ``MIN_TAGE_JE_GRUPPE_REGEL`` hat.
    """
    paare = _nacht_und_tag(naechte, stunden)
    if len(paare) < MIN_TAGE_VERGLEICH:
        return None
    ueblich = _lage([n["einschlafen"] for n, _ in paare])[0]
    ueblich_min = int(ueblich[:2]) * 60 + int(ueblich[3:5])

    def abweichung(uhrzeit: str) -> int:
        rest = (int(uhrzeit[:2]) * 60 + int(uhrzeit[3:5]) - ueblich_min) % TAG_MIN
        return min(rest, TAG_MIN - rest)

    nah = [k for n, k in paare if abweichung(n["einschlafen"]) <= UEBLICH_TOLERANZ_MIN]
    fern = [k for n, k in paare if abweichung(n["einschlafen"]) > UEBLICH_TOLERANZ_MIN]
    if len(nah) < MIN_TAGE_JE_GRUPPE_REGEL or len(fern) < MIN_TAGE_JE_GRUPPE_REGEL:
        return None

    def schnitt(gruppe: List[Dict[str, Any]], feld: str) -> Optional[float]:
        return _schnitt([k[feld] for k in gruppe if k[feld] is not None])

    text = (f"Regelmäßig eingeschlafen und Stimmung ({len(paare)} Tage): Nach Nächten nahe der üblichen "
            f"Einschlafzeit ({ueblich} ± {UEBLICH_TOLERANZ_MIN} Min.) lag die Stimmung im Schnitt bei "
            f"{_komma(schnitt(nah, 'stimmung'))} ({len(nah)} Tage), nach Nächten mit mehr Abweichung bei "
            f"{_komma(schnitt(fern, 'stimmung'))} ({len(fern)} Tage).")
    a_nah, a_fern = schnitt(nah, "anspannung"), schnitt(fern, "anspannung")
    if a_nah is not None and a_fern is not None:
        text += f" Anspannung im Schnitt {round(a_nah)} gegenüber {round(a_fern)}."
    return text + " Nur ein Zusammenhang, kein Beweis."


# ── Kurze Nächte in Folge und Stimmung (11.11.2026) ─────────────────────────

MIN_TAGE_JE_GRUPPE_FOLGE = 3


def kurze_naechte_folge_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Stimmung (und Anspannung) nach zwei kurzen Nächten hintereinander gegen Tage nach einer Nacht
    im üblichen Bereich oder länger.

    Kurz heißt: kürzer als der Median aller übergebenen Nächte (der eigene übliche Schlaf). Zur
    Folge gehört Tag D, wenn die Nacht zum D und die Nacht zum D-1 kurz sind; zu „normal“, wenn die
    Nacht zum D mindestens den Median erreicht. Eine einzelne kurze Nacht zählt in keiner Gruppe.
    ``None`` bei weniger als ``MIN_TAGE_JE_GRUPPE_FOLGE`` Tagen in einer Gruppe.
    """
    nacht = _naechte_je_tag(naechte)
    if len(nacht) < MIN_TAGE_VERGLEICH:
        return None
    ueblich = median(n["schlaf_min"] for n in nacht.values())
    kennzahlen = tag_kennzahlen([e for e in stunden or [] if isinstance(e, dict) and e.get("art", "stunde") == "stunde"])

    def kurz(tag: str) -> bool:
        return tag in nacht and nacht[tag]["schlaf_min"] < ueblich

    folge: List[Dict[str, Any]] = []
    normal: List[Dict[str, Any]] = []
    for tag, k in kennzahlen.items():
        if k["stimmung"] is None or tag not in nacht:
            continue
        vortag = (date.fromisoformat(tag) - timedelta(days=1)).isoformat()
        if kurz(tag) and kurz(vortag):
            folge.append(k)
        elif not kurz(tag):
            normal.append(k)
    if len(folge) < MIN_TAGE_JE_GRUPPE_FOLGE or len(normal) < MIN_TAGE_JE_GRUPPE_FOLGE:
        return None

    def schnitt(gruppe: List[Dict[str, Any]], feld: str) -> Optional[float]:
        return _schnitt([k[feld] for k in gruppe if k[feld] is not None])

    text = (f"Kurze Nächte in Folge und Stimmung ({len(folge) + len(normal)} Tage): Nach zwei kurzen Nächten "
            f"hintereinander (je kürzer als dein üblicher Schlaf von {dauer_text(round(ueblich))}) lag die "
            f"Stimmung im Schnitt bei {_komma(schnitt(folge, 'stimmung'))} ({len(folge)} Tage), nach einer "
            f"Nacht im üblichen Bereich oder länger bei {_komma(schnitt(normal, 'stimmung'))} ({len(normal)} Tage).")
    a_folge, a_normal = schnitt(folge, "anspannung"), schnitt(normal, "anspannung")
    if a_folge is not None and a_normal is not None:
        text += f" Anspannung im Schnitt {round(a_folge)} gegenüber {round(a_normal)}."
    return text + " Nur ein Zusammenhang, kein Beweis."


# ── Gefühle am Tag und die Nacht danach (16.11.2026) ────────────────────────

MIN_TAGE_JE_GRUPPE_GEFUEHL = 3
GEFUEHLE_NACHT_HOECHSTENS = 3


def gefuehle_nacht_danach_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]]) -> Optional[str]:
    """Schlafdauer der Nacht nach Tagen mit einem Grundgefühl gegen die übrigen Tage mit Gefühlen.

    Gegenstück zu ``gefuehle_nach_schlaf_text``: Gefühl am Tag D → Nacht zum D+1. Es zählen nur Tage
    mit mindestens einem Grundgefühl und einer Nacht danach. Je Gefühl beide Gruppen mit mindestens
    ``MIN_TAGE_JE_GRUPPE_GEFUEHL`` Tagen; gezeigt werden die ``GEFUEHLE_NACHT_HOECHSTENS`` Gefühle mit
    dem größten Unterschied (bei Gleichstand in der Reihenfolge der Grundgefühle).
    """
    nacht = _naechte_je_tag(naechte)
    kennzahlen = tag_kennzahlen([e for e in stunden or [] if isinstance(e, dict) and e.get("art", "stunde") == "stunde"])
    paare: List[Tuple[set, int]] = []
    for tag, k in kennzahlen.items():
        folgende = nacht.get((date.fromisoformat(tag) + timedelta(days=1)).isoformat())
        if k["gefuehle_alle"] and folgende:
            paare.append((k["gefuehle_alle"], folgende["schlaf_min"]))
    if len(paare) < MIN_TAGE_VERGLEICH:
        return None
    vergleiche = []
    for g in GRUNDGEFUEHLE:
        mit = [m for gefuehle, m in paare if g in gefuehle]
        ohne = [m for gefuehle, m in paare if g not in gefuehle]
        if len(mit) >= MIN_TAGE_JE_GRUPPE_GEFUEHL and len(ohne) >= MIN_TAGE_JE_GRUPPE_GEFUEHL:
            vergleiche.append((g, _mittel(mit), len(mit), _mittel(ohne), len(ohne)))
    if not vergleiche:
        return None
    vergleiche.sort(key=lambda v: -abs(v[1] - v[3]))  # stabil: Gleichstand bleibt in Grundgefühl-Reihenfolge
    teile = [f"{'Nach' if i == 0 else 'nach'} Tagen mit {g} {'schliefst du im Schnitt ' if i == 0 else ''}"
             f"{dauer_text(round(m))} ({a} Tage), an den übrigen {dauer_text(round(o))} ({b} Tage)"
             for i, (g, m, a, o, b) in enumerate(vergleiche[:GEFUEHLE_NACHT_HOECHSTENS])]
    return (f"Gefühle am Tag und die Nacht danach ({len(paare)} Tage mit Gefühlen): " + "; ".join(teile)
            + ". Nur ein Zusammenhang, kein Beweis.")


# ── Diese Woche gegenüber der Woche davor (10.11.2026) ──────────────────────

MIN_TAGE_JE_WOCHE = 3


def wochenvergleich_text(stunden: List[Dict[str, Any]], naechte: List[Dict[str, Any]], bis: str) -> Optional[str]:
    """Die sieben Tage bis ``bis`` gegen die sieben davor: Stimmung und Anspannung (Schnitt der
    Tagesschnitte) und Schlafdauer und Einschlafzeit (Nacht zum Tag des Aufwachens, ohne Nickerchen).
    Jeder Teil erst ab ``MIN_TAGE_JE_WOCHE`` Tagen bzw. Nächten je Woche; ``None`` ohne einen Teil.
    """
    ende = date.fromisoformat(bis)
    diese = {(ende - timedelta(days=i)).isoformat() for i in range(WOCHE_TAGE)}
    davor = {(ende - timedelta(days=i)).isoformat() for i in range(WOCHE_TAGE, 2 * WOCHE_TAGE)}
    kennzahlen = tag_kennzahlen([e for e in stunden or [] if isinstance(e, dict) and e.get("art", "stunde") == "stunde"])
    nacht = _naechte_je_tag(naechte)
    teile: List[str] = []

    def werte(woche_tage: set, feld: str) -> List[float]:
        return [k[feld] for tag, k in kennzahlen.items() if tag in woche_tage and k[feld] is not None]

    s_jetzt, s_vorher = werte(diese, "stimmung"), werte(davor, "stimmung")
    if len(s_jetzt) >= MIN_TAGE_JE_WOCHE and len(s_vorher) >= MIN_TAGE_JE_WOCHE:
        teil = (f"Stimmung im Schnitt {_komma(_mittel(s_jetzt))} statt {_komma(_mittel(s_vorher))} "
                f"({len(s_jetzt)} und {len(s_vorher)} Tage)")
        a_jetzt, a_vorher = werte(diese, "anspannung"), werte(davor, "anspannung")
        if len(a_jetzt) >= MIN_TAGE_JE_WOCHE and len(a_vorher) >= MIN_TAGE_JE_WOCHE:
            teil += f", Anspannung {round(_mittel(a_jetzt))} statt {round(_mittel(a_vorher))}"
        teile.append(teil)
    n_jetzt = [n for tag, n in nacht.items() if tag in diese]
    n_vorher = [n for tag, n in nacht.items() if tag in davor]
    if len(n_jetzt) >= MIN_TAGE_JE_WOCHE and len(n_vorher) >= MIN_TAGE_JE_WOCHE:
        def dauer(gruppe: List[Dict[str, Any]]) -> str:
            return dauer_text(round(_mittel([n["schlaf_min"] for n in gruppe])))
        teile.append(f"Schlaf {dauer(n_jetzt)} statt {dauer(n_vorher)}, eingeschlafen um "
                     f"{_lage([n['einschlafen'] for n in n_jetzt])[0]} statt "
                     f"{_lage([n['einschlafen'] for n in n_vorher])[0]} ({len(n_jetzt)} und {len(n_vorher)} Nächte)")
    if not teile:
        return None
    return "Diese Woche gegenüber der Woche davor: " + "; ".join(teile) + "."


# ── Letzte Nacht gegenüber dem eigenen Schnitt (11.11.2026) ─────────────────

NACHT_VERGLEICH_TAGE = 14
MIN_NAECHTE_NACHT_VERGLEICH = 4


def nacht_vergleich(naechte: List[Dict[str, Any]], datum: str) -> Optional[Dict[str, int]]:
    """Die Nacht zum ``datum`` gegen den Schnitt der bis zu ``NACHT_VERGLEICH_TAGE`` Nächte davor
    (ohne Nickerchen, ohne die Nacht selbst). ``None`` ohne diese Nacht oder unter
    ``MIN_NAECHTE_NACHT_VERGLEICH`` Nächten davor. Nur Minuten, kein Text.
    """
    je_tag = _naechte_je_tag(naechte)
    heute = je_tag.get(datum)
    if not heute:
        return None
    ab = (date.fromisoformat(datum) - timedelta(days=NACHT_VERGLEICH_TAGE)).isoformat()
    davor = [n["schlaf_min"] for tag, n in je_tag.items() if ab <= tag < datum]
    if len(davor) < MIN_NAECHTE_NACHT_VERGLEICH:
        return None
    schnitt = round(sum(davor) / len(davor))
    return {"schlaf_min": heute["schlaf_min"], "schnitt_min": schnitt, "naechte": len(davor),
            "unterschied_min": heute["schlaf_min"] - schnitt}


NACHT_VERGLEICH_ETWA_MIN = 10  # wie ``alltagNachtVergleichText`` in der Tagesansicht


def nacht_vergleich_text(v: Optional[Dict[str, int]]) -> str:
    """Satz fürs Chat-Werkzeug aus ``nacht_vergleich``; leer ohne Vergleich."""
    if not v:
        return ""
    schnitt = f"dein Schnitt der letzten {v['naechte']} Nächte ({dauer_text(v['schnitt_min'])})"
    unterschied = v["unterschied_min"]
    if abs(unterschied) < NACHT_VERGLEICH_ETWA_MIN:
        return f"Im Vergleich: etwa wie {schnitt}."
    richtung = "weniger" if unterschied < 0 else "mehr"
    return f"Im Vergleich: {dauer_text(abs(unterschied))} {richtung} als {schnitt}."


# ── Morgen-Erkenntnis (1/3, Issue #168) ─────────────────────────────────────

MORGEN_ANSPANNUNG_ABW = 10


def morgen_erkenntnis(
    naechte: List[Dict[str, Any]],
    stunden: List[Dict[str, Any]],
    datum: str,
    *,
    abend_musik: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Liefert für die Nacht zu ``datum`` 1–3 kurze, sachliche Sätze (Vergleich mit dem eigenen
    Schnitt plus höchstens zwei Verknüpfungen nach größter Abweichung). Leer ohne Nacht, ohne Modell,
    ohne Klarnamen oder Songtitel.
    """
    je_tag = _naechte_je_tag(naechte)
    heute = je_tag.get(datum)
    if not heute:
        return {"vorhanden": False, "datum": datum, "saetze": [], "text": "", "vergleich": None}

    vgl = nacht_vergleich(naechte, datum)
    if vgl:
        schnitt = f"dein Schnitt der letzten {vgl['naechte']} Nächte ({dauer_text(vgl['schnitt_min'])})"
        unterschied = vgl["unterschied_min"]
        if abs(unterschied) < NACHT_VERGLEICH_ETWA_MIN:
            kernsatz = f"Letzte Nacht: {dauer_text(heute['schlaf_min'])} Schlaf — etwa wie {schnitt}."
        else:
            richtung = "mehr" if unterschied > 0 else "weniger"
            kernsatz = (f"Letzte Nacht: {dauer_text(heute['schlaf_min'])} Schlaf — "
                        f"{dauer_text(abs(unterschied))} {richtung} als {schnitt}.")
    else:
        kernsatz = (f"Letzte Nacht: {dauer_text(heute['schlaf_min'])} Schlaf "
                    f"({heute['einschlafen']}–{heute['aufwachen']}).")

    tag_d = date.fromisoformat(datum)
    vortag = (tag_d - timedelta(days=1)).isoformat()
    kandidaten: List[Tuple[float, str]] = []

    # 1. Zwei kurze Nächte in Folge
    davor_schlaf = [n["schlaf_min"] for t, n in je_tag.items() if t < datum]
    if len(davor_schlaf) >= MIN_NAECHTE_NACHT_VERGLEICH and vortag in je_tag:
        ueblich_schlaf = median(davor_schlaf)
        if heute["schlaf_min"] < ueblich_schlaf and je_tag[vortag]["schlaf_min"] < ueblich_schlaf:
            abw = (ueblich_schlaf - heute["schlaf_min"]) + (ueblich_schlaf - je_tag[vortag]["schlaf_min"])
            zusatz = (" (nach zwei kurzen Nächten war deine Stimmung bisher oft etwas niedriger)"
                      if kurze_naechte_folge_text(naechte, stunden) else "")
            kandidaten.append((
                float(abw),
                f"Zweite kurze Nacht in Folge (unter deinem Median von {dauer_text(round(ueblich_schlaf))}){zusatz}.",
            ))

    # 2. Anspannung am Vorabend gegenüber eigenen Abenden davor
    abend_je_tag: Dict[str, List[float]] = {}
    for e in stunden or []:
        if not isinstance(e, dict) or e.get("art", "stunde") != "stunde":
            continue
        von = zeit_lesen(e.get("von"))
        wert = _zahl(e.get("anspannung"), 0, 100) if von else None
        if von is not None and wert is not None and von.hour in ABEND_STUNDEN:
            abend_je_tag.setdefault(von.date().isoformat(), []).append(wert)
    gestern_abend = abend_je_tag.get(vortag)
    davor_abende = [_mittel(w) for t, w in abend_je_tag.items() if t < vortag]
    if gestern_abend and len(davor_abende) >= MIN_NAECHTE_NACHT_VERGLEICH:
        m_gestern = _mittel(gestern_abend)
        m_sonst = _mittel(davor_abende)
        diff_ansp = abs(m_gestern - m_sonst)
        if diff_ansp >= MORGEN_ANSPANNUNG_ABW:
            richtung = "höher" if m_gestern > m_sonst else "niedriger"
            zusatz = (" (Abend-Anspannung hängt in deinen Daten mit dem Schlaf zusammen)"
                      if abendanspannung_text(naechte, stunden) else "")
            kandidaten.append((
                float(diff_ansp * 2.0),
                f"Gestern Abend lag deine Anspannung bei {round(m_gestern)} — "
                f"{richtung} als sonst ({round(m_sonst)}){zusatz}.",
            ))

    # 3. Einschlafzeit deutlich abweichend von üblicher Zeit
    davor_ein = [n["einschlafen"] for t, n in je_tag.items() if t < datum]
    if len(davor_ein) >= MIN_NAECHTE_NACHT_VERGLEICH:
        ueblich_ein = _lage(davor_ein)[0]
        u_min = int(ueblich_ein[:2]) * 60 + int(ueblich_ein[3:5])
        h_min = int(heute["einschlafen"][:2]) * 60 + int(heute["einschlafen"][3:5])
        roh = (h_min - u_min) % TAG_MIN
        abw_min = roh if roh <= TAG_MIN // 2 else roh - TAG_MIN
        if abs(abw_min) > UEBLICH_TOLERANZ_MIN:
            richtung = "später" if abw_min > 0 else "früher"
            kandidaten.append((
                float(abs(abw_min)),
                f"Eingeschlafen um {heute['einschlafen']} — {dauer_text(abs(abw_min))} "
                f"{richtung} als sonst ({ueblich_ein}).",
            ))

    # 4. Abendmusik vor dem Einschlafen (Opt-in, garantiert ohne Songtitel)
    if isinstance(abend_musik, dict) and abend_musik.get("mit_musik"):
        abend_min = int(round(abend_musik.get("abend_min") or 0))
        beim_txt = " (auch direkt beim Einschlafen)" if abend_musik.get("beim_einschlafen") else ""
        kandidaten.append((
            float(70 + min(abend_min, 180) * 0.5),
            f"Vor dem Einschlafen lief Abendmusik ({abend_min} Min.{beim_txt}).",
        ))

    # 5. Nickerchen am Vortag
    nick_min = sum(
        int(b.get("schlaf_min") or 0)
        for b in schlafbloecke(naechte)
        if b.get("nickerchen") and b.get("nacht_zum") == vortag
    )
    if nick_min >= 15:
        kandidaten.append((
            float(nick_min),
            f"Gestern gab es ein Nickerchen ({dauer_text(nick_min)}), das den Nachtschlaf verschieben kann.",
        ))

    kandidaten.sort(key=lambda item: item[0], reverse=True)
    saetze = [kernsatz] + [satz for _, satz in kandidaten[:2]]
    return {
        "vorhanden": True,
        "datum": datum,
        "saetze": saetze,
        "text": " ".join(saetze),
        "vergleich": vgl,
    }


# ── S14: Wochenübersicht für die Oberfläche (nur Zahlen und Grundgefühle) ──────

WOCHENTAGE_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
WOCHE_TAGE = 7


def woche(stunden: List[Dict[str, Any]], naechte: List[Dict[str, Any]], bis: str) -> Dict[str, Any]:
    """Die sieben Tage bis ``bis`` (JJJJ-MM-TT): je Tag Stimmung, Anspannung, Grundgefühle und die
    Nacht der Uhr, dazu Schnitte und die Erkenntnisse wie im Chat. Kein Freitext, kein Modell.
    """
    ende = date.fromisoformat(bis)
    tage = [(ende - timedelta(days=i)).isoformat() for i in range(WOCHE_TAGE - 1, -1, -1)]
    # Für den Vergleich mit der Vorwoche alle übergebenen Einträge, sonst nur die sieben Tage.
    alle_stunden = [e for e in stunden or [] if isinstance(e, dict) and e.get("art") == "stunde"]
    stunden = [e for e in alle_stunden if _tag(e) in tage]
    kennzahlen = tag_kennzahlen(stunden)
    nacht = _naechte_je_tag(naechte)
    zeilen: List[Dict[str, Any]] = []
    for tag in tage:
        k, n = kennzahlen.get(tag), nacht.get(tag)
        zeilen.append({
            "datum": tag, "wochentag": WOCHENTAGE_KURZ[date.fromisoformat(tag).weekday()],
            "eintraege": k["eintraege"] if k else 0,
            "stimmung": k["stimmung"] if k else None,
            "anspannung": k["anspannung"] if k else None,
            "gefuehle": [g for g, _ in k["gefuehle"]] if k else [],
            "mahlzeiten": k["mahlzeiten"] if k else 0,
            "schlaf_min": n["schlaf_min"] if n else None,
            "einschlafen": n["einschlafen"] if n else None,
            "aufwachen": n["aufwachen"] if n else None,
        })

    def mittel(feld: str) -> Optional[float]:
        return _schnitt([z[feld] for z in zeilen if z[feld] is not None])

    schlaf = mittel("schlaf_min")
    erkenntnisse: List[str] = []
    if len(_nacht_und_tag(naechte, stunden)) >= MIN_TAGE_VERGLEICH:
        erkenntnisse.append(verknuepfung_text(naechte, stunden))
    erkenntnisse += [t for t in (einschlafzeit_text(naechte, stunden), gefuehle_nach_schlaf_text(naechte, stunden),
                                 schlafqualitaet_text(naechte, stunden), tageszeit_text(stunden),
                                 abendanspannung_text(naechte, stunden),
                                 nickerchen_text(naechte, stunden, tage),
                                 schlafrhythmus_text(naechte, tage),
                                 regelmaessigkeit_text(naechte, stunden),
                                 kurze_naechte_folge_text(naechte, stunden),
                                 gefuehle_nacht_danach_text(naechte, stunden),
                                 wochenvergleich_text(alle_stunden, naechte, bis)) if t]
    # Kein ``wochentag_text``: er verlangt je Wochentag mindestens zwei Tage
    # (MIN_TAGE_WOCHENTAG). Ein Fenster von sieben aufeinanderfolgenden Tagen
    # enthaelt jeden Wochentag genau einmal - der Baustein kann hier also nie
    # anschlagen. Im Chat (beliebiger Zeitraum) bleibt er unveraendert.
    return {"tage": zeilen,
            "schnitt": {"stimmung": mittel("stimmung"), "anspannung": mittel("anspannung"),
                        "schlaf_min": None if schlaf is None else round(schlaf)},
            "erkenntnisse": erkenntnisse}


def protokoll_text(stunden: List[Dict[str, Any]], naechte: List[Dict[str, Any]],
                   schwaerzen: Optional[Schwaerzer], einzeln: bool) -> str:
    """Klartext fürs Chat-Werkzeug: einzelne Einträge (ein Tag) oder Tageszeilen (Zeitraum)."""
    stunden = [e for e in stunden or [] if isinstance(e, dict) and e.get("art") == "stunde"]
    if not stunden:
        # Ein Tag ohne Stundeneinträge (z. B. morgens): die Nacht davor trotzdem nennen (#392).
        bloecke = schlafbloecke(naechte) if einzeln else []
        if bloecke:
            return "\n".join([block_zeile(b) for b in bloecke]
                              + ["Noch keine Stundeneinträge für diesen Tag."])
        return "Keine Einträge im Alltagsprotokoll für diesen Zeitraum."
    zeilen: List[str] = []
    if einzeln:
        zeilen += [block_zeile(b) for b in schlafbloecke(naechte)]
        zeilen += [stunden_zeile(e, schwaerzen) for e in stunden]
    else:
        zeilen += [_tageszeile(tag, k) for tag, k in tag_kennzahlen(stunden).items()]
        zeilen.append(verknuepfung_text(naechte, stunden))
        zeilen += [t for t in (einschlafzeit_text(naechte, stunden), gefuehle_nach_schlaf_text(naechte, stunden),
                               schlafqualitaet_text(naechte, stunden),
                               tageszeit_text(stunden), wochentag_text(stunden),
                               nickerchen_text(naechte, stunden), abendanspannung_text(naechte, stunden),
                               regelmaessigkeit_text(naechte, stunden),
                               kurze_naechte_folge_text(naechte, stunden),
                               gefuehle_nacht_danach_text(naechte, stunden)) if t]
    if schwaerzen is None:
        zeilen.append("(Tätigkeiten und eigene Worte ausgeblendet: Namensliste nicht lesbar.)")
    return "\n".join(zeilen)


# ── Schlaf und Befinden rund um Anlässe (09.11.2026) ────────────────────────

ANLAESSE_ZEILEN = 15
MIN_TAGE_JE_GRUPPE = 3


def _anlass_zeile(anlass: Dict[str, Any], kennzahlen: Dict[str, Dict[str, Any]],
                  je_tag: Dict[str, Dict[str, Any]], schwaerzen: Optional[Schwaerzer]) -> str:
    """Eine Zeile je Anlass. Die Nacht davor endet am Anlasstag, die Nacht danach am Folgetag."""
    tag = anlass["datum"]
    folgetag = (date.fromisoformat(tag) + timedelta(days=1)).isoformat()

    def nacht(zum: str) -> str:
        return dauer_text(je_tag[zum]["schlaf_min"]) if zum in je_tag else "nicht erfasst"

    k = kennzahlen.get(tag) or {}
    teile = [f"Nacht davor {nacht(tag)}"]
    teile.append(f"Stimmung {_komma(k['stimmung'])}" if k.get("stimmung") is not None else "kein Protokolleintrag")
    if k.get("anspannung") is not None:
        teile.append(f"Anspannung {round(k['anspannung'])}")
    teile.append(f"Nacht danach {nacht(folgetag)}")
    kopf = f"„{schwaerzen(anlass['titel'])}“" if schwaerzen else "Anlass"
    return f"{kopf} am {_datum_de(tag)}: " + " · ".join(teile)


def _anlass_vergleich(anlass_tage: set, kennzahlen: Dict[str, Dict[str, Any]],
                      je_tag: Dict[str, Dict[str, Any]], von: str, bis: str) -> str:
    """Stimmung und Folgenacht an Tagen mit und ohne Anlass, nur bei genug Tagen je Gruppe."""
    stimmung: Dict[bool, List[float]] = {True: [], False: []}
    for tag, k in kennzahlen.items():
        if k["stimmung"] is not None:
            stimmung[tag in anlass_tage].append(k["stimmung"])
    schlaf: Dict[bool, List[float]] = {True: [], False: []}
    for zum, nacht in je_tag.items():
        tag = (date.fromisoformat(zum) - timedelta(days=1)).isoformat()
        if von <= tag <= bis:
            schlaf[tag in anlass_tage].append(nacht["schlaf_min"])
    saetze: List[str] = []
    if min(len(stimmung[True]), len(stimmung[False])) >= MIN_TAGE_JE_GRUPPE:
        saetze.append(f"Stimmung an Tagen mit Anlass im Schnitt {_komma(_mittel(stimmung[True]))} "
                      f"({len(stimmung[True])} Tage), sonst {_komma(_mittel(stimmung[False]))} "
                      f"({len(stimmung[False])} Tage).")
    if min(len(schlaf[True]), len(schlaf[False])) >= MIN_TAGE_JE_GRUPPE:
        saetze.append(f"Nacht nach einem Anlass im Schnitt {dauer_text(round(_mittel(schlaf[True])))} "
                      f"({len(schlaf[True])} Nächte), sonst {dauer_text(round(_mittel(schlaf[False])))} "
                      f"({len(schlaf[False])} Nächte).")
    if not saetze:
        return "Zu wenige Tage für einen Vergleich von Tagen mit und ohne Anlass."
    return " ".join(saetze) + " Nur ein Zusammenhang über wenige Tage, kein Beweis."


def anlaesse_befinden_text(anlaesse: List[Dict[str, Any]], stunden: List[Dict[str, Any]],
                           naechte: List[Dict[str, Any]], schwaerzen: Optional[Schwaerzer],
                           von: str, bis: str) -> str:
    """Klartext fürs Chat-Werkzeug: je Anlass Schlaf und Befinden, im Zeitraum der Vergleich.

    Titel laufen durch den Schwärzer, damit kein Name neben Gesundheitswerten steht;
    ohne Namensliste erscheinen gar keine Titel.
    """
    if not anlaesse:
        return "Keine Anlässe mit Tagesdatum in diesem Zeitraum."
    kennzahlen = tag_kennzahlen(stunden)
    je_tag = _naechte_je_tag(naechte)
    zeilen = [_anlass_zeile(a, kennzahlen, je_tag, schwaerzen) for a in anlaesse[:ANLAESSE_ZEILEN]]
    if len(anlaesse) > ANLAESSE_ZEILEN:
        zeilen.append(f"… und {len(anlaesse) - ANLAESSE_ZEILEN} weitere.")
    if von != bis:
        zeilen.append(_anlass_vergleich({a["datum"] for a in anlaesse}, kennzahlen, je_tag, von, bis))
    if schwaerzen is None:
        zeilen.append("(Titel ausgeblendet: Namensliste nicht lesbar.)")
    return "\n".join(zeilen)
