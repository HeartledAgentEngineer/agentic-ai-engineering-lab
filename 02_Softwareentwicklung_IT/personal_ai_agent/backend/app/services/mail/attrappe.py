"""Attrappen-Adapter: liefert vorbereitete Ergebnisse statt echter Postfächer.

Für Tests und Probeläufe. Je Ordner eine Liste von `AdapterErgebnis`, die
der Reihe nach ausgegeben wird; ist sie leer, kommt „ok, nichts Neues“.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from app.services.mail.modelle import AdapterErgebnis, Ordner


class AttrappenAdapter:
    def __init__(self, konto: str, plan: Dict[Ordner, List[AdapterErgebnis]],
                 anzeigename: Optional[str] = None) -> None:
        self.konto = konto
        self.anzeigename = anzeigename or konto
        self._plan = {o: list(ergebnisse) for o, ergebnisse in plan.items()}
        self.gesehene_marken: Dict[Ordner, List[Optional[str]]] = {}

    def ordner(self) -> List[Ordner]:
        return list(self._plan)

    def abholen(self, ordner: Ordner, marke: Optional[str]) -> AdapterErgebnis:
        self.gesehene_marken.setdefault(ordner, []).append(marke)
        vorrat = self._plan.get(ordner, [])
        if not vorrat:
            return AdapterErgebnis(True, [], marke)
        return vorrat.pop(0)
