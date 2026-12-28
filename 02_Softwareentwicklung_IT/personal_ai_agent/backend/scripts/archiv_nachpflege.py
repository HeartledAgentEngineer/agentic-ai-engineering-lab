"""Pflegt einen BESTEHENDEN Archiv-Index inkrementell und idempotent nach.

Warum es dieses Skript gibt
===========================

``scripts/archiv_index_bauen.py`` kennt genau zwei Wege: einen kompletten
Neubau (acht Minuten, ~447 MB, **jede** Einbettung erneut bezahlt) oder das
Nachtragen fehlender Quelldateien (``--nur-quelldatei``). Sobald das
Schwesterprojekt neue Chats nach ``db/memory.db`` importiert, fehlt ein
**inkrementeller** Weg: nur das Neue anhaengen, nichts Altes anfassen.

Dieses Skript schliesst genau diese Luecke. Es

  1. liest die Bestands-Kennungen aus dem **Index selbst** (kein id-Ordinal!),
  2. oeffnet die Quelle ``memory.db`` **nur lesend** und geht sie in
     Quellreihenfolge durch,
  3. haengt **nur die neuen** Nachrichten/Chunks hinten an, vergibt
     ``id = max(bestehende id) + 1`` aufsteigend,
  4. haengt neue Chunks in den Volltextindex (``chunks_fts``),
  5. rechnet **nur fuer neue Chunks** Vektoren — und nur mit
     ``--mit-vektoren``,
  6. zieht ``gespraeche`` nur fuer **beruehrte** Gespraeche nach,
  7. **ergaenzt** ``meta`` (``nachpflege_*``) und entfernt nie einen Eintrag.

Grenzen (hart)
==============

* **Nur anhaengen.** Kein Loeschen, kein Verwerfen von Tabellen, kein
  Neu-Schreiben der Datei, kein Tabellen-Neuaufbau. Erlaubt sind nur
  ``INSERT``/``UPDATE`` und das Anlegen fehlender Tabellen (``CREATE TABLE IF
  NOT EXISTS``) fuer den Fall eines aelteren Schemastands.
* **Standard ist Trockenlauf** (``--trocken``): Quelle und Index werden nur
  lesend geoeffnet, geschrieben wird **nichts** (Index-``sha256`` und ``mtime``
  bleiben gleich). Schreiben nur mit ``--schreiben``.
* **Repo-Ziel wird verweigert:** liegt ``--index`` im Projektordner
  (``personal_ai_agent``), endet der Lauf mit Exit **2** und deutscher Meldung
  — es wird nichts geschrieben.
* **Kein Netz ausser der Einbettung**, kein Zugriff auf Bild-/Fotodaten, kein
  Cloud-Zugriff, kein Loeschen. Der Schluessel wird nie ausgegeben (nur Laenge).

Erkennung „neu" per Inhaltsschluessel
=====================================

Nicht ueber ``id``/Ordinal (das kann sich beim Neu-Import verschieben),
sondern ueber einen aus dem Inhalt gerechneten Schluessel:

  * Nachricht: ``sha1("conv\\x1ftimestamp\\x1frole\\x1ftext")[:16]``
  * Chunk:     ``sha1("conv\\x1fteil\\x1fbeginn\\x1fende\\x1ftext")[:16]``

Der Index traegt alle Felder, die fuer den Schluessel noetig sind — die
Bestands-Schluessel werden also **aus dem Index selbst** gerechnet. Kein
Schema-Umbau, keine Zusatztabelle.

Aufruf
======

    cd backend
    .venv/Scripts/python -m scripts.archiv_nachpflege \\
        --quelle-db <memory.db> --index <archiv_index.db> \\
        [--schreiben] [--mit-vektoren] [--stapel 100] [--stand <ISO>]

Ohne ``--schreiben`` passiert nichts (nur Zahlen). Ohne ``--mit-vektoren``
bleiben neue Chunks ehrlich ``hat_vektor = 0`` und werden im Bericht als
„ohne Vektor" gezaehlt.

Abbruch und gleichzeitige Laeufe (Issue #612)
=============================================

* Der Text wird in **einer** Transaktion gespeichert, mit dem Journal von
  SQLite auf dem Speicher: Nach einem harten Abbruch gilt der alte Stand.
* Vektoren folgen danach, Buendel fuer Buendel. Faellt der Dienst aus, bleibt
  der Text erhalten. Die offenen Nummern stehen in ``meta``
  (``nachpflege_offene_vektoren``), der naechste Lauf mit ``--mit-vektoren``
  holt genau diese nach. Bewusst ohne Vektoren gespeicherte Texte bleiben so.
* Hat ein anderer Lauf inzwischen geschrieben, wird unter der Schreibsperre
  neu verglichen.

Kosten
======

``openai/text-embedding-3-small`` kostet rund 0,02 $ je 1 Mio Token. Fuer eine
Handvoll neuer Chunks sind das Bruchteile eines Cents. Die tatsaechlich
gezaehlte Zahl aus der API-Antwort steht im Bericht.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

# Das Skript liegt in backend/scripts/ — der Importpfad auf backend/ zeigen,
# damit `app.services.archiv_suche` und `scripts.archiv_index_bauen` gefunden
# werden.
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from app.services.archiv_suche import SCHEMA_SQL, abbruch_zurueckrollen  # noqa: E402
from scripts.archiv_index_bauen import (  # noqa: E402
    PREIS_JE_MIO_TOKEN,
    STANDARD_BASIS,
    STANDARD_MODELL,
    ZEICHEN_JE_TOKEN,
    Einbetter,
    EinbetterOpenRouter,
    _schluessel_holen,
    _vektor_blob,
)
from scripts.whatsapp_kennungen import namen_in_index  # noqa: E402

# Ordnername des Projekts — ein Index darunter gilt als „im Repo" und wird
# verweigert (er koennte sonst versehentlich mitcommittet werden).
PROJEKT_ORDNER = "personal_ai_agent"

# Der Projektwurzelpfad: BACKEND ist .../personal_ai_agent/backend.
PROJEKT_WURZEL = os.path.dirname(BACKEND)

# Trennzeichen zwischen den Schluessel-Feldern. \x1f (Unit Separator) kommt in
# normalem Text nicht vor, kann also keinen Schluessel verwechseln.
TRENNER = "\x1f"

# meta-Eintrag: Nummernbereiche, deren Vektoren noch fehlen.
OFFENE_VEKTOREN = "nachpflege_offene_vektoren"

# So lange wartet ein Lauf, bis ein anderer fertig geschrieben hat.
SPERRE_WARTEN_S = 60

# Ein ganzer Lauf mit Vektoren kann einige Minuten dauern.
LAUF_WARTEN_S = 600


# ── Reine Funktionen: Inhaltsschluessel ────────────────────────────────────
def _schluessel(teile: Sequence[Any]) -> str:
    """sha1 ueber die mit ``\\x1f`` verbundenen Felder, auf 16 Hex-Zeichen."""
    roh = TRENNER.join("" if t is None else str(t) for t in teile)
    return hashlib.sha1(roh.encode("utf-8")).hexdigest()[:16]


def schluessel_nachricht(
    conversation_id: Any, timestamp: Any, role: Any, text: Any
) -> str:
    """Inhaltsschluessel einer Nachricht (kein id-Ordinal)."""
    return _schluessel([conversation_id, timestamp, role, text])


def schluessel_chunk(
    conversation_id: Any, teil: Any, beginn: Any, ende: Any, text: Any
) -> str:
    """Inhaltsschluessel einer Fundstelle (kein id-Ordinal)."""
    return _schluessel([conversation_id, teil, beginn, ende, text])


# ── Zielsicherheit: kein Index im Projekt ──────────────────────────────────
def ist_im_repo(pfad: str) -> bool:
    """Liegt ``pfad`` innerhalb des Projektordners ``personal_ai_agent``?

    Der Index enthaelt die vollstaendigen Gespraeche und ist ~450 MB gross; im
    Repo koennte er versehentlich mitcommittet werden. Deshalb ist ein
    Repo-Ziel ein harter Fehler (Exit 2), kein Hinweis.
    """
    ziel = os.path.abspath(pfad)
    wurzel = os.path.abspath(PROJEKT_WURZEL)
    try:
        gemeinsam = os.path.commonpath([ziel, wurzel])
    except ValueError:
        return False
    if os.path.normcase(gemeinsam) != os.path.normcase(wurzel):
        return False
    # Zusaetzlich der Ordnername, falls das Projekt einmal verschoben wird.
    return PROJEKT_ORDNER in os.path.normcase(ziel)


# ── Bestand aus dem Index lesen ────────────────────────────────────────────
def _zeile_fehlt(*werte: Any) -> bool:
    """True, wenn eine strukturelle Pflichtangabe leer/None ist.

    Geprueft wird nur, was einen stabilen Inhaltsschluessel unmoeglich macht
    (leere ``conversation_id`` oder leere ``role``). Ein **leerer Text** ist
    dagegen zulaessig und kommt im echten Bestand vor (68 leere Nachrichten aus
    dem Claude-Export) — er traegt ueber Zeitstempel und Rolle trotzdem einen
    eindeutigen Schluessel und darf nicht als Fehler zaehlen.
    """
    return any(w is None or (isinstance(w, str) and not w.strip()) for w in werte)


def bestand_lesen(con: sqlite3.Connection) -> Dict[str, Any]:
    """Alle Bestands-Schluessel, Hoechstnummern und Quelldateien aus dem Index.

    Rein lesend. Die Schluessel werden aus den im Index gespeicherten Feldern
    gerechnet — es gibt keine Zusatztabelle und keinen Schema-Umbau.
    """
    nachrichten_schluessel: Set[str] = set()
    for cid, ts, role, text in con.execute(
        "SELECT conversation_id, timestamp, role, text FROM nachrichten"
    ):
        nachrichten_schluessel.add(schluessel_nachricht(cid, ts, role, text))

    chunk_schluessel: Set[str] = set()
    for cid, teil, beginn, ende, text in con.execute(
        "SELECT conversation_id, teil, beginn, ende, text FROM chunks"
    ):
        chunk_schluessel.add(schluessel_chunk(cid, teil, beginn, ende, text))

    max_nachricht = con.execute(
        "SELECT coalesce(max(id), -1) FROM nachrichten"
    ).fetchone()[0]
    max_chunk = con.execute("SELECT coalesce(max(id), 0) FROM chunks").fetchone()[0]

    # Quelldatei je Gespraech — damit neue Zeilen den Zeiger uebernehmen
    # koennen, wenn das Gespraech schon bekannt ist.
    quelldatei: Dict[str, Optional[str]] = {}
    for cid, pfad in con.execute(
        "SELECT conversation_id, max(quelldatei) FROM chunks GROUP BY conversation_id"
    ):
        if pfad:
            quelldatei[cid] = pfad
    for cid, pfad in con.execute(
        "SELECT conversation_id, quelldatei FROM gespraeche"
    ):
        if pfad and not quelldatei.get(cid):
            quelldatei[cid] = pfad

    return {
        "nachrichten_schluessel": nachrichten_schluessel,
        "chunk_schluessel": chunk_schluessel,
        "max_nachricht": int(max_nachricht),
        "max_chunk": int(max_chunk),
        "quelldatei": quelldatei,
    }


# ── Quelle nur lesend durchgehen, Neue einsammeln ──────────────────────────
def neue_nachrichten_sammeln(
    quelle: sqlite3.Connection,
    bestand: Dict[str, Any],
    fehler: List[str],
) -> List[Dict[str, Any]]:
    """Neue Nachrichten in Quellreihenfolge (``ORDER BY id``) einsammeln."""
    neu: List[Dict[str, Any]] = []
    for zeile in quelle.execute(
        "SELECT id, conversation_id, source, timestamp, role, text, title, project "
        "FROM messages ORDER BY id"
    ):
        cid, source, ts, role, text = (
            zeile["conversation_id"], zeile["source"], zeile["timestamp"],
            zeile["role"], zeile["text"],
        )
        if _zeile_fehlt(cid, role):
            fehler.append(f"Nachricht id={zeile['id']}: Pflichtfeld leer — uebersprungen")
            continue
        schluessel = schluessel_nachricht(cid, ts, role, text)
        if schluessel in bestand["nachrichten_schluessel"]:
            continue
        neu.append({
            "conversation_id": cid, "source": source or "", "timestamp": ts,
            "role": role, "text": text,
            "title": zeile["title"], "project": zeile["project"],
        })
    return neu


def neue_chunks_sammeln(
    quelle: sqlite3.Connection,
    bestand: Dict[str, Any],
    fehler: List[str],
) -> List[Dict[str, Any]]:
    """Neue Chunks in Quellreihenfolge (``ORDER BY id``) einsammeln."""
    neu: List[Dict[str, Any]] = []
    for zeile in quelle.execute(
        "SELECT id, conversation_id, source, text, nachricht_ids, beginn, ende, "
        "title, project, teil FROM chunks ORDER BY id"
    ):
        cid, text = zeile["conversation_id"], zeile["text"]
        if _zeile_fehlt(cid):
            fehler.append(f"Chunk id={zeile['id']}: Pflichtfeld leer — uebersprungen")
            continue
        schluessel = schluessel_chunk(
            cid, zeile["teil"], zeile["beginn"], zeile["ende"], text
        )
        if schluessel in bestand["chunk_schluessel"]:
            continue
        neu.append({
            "conversation_id": cid, "source": zeile["source"] or "",
            "text": text, "nachricht_ids": zeile["nachricht_ids"],
            "beginn": zeile["beginn"], "ende": zeile["ende"],
            "title": zeile["title"], "project": zeile["project"],
            "teil": zeile["teil"],
        })
    return neu


# ── Offene Vektoren: eigene Nummernbereiche in ``meta`` ────────────────────
def _offene_bereiche(con: sqlite3.Connection) -> List[List[int]]:
    zeile = con.execute(
        "SELECT wert FROM meta WHERE schluessel = ?", (OFFENE_VEKTOREN,)
    ).fetchone()
    try:
        return [[int(a), int(b)] for a, b in json.loads(zeile[0])] if zeile else []
    except (TypeError, ValueError):
        return []


def _offene_bereiche_setzen(con: sqlite3.Connection, bereiche: List[List[int]]) -> None:
    con.execute(
        "INSERT OR REPLACE INTO meta (schluessel, wert) VALUES (?,?)",
        (OFFENE_VEKTOREN, json.dumps(bereiche)),
    )


def _offene_chunks(con: sqlite3.Connection, bereiche: List[List[int]]) -> List[Tuple[int, str]]:
    offen: Dict[int, str] = {}
    for von, bis in bereiche:
        for cid, text in con.execute(
            "SELECT id, text FROM chunks WHERE id BETWEEN ? AND ? AND hat_vektor = 0",
            (von, bis),
        ):
            offen[cid] = text
    return sorted(offen.items())


@contextmanager
def _schreibsperre(con: sqlite3.Connection):
    """Eine Transaktion, die von Anfang an allein schreibt."""
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise


def _vektoren_nachholen(
    ziel: sqlite3.Connection, einbetter: Einbetter, stapel: int,
    zaehler: Dict[str, Any], fehler: List[str],
) -> None:
    """Vorgemerkte Chunks einbetten; jedes Buendel wird fuer sich gespeichert."""
    offen = _offene_chunks(ziel, _offene_bereiche(ziel))
    schritt = max(1, stapel)
    for anfang in range(0, len(offen), schritt):
        block = offen[anfang:anfang + schritt]
        try:
            vektoren, token = einbetter([text for _, text in block])
            if len(vektoren) != len(block):
                raise ValueError("Anzahl der Vektoren passt nicht")
        except Exception as e:  # noqa: BLE001 - Text ist sicher, der Rest bleibt vorgemerkt
            fehler.append(f"Vektordienst ausgefallen ({type(e).__name__}), Rest beim naechsten Lauf")
            break
        zaehler["tokens"] += int(token or 0)
        with _schreibsperre(ziel):
            ziel.executemany(
                "INSERT OR IGNORE INTO vektoren (chunk_id, dimension, modell, vektor) "
                "VALUES (?,?,?,?)",
                [
                    (cid, len(v), getattr(einbetter, "modell", STANDARD_MODELL), _vektor_blob(v))
                    for (cid, _), v in zip(block, vektoren)
                ],
            )
            ziel.executemany(
                "UPDATE chunks SET hat_vektor = 1 WHERE id = ?", [(cid,) for cid, _ in block]
            )
        zaehler["vektoren_gerechnet"] += len(block)
    with _schreibsperre(ziel):
        bereiche = _offene_bereiche(ziel)
        rest = [b for b in bereiche if _offene_chunks(ziel, [b])]
        if rest != bereiche:
            _offene_bereiche_setzen(ziel, rest)
        zaehler["ohne_vektor"] = len(_offene_chunks(ziel, rest))
        ziel.execute(
            "INSERT OR REPLACE INTO meta (schluessel, wert) VALUES (?,?)",
            ("nachpflege_neu_vektoren", str(zaehler["vektoren_gerechnet"])),
        )


# ── Kern ───────────────────────────────────────────────────────────────────
@contextmanager
def index_sperre(index_pfad: str, warten_s: float = LAUF_WARTEN_S):
    """Nur ein Programm arbeitet am Index: Nachpflege oder Uebernahme (Issue #618).

    Eigene leere Datei neben dem Index, weil die Uebernahme den Index selbst
    austauscht. SQLite sperrt sie; endet der Prozess, ist die Sperre weg.
    """
    con = sqlite3.connect(f"{index_pfad}.sperre", timeout=warten_s, isolation_level=None)
    try:
        con.execute("BEGIN EXCLUSIVE")
        yield
    finally:
        con.close()


def nachpflegen(quelle_db: str, index_pfad: str, schreiben: bool = False, **mehr: Any) -> Dict[str, Any]:
    """Wie ``_nachpflegen``; ein Schreiblauf wartet, bis kein anderer mehr laeuft."""
    if not schreiben or ist_im_repo(index_pfad) or not os.path.isfile(index_pfad):
        return _nachpflegen(quelle_db, index_pfad, schreiben=schreiben, **mehr)
    with index_sperre(index_pfad):
        return _nachpflegen(quelle_db, index_pfad, schreiben=True, **mehr)


def _nachpflegen(
    quelle_db: str,
    index_pfad: str,
    schreiben: bool = False,
    einbetter: Optional[Einbetter] = None,
    stapel: int = 100,
    stand: Optional[str] = None,
    ausgabe_strom=None,
) -> Dict[str, Any]:
    """Einen bestehenden Index inkrementell nachpflegen.

    Ohne ``schreiben=True`` passiert nichts ausser Lesen (Trockenlauf).
    ``einbetter`` ist injizierbar (Tests: Attrappe, kein Netz). Ohne
    ``einbetter`` bleiben neue Chunks ``hat_vektor = 0``.
    """
    strom = ausgabe_strom or sys.stdout
    start = time.time()
    fehler: List[str] = []

    zaehler: Dict[str, Any] = {
        "neu_nachrichten": 0,
        "neu_chunks": 0,
        "uebersprungen_nachrichten": 0,
        "uebersprungen_chunks": 0,
        "vektoren_gerechnet": 0,
        "ohne_vektor": 0,
        "tokens": 0,
        "kosten_usd": 0.0,
        "gespraeche_beruehrt": 0,
        "fehler": 0,
        "dauer_s": 0.0,
        "index_mb": 0.0,
    }

    if not os.path.isfile(quelle_db):
        raise FileNotFoundError(f"Quell-Datenbank nicht gefunden: {quelle_db}")
    if not os.path.isfile(index_pfad):
        raise FileNotFoundError(f"Index nicht gefunden: {index_pfad}")
    if ist_im_repo(index_pfad):
        raise ValueError(
            f"Index-Ziel liegt im Projektordner ({PROJEKT_ORDNER}) und wird "
            "verweigert. Der Index gehoert neben db/memory.db ausserhalb des "
            "Repos."
        )

    def vergleichen(index: sqlite3.Connection) -> Tuple[Dict[str, Any], list, list]:
        """Bestand gegen die Quelle halten; fuellt auch die Zaehler."""
        bestand = bestand_lesen(index)
        fehler.clear()
        quelle = sqlite3.connect(f"file:{quelle_db}?mode=ro", uri=True)
        quelle.row_factory = sqlite3.Row
        try:
            neue_na = neue_nachrichten_sammeln(quelle, bestand, fehler)
            neue_ch = neue_chunks_sammeln(quelle, bestand, fehler)
            gesamt_na = quelle.execute("SELECT count(*) FROM messages").fetchone()[0]
            gesamt_ch = quelle.execute("SELECT count(*) FROM chunks").fetchone()[0]
        finally:
            quelle.close()
        zaehler["neu_nachrichten"] = len(neue_na)
        zaehler["neu_chunks"] = len(neue_ch)
        zaehler["uebersprungen_nachrichten"] = max(0, int(gesamt_na) - len(neue_na))
        zaehler["uebersprungen_chunks"] = max(0, int(gesamt_ch) - len(neue_ch))
        return bestand, neue_na, neue_ch

    def beruehrt() -> Set[str]:
        return {z["conversation_id"] for z in neue_na + neue_ch}

    # Index lesend oeffnen (Trockenlauf und Schreiblauf lesen zuerst gleich).
    # Liegt ein abgebrochener Lauf herum, stellt SQLite zuerst dessen alten Stand her.
    abbruch_zurueckrollen(index_pfad)
    index_ro = sqlite3.connect(f"file:{index_pfad}?mode=ro", uri=True)
    index_ro.row_factory = sqlite3.Row
    try:
        bestand, neue_na, neue_ch = vergleichen(index_ro)
        nachholen = einbetter is not None and bool(_offene_bereiche(index_ro))
    finally:
        index_ro.close()

    def abschliessen() -> Dict[str, Any]:
        zaehler["fehler"] = len(fehler)
        zaehler["dauer_s"] = round(time.time() - start, 1)
        zaehler["index_mb"] = round(os.path.getsize(index_pfad) / 1024 / 1024, 1)
        for f in fehler:
            print(f"  ! {f}", file=strom, flush=True)
        return zaehler

    zaehler["gespraeche_beruehrt"] = len(beruehrt())
    zaehler["ohne_vektor"] = len(neue_ch)
    if not (schreiben and (neue_na or neue_ch or nachholen)):
        # Trockenlauf oder nichts Neues: kein Schreibzugriff, Datei unberuehrt.
        return abschliessen()

    # ── Schreibpfad: nur anhaengen ─────────────────────────────────────────
    ziel = sqlite3.connect(index_pfad, timeout=SPERRE_WARTEN_S, isolation_level=None)
    ziel.row_factory = sqlite3.Row
    try:
        with _schreibsperre(ziel):
            hoechste = ziel.execute(
                "SELECT (SELECT coalesce(max(id), -1) FROM nachrichten), "
                "(SELECT coalesce(max(id), 0) FROM chunks)"
            ).fetchone()
            if tuple(hoechste) != (bestand["max_nachricht"], bestand["max_chunk"]):
                bestand, neue_na, neue_ch = vergleichen(ziel)
                zaehler["gespraeche_beruehrt"] = len(beruehrt())
                zaehler["ohne_vektor"] = len(neue_ch)
            if neue_na or neue_ch:
                _text_anhaengen(ziel, bestand, neue_na, neue_ch, beruehrt(), zaehler,
                                stand, vormerken=einbetter is not None)
        if einbetter is not None:
            _vektoren_nachholen(ziel, einbetter, stapel, zaehler, fehler)
    finally:
        ziel.close()

    if not zaehler["tokens"]:
        zaehler["tokens"] = int(sum(len(c["text"] or "") for c in neue_ch) / ZEICHEN_JE_TOKEN)
    zaehler["kosten_usd"] = round(zaehler["tokens"] / 1_000_000 * PREIS_JE_MIO_TOKEN, 8)
    return abschliessen()


def _text_anhaengen(
    ziel: sqlite3.Connection, bestand: Dict[str, Any], neue_na: List[Dict[str, Any]],
    neue_ch: List[Dict[str, Any]], beruehrte: Set[str], zaehler: Dict[str, Any],
    stand: Optional[str], vormerken: bool,
) -> None:
    """Text, Volltext, Gespraeche und ``meta``; laeuft in der Transaktion des Aufrufers."""
    # 1) Neue Nachrichten anhaengen ------------------------------------
    naechste = bestand["max_nachricht"] + 1
    ziel.executemany(
        "INSERT INTO nachrichten (id, conversation_id, source, timestamp, role, "
        "text, title, project) VALUES (?,?,?,?,?,?,?,?)",
        [
            (naechste + i, n["conversation_id"], n["source"], n["timestamp"],
             n["role"], n["text"], n["title"], n["project"])
            for i, n in enumerate(neue_na)
        ],
    )

    # 2) Neue Chunks anhaengen (quelldatei aus dem Bestand, sonst NULL) -
    naechste_chunk = bestand["max_chunk"] + 1
    chunk_ids: List[int] = []
    quelldatei_karte = bestand["quelldatei"]
    for i, c in enumerate(neue_ch):
        cid = naechste_chunk + i
        chunk_ids.append(cid)
        ziel.execute(
            "INSERT INTO chunks (id, conversation_id, source, text, "
            "nachricht_ids, beginn, ende, title, project, teil, quelldatei, "
            "hat_vektor) VALUES (?,?,?,?,?,?,?,?,?,?,?,0)",
            (
                cid, c["conversation_id"], c["source"], c["text"],
                c["nachricht_ids"], c["beginn"], c["ende"], c["title"],
                c["project"], c["teil"],
                quelldatei_karte.get(c["conversation_id"]),
            ),
        )

    # 3) Neue Chunks in den Volltextindex ---------------------------------
    if chunk_ids:
        ziel.executemany(
            "INSERT INTO chunks_fts(rowid, text) VALUES (?, ?)",
            [(cid, c["text"]) for cid, c in zip(chunk_ids, neue_ch)],
        )

    # 4) Vektoren vormerken; gerechnet wird nach dem Festschreiben --------
    if vormerken and chunk_ids:
        _offene_bereiche_setzen(
            ziel, _offene_bereiche(ziel) + [[chunk_ids[0], chunk_ids[-1]]]
        )

    # 5) gespraeche nur fuer beruehrte Gespraeche nachziehen --------------
    for cid in sorted(beruehrte):
        nach = ziel.execute(
            "SELECT count(*) FROM nachrichten WHERE conversation_id = ?", (cid,)
        ).fetchone()[0]
        spur = ziel.execute(
            "SELECT source, title, quelldatei, min(beginn) AS von, "
            "max(ende) AS bis, count(*) AS anzahl FROM chunks "
            "WHERE conversation_id = ?",
            (cid,),
        ).fetchone()
        if spur and spur["anzahl"]:
            source = spur["source"] or ""
            title = spur["title"]
            quelldatei = spur["quelldatei"]
            von, bis = spur["von"], spur["bis"]
            anzahl_chunks = int(spur["anzahl"])
        else:
            zeile = ziel.execute(
                "SELECT source, title, min(timestamp) AS von, "
                "max(timestamp) AS bis FROM nachrichten WHERE conversation_id = ?",
                (cid,),
            ).fetchone()
            source = (zeile["source"] if zeile else "") or ""
            title = zeile["title"] if zeile else None
            quelldatei = quelldatei_karte.get(cid)
            von = zeile["von"] if zeile else None
            bis = zeile["bis"] if zeile else None
            anzahl_chunks = 0
        ziel.execute(
            "INSERT OR REPLACE INTO gespraeche (conversation_id, source, title, "
            "quelldatei, von, bis, anzahl_nachrichten, anzahl_chunks) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (cid, source, title, quelldatei, von, bis, int(nach), anzahl_chunks),
        )

    # 6) meta ergaenzen, nie entfernen ------------------------------------
    jetzt = stand or datetime.now(timezone.utc).isoformat()
    lauf = (
        f"neu {len(neue_na)} Nachrichten, {len(neue_ch)} Chunks, "
        f"{zaehler['uebersprungen_nachrichten']} uebersprungen"
    )
    meta = {
        "nachpflege_zuletzt": jetzt,
        "nachpflege_lauf": lauf,
        "nachpflege_neu_nachrichten": str(len(neue_na)),
        "nachpflege_neu_chunks": str(len(neue_ch)),
        "nachpflege_neu_vektoren": "0",
    }
    ziel.executemany(
        "INSERT OR REPLACE INTO meta (schluessel, wert) VALUES (?,?)",
        list(meta.items()),
    )


def bericht(zaehler: Dict[str, Any]) -> str:
    """Kurzer Abschlussbericht — Zahlen, keine Inhalte."""
    return (
        "\n=== Archiv-Index nachgepflegt ===\n"
        f"  neu (Nachrichten)     : {zaehler['neu_nachrichten']}\n"
        f"  neu (Chunks)          : {zaehler['neu_chunks']}\n"
        f"  uebersprungen (Nachr.): {zaehler['uebersprungen_nachrichten']}\n"
        f"  uebersprungen (Chunks): {zaehler['uebersprungen_chunks']}\n"
        f"  Vektoren gerechnet    : {zaehler['vektoren_gerechnet']}\n"
        f"  ohne Vektor           : {zaehler['ohne_vektor']}\n"
        f"  Token                 : {zaehler['tokens']}\n"
        f"  Kosten                : {zaehler['kosten_usd']} $ "
        f"({PREIS_JE_MIO_TOKEN} $/1M Token)\n"
        f"  Gespraeche beruehrt   : {zaehler['gespraeche_beruehrt']}\n"
        f"  Fehler                : {zaehler['fehler']}\n"
        f"  Dauer                 : {zaehler['dauer_s']} s\n"
        f"  Indexgroesse          : {zaehler['index_mb']} MB\n"
    )


def _standard_quelle() -> Optional[str]:
    """Die Quell-Datenbank neben dem Projekt suchen (bequemer Aufruf)."""
    kandidaten = [
        os.path.join(PROJEKT_WURZEL, "..", "..", "..", "Chats von GPT, GEMINI, Claude", "db", "memory.db"),
        os.path.join(PROJEKT_WURZEL, "..", "..", "Chats von GPT, GEMINI, Claude", "db", "memory.db"),
    ]
    for k in kandidaten:
        k = os.path.abspath(k)
        if os.path.isfile(k):
            return k
    return None


def _standard_index(quelle_db: Optional[str]) -> Optional[str]:
    """Der Index neben der Quelle (im Archivordner, nicht im Repo)."""
    if quelle_db:
        return os.path.join(os.path.dirname(quelle_db), "archiv_index.db")
    return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    wahl = argparse.ArgumentParser(
        description="Pflegt einen bestehenden Archiv-Index inkrementell nach "
                    "(nur anhaengen, idempotent)."
    )
    wahl.add_argument("--quelle-db", default=None, help="Quell-Datenbank (memory.db).")
    wahl.add_argument("--index", default=None, help="Bestehender Archiv-Index (archiv_index.db).")
    wahl.add_argument(
        "--schreiben", action="store_true",
        help="Wirklich schreiben (Standard: Trockenlauf — nichts wird geschrieben).",
    )
    wahl.add_argument(
        "--mit-vektoren", action="store_true",
        help="Vektoren fuer neue Chunks ueber OpenRouter rechnen (kostet Bruchteile eines Cents).",
    )
    wahl.add_argument("--stapel", type=int, default=100, help="Chunks je Einbettungs-Aufruf.")
    wahl.add_argument(
        "--stand", default=None,
        help="Zeitstempel einfrieren (ISO) — fuer zwei byte-gleiche Laeufe.",
    )
    wahl.add_argument("--modell", default=STANDARD_MODELL)
    wahl.add_argument("--basis-url", default=STANDARD_BASIS)
    args = wahl.parse_args(argv)

    quelle_db = args.quelle_db or _standard_quelle()
    index_pfad = args.index or _standard_index(quelle_db)

    if not quelle_db or not os.path.isfile(quelle_db):
        print("Quell-Datenbank nicht gefunden. Bitte --quelle-db angeben.")
        return 2
    if not index_pfad or not os.path.isfile(index_pfad):
        print("Index nicht gefunden. Bitte --index angeben.")
        return 2
    if ist_im_repo(index_pfad):
        print(
            f"Index-Ziel liegt im Projektordner ({PROJEKT_ORDNER}) und wird "
            "verweigert — er gehoert neben db/memory.db ausserhalb des Repos. "
            "Nichts geschrieben."
        )
        return 2

    einbetter = None
    if args.mit_vektoren and args.schreiben:
        schluessel = _schluessel_holen()
        if not schluessel:
            print(
                "Kein OPENROUTER_API_KEY gefunden. Ohne Schluessel bleiben neue "
                "Chunks ohne Vektor — dafuer --mit-vektoren weglassen."
            )
            return 3
        einbetter = EinbetterOpenRouter(
            schluessel, modell=args.modell, basis_url=args.basis_url, stapel=args.stapel
        )
        print(f"Modell: {args.modell} | Schluessel-Laenge: {len(schluessel)}")

    print(f"Quelle : {quelle_db}")
    print(f"Index  : {index_pfad}")
    print(f"Modus  : {'SCHREIBEN' if args.schreiben else 'Trockenlauf (nichts wird geschrieben)'}")

    zaehler = nachpflegen(
        quelle_db=quelle_db,
        index_pfad=index_pfad,
        schreiben=args.schreiben,
        einbetter=einbetter,
        stapel=args.stapel,
        stand=args.stand,
    )
    if args.schreiben:
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(quelle_db)))
        namen_in_index(os.path.join(wurzel, "normalized", "messages.jsonl"), index_pfad)
    print(bericht(zaehler))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
