"""Router: Konzerte und Setlists aus Concertify, nur lesend (Issue #774)."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from app.services import concertify_service

router = APIRouter(prefix="/api/concertify", tags=["concertify"])


@router.get("/konzerte")
def konzerte() -> Dict[str, Any]:
    return concertify_service.konzerte()
