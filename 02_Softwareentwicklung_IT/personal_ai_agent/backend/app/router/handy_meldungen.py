"""Router: Die Android-App übergibt ihre mitgelesenen WhatsApp-Benachrichtigungen (Issue #519).

``POST /api/handy/meldungen`` ersetzt den Bestand im Arbeitsspeicher und antwortet nur mit der Anzahl.
Einen Leseweg über HTTP gibt es nicht, lesen kann ihn nur das Werkzeug ``whatsapp_neu``.
"""
from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services import handy_meldungen

router = APIRouter(prefix="/api/handy", tags=["handy"])


class Meldung(BaseModel):
    chat: str = Field(max_length=200)
    von: str = Field(max_length=200)
    text: str = Field(max_length=4000)
    zeit_ms: int = Field(ge=0)


class Bestand(BaseModel):
    an: bool
    meldungen: List[Meldung] = Field(default_factory=list, max_length=handy_meldungen.HOECHSTENS)


@router.post("/meldungen")
def meldungen_ersetzen(bestand: Bestand) -> Dict[str, int]:
    return {"anzahl": handy_meldungen.ersetzen(bestand.an, [m.model_dump() for m in bestand.meldungen])}
