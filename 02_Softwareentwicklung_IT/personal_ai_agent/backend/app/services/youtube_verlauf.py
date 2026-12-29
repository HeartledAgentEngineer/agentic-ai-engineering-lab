"""YouTube-Verlauf aus dem Google-Export, lokal am Geraet (Issue #645).

Eigene kleine Datenbank statt Suchindex: Tausende kurze Videotitel wuerden dort Gespraeche aus den Treffern
verdraengen. Sie liegt im Datenordner, nie im Repo. „Gesehen“ heisst nicht „gemocht“; das steht in jeder Antwort.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

FEHLT = ("Der YouTube-Verlauf ist noch nicht am Handy. Er kommt aus dem Google-Export (takeout.google.com, nur "
         "YouTube-Verlauf, Format JSON) und wird mit youtube_verlauf_importieren.py übernommen.")
_DATEINAMEN = ("watch-history.json", "wiedergabeverlauf.json")
_VORNE = re.compile(r"^(?:Watched|Angesehen:)\s+", re.IGNORECASE)
_HINTEN = re.compile(r"\s+(?:wurde\s+)?angesehen$", re.IGNORECASE)
_VIDEO = re.compile(r"(?:[?&]v=|/shorts/|youtu\.be/)([\w-]{6,})")

Video = Tuple[str, str, str, str, str]           # zeit (UTC), tag (Ortszeit), video, titel, kanal


class ExportKaputt(Exception):
    """Kein lesbarer YouTube-Verlauf im JSON-Format."""


def pfad() -> str:
    return os.environ.get("YOUTUBE_VERLAUF_DB") or os.path.join(
        os.path.expanduser("~"), "foto_sortierung", "youtube_verlauf.db")


def export_lesen(datei: str) -> List[Any]:
    """Eintraege aus der JSON-Datei oder direkt aus der ZIP-Datei des Exports."""
    try:
        if zipfile.is_zipfile(datei):
            with zipfile.ZipFile(datei) as archiv:
                namen = [n for n in archiv.namelist() if n.rsplit("/", 1)[-1].lower() in _DATEINAMEN]
                roh = [archiv.read(n) for n in namen]
        else:
            with open(datei, "rb") as f:
                roh = [f.read()]
        listen = [json.loads(r.decode("utf-8-sig")) for r in roh]
    except (OSError, ValueError, zipfile.BadZipFile):
        raise ExportKaputt from None
    if not listen or not all(isinstance(liste, list) for liste in listen):
        raise ExportKaputt
    return [e for liste in listen for e in liste]


def videos(eintraege: Iterable[Any]) -> Tuple[List[Video], Dict[str, int]]:
    """Gesehene Videos ohne Werbung, Beitraege und geloeschte Videos ohne Titel."""
    fertig: List[Video] = []
    weg = {"werbung": 0, "ohne_titel": 0, "unlesbar": 0}
    for e in eintraege:
        try:
            if e.get("details"):                 # „Von Google Anzeigen“
                weg["werbung"] += 1
                continue
            treffer = _VIDEO.search(str(e.get("titleUrl") or ""))
            titel = _HINTEN.sub("", _VORNE.sub("", str(e["title"]).strip())).strip()
            if len(titel) > 2 and titel[0] == "„" and titel[-1] == "“":
                titel = titel[1:-1].strip()
            if not treffer or not titel or titel.startswith("http"):
                weg["ohne_titel"] += 1
                continue
            zeit = datetime.fromisoformat(str(e["time"]).replace("Z", "+00:00"))
            if zeit.tzinfo is None:
                zeit = zeit.replace(tzinfo=timezone.utc)
            kanal = str((e.get("subtitles") or [{}])[0].get("name") or "")
            fertig.append((zeit.astimezone(timezone.utc).isoformat(), zeit.astimezone().date().isoformat(),
                           treffer.group(1), titel, kanal))
        except (AttributeError, KeyError, IndexError, TypeError, ValueError):
            weg["unlesbar"] += 1
    return fertig, weg


def speichern(liste: List[Video], ziel: str, schreiben: bool = False) -> Dict[str, int]:
    """Haengt nur Neues an. Gleiche Zeit und gleiches Video gelten als derselbe Eintrag."""
    schluessel = {(v[0], v[2]) for v in liste}
    if not schreiben:
        bekannt = set()
        if os.path.isfile(ziel):
            with closing(sqlite3.connect(f"file:{ziel}?mode=ro", uri=True)) as db:
                bekannt = set(db.execute("SELECT zeit, video FROM gesehen"))
        return {"gelesen": len(schluessel), "neu": len(schluessel - bekannt)}
    os.makedirs(os.path.dirname(os.path.abspath(ziel)), exist_ok=True)
    with closing(sqlite3.connect(ziel, timeout=30)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS gesehen (zeit TEXT NOT NULL, tag TEXT NOT NULL, video TEXT NOT NULL, "
                   "titel TEXT NOT NULL, kanal TEXT NOT NULL, PRIMARY KEY (zeit, video))")
        vorher = db.total_changes
        db.executemany("INSERT OR IGNORE INTO gesehen VALUES (?,?,?,?,?)", liste)
        neu = db.total_changes - vorher
    return {"gelesen": len(schluessel), "neu": neu}


def antwort(suche: str = "", von: Optional[str] = None, bis: Optional[str] = None, kanaele: bool = False,
            anzahl: int = 15) -> Dict[str, Any]:
    """Text fuers Sprachmodell: gesehene Videos oder die haeufigsten Kanaele, immer mit Stand."""
    if not os.path.isfile(pfad()):
        return {"ok": False, "text": FEHLT}
    worte = suche.casefold().split()
    try:
        with closing(sqlite3.connect(f"file:{pfad()}?mode=ro", uri=True)) as db:
            erster, letzter = db.execute("SELECT min(tag), max(tag) FROM gesehen").fetchone()
            zeilen = db.execute("SELECT tag, video, titel, kanal FROM gesehen WHERE tag >= ? AND tag <= ? "
                                "ORDER BY zeit DESC", (von or "", bis or "9999")).fetchall()
    except sqlite3.Error:
        return {"ok": False, "text": "Der YouTube-Verlauf ist gerade nicht lesbar. Erfinde keine Videos."}
    if not letzter:
        return {"ok": False, "text": FEHLT}
    # In Python statt SQL, weil LIKE bei Umlauten Gross und Klein unterscheidet.
    treffer = [z for z in zeilen if all(w in f"{z[2]} {z[3]}".casefold() for w in worte)]
    teile = [f"YouTube-Verlauf von {erster} bis {letzter}, neuere Videos fehlen. Gesehen heißt nicht gemocht.",
             f"Passende Einträge: {len(treffer)}"]
    if kanaele:
        je_kanal: Dict[str, int] = {}
        for _tag, _video, _titel, kanal in treffer:
            je_kanal[kanal or "ohne Kanal"] = je_kanal.get(kanal or "ohne Kanal", 0) + 1
        teile += [f"- {k}: {n}" for k, n in sorted(je_kanal.items(), key=lambda x: (-x[1], x[0]))[:anzahl]]
    else:
        teile += [f"- {tag}: {titel}" + (f" ({kanal})" if kanal else "") + f" https://youtu.be/{video}"
                  for tag, video, titel, kanal in treffer[:anzahl]]
    return {"ok": True, "text": "\n".join(teile)}
