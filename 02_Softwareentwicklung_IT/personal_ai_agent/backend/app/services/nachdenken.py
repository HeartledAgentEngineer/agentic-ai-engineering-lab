"""Nachts ueber neue Gespraeche nachdenken (Issue #814, Teil 2).

Aus dem, was Sebastian seit dem letzten Lauf geschrieben oder gesprochen hat, werden wenige dauerhafte Fakten, jeder mit
Fundstelle. Loest ein Fakt einen alten ab, kommt der alte in den Papierkorb und steht im Verlauf des neuen. Ein
Modellaufruf je Nacht mit begrenztem Text; was nicht hineinpasst, folgt in der naechsten Nacht.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app import handy_text
from app.config import settings

logger = logging.getLogger(__name__)

AB_STUNDE = 3
VERSUCHE = 3
MAX_ZEICHEN = 30_000            # Gespraechstext je Nacht
MAX_JE_NACHRICHT = 1_500
MAX_BESTAND = 400               # so viele vorhandene Erinnerungen sieht das Modell
MAX_FAKTEN = 5
OHNE = {"conv_code"}            # Auftraege an die Programmierer, nichts Persoenliches
_SPERRE = threading.Lock()


def _pfad() -> str:
    from app.db.chroma_client import chroma_client

    return os.path.join(chroma_client.persist_dir, "nachdenken.json")


def _lesen() -> Optional[Dict[str, Any]]:
    try:
        with open(_pfad(), encoding="utf-8") as datei:
            stand = json.load(datei)
        return stand if isinstance(stand, dict) else None
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None


def _schreiben(stand: Dict[str, Any]) -> None:
    neu = _pfad() + ".tmp"
    with open(neu, "w", encoding="utf-8") as datei:
        json.dump(stand, datei, ensure_ascii=False)
    os.replace(neu, _pfad())


def bericht() -> Dict[str, Any]:
    return (_lesen() or {}).get("bericht") or {}


def _zeit(wert: Any) -> Optional[datetime]:
    try:
        zeit = datetime.fromisoformat(str(wert))
    except ValueError:
        return None
    return zeit if zeit.tzinfo else zeit.astimezone()


def _neue_nachrichten(seit: datetime, bis: datetime) -> List[Dict[str, Any]]:
    """Eigene Nachrichten nach ``seit``, aelteste zuerst, jede mit dem Satz des Agenten davor."""
    from app.services import chat_verlauf

    with chat_verlauf._verlauf_sperre:
        gespraeche = {k: list(v) for k, v in chat_verlauf.conversations.items() if k not in OHNE}
    neu = []
    for kennung, nachrichten in gespraeche.items():
        davor = ""
        for n in nachrichten:
            text = " ".join(str(n.get("content") or "").split())
            if n.get("role") != "user":
                davor = text[-300:]
                continue
            zeit = _zeit(n.get("zeit"))
            if zeit and seit < zeit <= bis and text and not handy_text.enthaelt(text):
                neu.append({"gespraech": kennung, "zeit": zeit, "text": text[:MAX_JE_NACHRICHT], "davor": davor})
            davor = ""
    return sorted(neu, key=lambda n: n["zeit"])


def _uebernehmen(fakt: Dict[str, Any], nachrichten: List[Dict[str, Any]], bestand: List[Dict[str, Any]]) -> Optional[bool]:
    """Speichert einen Fakt; ``True`` = hat einen alten abgeloest, ``None`` = nicht uebernommen."""
    from app.db.chroma_client import chroma_client
    from app.services.memory_service import memory_service

    text, beleg = str(fakt.get("fakt") or "").strip(), fakt.get("beleg")
    if type(beleg) is not int or not 1 <= beleg <= len(nachrichten):
        return None
    quelle = nachrichten[beleg - 1]
    if not memory_service.belegt(text, quelle["text"]) or memory_service.aussortiert(text):
        return None
    vorher = {m["id"] for m in chroma_client.get_all_memories(limit=100000)}
    alte = {memory_service.widerspricht(text)}
    nr = fakt.get("ersetzt")
    kennung = memory_service.store_memory(text, conversation_id=quelle["gespraech"], korrigieren=False)
    if not kennung:
        return None
    eintraege = {m["id"]: m for m in chroma_client.get_all_memories(limit=100000)}
    if not eintraege.get(kennung, {}).get("fundstelle"):
        chroma_client.aktualisiere_memory(kennung, {"fundstelle": {
            "gespraech": quelle["gespraech"], "zeit": quelle["zeit"].isoformat(timespec="minutes"),
            "text": quelle["text"][:200]}})
    if type(nr) is int and 1 <= nr <= len(bestand) and eintraege.get(bestand[nr - 1]["id"], {}).get(
            "content") == bestand[nr - 1]["content"]:          # inzwischen geaendert: nicht anfassen
        alte.add(bestand[nr - 1]["id"])
    weg = [memory_service.ablosen(eintraege[k], kennung) for k in alte if k in eintraege and k != kennung]
    if any(weg):
        return True
    return False if kennung not in vorher else None


def lauf(jetzt: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """Denkt einmal am Tag nach; gibt den Bericht zurueck, sonst ``None``."""
    from app.db.chroma_client import chroma_client
    from app.services.llm_service import llm_service

    jetzt = (jetzt or datetime.now()).astimezone()
    heute = jetzt.date().isoformat()
    if not settings.nachdenken_nachts or jetzt.hour < AB_STUNDE:
        return None
    with _SPERRE:
        stand = _lesen()
        if stand is None:
            logger.warning("Nachdenken: Stand unlesbar, nichts getan")
            return None
        versuche = stand.get("versuche", 0) if stand.get("tag") == heute else 0
        if stand.get("fertig") == heute or versuche >= VERSUCHE:
            return None
        # Erster Lauf: nur der letzte Tag, nicht die ganze Vergangenheit.
        seit = _zeit(stand.get("bis")) or jetzt - timedelta(days=1)
        alle = _neue_nachrichten(seit, jetzt)
        nachrichten, zeichen = [], 0
        for n in alle:
            zeichen += len(n["text"]) + len(n["davor"])
            if nachrichten and zeichen > MAX_ZEICHEN:
                break
            nachrichten.append(n)
        # ``bis`` steht ab dem ersten Versuch fest: Faellt das Modell tagelang aus, wandert das Fenster nicht weiter.
        stand.update(tag=heute, versuche=versuche + 1, bis=seit.isoformat())
        vorher = stand.get("bericht") or {}
        kosten = vorher.get("kosten_usd", 0.0) if vorher.get("tag") == heute else 0.0
        zahlen = {"tag": heute, "gelesen": 0, "gelernt": 0, "abgeloest": 0, "noch_offen": len(alle), "kosten_usd": kosten}
        if nachrichten:
            bestand = chroma_client.get_all_memories(limit=MAX_BESTAND)
            _schreiben(stand)                     # auch ein Absturz zaehlt als Versuch
            fakten, preis = llm_service.nachdenken(nachrichten, [m["content"] for m in bestand])
            zahlen["kosten_usd"] = round(kosten + (preis or 0.0), 6)
            if fakten is None:                    # keine Antwort: Die Gespraeche bleiben fuer den naechsten Versuch
                stand["bericht"] = zahlen
                _schreiben(stand)
                return zahlen
            # Zuerst merken, dann speichern: Ein Absturz dazwischen lernt lieber nichts als alles doppelt.
            stand["bis"] = nachrichten[-1]["zeit"].isoformat()
            stand["fertig"] = heute
            _schreiben(stand)
            ergebnis = [_uebernehmen(f, nachrichten, bestand) for f in fakten[:MAX_FAKTEN]]
            zahlen.update(gelesen=len(nachrichten), noch_offen=len(alle) - len(nachrichten),
                          gelernt=sum(e is not None for e in ergebnis), abgeloest=sum(e is True for e in ergebnis))
        stand.update(fertig=heute, bericht=zahlen)
        _schreiben(stand)
    logger.info("Nachdenken: %d Nachrichten, %d gelernt, %d abgeloest", zahlen["gelesen"], zahlen["gelernt"], zahlen["abgeloest"])
    return zahlen
