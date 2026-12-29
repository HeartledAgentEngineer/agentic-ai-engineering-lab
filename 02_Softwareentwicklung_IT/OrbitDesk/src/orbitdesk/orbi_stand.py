"""Der Stand der Leitwarte für genau eine Anfrage an Orbi (#857).

Gemessen am 29.12.2026: Das Sprachmodell brauchte 4 bis 7 Sekunden, die Antwort kam nach 17 bis 29. Jeder Schritt der Einordnung las
den Stand neu und wartete dabei bis zu acht Sekunden auf GitHub. Jetzt gilt je Anfrage: einordnen mit dem vorhandenen Stand, höchstens
einmal auf einen frischen warten, und nur für Antworten, die ihn brauchen.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from . import orbi_log


class Quelle:
    """Zwei Wege zum Stand: `frisch` darf auf GitHub warten, `sofort` nimmt, was da ist."""

    def __init__(self, frisch: Callable[[], dict[str, Any]], sofort: Callable[[], dict[str, Any]] | None = None) -> None:
        self.frisch, self.sofort = frisch, sofort or frisch

    def __call__(self) -> dict[str, Any]:
        return self.frisch()


class FuerEineAnfrage:
    """Aufruf wie bisher: der frische Stand, einmal gelesen und dann behalten. Ein Fehler wird nicht behalten."""

    def __init__(self, quelle: Callable[[], dict[str, Any]]) -> None:
        self.quelle = quelle      # für Prüfungen direkt vor einem Start: liest jedes Mal neu
        self._frisch: dict[str, Any] | None = None
        self._sofort: dict[str, Any] | None = None

    def __call__(self) -> dict[str, Any]:
        if self._frisch is None:
            self._frisch = self._lesen(self.quelle, "stand")
        return self._frisch

    def sofort(self) -> dict[str, Any]:
        if self._frisch is not None:
            return self._frisch
        if self._sofort is None:
            schnell = getattr(self.quelle, "sofort", None)
            if schnell is None:
                return self()
            self._sofort = self._lesen(schnell, "stand_sofort")
        return self._sofort

    @staticmethod
    def _lesen(fn: Callable[[], dict[str, Any]], teil: str) -> dict[str, Any]:
        ab = time.monotonic()
        try:
            return fn()
        finally:
            orbi_log.ereignis("dauer", teil=teil, ms=round((time.monotonic() - ab) * 1000))


def fuer(quelle: Callable[[], dict[str, Any]] | None) -> FuerEineAnfrage | None:
    return quelle if quelle is None or isinstance(quelle, FuerEineAnfrage) else FuerEineAnfrage(quelle)
