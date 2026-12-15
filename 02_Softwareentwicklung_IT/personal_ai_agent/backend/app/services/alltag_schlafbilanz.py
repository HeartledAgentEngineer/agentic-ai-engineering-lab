"""Schlafbilanz (16.11.2026): Wie viel Schlaf fehlt im Zeitraum gegenüber dem eigenen Üblichen?

Rein und ohne Modell. Üblich ist der Median der Nächte in den ``BEZUG_TAGE`` Tagen **vor** dem
Zeitraum, damit eine kurze Woche ihren eigenen Maßstab nicht nach unten zieht. Eine Nacht zählt
zum Tag des Aufwachens; geteilte Nächte werden verbunden, Nickerchen zählen nicht (beides über
``alltag_auswertung._naechte_je_tag``). Hinaus gehen nur Dauern und Daten, keine Freitexte.
"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, List

from app.services.alltag_auswertung import _naechte_je_tag
from app.services.alltag_rechnen import dauer_text

BEZUG_TAGE = 28
MIN_BEZUG_NAECHTE = 7
ETWA_MIN = 10  # Bilanz unter 10 Min. gilt als „etwa so viel wie üblich“


def _datum_de(iso: str) -> str:
    j, m, t = iso.split("-")
    return f"{t}.{m}.{j}"


def bezug_beginn(von: str) -> str:
    """Erster Tag, ab dem Nächte geladen werden müssen (Bezug plus Abendteil davor)."""
    return (date.fromisoformat(von) - timedelta(days=BEZUG_TAGE + 1)).isoformat()


def schlafbilanz_text(naechte: List[Dict[str, Any]], von: str, bis: str) -> str:
    """Bilanz der Nächte zum ``von``…``bis`` (je einschließlich) gegen den Median davor."""
    kopf = f"Schlafbilanz {_datum_de(von)}–{_datum_de(bis)}"
    je_tag = _naechte_je_tag(naechte)
    bezug_von = (date.fromisoformat(von) - timedelta(days=BEZUG_TAGE)).isoformat()
    im_zeitraum = {tag: n for tag, n in je_tag.items() if von <= tag <= bis}
    bezug = [n["schlaf_min"] for tag, n in je_tag.items() if bezug_von <= tag < von]
    if not im_zeitraum:
        return f"{kopf}: Im Zeitraum ist keine Nacht erfasst."
    if len(bezug) < MIN_BEZUG_NAECHTE:
        return (f"{kopf}: Zu wenige Nächte vor dem Zeitraum für einen Vergleich "
                f"({len(bezug)} von mindestens {MIN_BEZUG_NAECHTE} in den {BEZUG_TAGE} Tagen davor).")
    ueblich = round(median(bezug))
    bilanz = sum(n["schlaf_min"] - ueblich for n in im_zeitraum.values())
    tage = (date.fromisoformat(bis) - date.fromisoformat(von)).days + 1
    if abs(bilanz) < ETWA_MIN:
        summe = "zusammen etwa so viel wie üblich"
    else:
        summe = f"zusammen {dauer_text(abs(bilanz))} {'weniger' if bilanz < 0 else 'mehr'} als üblich"
    text = (f"{kopf} ({len(im_zeitraum)} von {tage} {'Nacht' if tage == 1 else 'Nächten'} erfasst): {summe} "
            f"(dein Median der {BEZUG_TAGE} Tage davor: {dauer_text(ueblich)}, {len(bezug)} Nächte).")
    darunter = sorted((n["schlaf_min"], tag) for tag, n in im_zeitraum.items() if n["schlaf_min"] < ueblich)
    if darunter:
        minuten, tag = darunter[0]
        anzahl = f"{len(darunter)} Nacht" if len(darunter) == 1 else f"{len(darunter)} Nächte"
        satz = f" {anzahl} unter dem Üblichen, die kürzeste zum {_datum_de(tag)[:6]} mit {dauer_text(minuten)}"
        text += satz if satz.endswith(".") else satz + "."  # „5 Std.“ trägt den Punkt schon
    else:
        text += " Keine Nacht unter dem Üblichen."
    return text + " Keine medizinische Bewertung."
