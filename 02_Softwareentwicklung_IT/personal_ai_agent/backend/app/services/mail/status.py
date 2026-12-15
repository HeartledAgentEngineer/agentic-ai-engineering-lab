"""Statusregeln des Bewerbungstrackers (Plan §5): Status geht nur vorwärts.

Reihenfolge: abgeschickt < eingegangen < rueckfrage ⇄ einladung < abgelehnt | zusage.
Die beiden letzten sind Endzustände und werden nie automatisch verlassen.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

RANG = {
    "abgeschickt": 0,
    "eingegangen": 1,
    "rueckfrage": 2,
    "einladung": 2,
    "abgelehnt": 3,
    "zusage": 3,
}
ENDZUSTAENDE = frozenset({"abgelehnt", "zusage"})


def entscheide(aktuell: str, seit: Optional[datetime], ziel: str, mail_datum: datetime) -> str:
    """Was eine eingestufte Mail mit der Bewerbung macht.

    Rückgabe: 'aenderung' (Status wechselt, Mitteilung folgt), 'beleg' (nur
    anhängen) oder 'pruefliste' (Sebastian schaut drauf).
    `seit` ist das Maildatum des aktuellen Status, None bei frisch importierten.
    """
    if ziel not in RANG or aktuell not in RANG:
        raise ValueError(f"unbekannter Status: {aktuell!r} → {ziel!r}")
    neuer = seit is None or mail_datum > seit
    if aktuell in ENDZUSTAENDE:
        # Eine neuere Mail, die eine Rückkehr nahelegt, entscheidet niemand automatisch.
        return "pruefliste" if ziel != aktuell and neuer else "beleg"
    if seit is not None and mail_datum < seit:
        return "beleg"
    if RANG[ziel] > RANG[aktuell]:
        return "aenderung"
    if RANG[ziel] == RANG[aktuell] and ziel != aktuell:
        # rueckfrage ⇄ einladung nur mit echt neuerer Mail, sonst doppelte Wechsel
        # bei Kopien mit gleichem Zeitstempel.
        return "aenderung" if neuer else "beleg"
    return "beleg"


def datum_fortschreiben(aktuell: str, seit: Optional[datetime], ziel: str, mail_datum: datetime) -> bool:
    """Ob ein Beleg das Vergleichsdatum nachzieht (ohne Statuswechsel, ohne Mitteilung).

    Codex Runde 16: Eine neuere gleichrangige Mail (z. B. zweite Einladung) muss
    das Datum schieben, sonst verdrängt eine verspätet abgeholte, ältere
    Rückfrage den aktuelleren Stand.
    """
    if ziel not in RANG or aktuell not in RANG:
        return False
    return RANG[ziel] == RANG[aktuell] and (seit is None or mail_datum > seit)
