"""Uebernimmt einen Archiv-Index aus dem Download-Ordner, wenn dabei nichts verloren geht.

Aufruf (aus ``start-termux.sh``)::

    python backend/scripts/archiv_uebernehmen.py <download/archiv_index.db> <~/archiv_index.db>

Die Datei vom PC kann aelter sein als der Index am Handy, den der Nachtlauf
fortschreibt (Issue #618). Ersetzt wird deshalb nur, wenn sie jede Nachricht
und jeden Vektor des Handys enthaelt. Verglichen wird der Inhalt,
nicht das Dateidatum. Der bisherige Index bleibt als ``archiv_index_alt.db``.

Ausgabe: nur Zahlen, keine Inhalte. Exit 0 = uebernommen oder nichts zu tun,
1 = abgelehnt, 2 = Fehler. In jedem Fall bleibt ein nutzbarer Index liegen.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from typing import Optional, Sequence, Set, Tuple

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from app.services.archiv_suche import abbruch_zurueckrollen  # noqa: E402
from scripts.archiv_nachpflege import index_sperre, schluessel_chunk, schluessel_nachricht  # noqa: E402

SPERRE_WARTEN_S = 30          # laenger haelt der Start den Server nicht auf
RESERVE = 200 * 1024 * 1024   # so viel Speicher bleibt nach der Kopie frei


class Abgelehnt(RuntimeError):
    """Die Datei wird nicht uebernommen; sie bleibt liegen."""


def _inhalt(con: sqlite3.Connection) -> Tuple[Set[str], Set[str]]:
    """Inhaltsschluessel der Nachrichten und der Abschnitte mit Vektor."""
    nachrichten = {
        schluessel_nachricht(*zeile)
        for zeile in con.execute("SELECT conversation_id, timestamp, role, text FROM nachrichten")
    }
    con.execute("SELECT count(*) FROM chunks_fts").fetchone()
    mit_vektor = {
        schluessel_chunk(*zeile)
        for zeile in con.execute(
            "SELECT c.conversation_id, c.teil, c.beginn, c.ende, c.text "
            "FROM chunks c JOIN vektoren v ON v.chunk_id = c.id"
        )
    }
    return nachrichten, mit_vektor


def _lesen(pfad: str) -> Tuple[Set[str], Set[str]]:
    with closing(sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)) as con:
        return _inhalt(con)


def _stempel(pfad: str) -> str:
    st = os.stat(pfad)
    return f"{st.st_size} {st.st_mtime_ns}"


def _alt_name(ziel: str, neu: Set[str]) -> str:
    """Name fuer den bisherigen Index; ein aelterer Rueckweg mit eigenem Inhalt bleibt."""
    stamm = ziel[:-3] if ziel.endswith(".db") else ziel
    alt = f"{stamm}_alt.db"
    if os.path.exists(alt):
        try:
            abbruch_zurueckrollen(alt)
            if _lesen(alt)[0] <= neu:
                return alt
        except sqlite3.Error:
            pass
        return f"{stamm}_alt_{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
    return alt


def uebernehmen(quelle: str, ziel: str) -> str:
    """Prueft und tauscht unter der Sperre, die auch der Nachtlauf nimmt."""
    with index_sperre(ziel, SPERRE_WARTEN_S):
        return _uebernehmen(quelle, ziel)


def _uebernehmen(quelle: str, ziel: str) -> str:
    """Prueft und tauscht; liefert die Meldung. Wirft ``Abgelehnt``, OSError, sqlite3.Error."""
    merker = f"{ziel}.uebernahme"
    stempel = _stempel(quelle)
    vorhanden = os.path.exists(ziel)
    if vorhanden and os.path.exists(merker):
        with open(merker, encoding="utf-8") as f:
            if f.read() == stempel:
                return "Datei im Download-Ordner schon geprueft, Handy-Stand bleibt."

    def merken() -> None:
        with open(merker, "w", encoding="utf-8") as f:
            f.write(stempel)

    if any(os.path.exists(quelle + e) for e in ("-journal", "-wal")):
        raise Abgelehnt("Datei ist unvollstaendig kopiert (Begleitdatei liegt daneben).")
    if shutil.disk_usage(os.path.dirname(os.path.abspath(ziel))).free < os.path.getsize(quelle) + RESERVE:
        raise Abgelehnt("Zu wenig freier Speicher fuer die Uebernahme.")

    kopie = f"{ziel}.neu"
    try:
        shutil.copyfile(quelle, kopie)
        with open(kopie, "rb+") as f:
            os.fsync(f.fileno())           # erst sicher auf dem Speicher, dann tauschen
        if _stempel(quelle) != stempel:
            raise Abgelehnt("Datei wird gerade noch kopiert, naechster Versuch beim naechsten Start.")
        try:
            with closing(sqlite3.connect(f"file:{kopie}?mode=ro", uri=True)) as con:
                if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise Abgelehnt("Datei ist beschaedigt.")
                neu, vektoren_neu = _inhalt(con)
        except sqlite3.DatabaseError:
            raise Abgelehnt("Datei ist beschaedigt oder kein Archiv-Index.") from None

        if vorhanden:
            abbruch_zurueckrollen(ziel)
            alt, vektoren_alt = _lesen(ziel)
            fehlend, ohne = len(alt - neu), len(vektoren_alt - vektoren_neu)
            if fehlend or ohne:
                merken()
                raise Abgelehnt(
                    f"Handy-Stand bleibt: der Datei fehlen {fehlend} Nachrichten "
                    f"und {ohne} Vektoren."
                )
            beiseite = _alt_name(ziel, neu)
            # Bricht der Prozess genau dazwischen hart ab, liegt die gepruefte Datei
            # noch im Download-Ordner; Suche und naechster Start nehmen sie von dort.
            try:
                os.replace(ziel, beiseite)
                os.replace(kopie, ziel)
            except BaseException:
                if not os.path.exists(ziel):
                    os.replace(beiseite, ziel)
                raise
        else:
            os.replace(kopie, ziel)
    finally:
        if os.path.exists(kopie):
            os.remove(kopie)
    merken()
    try:
        os.remove(quelle)          # wie bisher: verschoben, nicht doppelt gespeichert
    except OSError:
        pass
    return f"Archiv-Index uebernommen: {len(neu)} Nachrichten, {len(vektoren_neu)} Vektoren."


def main(argv: Optional[Sequence[str]] = None) -> int:
    argumente = list(sys.argv[1:] if argv is None else argv)
    if len(argumente) != 2:
        print("Aufruf: archiv_uebernehmen.py <quelle> <ziel>")
        return 2
    quelle, ziel = argumente
    if not os.path.isfile(quelle) or os.path.realpath(quelle) == os.path.realpath(ziel):
        return 0
    try:
        print(f"  ✔ {uebernehmen(quelle, ziel)}")
        return 0
    except Abgelehnt as e:
        print(f"  ⚠ Nicht uebernommen. {e}")
        return 1
    except (OSError, sqlite3.Error) as e:
        print(f"  ⚠ Uebernahme fehlgeschlagen ({type(e).__name__}), Handy-Stand bleibt.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
