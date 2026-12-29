"""Gespraeche mit Claude Code, Codex, Antigravity und Hermes in den Suchindex haengen (Issue #653, Schritt 2).

Das Paket stellt ``tools/archiv/agentenverlaeufe_lesen.py`` am PC zusammen. Jedes Programm ist eine eigene
Quelle (``claude-code``, ``codex``, ``antigravity``, ``hermes``) und bleibt damit getrennt von den privaten Chats filterbar.

* Haengt nur an, in einer Transaktion. Bricht der Lauf ab, gilt der alte Stand.
* Eine Nachricht erkennt er an Quelle, Rolle und Zeitpunkt wieder. Der Text zaehlt nicht mit, denn neue Regeln
  zum Entfernen von Zugangsdaten aendern ihn und wuerden sonst alles verdoppeln.
* Rechnet keine Vektoren und merkt auch keine vor: Kein Text verlaesst das Geraet.
* Die Nummernbereiche jedes Laufs stehen in ``meta`` (``agentenverlaeufe_importe``).
"""

from __future__ import annotations

import collections
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services.archiv_suche import abbruch_zurueckrollen
from scripts import archiv_nachpflege as pflege

QUELLEN = {"claude-code": "Claude Code", "codex": "Codex", "antigravity": "Antigravity",
           "hermes": "Hermes"}
# Sprecher in den Fundstellen; Gemini kommt aus gemini_import, ChatGPT und Claude im Web aus web_chats_import
NAMEN = {**QUELLEN, "gemini": "Gemini", "chatgpt": "ChatGPT", "claude-ai": "Claude", "claude": "Claude"}
META_IMPORTE = "agentenverlaeufe_importe"
ABSCHNITT_ZEICHEN = 1500


class PaketKaputt(Exception):
    """Das Paket ist unvollstaendig oder hat ein unbekanntes Format."""


def paket_lesen(zeilen: Iterable[str]) -> List[Dict[str, Any]]:
    """Nachrichten aller Sitzungen, zeitlich geordnet. Eine kaputte Zeile verwirft das ganze Paket."""
    nachrichten: List[Dict[str, Any]] = []
    try:
        for zeile in zeilen:
            s = json.loads(zeile)
            if s["programm"] not in QUELLEN or not str(s["id"]).startswith(s["programm"] + ":"):
                raise ValueError
            for n in s["nachrichten"]:
                if n["rolle"] not in ("user", "assistant") or not isinstance(n["text"], str):
                    raise ValueError
                nachrichten.append({
                    "conversation_id": s["id"], "source": s["programm"], "timestamp": _utc(n["zeit"]),
                    "role": n["rolle"], "text": n["text"], "title": str(s["titel"]), "project": str(s["projekt"])})
    except (KeyError, TypeError, ValueError):
        raise PaketKaputt from None
    # Bei gleicher Zeit gilt die Reihenfolge des Pakets: Frage und Entscheidung tragen denselben Zeitpunkt.
    return sorted(nachrichten, key=lambda n: (n["timestamp"], n["conversation_id"]))


def _utc(zeit: Any) -> str:
    t = datetime.fromisoformat(str(zeit).replace("Z", "+00:00"))
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


def _schluessel(quelle: str, rolle: str, zeit: Any) -> Optional[Tuple[str, str, str]]:
    try:
        return quelle, rolle, _utc(zeit)
    except ValueError:
        return None


def neue_nachrichten(index: sqlite3.Connection, nachrichten: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    marken = ",".join("?" * len(QUELLEN))
    bekannt = collections.Counter(_schluessel(*z) for z in index.execute(
        f"SELECT source, role, timestamp FROM nachrichten WHERE source IN ({marken})", tuple(QUELLEN)))
    neu = []
    for n in nachrichten:
        schluessel = _schluessel(n["source"], n["role"], n["timestamp"])
        if bekannt[schluessel] > 0:      # zwei Nachrichten zur selben Zeit zaehlen zweimal
            bekannt[schluessel] -= 1
        else:
            neu.append(n)
    return neu


def _stuecke(text: str) -> List[str]:
    """Lange Texte an Zeilenenden oder Leerzeichen teilen."""
    teile = []
    while len(text) > ABSCHNITT_ZEICHEN:
        schnitt = max(text.rfind("\n", ABSCHNITT_ZEICHEN // 2, ABSCHNITT_ZEICHEN),
                      text.rfind(" ", ABSCHNITT_ZEICHEN // 2, ABSCHNITT_ZEICHEN))
        schnitt = schnitt if schnitt > 0 else ABSCHNITT_ZEICHEN
        teile.append(text[:schnitt].rstrip())
        text = text[schnitt:].lstrip()
    return [t for t in teile + [text] if t]


def abschnitte(zeilen: List[Dict[str, Any]], erste_nummer: int, naechster_teil: Dict[str, int]) -> List[Dict[str, Any]]:
    """Fundstellen der Suche: Eingabe und Antwort zusammen, solange sie in einen Abschnitt passen."""
    je_sitzung: Dict[str, List[Tuple[int, Dict[str, Any]]]] = collections.defaultdict(list)
    for nummer, z in enumerate(zeilen, erste_nummer):
        je_sitzung[z["conversation_id"]].append((nummer, z))
    fertig: List[Dict[str, Any]] = []
    for kennung, eintraege in je_sitzung.items():
        offen: Optional[Dict[str, Any]] = None
        teil = naechster_teil.get(kennung, 0)
        for nummer, z in eintraege:
            wer = "Ich" if z["role"] == "user" else NAMEN[z["source"]]
            for i, stueck in enumerate(_stuecke(z["text"])):
                text = f"{wer}: {stueck}" if i == 0 else stueck
                neu_beginnen = z["role"] == "user" and i == 0
                if offen is None or neu_beginnen or len(offen["text"]) + len(text) > ABSCHNITT_ZEICHEN:
                    offen = {**{k: z[k] for k in ("conversation_id", "source", "title", "project")},
                             "beginn": z["timestamp"], "teil": teil, "text": text, "ids": []}
                    fertig.append(offen)
                    teil += 1
                else:
                    offen["text"] += "\n" + text
                offen["ende"] = z["timestamp"]
                if nummer not in offen["ids"]:
                    offen["ids"].append(nummer)
    for a in fertig:
        a["nachricht_ids"] = json.dumps(a.pop("ids"))
    return fertig


def importieren(zeilen: Iterable[str], index_pfad: str, schreiben: bool = False,
                stand: Optional[str] = None) -> Dict[str, Any]:
    """Zahlen des Laufs; geschrieben wird nur mit ``schreiben=True``."""
    if pflege.ist_im_repo(index_pfad):
        raise ValueError("Index liegt im Projektordner")
    if not os.path.isfile(index_pfad):
        raise FileNotFoundError("Index fehlt")
    nachrichten = paket_lesen(zeilen)
    if not schreiben:
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(f"file:{index_pfad}?mode=ro", uri=True)) as index:
            return _zahlen(nachrichten, neue_nachrichten(index, nachrichten))
    with pflege.index_sperre(index_pfad):
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(index_pfad, timeout=pflege.SPERRE_WARTEN_S, isolation_level=None)) as index:
            index.row_factory = sqlite3.Row
            with pflege._schreibsperre(index):
                neu = neue_nachrichten(index, nachrichten)
                zahlen = _zahlen(nachrichten, neu)
                if neu:
                    zahlen["abschnitte"] = _schreiben(index, neu, zahlen, stand)
    return zahlen


def _zahlen(alle: List[Dict[str, Any]], neu: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"paket": len(alle), "schon_da": len(alle) - len(neu), "neu": len(neu),
            "sitzungen": len({n["conversation_id"] for n in neu}),
            "je_quelle": dict(collections.Counter(n["source"] for n in neu))}


def _schreiben(index: sqlite3.Connection, neu: List[Dict[str, Any]], zahlen: Dict[str, Any],
               stand: Optional[str], protokoll: str = META_IMPORTE) -> int:
    """Laeuft in der Transaktion des Aufrufers."""
    stand = stand or datetime.now(timezone.utc).isoformat()
    bestand = pflege.bestand_lesen(index)
    erste = bestand["max_nachricht"] + 1
    teile = {k: t + 1 for k, t in index.execute(
        "SELECT conversation_id, max(teil) FROM chunks GROUP BY conversation_id") if t is not None}
    stuecke = abschnitte(neu, erste, teile)
    pflege._text_anhaengen(index, bestand, neu, stuecke, {n["conversation_id"] for n in neu},
                           {"uebersprungen_nachrichten": zahlen["schon_da"]}, stand, vormerken=False)
    zeile = index.execute("SELECT wert FROM meta WHERE schluessel = ?", (protokoll,)).fetchone()
    laeufe = json.loads(zeile[0]) if zeile else []
    laeufe.append({"stand": stand, "nachrichten": [erste, erste + len(neu) - 1],
                   "abschnitte": [bestand["max_chunk"] + 1, bestand["max_chunk"] + len(stuecke)]})
    index.execute("INSERT OR REPLACE INTO meta (schluessel, wert) VALUES (?,?)", (protokoll, json.dumps(laeufe)))
    return len(stuecke)
