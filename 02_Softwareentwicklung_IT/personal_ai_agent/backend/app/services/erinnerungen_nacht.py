"""Erinnerungen nachts selbst aufraeumen, nur in den Papierkorb (Issue #814).

Laeuft im Server, weil nur er den Speicher im Arbeitsspeicher haelt: einmal je Tag ab drei Uhr, sonst beim naechsten
Start. Was im Papierkorb lag, wird nie noch einmal von selbst verschoben, auch nicht nach dem Zurueckholen. Was das
Modell behalten wollte, beurteilt es nicht jede Nacht neu, sonst wuerde guter Bestand langsam abgetragen.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import date, datetime
from typing import Any, Dict, Optional

from app.config import settings

logger = logging.getLogger(__name__)

AB_STUNDE = 3
JE_NACHT = 60                   # der Rest folgt in der naechsten Nacht
VERSUCHE = 3                    # so oft am Tag, wenn das Modell nicht antwortet
WARTEN_S = 1800
_SPERRE = threading.Lock()


def _pfad() -> str:
    from app.db.chroma_client import chroma_client

    return os.path.join(chroma_client.persist_dir, "erinnerungen_nacht.json")


def _lesen() -> Optional[Dict[str, Any]]:
    """Stand der letzten Nacht; leer, wenn es noch keine gab, ``None`` bei einer unlesbaren Datei."""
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
    """Zahlen der letzten Nacht fuer App und Gespraech; leer, solange keine lief."""
    return (_lesen() or {}).get("bericht") or {}


def lauf(jetzt: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """Raeumt auf, wenn heute noch faellig; gibt den Bericht zurueck, sonst ``None``."""
    from app.db.chroma_client import chroma_client
    from app.services.memory_service import memory_service

    jetzt = jetzt or datetime.now()
    heute = jetzt.date().isoformat()
    if not settings.erinnerungen_nachts or jetzt.hour < AB_STUNDE:
        return None
    with _SPERRE:
        stand = _lesen()
        if stand is None:                         # ohne Gedaechtnis kaeme Zurueckgeholtes wieder weg
            logger.warning("Nachtlauf Erinnerungen: Stand unlesbar, nichts verschoben")
            return None
        versuche = stand.get("versuche", 0) if stand.get("tag") == heute else 0
        if stand.get("fertig") == heute or versuche >= VERSUCHE:
            return None
        vorher = stand.get("bericht") or {}
        schon = vorher.get("verschoben", 0) if vorher.get("tag") == heute else 0
        nie = set(stand.get("nie") or []) | {m["id"] for m in chroma_client.papierkorb()}
        nie |= {m["id"] for m in chroma_client.get_all_memories(limit=100000) if m.get("behalten")}
        bleibt = set(stand.get("bleibt") or [])
        v = memory_service.aufraeum_vorschlag(heute=date.fromisoformat(heute), nie=nie, bleibt=bleibt)
        wahl = {e["id"]: e["content"] for e in v["vorschlaege"][:max(0, JE_NACHT - schon)]}
        vorgeschlagen = {e["id"] for e in v["vorschlaege"]}
        # Zuerst merken, dann verschieben: Bricht der Lauf dazwischen ab, bleibt hoechstens etwas liegen.
        jetzt_da = {m["id"]: m["content"] for m in chroma_client.get_all_memories(limit=100000)
                    if not m.get("behalten")}
        ids = [k for k, inhalt in wahl.items() if jetzt_da.get(k) == inhalt]
        stand.update(tag=heute, versuche=versuche + 1, nie=sorted(nie | set(ids)),
                     bleibt=sorted((bleibt | set(v["beurteilt"])) - vorgeschlagen))
        if not v["unbeurteilt"]:
            stand["fertig"] = heute
        stand["bericht"] = {"tag": heute, "verschoben": schon + len(ids), "aktiv": chroma_client.count() - len(ids),
                            "noch_offen": len(vorgeschlagen) - len(ids), "unbeurteilt": v["unbeurteilt"]}
        _schreiben(stand)
        verschoben = schon + chroma_client.papierkorb_setzen(ids, True)
        stand["bericht"].update(verschoben=verschoben, aktiv=chroma_client.count())
        _schreiben(stand)
    logger.info("Nachtlauf Erinnerungen: %d in den Papierkorb, %d aktiv", verschoben, stand["bericht"]["aktiv"])
    return stand["bericht"]


def dauerlauf() -> None:
    """Hintergrundfaden des Servers. Der erste Blick kommt spaet, damit der Start frei bleibt."""
    from app.services import nachdenken

    time.sleep(300)
    while True:
        for schritt in (nachdenken.lauf, lauf):   # erst lernen, dann aufraeumen
            try:
                schritt()
            except Exception as fehler:           # Meldung koennte Inhalt tragen, deshalb nur die Art
                logger.warning("Nachtlauf Erinnerungen fehlgeschlagen (%s)", type(fehler).__name__)
        time.sleep(WARTEN_S)
