"""Mitteilungen ohne Doppelsendung (Plan §7).

Jede Änderung hat genau eine Mitteilung. Jeder Zustandswechsel ist eine eigene
Transaktion mit bedingtem UPDATE; ändert es 0 Zeilen, war ein anderer schneller
und es wird nicht gesendet.

  offen         → wird_gesendet → senden → zugestellt
  wird_gesendet → nachsendung   → einmal senden → zugestellt   (Absturz beim Senden)
  nachsendung   → zugestellt ohne Senden, dazu ein Hinweis im Agenten

So erscheint eine Mitteilung höchstens zweimal; die feste Kennung
`bewerbung-<aenderung_id>` lässt die zweite die erste ersetzen.
"""
from __future__ import annotations

import sqlite3
from typing import Callable, Optional

from app.services.mail import tracker_db

Sender = Callable[[str, str], None]
Hinweis = Callable[[str], None]

STATUS_TEXT = {
    "abgeschickt": "abgeschickt",
    "eingegangen": "eingegangen",
    "rueckfrage": "Rückfrage",
    "einladung": "Einladung",
    "abgelehnt": "Absage",
    "zusage": "Zusage",
}


def _wechsel(con: sqlite3.Connection, mitteilung_id: int, von: str, nach: str) -> bool:
    with tracker_db.transaktion(con):
        cur = con.execute("UPDATE mitteilung SET zustand = ? WHERE id = ? AND zustand = ?",
                          (nach, mitteilung_id, von))
        return cur.rowcount == 1


def _text(zeile: sqlite3.Row) -> str:
    von = STATUS_TEXT.get(zeile["von_status"], zeile["von_status"])
    zu = STATUS_TEXT.get(zeile["zu_status"], zeile["zu_status"])
    return f"Bewerbung {zeile['firma']} – {zeile['stelle']}: {von} → {zu}"


def zustellen(con: sqlite3.Connection, sender: Sender, hinweis: Optional[Hinweis] = None) -> int:
    """Stellt offene Mitteilungen zu. Gibt die Zahl der Sendungen zurück.

    Wirft der Sender, bleibt die Mitteilung auf `wird_gesendet` und der Fehler
    geht nach oben; der nächste Lauf sendet sie genau einmal nach.
    """
    zeilen = con.execute(
        "SELECT m.id, m.zustand, a.id AS aenderung_id, a.von_status, a.zu_status, b.firma, b.stelle "
        "FROM mitteilung m JOIN aenderung a ON a.id = m.aenderung_id JOIN bewerbung b ON b.id = a.bewerbung_id "
        "WHERE m.zustand IN ('offen', 'wird_gesendet', 'nachsendung') ORDER BY m.id").fetchall()
    gesendet = 0
    for z in zeilen:
        kennung = f"bewerbung-{z['aenderung_id']}"
        text = _text(z)
        if z["zustand"] == "offen":
            if not _wechsel(con, z["id"], "offen", "wird_gesendet"):
                continue
            sender(kennung, text)
            _wechsel(con, z["id"], "wird_gesendet", "zugestellt")
            gesendet += 1
        elif z["zustand"] == "wird_gesendet":
            if not _wechsel(con, z["id"], "wird_gesendet", "nachsendung"):
                continue
            sender(kennung, text)
            _wechsel(con, z["id"], "nachsendung", "zugestellt")
            gesendet += 1
        else:  # nachsendung: schon zweimal versucht, nie ein drittes Mal
            if _wechsel(con, z["id"], "nachsendung", "zugestellt") and hinweis:
                hinweis(f"{text} – Mitteilung ist vielleicht nicht angekommen, der Stand steht im Agenten.")
    return gesendet
