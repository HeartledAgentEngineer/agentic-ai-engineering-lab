"""Router: Konzerte, Setlists und bestätigte Spotify-Playlist-Änderungen (Issue #774, #68 Teil 3)."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import concertify_service, spotify_service

router = APIRouter(prefix="/api/concertify", tags=["concertify"])


class PlaylistErstellenAnfrage(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    beschreibung: str = Field(default="", max_length=300)
    oeffentlich: bool = False
    bestaetigt: bool = False


class PlaylistAendernAnfrage(BaseModel):
    playlist: str = Field(..., min_length=1, max_length=120)
    aktion: str = Field(..., pattern="^(hinzufuegen|entfernen)$")
    track_uris: List[str] = Field(..., min_length=1, max_length=50)
    bestaetigt: bool = False


@router.get("/konzerte")
def konzerte() -> Dict[str, Any]:
    return concertify_service.konzerte()


@router.get("/spotify/suche")
def spotify_track_suche(
    q: str = Query(..., min_length=2, max_length=120, description="Song- oder Künstler-Suche"),
    limit: int = Query(default=5, ge=1, le=10),
) -> Dict[str, Any]:
    """Rein lesende Spotify-Track-Suche für Playlist-Änderungen (#68 Teil 3)."""
    return spotify_service.track_suchen(q, limit=limit)


@router.post("/spotify/playlist/erstellen")
def spotify_playlist_erstellen(anfrage: PlaylistErstellenAnfrage) -> Dict[str, Any]:
    """Erstellt eine Spotify-Playlist erst bei ``bestaetigt=true`` (sonst nur Vorschau, #68 Teil 3)."""
    erg = spotify_service.playlist_erstellen(
        anfrage.name,
        beschreibung=anfrage.beschreibung,
        oeffentlich=anfrage.oeffentlich,
        bestaetigt=anfrage.bestaetigt,
    )
    if erg.get("status") == "ungueltig":
        raise HTTPException(status_code=400, detail=erg.get("fehler") or "Ungültige Anfrage.")
    return erg


@router.post("/spotify/playlist/aendern")
def spotify_playlist_aendern(anfrage: PlaylistAendernAnfrage) -> Dict[str, Any]:
    """Fügt Tracks hinzu oder entfernt sie erst bei ``bestaetigt=true`` (sonst nur Vorschau, #68 Teil 3)."""
    erg = spotify_service.playlist_tracks_aendern(
        anfrage.playlist,
        anfrage.aktion,
        anfrage.track_uris,
        bestaetigt=anfrage.bestaetigt,
    )
    if erg.get("status") == "ungueltig":
        raise HTTPException(status_code=400, detail=erg.get("fehler") or "Ungültige Anfrage.")
    return erg
