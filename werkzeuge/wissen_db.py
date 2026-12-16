#!/usr/bin/env python3
"""wissen_db.py — lokale Wissens-DB für Lehren, Entscheidungen und Prüfurteile.

Hunderte Markdown-Protokolle unter .hermes/ kosten beim Nachlesen Kontext. Diese DB hält
kurze Einträge, die ein Agent mit einer Volltextsuche (SQLite FTS5) gezielt wiederfindet.

- Die DB liegt im Hauptordner unter .hermes/wissen.db (gitignored), auch wenn der Aufruf
  aus einem Arbeitsbaum kommt. Abweichend: Umgebungsvariable WISSEN_DB oder --db.
- Nur anhängen: Es gibt keinen Lösch- oder Änderungsbefehl.
- Jeder Eintrag durchläuft vor dem Speichern die Prüfung der PII-Schranke (Benutzerpfade,
  fremde Mailadressen, Schlüssel, Mobilnummern, lokale Namensliste). Bei einem Fund wird
  nichts gespeichert. Sensibles gehört zu Hermes, nicht hierher.

Aufruf:
  python werkzeuge/wissen_db.py add --art lehre --thema portfolio-optimierung "Text"
  python werkzeuge/wissen_db.py suche "venv worktree" --thema portfolio-optimierung --limit 5

Exit-Codes: 0 ok, 1 Datenschutz-Fund (nichts gespeichert), 2 Bedienfehler oder DB-Fehler.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pii_schranke as pii  # noqa: E402  (gleiche Prüfung wie im pre-commit-Hook)

ARTEN = ("lehre", "entscheidung", "pruefung")

SCHEMA = """
CREATE TABLE IF NOT EXISTS eintraege (
    id      INTEGER PRIMARY KEY,
    zeit    TEXT NOT NULL,
    art     TEXT NOT NULL CHECK (art IN ('lehre', 'entscheidung', 'pruefung')),
    thema   TEXT NOT NULL,
    projekt TEXT NOT NULL DEFAULT '',
    text    TEXT NOT NULL,
    quelle  TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS eintraege_fts USING fts5(
    text, thema, projekt,
    content='eintraege', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS eintraege_neu AFTER INSERT ON eintraege BEGIN
    INSERT INTO eintraege_fts(rowid, text, thema, projekt)
    VALUES (new.id, new.text, new.thema, new.projekt);
END;
"""


class Bedienfehler(Exception):
    pass


def wurzeln() -> tuple[str, str | None]:
    try:
        return pii.repo_wurzeln()
    except pii.Fehler as exc:
        raise Bedienfehler(f"{exc} wissen_db.py läuft nur in diesem Repository.") from exc


def standard_db() -> Path:
    if os.environ.get("WISSEN_DB"):
        return Path(os.environ["WISSEN_DB"])
    wurzel, haupt = wurzeln()
    return Path(haupt or wurzel) / ".hermes" / "wissen.db"


def oeffne(pfad: Path) -> sqlite3.Connection:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(pfad, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")  # mehrere Agenten lesen und schreiben gleichzeitig
    con.executescript(SCHEMA)
    return con


def datenschutz_funde(felder: dict[str, str], namen_aus: list[str],
                      keine_lokalen_namen: bool) -> list[pii.Fund]:
    """Prüft jedes Feld wie eine hinzugefügte Zeile im pre-commit-Hook."""
    wurzel, haupt = wurzeln()
    erlaubt = pii.Erlaubt()
    erlaubt.lade(Path(wurzel) / pii.ERLAUBT_DATEI)
    quellen: list[Path] = []
    if not keine_lokalen_namen:
        gesehen: set[str] = set()
        for basis in [wurzel, *([haupt] if haupt else [])]:
            for kandidat in [*pii.finde_personen_dateien(basis), Path(basis) / pii.NAMEN_LOKAL_DATEI]:
                schluessel = os.path.normcase(os.path.realpath(kandidat))
                if kandidat.is_file() and schluessel not in gesehen:
                    gesehen.add(schluessel)
                    quellen.append(kandidat)
    for extra in namen_aus:
        if not Path(extra).is_file():
            raise Bedienfehler("--namen-aus: Datei nicht gefunden.")
        quellen.append(Path(extra))
    namen = pii.namen_muster(pii.lade_namen(quellen)) if quellen else []
    funde: list[pii.Fund] = []
    for feld, wert in felder.items():
        for nr, zeile in enumerate(wert.splitlines() or [""], start=1):
            funde.extend(pii.pruefe_zeile(feld, nr, zeile, erlaubt, namen))
    return funde


def fts_anfrage(suchtext: str) -> str:
    """Jedes Wort als Präfix-Phrase, alle Wörter UND-verknüpft: 'worktree' findet 'Worktrees'.

    Die Anführungszeichen machen Sonderzeichen wie '-', ':' oder '\\' unschädlich.
    """
    teile = []
    for wort in suchtext.split():
        kern = wort.rstrip("*")
        if any(z.isalnum() for z in kern):
            teile.append('"' + kern.replace('"', '""') + '"*')
    return " ".join(teile)


def hinzufuegen(con: sqlite3.Connection, art: str, thema: str, text: str,
                projekt: str = "", quelle: str = "") -> int:
    zeit = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with con:
        cur = con.execute(
            "INSERT INTO eintraege (zeit, art, thema, projekt, text, quelle) VALUES (?, ?, ?, ?, ?, ?)",
            (zeit, art, thema, projekt, text, quelle))
    nummer = cur.lastrowid
    assert nummer is not None  # nach einem INSERT immer gesetzt
    return nummer


def suchen(con: sqlite3.Connection, suchtext: str = "", thema: str = "", art: str = "",
           projekt: str = "", limit: int = 5) -> list[dict[str, object]]:
    bedingungen, werte = [], []
    for spalte, wert in (("e.thema", thema), ("e.art", art), ("e.projekt", projekt)):
        if wert:
            bedingungen.append(f"{spalte} = ?")
            werte.append(wert)
    anfrage = fts_anfrage(suchtext)
    if anfrage:
        sql = ("SELECT e.* FROM eintraege_fts JOIN eintraege e ON e.id = eintraege_fts.rowid "
               "WHERE eintraege_fts MATCH ?")
        werte.insert(0, anfrage)
        reihenfolge = " ORDER BY bm25(eintraege_fts), e.id DESC"
    else:
        sql = "SELECT e.* FROM eintraege e WHERE 1 = 1"
        reihenfolge = " ORDER BY e.id DESC"
    sql += "".join(f" AND {b}" for b in bedingungen) + reihenfolge + " LIMIT ?"
    werte.append(limit)
    return [dict(z) for z in con.execute(sql, werte)]


def zeile_text(e: dict[str, object]) -> str:
    ort = f"{e['thema']}/{e['projekt']}" if e["projekt"] else str(e["thema"])
    quelle = f"  [{e['quelle']}]" if e["quelle"] else ""
    return f"#{e['id']} {str(e['zeit'])[:10]} {e['art']} {ort}: {e['text']}{quelle}"


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Lokale Wissens-DB: Lehren, Entscheidungen und Prüfurteile kurz festhalten und wiederfinden.")
    parser.add_argument("--db", help="Pfad der DB (Standard: <Hauptordner>/.hermes/wissen.db oder WISSEN_DB)")
    befehle = parser.add_subparsers(dest="befehl", required=True)

    neu = befehle.add_parser("add", help="einen Eintrag speichern")
    neu.add_argument("--art", required=True, choices=ARTEN)
    neu.add_argument("--thema", required=True)
    neu.add_argument("--projekt", default="")
    neu.add_argument("--quelle", default="", help="z. B. Commit, PR-Nummer oder Protokolldatei")
    neu.add_argument("--namen-aus", action="append", default=[], metavar="DATEI",
                     help="zusätzliche Namensquelle für die Datenschutzprüfung")
    neu.add_argument("--keine-lokalen-namen", action="store_true",
                     help="lokale Namenslisten nicht laden (nur für Tests mit --namen-aus)")
    neu.add_argument("text")

    such = befehle.add_parser("suche", help="Volltextsuche; ohne Suchtext die neuesten Einträge")
    such.add_argument("suchtext", nargs="?", default="")
    such.add_argument("--thema", default="")
    such.add_argument("--art", default="", choices=("", *ARTEN))
    such.add_argument("--projekt", default="")
    such.add_argument("--limit", type=int, default=5)
    such.add_argument("--json", action="store_true", help="Ausgabe als JSON-Liste")

    args = parser.parse_args(argv)
    try:
        if args.befehl == "add":
            felder = {"thema": args.thema, "projekt": args.projekt,
                      "quelle": args.quelle, "text": args.text}
            if not args.text.strip() or not args.thema.strip():
                raise Bedienfehler("Text und Thema dürfen nicht leer sein.")
            funde = datenschutz_funde(felder, args.namen_aus, args.keine_lokalen_namen)
            if funde:
                print("WISSEN-DB: nichts gespeichert, die Datenschutzprüfung meldet:")
                for f in funde:
                    print(f"  {f.datei}: {f.kategorie} — {f.text}")
                print("  Sensibles gehört zu Hermes. Eintrag ohne diese Angaben erneut speichern.")
                return 1
            pfad = Path(args.db) if args.db else standard_db()
            with closing(oeffne(pfad)) as con:
                nummer = hinzufuegen(con, args.art, args.thema, args.text, args.projekt, args.quelle)
            print(f"gespeichert: #{nummer}")
            return 0

        if args.limit < 1:
            raise Bedienfehler("--limit muss mindestens 1 sein.")
        pfad = Path(args.db) if args.db else standard_db()
        with closing(oeffne(pfad)) as con:
            treffer = suchen(con, args.suchtext, args.thema, args.art, args.projekt, args.limit)
        if args.json:
            print(json.dumps(treffer, ensure_ascii=False, indent=2))
        else:
            for e in treffer:
                print(zeile_text(e))
            if not treffer:
                print("keine Treffer")
        return 0
    except (Bedienfehler, pii.Fehler) as exc:
        print(f"WISSEN-DB FEHLER: {exc}")
        return 2
    except sqlite3.Error as exc:
        print(f"WISSEN-DB FEHLER: SQLite ({type(exc).__name__}): {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
