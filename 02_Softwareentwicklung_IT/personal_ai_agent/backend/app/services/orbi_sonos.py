"""Orbi ↔ Sonos: Solange ein Orbi-Gespräch verbunden ist, bleibt die Musik leise (S3, 24.11.2026).

Der Sprach-WebSocket meldet ``halten("orbi:<session>", True)`` beim Verbinden und
``halten(..., False)`` im ``finally`` beim Trennen. Die Sonos-Aufrufe gehen übers Netz und
dürfen Orbi nie bremsen. Deshalb arbeitet sie **ein** Hintergrund-Thread aus einer Warteschlange
ab, in Reihenfolge: Ein schnelles Trennen kann nie vor dem Halten ankommen. Fehler (Box weg,
kein WLAN im Auto) werden nur protokolliert.

In Tests ist die Kopplung aus (``ORBI_SONOS_KOPPLUNG_AUS=1`` per conftest), damit kein Test
echte Boxen anspricht.
"""
from __future__ import annotations

import logging
import os
import queue
import threading
from typing import Any, Optional, Tuple

log = logging.getLogger(__name__)

_AUFTRAEGE: "queue.Queue[Tuple[str, bool]]" = queue.Queue()
_ARBEITER: Optional[threading.Thread] = None
_ARBEITER_LOCK = threading.Lock()


def _aus() -> bool:
    return os.environ.get("ORBI_SONOS_KOPPLUNG_AUS", "").strip().lower() in ("1", "true", "ja", "yes")


def _engine_holen() -> Any:
    """Die gemeinsame Music-Drop-Engine (lazy: der Router baut sie aus ``sonos_drop.json``)."""
    from app.router import sonos as sonos_router
    return sonos_router.engine()


def _arbeiten() -> None:
    while True:
        quelle, aktiv = _AUFTRAEGE.get()
        try:
            _engine_holen().extern_halten(quelle, aktiv)
        except Exception as fehler:  # Netz/Box-Probleme dürfen Orbi nie stören
            log.info("Orbi→Sonos (%s, %s) übersprungen: %s", quelle, aktiv, fehler)
        finally:
            _AUFTRAEGE.task_done()


def halten(quelle: str, aktiv: bool) -> None:
    """Orbi-Gespräch verbunden (``aktiv=True``) oder getrennt (``False``). Kehrt sofort zurück."""
    if _aus():
        return
    global _ARBEITER
    with _ARBEITER_LOCK:
        if _ARBEITER is None or not _ARBEITER.is_alive():
            _ARBEITER = threading.Thread(target=_arbeiten, name="orbi-sonos", daemon=True)
            _ARBEITER.start()
    _AUFTRAEGE.put((str(quelle), bool(aktiv)))


def warten_bis_leer() -> None:
    """Für Tests: warten, bis alle Aufträge abgearbeitet sind."""
    _AUFTRAEGE.join()
