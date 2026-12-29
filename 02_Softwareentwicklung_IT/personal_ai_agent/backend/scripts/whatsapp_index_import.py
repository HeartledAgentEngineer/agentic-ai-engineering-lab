"""Neue WhatsApp-Nachrichten direkt in den Suchindex am Handy (Issue #519, Stufe 6).

Am PC geht der Weg ueber ``messages.jsonl`` und ``memory.db``; beide gibt es am
Handy nicht. Hier kommt die entschluesselte Datenbank als offene Verbindung (im
Arbeitsspeicher, siehe ``tools/handy/whatsapp_importieren.py``), verglichen wird
mit den Nachrichten im Index. Zuordnung und Dublettenregeln sind dieselben wie in
``whatsapp_db_import.py``.

* Haengt nur an, in einer Transaktion. Bricht der Lauf ab, gilt der alte Stand.
* Rechnet keine Vektoren und merkt auch keine vor: Kein Text verlaesst das Geraet.
* Die Nummernbereiche jedes Laufs stehen in ``meta`` (``whatsapp_importe``).
"""

from __future__ import annotations

import collections
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from app.services.archiv_suche import META_CHAT_NAMEN, META_GRUPPEN, abbruch_zurueckrollen
from scripts import archiv_nachpflege as pflege
from scripts import whatsapp_db_import as wdi
from scripts.whatsapp_gruppen import _werkzeug
from scripts.whatsapp_kennungen import Kennungsbuch, standard_pfad

META_IMPORTE = "whatsapp_importe"

# Ein Abschnitt ist eine Fundstelle der Suche: ein zusammenhaengendes Stueck Chat.
ABSCHNITT_ZEICHEN = 1500
ABSCHNITT_PAUSE = timedelta(hours=12)


def zuordnung_bauen(con: sqlite3.Connection, kontakte: Sequence[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """Chat -> Namen aus dem Telefonbuch (``kontakte.json``), sonst WhatsApp-Anzeigename."""
    telefonbuch = [{"name": k["name"], "nummer": nummer} for k in kontakte for nummer in k["nummern"]]
    return {c["chat_row_id"]: c for c in _werkzeug().baue_zuordnung(con, telefonbuch, [])["chats"]}


def abschnitte(zeilen: Sequence[Dict[str, Any]], erste_nummer: int) -> List[Dict[str, Any]]:
    """Neue Nachrichten je Chat zu Abschnitten buendeln, getrennt nach Laenge und langer Pause."""
    offen: Dict[str, Dict[str, Any]] = {}
    teil: collections.Counter = collections.Counter()
    fertig: List[Dict[str, Any]] = []

    def abschliessen(a: Dict[str, Any]) -> None:
        fertig.append({**{k: a[k] for k in ("conversation_id", "source", "title", "project", "beginn", "ende", "teil")},
                       "text": "\n".join(a["texte"]), "nachricht_ids": json.dumps(a["ids"])})

    for nummer, z in enumerate(zeilen, erste_nummer):
        text = z["text"]
        if text in (wdi.TEXT_GELOESCHT_FREMD, wdi.TEXT_GELOESCHT_EIGEN, wdi.ZITAT_ANHANG.strip()):
            continue            # bleibt im Verlauf lesbar, ist aber keine Fundstelle
        if z["role"] == "user":
            text = f"Ich: {text}"
        elif z["role"] == "kontakt" and not text.startswith("["):
            text = f"Gegenüber: {text}"
        kennung, zeit = z["conversation_id"], datetime.fromisoformat(z["timestamp"])
        a = offen.get(kennung)
        if a and (a["zeichen"] + len(text) > ABSCHNITT_ZEICHEN or zeit - a["zuletzt"] > ABSCHNITT_PAUSE):
            abschliessen(offen.pop(kennung))
            a = None
        if a is None:
            a = offen[kennung] = {**z, "beginn": z["timestamp"], "teil": teil[kennung],
                                  "texte": [], "ids": [], "zeichen": 0}
            teil[kennung] += 1
        a["texte"].append(text)
        a["ids"].append(nummer)
        a["zeichen"] += len(text)
        a["ende"], a["zuletzt"] = z["timestamp"], zeit
    for a in offen.values():
        abschliessen(a)
    return sorted(fertig, key=lambda a: json.loads(a["nachricht_ids"])[0])


def _bestand(index: sqlite3.Connection) -> Dict[str, Any]:
    felder = ("conversation_id", "source", "timestamp", "text", "title")
    return wdi.bestand_aus_zeilen(dict(zip(felder, z)) for z in index.execute(
        f"SELECT {', '.join(felder)} FROM nachrichten ORDER BY id"))


def _meta(index: sqlite3.Connection, schluessel: str, leer: Any) -> Any:
    zeile = index.execute("SELECT wert FROM meta WHERE schluessel = ?", (schluessel,)).fetchone()
    try:
        wert = json.loads(zeile[0]) if zeile else leer
    except (TypeError, ValueError):
        return leer
    return wert if isinstance(wert, type(leer)) else leer


def _namen_mischen(alt: Dict[str, Any], neu: Dict[str, List[str]]) -> Dict[str, List[str]]:
    """Spaetere Chatnamen vom PC behalten; der heutige Name am Handy steht zuletzt."""
    ergebnis = {k: [n for n in v if isinstance(n, str)] for k, v in alt.items() if isinstance(v, list)}
    for kennung, namen in neu.items():
        ergebnis[kennung] = [n for n in ergebnis.get(kennung, []) if n not in namen] + namen
    return ergebnis


def importieren(con: sqlite3.Connection, index_pfad: str, kontakte: Sequence[Dict[str, Any]],
                schreiben: bool = False, stand: Optional[str] = None, bildpfad=None) -> Dict[str, Any]:
    """Zahlen des Laufs; geschrieben wird nur mit ``schreiben=True``."""
    if pflege.ist_im_repo(index_pfad):
        raise ValueError("Index liegt im Projektordner")
    if not os.path.isfile(index_pfad):
        raise FileNotFoundError("Index fehlt")
    if not schreiben:
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(f"file:{index_pfad}?mode=ro", uri=True)) as index:
            return _rechnen(con, index, index_pfad, kontakte)[0]
    with pflege.index_sperre(index_pfad):
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(index_pfad, timeout=pflege.SPERRE_WARTEN_S, isolation_level=None)) as index:
            index.row_factory = sqlite3.Row
            with pflege._schreibsperre(index):
                from app.services.whatsapp_bildindex import Abgleich, laden
                bilder = Abgleich(laden(bildpfad))
                zahlen, zeilen, buch = _rechnen(con, index, index_pfad, kontakte, bilder)
                buch.speichern()        # vor dem Festschreiben: Ein Abbruch danach verdoppelt nichts
                _schreiben(index, zeilen, buch, zahlen, bool(kontakte), stand)
                bilder.speichern(index)
    return zahlen


def _rechnen(con: sqlite3.Connection, index: sqlite3.Connection, index_pfad: str,
             kontakte: Sequence[Dict[str, Any]], bilder=None) -> Any:
    bestehende = _bestand(index)
    buch = Kennungsbuch.laden(standard_pfad(index_pfad))
    ergebnis = wdi.baue_zeilen(con, bestehende, wdi.lade_chats(con), zuordnung_bauen(con, kontakte),
                               wdi.lade_zusatz(con), buch, bildabgleich=bilder)
    roh, zeilen = ergebnis["zahlen"], ergebnis["zeilen"]
    neue_chats = {z["conversation_id"] for z in zeilen} - bestehende["alle_kennungen"]
    zahlen = {
        "sicherung": roh["nachrichten_gesamt"], "schon_da": roh["duplikat"], "neu": len(zeilen),
        "chats": len({z["conversation_id"] for z in zeilen}), "neue_chats": len(neue_chats),
        "offen": roh["offen"], "offene_chats": roh["offene_chats"], "gruppen": roh["gruppen"],
        "von": zeilen[0]["timestamp"] if zeilen else None, "bis": zeilen[-1]["timestamp"] if zeilen else None,
    }
    return zahlen, zeilen, buch


def _schreiben(index: sqlite3.Connection, zeilen: List[Dict[str, Any]], buch: Kennungsbuch,
               zahlen: Dict[str, Any], mit_telefonbuch: bool, stand: Optional[str]) -> None:
    """Laeuft in der Transaktion des Aufrufers."""
    stand = stand or datetime.now(timezone.utc).isoformat()
    alt = _meta(index, META_GRUPPEN, {})
    # Ohne Telefonbuch nur ergaenzen, sonst verdraengten WhatsApp-Anzeigenamen die Namen von dort.
    meta: Dict[str, Any] = {META_GRUPPEN: {**alt, **buch.gruppen} if mit_telefonbuch else {**buch.gruppen, **alt}}
    if mit_telefonbuch:
        meta[META_CHAT_NAMEN] = _namen_mischen(_meta(index, META_CHAT_NAMEN, {}), buch.weitere_namen())
    if zeilen:
        bestand = pflege.bestand_lesen(index)
        erste = bestand["max_nachricht"] + 1
        neue = abschnitte(zeilen, erste)
        pflege._text_anhaengen(index, bestand, zeilen, neue, {z["conversation_id"] for z in zeilen},
                               {"uebersprungen_nachrichten": zahlen["schon_da"]}, stand, vormerken=False)
        zahlen["abschnitte"] = len(neue)
        meta[META_IMPORTE] = _meta(index, META_IMPORTE, []) + [{
            "stand": stand, "nachrichten": [erste, erste + len(zeilen) - 1],
            "abschnitte": [bestand["max_chunk"] + 1, bestand["max_chunk"] + len(neue)]}]
    index.executemany("INSERT OR REPLACE INTO meta (schluessel, wert) VALUES (?,?)",
                      [(k, json.dumps(v, ensure_ascii=False)) for k, v in meta.items()])
