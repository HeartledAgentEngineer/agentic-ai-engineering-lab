"""API-Router fuer sichere lokale Android-Steuerung (#65).

  GET  /api/android/aktionen   Feste Allowlist der erlaubten Lese-/Steueraktionen
  POST /api/android/aktion     Prueft Allowlist, lokales Netz & Bestaetigungspflicht
                               und fuehrt bestaetigte Aktionen lokal per ADB aus

Sicherheit:
- Haengt in ``app/main.py`` hinter ``Depends(auth.require_api_key)``.
- Aendernde Aktionen ohne ``bestaetigt=true`` werden nie ausgefuehrt.
- Fremde/oeffentliche Ziele und verbotene Aktionen liefern HTTP 400.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import android_steuerung as dienst

router = APIRouter(prefix="/api/android", tags=["android-steuerung"])


class AndroidAktionAnfrage(BaseModel):
    aktion: str = Field(..., min_length=1, max_length=64)
    parameter: Dict[str, Any] = Field(default_factory=dict)
    ziel: str = Field(default="127.0.0.1:5555", min_length=3, max_length=64)
    bestaetigt: bool = False


@router.get("/aktionen")
def erlaubte_aktionen() -> Dict[str, Any]:
    """Gibt die feste Allowlist erlaubter Android-Aktionen zurueck."""
    return {"aktionen": dienst.ERLAUBTE_AKTIONEN}


@router.get("/status")
def adb_status(
    ziel: str = Query(default="127.0.0.1:5555", min_length=3, max_length=64),
) -> Dict[str, Any]:
    """Prueft rein lesend, ob das angegebene lokale ADB-Ziel verbunden ist (#65)."""
    erg = dienst.adb_status_pruefen(ziel=ziel)
    if erg.get("status") == "ungueltiges_ziel":
        raise HTTPException(status_code=400, detail=erg.get("hinweis") or "Ungueltiges Ziel.")
    return erg


@router.get("/protokoll")
def aktions_protokoll(
    limit: int = Query(default=50, ge=1, le=100),
) -> Dict[str, Any]:
    """Gibt die neuesten Eintraege des Android-Aktionsprotokolls zurueck (neueste zuerst, #65)."""
    return dienst.protokoll_lesen(limit=limit)


@router.post("/aktion")
def aktion_ausfuehren(anfrage: AndroidAktionAnfrage) -> Dict[str, Any]:
    """Prueft und (nur nach Bestaetigung) fuehrt eine erlaubte Android-Aktion aus."""
    erg = dienst.android_aktion_ausfuehren(
        anfrage.aktion,
        anfrage.parameter,
        ziel=anfrage.ziel,
        bestaetigt=anfrage.bestaetigt,
    )
    if erg.get("status") in ("verboten", "ungueltiges_ziel"):
        raise HTTPException(status_code=400, detail=erg.get("hinweis") or "Aktion abgelehnt.")
    return erg
