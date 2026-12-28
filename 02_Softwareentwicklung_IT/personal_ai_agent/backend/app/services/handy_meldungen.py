"""Gerade eingegangene WhatsApp-Nachrichten aus den Benachrichtigungen des Handys (Issue #519).

Die Android-App schickt jedes Mal ihren ganzen kurzen Bestand, der alte wird ersetzt. Alles bleibt
im Arbeitsspeicher: nichts auf Platte, nichts im Log, nach 12 Stunden verfallen die Texte.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

HOECHSTENS = 200
HALTBAR_S = 12 * 3600

_schloss = threading.Lock()
_stand: Optional[Dict[str, Any]] = None


def ersetzen(an: bool, meldungen: List[Dict[str, Any]]) -> int:
    """Neuer Bestand der App. Ausgeschaltet heißt: alles vergessen."""
    global _stand
    with _schloss:
        _stand = {"an": an, "meldungen": list(meldungen)[-HOECHSTENS:] if an else []}
        return len(_stand["meldungen"])


def lesen(name: str = "", anzahl: int = 20, jetzt: Optional[float] = None) -> Dict[str, Any]:
    """``status``: unbekannt (App hat sich noch nicht gemeldet), aus oder an; dazu die neuesten Meldungen."""
    ab = ((time.time() if jetzt is None else jetzt) - HALTBAR_S) * 1000
    with _schloss:
        if _stand is None:
            return {"status": "unbekannt", "meldungen": []}
        _stand["meldungen"] = [m for m in _stand["meldungen"] if m["zeit_ms"] >= ab]
        alle, an = list(_stand["meldungen"]), _stand["an"]
    gesucht = name.casefold().strip()
    if gesucht:
        alle = [m for m in alle if gesucht in m["chat"].casefold() or gesucht in m["von"].casefold()]
    return {"status": "an" if an else "aus", "meldungen": sorted(alle, key=lambda m: m["zeit_ms"])[-anzahl:]}
