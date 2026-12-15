"""Zuordnung einer Mail zu genau einer Bewerbung (Plan §5).

Reihenfolge:
  0. Dieselbe Mail (gleiche Message-ID) ist schon bekannt → nur Beleg.
  W. Weiterleitung: Original bekannt → nur Beleg; sonst nur Regel 3.
  1. Verlauf (In-Reply-To/References) zeigt auf genau eine Bewerbung.
  2. Genau eine Firma erkannt, und sie hat genau eine Bewerbung.
  3. Die Stelle steht eindeutig im Betreff oder Textanfang.
Sonst: Prüfliste. Unscharfe Vergleiche über Datum oder Domain gibt es nicht.

Firmenabgleich: Der Firmenname wird normalisiert (Kleinschrift, Umlaute
umschrieben, Rechtsform entfernt). Alle übrigen Wörter müssen als ganze Wörter
in Absender oder Betreff vorkommen — „Nordlicht Software GmbH“ passt auf
`jobs@nordlicht-software.example`.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from typing import Dict, List, Optional

from app.services.mail import tracker_db
from app.services.mail.einstufung import normal
from app.services.mail.modelle import MailKopf

_RECHTSFORMEN = frozenset({
    "gmbh", "mbh", "ag", "se", "kg", "kgaa", "co", "ug", "ohg", "gbr", "ev", "e", "v",
    "inc", "ltd", "llc", "plc", "gruppe", "group", "holding", "und",
})
_WEITERLEITUNG = re.compile(r"(?i)(?:^|[\s:])(?:wg|fwd?|fw)\s*:")
_KLAMMERN = re.compile(r"\([^)]*\)")


@dataclass
class Zuordnung:
    bewerbung_id: Optional[int]
    nur_beleg: bool
    grund: str


def ist_weiterleitung(kopf: MailKopf) -> bool:
    return kopf.weitergeleitet_kopf or bool(_WEITERLEITUNG.search(kopf.betreff or ""))


def woerter(text: str) -> List[str]:
    return re.sub(r"[^a-z0-9]+", " ", normal(text)).split()


def firmen_schluessel(firma: str) -> tuple:
    return tuple(w for w in woerter(firma) if w not in _RECHTSFORMEN and len(w) >= 2)


def firmen_kandidaten(con: sqlite3.Connection, kopf: MailKopf) -> Dict[tuple, List[int]]:
    vorrat = set(woerter(f"{kopf.absender} {kopf.betreff}"))
    gefunden: Dict[tuple, List[int]] = {}
    for b in tracker_db.bewerbungen(con):
        schluessel = firmen_schluessel(b["firma"])
        if schluessel and all(w in vorrat for w in schluessel):
            gefunden.setdefault(schluessel, []).append(int(b["id"]))
    return gefunden


def _stellen_phrase(stelle: str) -> str:
    return " ".join(woerter(_KLAMMERN.sub(" ", stelle or "")))


def _regel_stelle(con: sqlite3.Connection, kopf: MailKopf, nur: Optional[List[int]]) -> Optional[int]:
    text = " " + " ".join(woerter(f"{kopf.betreff}\n{kopf.textanfang}")) + " "
    treffer = []
    for b in tracker_db.bewerbungen(con):
        if nur is not None and int(b["id"]) not in nur:
            continue
        phrase = _stellen_phrase(b["stelle"])
        if len(phrase) >= 4 and f" {phrase} " in text:
            treffer.append(int(b["id"]))
    return treffer[0] if len(treffer) == 1 else None


def zuordnen(con: sqlite3.Connection, kopf: MailKopf) -> Zuordnung:
    if kopf.message_id:
        zeile = con.execute(
            "SELECT bewerbung_id FROM nachricht WHERE message_id = ? AND mail_schluessel <> ? "
            "ORDER BY bewerbung_id IS NULL LIMIT 1", (kopf.message_id, kopf.mail_schluessel)).fetchone()
        if zeile is not None:
            return Zuordnung(zeile[0], True, "dieselbe Mail aus anderem Postfach")

    verweise = [r for r in [kopf.in_reply_to, *kopf.references] if r]
    im_verlauf = tracker_db.bewerbungen_zu_message_ids(con, verweise)

    if ist_weiterleitung(kopf):
        if tracker_db.message_ids_bekannt(con, verweise):
            return Zuordnung(im_verlauf[0] if len(im_verlauf) == 1 else None, True,
                             "Weiterleitung, Original bekannt")
        bid = _regel_stelle(con, kopf, None)
        if bid is not None:
            return Zuordnung(bid, False, "Weiterleitung, Stelle eindeutig")
        return Zuordnung(None, False, "Weiterleitung ohne Original und ohne eindeutige Stelle")

    if len(im_verlauf) == 1:
        return Zuordnung(im_verlauf[0], False, "Verlauf")
    if len(im_verlauf) > 1:
        return Zuordnung(None, False, "Verlauf zeigt auf mehrere Bewerbungen")

    firmen = firmen_kandidaten(con, kopf)
    if len(firmen) == 1:
        ids = next(iter(firmen.values()))
        if len(ids) == 1:
            return Zuordnung(ids[0], False, "Firma mit genau einer Bewerbung")
        nur: Optional[List[int]] = ids
    elif firmen:
        nur = [i for ids in firmen.values() for i in ids]
    else:
        nur = None
    bid = _regel_stelle(con, kopf, nur)
    if bid is not None:
        return Zuordnung(bid, False, "Stelle eindeutig")
    return Zuordnung(None, False, "nicht eindeutig zuordenbar")
