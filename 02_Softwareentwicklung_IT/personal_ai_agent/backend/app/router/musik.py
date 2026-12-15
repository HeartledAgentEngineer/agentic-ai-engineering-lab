"""Router: Musik-Historie & Live-Status über stats.fm API v1 (21.11.2026).

* ``GET  /api/musik/aktuell``          — Gerade laufender Track + zuletzt gehörte Tracks
* ``GET  /api/musik/statistiken``      — Hörzeit & Top-Künstler/-Tracks/-Alben/-Genres
* ``GET  /api/musik/anlass/{kennung}`` — Soundtrack passend zu Datum/Jahr eines Anlasses
* ``GET  /api/musik/einstellungen``    — Ist ein stats.fm-Benutzername hinterlegt?
* ``POST /api/musik/einstellungen``    — stats.fm-Benutzernamen lokal speichern

Hängt in ``main.py`` am API-Key. GET-Routen werfen nie (HTTP 200 mit ``ok``/``error``).
Fachlogik: ``services/statsfm_service.py``.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from app.services import erzaehl_service, statsfm_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/musik", tags=["musik"])


@router.get("/aktuell")
def musik_aktuell(
    erfrischen: bool = False,
    zuletzt_limit: int = Query(3, ge=1, le=20),
) -> Dict[str, Any]:
    """Aktueller Spotify-Status und die zuletzt gehörten Tracks laut stats.fm."""
    try:
        aktuell = statsfm_service.aktuell_laeuft(erfrischen=erfrischen)
        eingerichtet = bool(aktuell.get("eingerichtet"))
        zuletzt = (
            statsfm_service.zuletzt_gehoert(limit=zuletzt_limit, erfrischen=erfrischen)
            if eingerichtet and aktuell.get("ok")
            else {"ok": True, "eintraege": []}
        )
        ok = bool(aktuell.get("ok"))
        return {
            "ok": ok,
            "eingerichtet": eingerichtet,
            "laeuft": bool(aktuell.get("laeuft")),
            "aktuell": aktuell.get("track"),
            "zuletzt": zuletzt.get("eintraege", []) if zuletzt.get("ok") else [],
            "hinweis": str(aktuell.get("hinweis") or ""),
            "error": None if ok else str(aktuell.get("fehler") or "Status nicht abrufbar."),
        }
    except Exception as e:  # noqa: BLE001 – GET-Routen dürfen nie 500en
        logger.error("Musik aktuell fehlgeschlagen: %s", type(e).__name__)
        return {
            "ok": False,
            "eingerichtet": False,
            "laeuft": False,
            "aktuell": None,
            "zuletzt": [],
            "hinweis": "",
            "error": f"Musikstatus nicht abrufbar ({type(e).__name__}).",
        }


@router.get("/statistiken")
def musik_statistiken(
    art: str = Query("kuenstler", description="kuenstler | tracks | alben | genres"),
    zeitraum: str = Query("lifetime", description="wochen | monate | allzeit | JJJJ | JJJJ-MM"),
    von: Optional[str] = Query(None, description="Startdatum (JJJJ-MM-TT, JJJJ-MM, JJJJ)"),
    bis: Optional[str] = Query(None, description="Enddatum (optional)"),
    limit: int = Query(10, ge=1, le=50),
) -> Dict[str, Any]:
    """Musikstatistiken und Top-Listen für Bereich oder Zeitraum."""
    try:
        uebersicht = statsfm_service.statistik_uebersicht(zeitraum=zeitraum, von=von, bis=bis)
        top = statsfm_service.top_abrufen(art=art, zeitraum=zeitraum, von=von, bis=bis, limit=limit)
        ok = bool(top.get("ok"))
        return {
            "ok": ok,
            "eingerichtet": bool(top.get("eingerichtet")),
            "art": top.get("art", art),
            "zeitraum_text": top.get("zeitraum_text") or uebersicht.get("zeitraum_text") or "",
            "uebersicht": uebersicht if uebersicht.get("ok") else None,
            "eintraege": top.get("eintraege", []) if ok else [],
            "hinweis": str(top.get("hinweis") or ""),
            "error": None if ok else str(top.get("fehler") or "Statistiken nicht abrufbar."),
        }
    except Exception as e:  # noqa: BLE001
        logger.error("Musikstatistiken fehlgeschlagen: %s", type(e).__name__)
        return {
            "ok": False,
            "eingerichtet": False,
            "art": art,
            "zeitraum_text": "",
            "uebersicht": None,
            "eintraege": [],
            "hinweis": "",
            "error": f"Musikstatistiken nicht abrufbar ({type(e).__name__}).",
        }


@router.get("/anlass/{kennung}")
def musik_anlass(
    kennung: str,
    limit: int = Query(6, ge=1, le=20),
) -> Dict[str, Any]:
    """Soundtrack passend zu Datum oder Jahr eines Anlasses aus ``ereignis_detail``."""
    try:
        detail = erzaehl_service.ereignis_detail(kennung)
        if detail is None:
            return {
                "ok": False,
                "eingerichtet": bool(statsfm_service.benutzer_laden()),
                "verfuegbar": False,
                "zeitraum_text": "",
                "streams": 0,
                "minuten": 0,
                "tracks": [],
                "kuenstler": [],
                "hinweis": "",
                "error": f"Ereignis '{kennung}' nicht gefunden.",
            }
        ergebnis = statsfm_service.musik_fuer_anlass(detail, limit=limit)
        ok = bool(ergebnis.get("ok"))
        return {
            "ok": ok,
            "eingerichtet": bool(ergebnis.get("eingerichtet")),
            "verfuegbar": bool(ergebnis.get("verfuegbar")),
            "zeitraum_text": str(ergebnis.get("zeitraum_text") or ""),
            "streams": int(ergebnis.get("streams") or 0),
            "minuten": int(ergebnis.get("minuten") or 0),
            "tracks": ergebnis.get("tracks", []),
            "kuenstler": ergebnis.get("kuenstler", []),
            "hinweis": str(ergebnis.get("hinweis") or ""),
            "error": None if ok else str(ergebnis.get("fehler") or "Musik zum Anlass nicht abrufbar."),
        }
    except Exception as e:  # noqa: BLE001
        logger.error("Musik zum Anlass fehlgeschlagen: %s", type(e).__name__)
        return {
            "ok": False,
            "eingerichtet": False,
            "verfuegbar": False,
            "zeitraum_text": "",
            "streams": 0,
            "minuten": 0,
            "tracks": [],
            "kuenstler": [],
            "hinweis": "",
            "error": f"Musik zum Anlass nicht abrufbar ({type(e).__name__}).",
        }


@router.get("/einstellungen")
def musik_einstellungen_lesen() -> Dict[str, Any]:
    """Aktuell lokal hinterlegten stats.fm-Benutzernamen melden."""
    benutzer = statsfm_service.benutzer_laden()
    return {"ok": True, "eingerichtet": bool(benutzer), "benutzer": benutzer}


@router.post("/einstellungen")
async def musik_einstellungen_speichern(request: Request) -> Dict[str, Any]:
    """stats.fm-Benutzernamen validieren und lokal speichern."""
    try:
        daten = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="JSON-Körper erwartet.")
    if not isinstance(daten, dict) or "benutzer" not in daten:
        raise HTTPException(status_code=400, detail="JSON-Objekt mit Feld 'benutzer' erwartet.")
    ergebnis = statsfm_service.benutzer_speichern(daten.get("benutzer"))
    if not ergebnis.get("ok"):
        raise HTTPException(status_code=400, detail=str(ergebnis.get("fehler") or "Ungültiger Benutzername."))
    return ergebnis
