"""Gespraechs-Zusammenhang (Kurzfassung, Thema, Zeitraum) & Trefferquoten-Messung (#698 Schritt 1 & 2).

Ergaenzt den lokalen Archiv-Index um eine rein additive Tabelle
``gespraech_zusammenhang`` samt FTS5-Index ``gespraech_zusammenhang_fts``, ohne
die Originaltabellen (``gespraeche``, ``nachrichten``, ``chunks``) zu aendern.

Schutzgrenzen (Issue #698):
- **Originale unveraendert:** ``nachrichten``, ``chunks`` und ``gespraeche``
  werden ausschliesslich gelesen.
- **Nutzer und KI getrennt:** ``kurzfassung`` trennt Nutzer-Aussagen und
  KI-Antworten ausdruecklich (``Nutzer: ... | KI: ...``); KI-Aussagen werden
  nie als Aussagen des Nutzers gefuehrt.
- **Keine Protokolle mit Inhalten:** ``trefferquote_messen()`` liefert nur
  Zahlen (Treffer, Quote, Delta), keine Fragetexte.
- **Kein Netz / kein LLM:** deterministischer, kostenfreier Aufbau aus den
  lokalen Tabellen.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCHEMA_ZUSAMMENHANG = """
CREATE TABLE IF NOT EXISTS gespraech_zusammenhang (
    conversation_id TEXT PRIMARY KEY,
    thema           TEXT NOT NULL,
    kurzfassung     TEXT NOT NULL,
    von             TEXT,
    bis             TEXT,
    stand           TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS gespraech_zusammenhang_fts USING fts5(
    thema,
    kurzfassung,
    content='gespraech_zusammenhang',
    content_rowid='rowid',
    tokenize='unicode61 remove_diacritics 2'
);
"""


def _kuerzen_satz(text: str, grenze: int) -> str:
    sauber = " ".join(str(text or "").split())
    if len(sauber) <= grenze:
        return sauber
    return sauber[: grenze - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _zeitraum_text(von: Optional[str], bis: Optional[str]) -> str:
    v = str(von or "").strip()[:10]
    b = str(bis or "").strip()[:10]
    if v and b and v != b:
        return f"{v} bis {b}"
    return v or b


def tabelle_vorhanden(con: sqlite3.Connection) -> bool:
    """Prueft, ob ``gespraech_zusammenhang`` im Index existiert."""
    zeile = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='gespraech_zusammenhang'"
    ).fetchone()
    return zeile is not None


def zusammenhaenge_aufbauen(db_pfad: str | Path) -> Dict[str, Any]:
    """Baut ``gespraech_zusammenhang`` + FTS5-Index deterministisch neu auf.

    Liest ausschliesslich aus ``gespraeche`` und ``nachrichten``; die
    Originaltabellen bleiben vollstaendig unveraendert.
    """
    pfad = str(db_pfad)
    if not os.path.isfile(pfad):
        return {"status": "ohne_daten", "anzahl": 0}

    con = sqlite3.connect(pfad, timeout=30.0)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA_ZUSAMMENHANG)
        gespraeche = con.execute(
            "SELECT conversation_id, title, von, bis FROM gespraeche ORDER BY conversation_id ASC"
        ).fetchall()

        jetzt = datetime.now(timezone.utc).isoformat(timespec="seconds")
        eintraege: List[Tuple[str, str, str, Optional[str], Optional[str], str]] = []
        for g in gespraeche:
            cid = str(g["conversation_id"])
            nachrichten = con.execute(
                """
                SELECT role, text, timestamp
                FROM nachrichten
                WHERE conversation_id = ?
                ORDER BY id ASC
                """,
                (cid,),
            ).fetchall()

            nutzer_texte = [
                " ".join(str(n["text"] or "").split())
                for n in nachrichten
                if str(n["role"] or "").lower() == "user" and str(n["text"] or "").strip()
            ]
            ki_texte = [
                " ".join(str(n["text"] or "").split())
                for n in nachrichten
                if str(n["role"] or "").lower() in ("assistant", "ai", "ki") and str(n["text"] or "").strip()
            ]

            titel = " ".join(str(g["title"] or "").split())
            if titel and titel.lower() not in ("chat", "neu", "untitled", "unbenannt"):
                thema = _kuerzen_satz(titel, 120)
            elif nutzer_texte:
                thema = _kuerzen_satz(nutzer_texte[0], 120)
            else:
                thema = cid

            # Strenge Trennung von Nutzer- und KI-Aussagen (Grenze in Issue #698)
            teile: List[str] = []
            if nutzer_texte:
                nutzer_block = nutzer_texte[0]
                if len(nutzer_texte) > 1 and len(nutzer_block) < 120:
                    nutzer_block = f"{nutzer_block} / {nutzer_texte[-1]}"
                teile.append("Nutzer: " + _kuerzen_satz(nutzer_block, 180))
            if ki_texte:
                teile.append("KI: " + _kuerzen_satz(ki_texte[0], 140))
            kurzfassung = " | ".join(teile) if teile else thema

            zeiten = [str(n["timestamp"] or "").strip()[:10] for n in nachrichten if str(n["timestamp"] or "").strip()]
            von = str(g["von"] or (zeiten[0] if zeiten else "")).strip()[:10] or None
            bis = str(g["bis"] or (zeiten[-1] if zeiten else "")).strip()[:10] or None
            eintraege.append((cid, thema, kurzfassung, von, bis, jetzt))

        with con:
            con.execute("DELETE FROM gespraech_zusammenhang")
            con.executemany(
                """
                INSERT INTO gespraech_zusammenhang (conversation_id, thema, kurzfassung, von, bis, stand)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                eintraege,
            )
            con.execute("INSERT INTO gespraech_zusammenhang_fts(gespraech_zusammenhang_fts) VALUES('rebuild')")
        return {"status": "ok", "anzahl": len(eintraege)}
    finally:
        con.close()


def zusammenhang_laden(
    con: sqlite3.Connection, conversation_ids: Iterable[str]
) -> Dict[str, Dict[str, str]]:
    """Liest den gespeicherten Zusammenhang je ``conversation_id`` (leer bei altem Index)."""
    ids = sorted({str(c) for c in conversation_ids if c})
    if not ids or not tabelle_vorhanden(con):
        return {}
    platzhalter = ",".join("?" for _ in ids)
    try:
        zeilen = con.execute(
            f"""
            SELECT conversation_id, thema, kurzfassung, von, bis
            FROM gespraech_zusammenhang
            WHERE conversation_id IN ({platzhalter})
            """,
            ids,
        ).fetchall()
    except sqlite3.Error:
        return {}
    ergebnis: Dict[str, Dict[str, str]] = {}
    for z in zeilen:
        ergebnis[str(z["conversation_id"])] = {
            "thema": str(z["thema"] or ""),
            "kurzfassung": str(z["kurzfassung"] or ""),
            "zeitraum": _zeitraum_text(z["von"], z["bis"]),
        }
    return ergebnis


def zusammenhang_treffer_suchen(
    con: sqlite3.Connection,
    fts_anfrage: str,
    *,
    limit: int = 15,
) -> Dict[str, Tuple[float, Dict[str, str]]]:
    """Sucht passende Gespraeche ueber Thema & Kurzfassung (FTS5)."""
    if not fts_anfrage or not tabelle_vorhanden(con):
        return {}
    try:
        zeilen = con.execute(
            """
            SELECT z.conversation_id, z.thema, z.kurzfassung, z.von, z.bis,
                   bm25(gespraech_zusammenhang_fts) AS rang
            FROM gespraech_zusammenhang_fts f
            JOIN gespraech_zusammenhang z ON z.rowid = f.rowid
            WHERE gespraech_zusammenhang_fts MATCH ?
            ORDER BY bm25(gespraech_zusammenhang_fts)
            LIMIT ?
            """,
            (fts_anfrage, max(1, int(limit))),
        ).fetchall()
    except sqlite3.Error:
        return {}
    ergebnis: Dict[str, Tuple[float, Dict[str, str]]] = {}
    for z in zeilen:
        cid = str(z["conversation_id"])
        ergebnis[cid] = (
            float(z["rang"]),
            {
                "thema": str(z["thema"] or ""),
                "kurzfassung": str(z["kurzfassung"] or ""),
                "zeitraum": _zeitraum_text(z["von"], z["bis"]),
            },
        )
    return ergebnis


def trefferquote_messen(
    db_pfad: str | Path,
    fragen: Sequence[Dict[str, str]],
    *,
    top_k: int = 5,
) -> Dict[str, Any]:
    """Misst die Trefferquote vorher (ohne Zusammenhang) vs. nachher (mit Zusammenhang).

    Jeder Eintrag in ``fragen`` hat ``{"frage": "...", "erwartet_chat": "<conversation_id>"}``.
    Gibt ausschliesslich Kennzahlen zurueck (keine Fragetexte im Protokoll).
    """
    from app.services.archiv_suche import ArchivSuche

    dienst = ArchivSuche(pfad=str(db_pfad), frage_einbetter=lambda _t: None)
    gesamt = len(fragen)
    vorher_ok = 0
    nachher_ok = 0
    for eintrag in fragen:
        frage = str(eintrag.get("frage") or "").strip()
        erwartet = str(eintrag.get("erwartet_chat") or "").strip()
        if not frage or not erwartet:
            continue
        alt = dienst.hybrid(frage, top_k=top_k, modus="volltext", mit_zusammenhang=False)
        alt_chats = {t["zeiger"]["chat_kennung"] for t in alt.get("treffer") or []}
        if erwartet in alt_chats:
            vorher_ok += 1

        neu = dienst.hybrid(frage, top_k=top_k, modus="volltext", mit_zusammenhang=True)
        neu_chats = {t["zeiger"]["chat_kennung"] for t in neu.get("treffer") or []}
        if erwartet in neu_chats:
            nachher_ok += 1

    vorher_quote = round(vorher_ok / gesamt, 4) if gesamt else 0.0
    nachher_quote = round(nachher_ok / gesamt, 4) if gesamt else 0.0
    return {
        "anzahl_fragen": gesamt,
        "vorher_treffer": vorher_ok,
        "nachher_treffer": nachher_ok,
        "vorher_quote": vorher_quote,
        "nachher_quote": nachher_quote,
        "delta_treffer": nachher_ok - vorher_ok,
        "verbessert": nachher_ok > vorher_ok,
    }
