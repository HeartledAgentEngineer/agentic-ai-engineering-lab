"""Erkenntnisse aus frueheren KI-Gespraechen ableiten und gezielt abrufen (#698 Schritt 3 & 4).

Schutzgrenzen (Issue #698):
- **Originale unveraendert:** ``gespraeche``, ``nachrichten`` und ``chunks``
  werden ausschliesslich gelesen. Die Tabelle ``archiv_erkenntnisse`` samt
  FTS5-Index ist rein additiv.
- **Nutzer und KI strikt getrennt:** Nur Nachrichten mit ``role = 'user'``
  duerfen Erkenntnisse begründen. Aussagen der KI werden nie als Aussagen
  des Nutzers gespeichert.
- **Zeitgebundenheit & keine Diagnosen:** Jede Erkenntnis traegt ihr
  Original-``datum`` (Stand zu ihrer Zeit) und einen exakten Verweis
  (``conversation_id``, ``nachricht_ordinal``).
- **Vorschlag vor Uebernahme:** Abgeleitete Eintraege starten immer im Status
  ``vorschlag`` und werden erst nach ausdruecklicher Bestaetigung
  (``bestaetigt``) vom Agenten herangezogen.
- **Gezielter Abruf:** ``passende_erkenntnisse_suchen()`` liefert nur wenige
  zur Frage passende, bestaetigte Treffer (nie alle auf einmal) und oeffnet
  SQLite streng lesend (``mode=ro``).
- **Protokolle nur mit Zahlen:** Rueckgabewerte von ``erkenntnisse_vorschlagen``
  enthalten keine privaten Nachrichtentexte, nur Zaehlwerte und Kosten (0,00 USD).
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

ERLAUBTE_KATEGORIEN = ("thema", "entscheidung", "wert", "entwicklung")
ERLAUBTE_STATUS = ("vorschlag", "bestaetigt", "verworfen")

SCHEMA_ERKENNTNISSE = """
CREATE TABLE IF NOT EXISTS archiv_erkenntnisse (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    kategorie          TEXT NOT NULL,
    aussage            TEXT NOT NULL,
    datum              TEXT NOT NULL,
    conversation_id    TEXT NOT NULL,
    nachricht_ordinal  INTEGER NOT NULL,
    urheber            TEXT NOT NULL DEFAULT 'nutzer',
    status             TEXT NOT NULL DEFAULT 'vorschlag',
    erstellt_am        TEXT NOT NULL,
    entschieden_am     TEXT,
    UNIQUE(kategorie, conversation_id, nachricht_ordinal, aussage)
);
CREATE VIRTUAL TABLE IF NOT EXISTS archiv_erkenntnisse_fts USING fts5(
    kategorie,
    aussage,
    content='archiv_erkenntnisse',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
"""

_MUSTER_ENTSCHEIDUNG = re.compile(
    r"\b(ich habe mich entschieden|wir machen jetzt|ich wechsle zu|ab jetzt nutze ich|"
    r"ich bleibe bei|meine entscheidung ist|ich entscheide mich|wir setzen auf)\b",
    re.IGNORECASE,
)
_MUSTER_WERT = re.compile(
    r"\b(mir ist wichtig|mir ist besonders wichtig|ich lege wert auf|"
    r"datenschutz ist mir|ich möchte nicht,? dass|ich moechte nicht,? dass|"
    r"mir kommt es darauf an)\b",
    re.IGNORECASE,
)
_MUSTER_ENTWICKLUNG = re.compile(
    r"\b(früher habe ich|frueher habe ich|inzwischen|mittlerweile|"
    r"ich habe gelernt|seitdem|in den letzten monaten)\b",
    re.IGNORECASE,
)
_WORT_RE = re.compile(r"[a-zA-Z0-9äöüÄÖÜß]{3,}")
_STOPP = {
    "und", "oder", "aber", "nicht", "kein", "keine", "einen", "eine", "einem",
    "einer", "dass", "weil", "wenn", "dann", "auch", "noch", "schon", "sehr",
    "hier", "dort", "mich", "dich", "sich", "mein", "meine", "dein", "deine",
    "haben", "hatte", "wird", "werden", "wurde", "kann", "konnte", "soll",
    "muss", "will", "wollte", "gibt", "geht", "über", "ueber", "unter", "nach",
    "fuer", "für", "beim", "vom", "zum", "zur", "mit", "von", "aus", "bei",
    "wie", "was", "wer", "warum", "welche", "welcher", "welches", "bitte",
}


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _kuerzen(text: str, grenze: int = 220) -> str:
    sauber = " ".join(str(text or "").split())
    if len(sauber) <= grenze:
        return sauber
    return sauber[: grenze - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _datum_iso(zeitstempel: Any) -> str:
    roh = str(zeitstempel or "").strip()
    if len(roh) >= 10 and roh[4:5] == "-" and roh[7:8] == "-":
        return roh[:10]
    return "unbekannt"


def _ro_verbinden(db_pfad: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db_pfad.resolve()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _hat_tabelle(con: sqlite3.Connection, name: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,),
    ).fetchone()
    return row is not None


def _fts_neu_aufbauen(con: sqlite3.Connection) -> None:
    con.execute("INSERT INTO archiv_erkenntnisse_fts(archiv_erkenntnisse_fts) VALUES('rebuild')")


def _kategorie_erkennen(text: str) -> Optional[str]:
    if _MUSTER_ENTSCHEIDUNG.search(text):
        return "entscheidung"
    if _MUSTER_WERT.search(text):
        return "wert"
    if _MUSTER_ENTWICKLUNG.search(text):
        return "entwicklung"
    return None


def erkenntnisse_vorschlagen(
    db_pfad: Union[str, Path],
    *,
    limit: int = 30,
    stichprobe: Optional[int] = None,
) -> Dict[str, Any]:
    """Leitet rein lokal Vorschlaege aus Nutzer-Nachrichten ab (Status immer ``vorschlag``).

    Liest ausschliesslich ``role = 'user'`` aus ``nachrichten`` und ``gespraeche``.
    Gibt nur Zaehlwerte zurueck (keine Inhalte).
    """
    pfad = Path(db_pfad)
    if not pfad.is_file():
        return {
            "status": "ohne_daten",
            "geprueft_gespraeche": 0,
            "geprueft_nutzer_nachrichten": 0,
            "vorschlaege_neu": 0,
            "vorschlaege_gesamt": 0,
            "kosten_usd": 0.0,
        }

    max_treffer = max(1, min(200, int(limit)))
    con = sqlite3.connect(str(pfad), timeout=30.0)
    con.row_factory = sqlite3.Row
    try:
        if not _hat_tabelle(con, "nachrichten") or not _hat_tabelle(con, "gespraeche"):
            return {
                "status": "ohne_daten",
                "geprueft_gespraeche": 0,
                "geprueft_nutzer_nachrichten": 0,
                "vorschlaege_neu": 0,
                "vorschlaege_gesamt": 0,
                "kosten_usd": 0.0,
            }
        con.executescript(SCHEMA_ERKENNTNISSE)
        vorher = con.execute("SELECT COUNT(*) FROM archiv_erkenntnisse").fetchone()[0]

        g_sql = "SELECT conversation_id, title, von, bis FROM gespraeche ORDER BY conversation_id ASC"
        if stichprobe is not None and int(stichprobe) > 0:
            g_sql += f" LIMIT {int(stichprobe)}"
        gespraeche = con.execute(g_sql).fetchall()

        jetzt = _jetzt_iso()
        geprueft_nachrichten = 0
        kandidaten: List[Tuple[str, str, str, str, int]] = []
        themen_hits: Dict[str, List[Tuple[str, str, int]]] = {}

        for g in gespraeche:
            cid = str(g["conversation_id"])
            # Strikte Trennung: ausschliesslich Nutzer-Nachrichten (role = 'user')
            rows = con.execute(
                """
                SELECT id, text, timestamp
                FROM nachrichten
                WHERE conversation_id = ? AND LOWER(COALESCE(role, '')) = 'user'
                ORDER BY id ASC
                """,
                (cid,),
            ).fetchall()

            gesehen_in_chat: set = set()
            for r in rows:
                geprueft_nachrichten += 1
                nachricht_id = int(r["id"])
                text = " ".join(str(r["text"] or "").split())
                if len(text) < 20:
                    continue
                datum = _datum_iso(r["timestamp"] or g["von"] or g["bis"])
                kat = _kategorie_erkennen(text)
                if kat:
                    kandidaten.append((kat, _kuerzen(text, 220), datum, cid, nachricht_id))

                for w in _WORT_RE.findall(text):
                    kl = w.lower()
                    if len(kl) >= 6 and kl not in _STOPP and kl not in gesehen_in_chat:
                        gesehen_in_chat.add(kl)
                        themen_hits.setdefault(kl, []).append((datum, cid, nachricht_id))

        # Wiederkehrende Themen ueber mindestens 2 verschiedene Gespraeche
        for wort, stellen in sorted(themen_hits.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            if len(stellen) >= 2:
                datum, cid, idx = stellen[-1]
                aussage = f"Wiederkehrendes Thema in {len(stellen)} Gesprächen: {wort}"
                kandidaten.append(("thema", aussage, datum, cid, idx))

        for kat, aussage, datum, cid, ordinal in kandidaten[:max_treffer]:
            con.execute(
                """
                INSERT OR IGNORE INTO archiv_erkenntnisse
                    (kategorie, aussage, datum, conversation_id, nachricht_ordinal, urheber, status, erstellt_am)
                VALUES (?, ?, ?, ?, ?, 'nutzer', 'vorschlag', ?)
                """,
                (kat, aussage, datum, cid, int(ordinal), jetzt),
            )

        _fts_neu_aufbauen(con)
        con.commit()
        nachher = con.execute("SELECT COUNT(*) FROM archiv_erkenntnisse").fetchone()[0]
    finally:
        con.close()

    return {
        "status": "ok",
        "geprueft_gespraeche": len(gespraeche),
        "geprueft_nutzer_nachrichten": geprueft_nachrichten,
        "vorschlaege_neu": max(0, int(nachher) - int(vorher)),
        "vorschlaege_gesamt": int(nachher),
        "kosten_usd": 0.0,
    }


def erkenntnis_entscheiden(
    db_pfad: Union[str, Path],
    erkenntnis_id: int,
    entscheidung: str,
) -> Dict[str, Any]:
    """Bestaetigt oder verwirft einen Vorschlag (nie hartes Loeschen)."""
    ziel_status = str(entscheidung or "").strip().lower()
    if ziel_status not in ("bestaetigt", "verworfen"):
        return {"ok": False, "grund": "ungueltige_entscheidung"}
    pfad = Path(db_pfad)
    if not pfad.is_file():
        return {"ok": False, "grund": "ohne_daten"}

    con = sqlite3.connect(str(pfad), timeout=30.0)
    try:
        if not _hat_tabelle(con, "archiv_erkenntnisse"):
            return {"ok": False, "grund": "ohne_daten"}
        cur = con.execute(
            "UPDATE archiv_erkenntnisse SET status = ?, entschieden_am = ? WHERE id = ?",
            (ziel_status, _jetzt_iso(), int(erkenntnis_id)),
        )
        con.commit()
        if cur.rowcount == 0:
            return {"ok": False, "grund": "nicht_gefunden"}
    finally:
        con.close()
    return {"ok": True, "id": int(erkenntnis_id), "status": ziel_status}


def erkenntnisse_auflisten(
    db_pfad: Optional[Union[str, Path]],
    *,
    status: str = "bestaetigt",
    limit: int = 20,
) -> Dict[str, Any]:
    """Listet Erkenntnisse streng lesend nach Status (Standard: nur bestaetigte)."""
    if status not in ERLAUBTE_STATUS:
        return {"vorhanden": False, "eintraege": [], "anzahl": 0}
    if not db_pfad:
        return {"vorhanden": False, "eintraege": [], "anzahl": 0}
    pfad = Path(db_pfad)
    if not pfad.is_file():
        return {"vorhanden": False, "eintraege": [], "anzahl": 0}

    n = max(1, min(100, int(limit)))
    try:
        with _ro_verbinden(pfad) as con:
            if not _hat_tabelle(con, "archiv_erkenntnisse"):
                return {"vorhanden": True, "eintraege": [], "anzahl": 0}
            rows = con.execute(
                """
                SELECT id, kategorie, aussage, datum, conversation_id, nachricht_ordinal, urheber, status
                FROM archiv_erkenntnisse
                WHERE status = ? AND urheber = 'nutzer'
                ORDER BY datum DESC, id DESC
                LIMIT ?
                """,
                (status, n),
            ).fetchall()
    except sqlite3.Error:
        return {"vorhanden": False, "eintraege": [], "anzahl": 0}

    eintraege = [
        {
            "id": int(r["id"]),
            "kategorie": r["kategorie"],
            "aussage": r["aussage"],
            "datum": r["datum"],
            "urheber": r["urheber"],
            "status": r["status"],
            "zeiger": {"conversation_id": r["conversation_id"], "ordinal": int(r["nachricht_ordinal"])},
        }
        for r in rows
    ]
    return {"vorhanden": True, "eintraege": eintraege, "anzahl": len(eintraege)}


def passende_erkenntnisse_suchen(
    db_pfad: Optional[Union[str, Path]],
    frage: str,
    *,
    limit: int = 5,
    nur_bestaetigt: bool = True,
) -> Dict[str, Any]:
    """Zieht gezielt wenige zur Frage passende Erkenntnisse heran (nie alle auf einmal, mode=ro)."""
    if not db_pfad:
        return {"vorhanden": False, "treffer": [], "anzahl": 0}
    pfad = Path(db_pfad)
    if not pfad.is_file():
        return {"vorhanden": False, "treffer": [], "anzahl": 0}

    woerter = [w.lower() for w in _WORT_RE.findall(str(frage or "")) if w.lower() not in _STOPP]
    if not woerter:
        return {"vorhanden": True, "treffer": [], "anzahl": 0}

    fts_query = " OR ".join(f'"{w}"' for w in woerter[:8])
    n = max(1, min(15, int(limit)))
    status_sql = "AND e.status = 'bestaetigt'" if nur_bestaetigt else "AND e.status != 'verworfen'"

    try:
        with _ro_verbinden(pfad) as con:
            if not _hat_tabelle(con, "archiv_erkenntnisse") or not _hat_tabelle(con, "archiv_erkenntnisse_fts"):
                return {"vorhanden": True, "treffer": [], "anzahl": 0}
            rows = con.execute(
                f"""
                SELECT e.id, e.kategorie, e.aussage, e.datum, e.conversation_id,
                       e.nachricht_ordinal, e.urheber, e.status
                FROM archiv_erkenntnisse_fts f
                JOIN archiv_erkenntnisse e ON e.id = f.rowid
                WHERE archiv_erkenntnisse_fts MATCH ?
                  AND e.urheber = 'nutzer'
                  {status_sql}
                ORDER BY bm25(archiv_erkenntnisse_fts), e.datum DESC
                LIMIT ?
                """,
                (fts_query, n),
            ).fetchall()
    except sqlite3.Error:
        return {"vorhanden": False, "treffer": [], "anzahl": 0}

    treffer = [
        {
            "id": int(r["id"]),
            "kategorie": r["kategorie"],
            "aussage": r["aussage"],
            "datum": r["datum"],
            "urheber": r["urheber"],
            "status": r["status"],
            "zeiger": {"conversation_id": r["conversation_id"], "ordinal": int(r["nachricht_ordinal"])},
        }
        for r in rows
    ]
    return {"vorhanden": True, "treffer": treffer, "anzahl": len(treffer)}
