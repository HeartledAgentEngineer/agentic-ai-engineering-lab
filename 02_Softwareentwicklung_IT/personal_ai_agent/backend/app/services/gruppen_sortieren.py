"""Offene Gesichtsgruppen neu sortieren (08.11.2026).

Rechnet für jede benannte Person einen Mittelwert aus ihren Gruppen-Mittelpunkten,
vergleicht jede offene Gruppe damit und legt die Reihenfolge fürs Quiz ab. Reine
Rechnung am Gerät: kein Sprachmodell, kein Netz, keine automatische Benennung und
kein Löschen. Das Ergebnis lässt sich jederzeit neu erzeugen.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.services import gruppen_quiz as gq
from app.services import lebensabschnitte_service as la

KLAR_AEHNLICH = 0.60      # wie VERSCHMELZ_AEHNLICH in personen_gruppieren.py
ABSTAND_KLAR = 0.08       # Vorsprung vor der zweitbesten Person
MOEGLICH_AEHNLICH = 0.45  # wie ZWILLING_AEHNLICH in personen_gruppieren.py
_RANG = {"klar": 0, "moeglich": 1}


def _normiert(vektor: Any) -> Optional[List[float]]:
    if not isinstance(vektor, list) or not vektor:
        return None
    try:
        werte = [float(x) for x in vektor]
    except (TypeError, ValueError):
        return None
    laenge = sum(x * x for x in werte) ** 0.5
    return [x / laenge for x in werte] if laenge > 0 else None


def personen_mittelwerte(gruppen: List[Dict[str, Any]], namen: Dict[str, str],
                         mittelpunkte: Dict[str, List[float]]) -> Dict[str, List[float]]:
    """Mittelwert je Person über ihre benannten Gruppen, gewichtet nach Gruppengröße."""
    summen: Dict[str, List[float]] = {}
    for gruppe in gruppen:
        name = namen.get(gruppe["kennung"])
        vektor = _normiert(mittelpunkte.get(gruppe["kennung"]))
        if not name or vektor is None:
            continue
        gewicht = max(1, int(gruppe.get("groesse") or 0))
        bisher = summen.setdefault(name, [0.0] * len(vektor))
        if len(bisher) == len(vektor):
            summen[name] = [a + gewicht * b for a, b in zip(bisher, vektor)]
    return {name: mittel for name, summe in summen.items() if (mittel := _normiert(summe))}


def einordnen(vektor: Optional[List[float]], mittelwerte: Dict[str, List[float]]) -> Optional[Dict[str, Any]]:
    """Beste Person mit Ähnlichkeit, Abstand zur zweitbesten und Klasse; None ohne Treffer."""
    if not vektor or not mittelwerte:
        return None
    wertung = sorted(((la.cosinus_aehnlichkeit(vektor, mittel), name) for name, mittel in mittelwerte.items()),
                     key=lambda eintrag: (-eintrag[0], eintrag[1]))
    beste, name = wertung[0]
    abstand = beste - (wertung[1][0] if len(wertung) > 1 else 0.0)
    if beste >= KLAR_AEHNLICH and abstand >= ABSTAND_KLAR:
        klasse = "klar"
    elif beste >= MOEGLICH_AEHNLICH:
        klasse = "moeglich"
    else:
        return None
    return {"name": name, "aehnlichkeit": round(beste, 4), "abstand": round(abstand, 4), "klasse": klasse}


def _abgelehnte_personen(kennung: str, verschieden: List[List[str]], namen: Dict[str, str]) -> set:
    """Personen, von denen diese Gruppe schon als „verschieden" markiert wurde."""
    return {namen[andere] for paar in verschieden if kennung in paar
            for andere in paar if andere != kennung and andere in namen}


def neu_sortieren(min_px: int = gq.MIN_GESICHT_PX) -> Dict[str, Any]:
    """Berechnet die Quiz-Reihenfolge neu und legt sie in ``gruppen_sortierung.json`` ab."""
    gq.invalidiere_cache()
    try:
        gruppen, _ = gq._gruppen_laden()
        namen = gq.bestaetigt_lesen()
        stand = gq._stand_lesen()
        verschieden = gq.vorgaben_lesen()["verschieden"]
    except gq.GruppenFehler as fehler:
        return {"ok": False, "fehler": str(fehler)}
    mittelpunkte = la._kennungen_mittelpunkte()
    if not mittelpunkte:
        return {"ok": False, "fehler": "Die Gruppen-Mittelpunkte (kennungen.json) fehlen hier. "
                                       "Sie entstehen beim Gruppieren am PC."}
    aufgeloest, unbekannt = set(stand["aufgeloest"]), set(stand["unbekannt"])
    mittelwerte = personen_mittelwerte([g for g in gruppen if g["kennung"] not in aufgeloest], namen, mittelpunkte)
    offen = [g for g in gruppen if g["kennung"] not in namen
             and g["kennung"] not in unbekannt and g["kennung"] not in aufgeloest]
    bleiben = [g for g in offen if gq._hat_min_groesse(g, min_px)]
    zu_klein = [g["kennung"] for g in offen if not gq._hat_min_groesse(g, min_px)]

    vorschlaege: Dict[str, Dict[str, Any]] = {}
    for gruppe in bleiben:
        kennung = gruppe["kennung"]
        abgelehnt = _abgelehnte_personen(kennung, verschieden, namen)
        erlaubt = {n: v for n, v in mittelwerte.items() if n not in abgelehnt}
        treffer = einordnen(_normiert(mittelpunkte.get(kennung)), erlaubt)
        if treffer:
            vorschlaege[kennung] = treffer
    bleiben.sort(key=lambda g: (_RANG.get(str((vorschlaege.get(g["kennung"]) or {}).get("klasse")), 2),
                                -int(g.get("groesse") or 0), g["kennung"]))
    klar = sum(1 for v in vorschlaege.values() if v["klasse"] == "klar")
    moeglich = len(vorschlaege) - klar
    gq._atomar_schreiben(gq.SORTIERUNG_DATEINAME, {
        "stand": datetime.now().isoformat(timespec="seconds"),
        "reihe": [g["kennung"] for g in bleiben],
        "zu_klein": zu_klein,
        "vorschlaege": vorschlaege,
    })
    gq.invalidiere_cache()
    return {
        "ok": True, "gruppen": len(bleiben), "klar": klar, "moeglich": moeglich,
        "ohne": len(bleiben) - klar - moeglich, "zu_klein": len(zu_klein), "personen": len(mittelwerte),
        "meldung": (f"{len(bleiben)} offene Gruppen neu sortiert: {klar} klar, {moeglich} möglich, "
                    f"{len(bleiben) - klar - moeglich} ohne Treffer. {len(zu_klein)} mit zu kleinen Gesichtern "
                    f"herausgenommen. Verglichen mit {len(mittelwerte)} Personen."),
    }
