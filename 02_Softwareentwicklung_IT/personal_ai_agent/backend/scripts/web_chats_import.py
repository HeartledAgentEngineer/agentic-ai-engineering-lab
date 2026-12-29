"""Chats von ChatGPT und Claude im Web aus deren Export in den Suchindex haengen (Issue #732).

* Beide liefern eine ZIP-Datei mit ``conversations.json``, grosse Exporte in mehreren Teilen (``conversations-000.json``).
* Uebernommen wird je Quelle nur, was juenger ist als ihr juengster Eintrag im Archiv. Der alte Bestand bleibt unberuehrt.
* Bei ChatGPT zaehlt der zuletzt gezeigte Verlauf, nicht die verworfenen Antwortversuche.
* Haengt nur an, in einer Transaktion. Rechnet keine Vektoren: Kein Text verlaesst das Geraet.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services.archiv_suche import abbruch_zurueckrollen
from scripts import agentenverlaeufe_import as anhaengen

pflege = anhaengen.pflege
META_IMPORTE = "web_chats_importe"
QUELLEN = {"chatgpt": "ChatGPT", "claude-ai": "Claude"}
_DATEI = re.compile(r"(?:^|/)conversations(?:-\d+)?\.json$")
_ROLLEN = {"user": "user", "human": "user", "assistant": "assistant"}


class ExportKaputt(Exception):
    """Keine lesbaren Chats im Format von ChatGPT oder Claude."""


def export_lesen(datei: str) -> List[Any]:
    """Alle Gespraeche aus der ZIP-Datei des Exports oder aus einer einzelnen JSON-Datei."""
    try:
        if zipfile.is_zipfile(datei):
            with zipfile.ZipFile(datei) as archiv:
                listen = [json.loads(archiv.read(n).decode("utf-8-sig")) for n in archiv.namelist() if _DATEI.search(n)]
        else:
            with open(datei, "rb") as f:
                listen = [json.loads(f.read().decode("utf-8-sig"))]
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):
        raise ExportKaputt from None
    gespraeche = [g for liste in listen if isinstance(liste, list) for g in liste]
    if not any(isinstance(g, dict) and ("mapping" in g or "chat_messages" in g) for g in gespraeche):
        raise ExportKaputt
    return gespraeche


def _sekunden(zeit: Any) -> str:
    """UTC in ganzen Sekunden; ChatGPT liefert Unixzeit, Claude einen Text."""
    if isinstance(zeit, (int, float)) and not isinstance(zeit, bool):
        return datetime.fromtimestamp(zeit, timezone.utc).replace(microsecond=0).isoformat()
    return datetime.fromisoformat(anhaengen._utc(zeit)).replace(microsecond=0).isoformat()


def _chatgpt(g: Dict[str, Any]) -> Iterable[Tuple[str, Any, str]]:
    knoten, kennung, weg, gesehen = g["mapping"], g.get("current_node"), [], set()
    while kennung in knoten and kennung not in gesehen:
        gesehen.add(kennung)
        weg.append(knoten[kennung])
        kennung = knoten[kennung].get("parent")
    for k in reversed(weg):
        m = k.get("message") or {}
        inhalt, meta = m.get("content") or {}, m.get("metadata") or {}
        # Nur Sichtbares: keine Werkzeugaufrufe, keine Denkschritte, keine versteckten Vorgaben.
        if (meta.get("is_visually_hidden_from_conversation") or m.get("recipient", "all") != "all"
                or inhalt.get("content_type") not in ("text", "multimodal_text")):
            continue
        text = "\n".join(t for t in inhalt.get("parts") or [] if isinstance(t, str))
        yield (m.get("author") or {}).get("role", ""), m.get("create_time"), text


def _claude(g: Dict[str, Any]) -> Iterable[Tuple[str, Any, str]]:
    for m in g["chat_messages"]:
        teile = [t.get("text") for t in m.get("content") or [] if isinstance(t, dict) and t.get("type") == "text"]
        yield m.get("sender", ""), m.get("created_at"), "\n".join(t for t in teile if t) or str(m.get("text") or "")


def nachrichten_bauen(gespraeche: Iterable[Any]) -> Tuple[List[Dict[str, Any]], int]:
    """Nachrichten mit Text, zeitlich geordnet, und die Zahl unlesbarer Gespraeche. Doppelte Gespraeche zaehlen einmal."""
    fertig: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    unlesbar = 0
    for g in gespraeche:
        try:
            gpt = "mapping" in g
            quelle = "chatgpt" if gpt else "claude-ai"
            kennung = str((g.get("conversation_id") or g["id"]) if gpt else g["uuid"])
            titel = str(g.get("title" if gpt else "name") or "Ohne Titel")
            zeit = _sekunden(g["create_time"] if gpt else g["created_at"])
            liste = []
            for rolle, wann, text in (_chatgpt if gpt else _claude)(g):
                zeit = _sekunden(wann) if wann else zeit         # ohne Angabe gilt die Zeit davor
                if rolle in _ROLLEN and text.strip():
                    liste.append({"conversation_id": kennung, "source": quelle, "timestamp": zeit, "role": _ROLLEN[rolle],
                                  "text": text.strip(), "title": titel, "project": None})
        except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError):
            unlesbar += 1
            continue
        bisher = fertig.get((quelle, kennung))
        if liste and (not bisher or (liste[-1]["timestamp"], len(liste)) > (bisher[-1]["timestamp"], len(bisher))):
            # in zwei Exporten: der juengere Stand
            fertig[quelle, kennung] = liste
    return sorted((n for liste in fertig.values() for n in liste), key=lambda n: n["timestamp"]), unlesbar


def _glatt(text: Any) -> str:
    return " ".join(str(text or "").split()).casefold()


def _versetzt(zeit: str, bekannte: List[str]) -> bool:
    """Dieselbe Nachricht, nur ohne Zeitzone gespeichert: Der Abstand betraegt genau null bis drei Stunden."""
    for alt in bekannte:
        abstand = (datetime.fromisoformat(zeit) - datetime.fromisoformat(alt)).total_seconds()
        if -2 <= abstand <= 3 * 3600 + 2 and abs(abstand - 3600 * round(abstand / 3600)) <= 2:
            return True
    return False


def _bestand(index: sqlite3.Connection, quelle: str) -> Tuple[str, List[Tuple[str, str, str, bool]]]:
    """Name der Quelle im Archiv und ihre Nachrichten; aeltere Bestaende fuehren Claude im Web als ``claude``."""
    for name in (quelle, "claude") if quelle == "claude-ai" else (quelle,):
        zeilen = []
        for zeit, rolle, text in index.execute("SELECT timestamp, role, text FROM nachrichten WHERE source = ?", (name,)):
            try:
                zeilen.append((anhaengen._utc(zeit), rolle, text, datetime.fromisoformat(
                    str(zeit).replace("Z", "+00:00")).tzinfo is None))
            except ValueError:
                continue
        if zeilen:
            return name, zeilen
    return quelle, []


def neue_nachrichten(index: sqlite3.Connection, alle: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Alles nach dem juengsten Eintrag der Quelle. Um ganze Stunden versetzte Doppelte gelten als bekannt."""
    neu: List[Dict[str, Any]] = []
    zahlen: Dict[str, Any] = {}
    for quelle in QUELLEN:
        davon = [n for n in alle if n["source"] == quelle]
        if not davon:
            continue
        name, bestand = _bestand(index, quelle)
        grenze = ""
        bekannt: Dict[Tuple[str, str], List[str]] = {}
        if bestand:
            letzter = datetime.fromisoformat(max(b[0] for b in bestand)).replace(microsecond=0)
            grenze, ab = letzter.isoformat(), (letzter - timedelta(days=1)).isoformat()
            for z, r, t, ohne_zone in bestand:
                if ohne_zone and z >= ab:         # nur diese koennen versetzt sein
                    bekannt.setdefault((r, _glatt(t)), []).append(z)
        hinzu = [{**n, "source": name} for n in davon if n["timestamp"] > grenze
                 and not _versetzt(n["timestamp"], bekannt.get((n["role"], _glatt(n["text"])), []))]
        neu += hinzu
        zahlen[quelle] = {"gelesen": len(davon), "neu": len(hinzu), "chats": len({n["conversation_id"] for n in hinzu}),
                          "bisher_bis": grenze[:10], "bis": hinzu[-1]["timestamp"][:10] if hinzu else ""}
    return sorted(neu, key=lambda n: n["timestamp"]), zahlen


def importieren(alle: List[Dict[str, Any]], index_pfad: str, schreiben: bool = False,
                stand: Optional[str] = None) -> Dict[str, Any]:
    """Zahlen je Quelle; geschrieben wird nur mit ``schreiben=True``."""
    if pflege.ist_im_repo(index_pfad):
        raise ValueError("Index liegt im Projektordner")
    if not os.path.isfile(index_pfad):
        raise FileNotFoundError("Index fehlt")
    if not schreiben:
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(f"file:{index_pfad}?mode=ro", uri=True)) as index:
            return neue_nachrichten(index, alle)[1]
    with pflege.index_sperre(index_pfad):
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(index_pfad, timeout=pflege.SPERRE_WARTEN_S, isolation_level=None)) as index:
            index.row_factory = sqlite3.Row
            with pflege._schreibsperre(index):
                neu, zahlen = neue_nachrichten(index, alle)
                if neu:
                    anhaengen._schreiben(index, neu, {"schon_da": len(alle) - len(neu)}, stand, META_IMPORTE)
    return zahlen
