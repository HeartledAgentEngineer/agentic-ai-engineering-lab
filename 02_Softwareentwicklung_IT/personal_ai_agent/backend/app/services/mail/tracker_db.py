"""SQLite-Speicher des Bewerbungstrackers (Plan §3).

Gespeichert werden nur Kennungen, Hashes, Einstufung, Zuordnung und Protokoll.
Betreffzeilen, Mailtexte, Absenderadressen und Rohmails kommen nie hier hinein.

Die Verbindung läuft ohne implizite Transaktionen (`isolation_level=None`);
geschrieben wird über `transaktion()` mit `BEGIN IMMEDIATE`, damit ein Lauf
alles oder nichts speichert.
"""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Union

ENDZUSTAENDE = ("abgelehnt", "zusage")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bewerbung (
    id INTEGER PRIMARY KEY,
    firma TEXT NOT NULL,
    stelle TEXT NOT NULL,
    datum TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'abgeschickt',
    status_seit_mail_datum TEXT,
    offen INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS nachricht (
    mail_schluessel TEXT PRIMARY KEY,
    konto TEXT NOT NULL,
    ordner TEXT NOT NULL,
    message_id TEXT,
    in_reply_to TEXT,
    references_hash TEXT,
    datum TEXT NOT NULL,
    einstufung TEXT,
    bewerbung_id INTEGER REFERENCES bewerbung(id),
    beleg_art TEXT NOT NULL CHECK (beleg_art IN ('aenderung', 'beleg', 'pruefliste'))
);
CREATE INDEX IF NOT EXISTS nachricht_message_id ON nachricht(message_id);
CREATE TABLE IF NOT EXISTS pruefstand (
    konto TEXT NOT NULL,
    ordner TEXT NOT NULL,
    marke TEXT,
    letzter_erfolg TEXT,
    letzter_fehler TEXT,
    fehler_in_folge INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (konto, ordner)
);
CREATE TABLE IF NOT EXISTS aenderung (
    id INTEGER PRIMARY KEY,
    bewerbung_id INTEGER NOT NULL REFERENCES bewerbung(id),
    mail_schluessel TEXT NOT NULL,
    von_status TEXT NOT NULL,
    zu_status TEXT NOT NULL,
    mail_datum TEXT NOT NULL,
    zeit TEXT NOT NULL,
    UNIQUE (bewerbung_id, mail_schluessel)
);
CREATE TABLE IF NOT EXISTS mitteilung (
    id INTEGER PRIMARY KEY,
    aenderung_id INTEGER NOT NULL UNIQUE REFERENCES aenderung(id),
    zustand TEXT NOT NULL CHECK (zustand IN ('offen', 'wird_gesendet', 'nachsendung', 'zugestellt')),
    zeit TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pruefliste (
    id INTEGER PRIMARY KEY,
    mail_schluessel TEXT NOT NULL,
    grund TEXT NOT NULL,
    zeit TEXT NOT NULL,
    erledigt INTEGER NOT NULL DEFAULT 0
);
"""


def oeffnen(pfad: Union[str, Path]) -> sqlite3.Connection:
    con = sqlite3.connect(str(pfad), isolation_level=None, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    # Gelöschte Seiten werden überschrieben, nicht nur freigegeben.
    con.execute("PRAGMA secure_delete = ON")
    con.executescript(_SCHEMA)
    return con


@contextmanager
def transaktion(con: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    else:
        con.execute("COMMIT")


# ── Zeit ──────────────────────────────────────────────────────────────────

def zeit_text(zeit: datetime) -> str:
    if zeit.tzinfo is None:
        zeit = zeit.replace(tzinfo=timezone.utc)
    return zeit.astimezone(timezone.utc).isoformat()


def zeit_lesen(text: Optional[str]) -> Optional[datetime]:
    if not text:
        return None
    zeit = datetime.fromisoformat(text)
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)


# ── Bewerbungen ───────────────────────────────────────────────────────────

def bewerbung_anlegen(con: sqlite3.Connection, firma: str, stelle: str,
                      datum: Union[date, str], status: str = "abgeschickt") -> int:
    datum_text = datum.isoformat() if isinstance(datum, date) else str(datum)
    cur = con.execute(
        "INSERT INTO bewerbung (firma, stelle, datum, status, offen) VALUES (?, ?, ?, ?, ?)",
        (firma, stelle, datum_text, status, 0 if status in ENDZUSTAENDE else 1))
    return int(cur.lastrowid)


def bewerbung(con: sqlite3.Connection, bewerbung_id: int) -> Optional[sqlite3.Row]:
    return con.execute("SELECT * FROM bewerbung WHERE id = ?", (bewerbung_id,)).fetchone()


def bewerbungen(con: sqlite3.Connection) -> List[sqlite3.Row]:
    return con.execute("SELECT * FROM bewerbung ORDER BY id").fetchall()


def status_setzen(con: sqlite3.Connection, bewerbung_id: int, status: str, mail_datum: datetime) -> None:
    con.execute(
        "UPDATE bewerbung SET status = ?, status_seit_mail_datum = ?, offen = ? WHERE id = ?",
        (status, zeit_text(mail_datum), 0 if status in ENDZUSTAENDE else 1, bewerbung_id))


def status_datum_setzen(con: sqlite3.Connection, bewerbung_id: int, mail_datum: datetime) -> None:
    """Nur das Vergleichsdatum nachziehen, Status bleibt."""
    con.execute("UPDATE bewerbung SET status_seit_mail_datum = ? WHERE id = ?",
                (zeit_text(mail_datum), bewerbung_id))


# ── Nachrichten ───────────────────────────────────────────────────────────

def nachricht_bekannt(con: sqlite3.Connection, mail_schluessel: str) -> bool:
    return con.execute("SELECT 1 FROM nachricht WHERE mail_schluessel = ?",
                       (mail_schluessel,)).fetchone() is not None


def message_ids_bekannt(con: sqlite3.Connection, message_ids: Iterable[str]) -> bool:
    ids = [m for m in message_ids if m]
    if not ids:
        return False
    platz = ",".join("?" * len(ids))
    return con.execute(f"SELECT 1 FROM nachricht WHERE message_id IN ({platz}) LIMIT 1",
                       ids).fetchone() is not None


def bewerbungen_zu_message_ids(con: sqlite3.Connection, message_ids: Iterable[str]) -> List[int]:
    ids = [m for m in message_ids if m]
    if not ids:
        return []
    platz = ",".join("?" * len(ids))
    zeilen = con.execute(
        f"SELECT DISTINCT bewerbung_id FROM nachricht WHERE message_id IN ({platz}) "
        "AND bewerbung_id IS NOT NULL ORDER BY bewerbung_id", ids).fetchall()
    return [int(z[0]) for z in zeilen]


def nachricht_eintragen(con: sqlite3.Connection, kopf, einstufung: Optional[str],
                        bewerbung_id: Optional[int], beleg_art: str) -> None:
    refs = "\n".join(r for r in kopf.references if r)
    refs_hash = hashlib.sha256(refs.encode("utf-8")).hexdigest() if refs else None
    con.execute(
        "INSERT INTO nachricht (mail_schluessel, konto, ordner, message_id, in_reply_to, references_hash, "
        "datum, einstufung, bewerbung_id, beleg_art) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kopf.mail_schluessel, kopf.konto, kopf.ordner, kopf.message_id or None, kopf.in_reply_to or None,
         refs_hash, zeit_text(kopf.datum), einstufung, bewerbung_id, beleg_art))


# ── Änderungen und Mitteilungen ───────────────────────────────────────────

def aenderung_eintragen(con: sqlite3.Connection, bewerbung_id: int, mail_schluessel: str,
                        von: str, zu: str, mail_datum: datetime, jetzt: datetime) -> int:
    cur = con.execute(
        "INSERT INTO aenderung (bewerbung_id, mail_schluessel, von_status, zu_status, mail_datum, zeit) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (bewerbung_id, mail_schluessel, von, zu, zeit_text(mail_datum), zeit_text(jetzt)))
    aenderung_id = int(cur.lastrowid)
    con.execute("INSERT INTO mitteilung (aenderung_id, zustand, zeit) VALUES (?, 'offen', ?)",
                (aenderung_id, zeit_text(jetzt)))
    return aenderung_id


# ── Prüfliste ─────────────────────────────────────────────────────────────

def pruefliste_eintragen(con: sqlite3.Connection, mail_schluessel: str, grund: str, jetzt: datetime) -> None:
    con.execute("INSERT INTO pruefliste (mail_schluessel, grund, zeit) VALUES (?, ?, ?)",
                (mail_schluessel, grund, zeit_text(jetzt)))


def pruefliste_offen(con: sqlite3.Connection) -> List[sqlite3.Row]:
    return con.execute("SELECT * FROM pruefliste WHERE erledigt = 0 ORDER BY id").fetchall()


# ── Prüfstand ─────────────────────────────────────────────────────────────

def pruefstand(con: sqlite3.Connection, konto: str, ordner: str) -> Optional[sqlite3.Row]:
    return con.execute("SELECT * FROM pruefstand WHERE konto = ? AND ordner = ?",
                       (konto, ordner)).fetchone()


def marke_setzen(con: sqlite3.Connection, konto: str, ordner: str, marke: Optional[str],
                 jetzt: datetime) -> None:
    """Erfolg vermerken. Ohne neue Marke bleibt die alte stehen."""
    con.execute(
        "INSERT INTO pruefstand (konto, ordner, marke, letzter_erfolg, fehler_in_folge) VALUES (?, ?, ?, ?, 0) "
        "ON CONFLICT (konto, ordner) DO UPDATE SET marke = COALESCE(excluded.marke, pruefstand.marke), "
        "letzter_erfolg = excluded.letzter_erfolg, fehler_in_folge = 0",
        (konto, ordner, marke, zeit_text(jetzt)))


def fehler_vermerken(con: sqlite3.Connection, konto: str, ordner: str, grund: str, jetzt: datetime) -> int:
    """Fehlschlag vermerken, Marke bleibt. Gibt die Zahl der Fehler in Folge zurück."""
    con.execute(
        "INSERT INTO pruefstand (konto, ordner, letzter_fehler, fehler_in_folge) VALUES (?, ?, ?, 1) "
        "ON CONFLICT (konto, ordner) DO UPDATE SET letzter_fehler = excluded.letzter_fehler, "
        "fehler_in_folge = pruefstand.fehler_in_folge + 1",
        (konto, ordner, f"{zeit_text(jetzt)} {grund}"))
    return int(pruefstand(con, konto, ordner)["fehler_in_folge"])
