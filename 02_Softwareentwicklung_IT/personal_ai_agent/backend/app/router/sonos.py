"""Sonos Music Drop: Schalter, Pegel-Fütterung, Stand, Paare & Transport (21.11.2026).

* ``GET  /api/sonos/stand``           ``?erfrischen=true`` — Modus, Gruppen, Paare, Track.
* ``POST /api/sonos/drop``            ``{an, duck_ziel?, schwelle?, nachlauf_s?, modus?, rampe_s?, sprache_filter?}``
* ``POST /api/sonos/pegel``           ``{wert, ist_sprache?}`` — Pegel des Handy-Mikrofons (0..1).
* ``POST /api/sonos/boxen``           ``{boxen: [...]}`` — private Box-Adressen merken.
* ``POST /api/sonos/suchen``          — Sonos-Boxen im WLAN suchen (SSDP + TCP-Fallback).
* ``POST /api/sonos/transport``       ``{aktion, ziel?}`` — Play/Pause/Toggle/Stop/Next/Previous/Sofort-Stopp.
* ``POST /api/sonos/lautstaerke``     ``{wert, ziel?}`` — Gruppen-Lautstärke 0..100.
* ``POST /api/sonos/paar/lautstaerke`` ``{pair_key, wert}`` — Master-Lautstärke eines Stereopaars.
* ``POST /api/sonos/paar/balance``    ``{pair_key, links, rechts}`` — Kanalbalance (LF/RF).
* ``POST /api/sonos/paar/probe``      ``{pair_key, seite, sekunden?}`` — 3s-Seiten-Identifikation.
* ``POST /api/sonos/blinken``         ``{ip, anzahl?}`` — Status-LED einer Box blinken lassen.

Hängt in ``main.py`` am API-Key. Alles bleibt im Heimnetz; nichts wird aufgezeichnet.
"""
from __future__ import annotations

import inspect
import logging
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, HTTPException, Request

from app.services import sonos_drop as sd

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sonos", tags=["sonos"])

_ENGINE: Optional[sd.DropEngine] = None


def engine() -> sd.DropEngine:
    """Eine Engine je App-Lauf; Einstellungen kommen aus ``sonos_drop.json``."""
    global _ENGINE
    if _ENGINE is None:
        neu = sd.DropEngine(einstellungen=sd.einstellungen_laden())
        try:
            neu.recover()
        except Exception as err:  # pragma: no cover - darf Engine-Start nie blockieren
            logger.debug("Sonos Recovery beim Start übersprungen: %s", err)
        _ENGINE = neu
    return _ENGINE


def engine_setzen(engine_neu: Optional[sd.DropEngine]) -> None:
    """Für Tests: Engine austauschen (None = wieder frisch aufbauen)."""
    global _ENGINE
    _ENGINE = engine_neu


async def _koerper(request: Request) -> Dict[str, Any]:
    try:
        daten = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="JSON-Körper erwartet.")
    if not isinstance(daten, dict):
        raise HTTPException(status_code=400, detail="JSON-Objekt erwartet.")
    return daten


def _sonos_ausfuehren(fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """Führt eine Engine-Aktion aus: ValueError -> 400, SonosFehler -> ok=False."""
    try:
        return fn()
    except (ValueError, TypeError) as err:
        raise HTTPException(status_code=400, detail=str(err))
    except sd.SonosFehler as err:
        return {"ok": False, "fehler": str(err)}


def _pflicht_str(daten: Dict[str, Any], feld: str, beschreibung: str) -> str:
    wert = daten.get(feld)
    if not isinstance(wert, str) or not wert.strip():
        raise HTTPException(status_code=400, detail=f"Feld '{feld}' ({beschreibung}) fehlt.")
    return wert.strip()


def _pflicht_zahl(daten: Dict[str, Any], feld: str) -> int:
    wert = daten.get(feld)
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise HTTPException(status_code=400, detail=f"Feld '{feld}' (Zahl 0..100) fehlt.")
    return int(wert)


@router.get("/stand")
def stand(erfrischen: bool = False) -> Dict[str, Any]:
    aktuell = engine()
    aktuell.tick()
    ergebnis = aktuell.stand(erfrischen=erfrischen)
    if erfrischen and (not aktuell.boxen or not ergebnis.get("gruppen")):
        auto = aktuell.auto_verbinden(erzwingen=False)
        if auto.get("auto_verbunden"):
            ergebnis = aktuell.stand(erfrischen=True)
            ergebnis["auto_verbunden"] = True
            ergebnis["meldung"] = auto.get("meldung") or ""
    return ergebnis


@router.post("/drop")
async def drop(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    if not isinstance(daten.get("an"), bool):
        raise HTTPException(status_code=400, detail="Feld 'an' (true/false) fehlt.")
    rampe_s = daten.get("rampe_s")
    if rampe_s is not None and (isinstance(rampe_s, bool) or not isinstance(rampe_s, (int, float))):
        raise HTTPException(status_code=400, detail="Feld 'rampe_s' muss eine Zahl sein.")
    sprache_filter = daten.get("sprache_filter")
    if sprache_filter is not None and not isinstance(sprache_filter, bool):
        raise HTTPException(status_code=400, detail="Feld 'sprache_filter' muss boolean sein.")
    orbi_ducken = daten.get("orbi_ducken")          # S3: Orbi-Gespräch duckt Sonos (Standard an)
    if orbi_ducken is not None and not isinstance(orbi_ducken, bool):
        raise HTTPException(status_code=400, detail="Feld 'orbi_ducken' muss boolean sein.")
    return _sonos_ausfuehren(
        lambda: engine().schalten(
            daten["an"],
            duck_ziel=daten.get("duck_ziel"),
            schwelle=daten.get("schwelle"),
            nachlauf_s=daten.get("nachlauf_s"),
            modus=daten.get("modus"),
            rampe_s=rampe_s,
            sprache_filter=sprache_filter,
            orbi_ducken=orbi_ducken,
        )
    )


@router.post("/pegel")
async def pegel(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    wert = daten.get("wert")
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise HTTPException(status_code=400, detail="Feld 'wert' (Zahl 0..1) fehlt.")
    ist_sprache = daten.get("ist_sprache", True)
    if not isinstance(ist_sprache, bool):
        raise HTTPException(status_code=400, detail="Feld 'ist_sprache' muss boolean sein.")
    return _sonos_ausfuehren(lambda: engine().pegel(wert, ist_sprache=ist_sprache))


@router.post("/boxen")
async def boxen(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    liste = daten.get("boxen")
    if not isinstance(liste, list):
        raise HTTPException(status_code=400, detail="Feld 'boxen' (Liste) fehlt.")
    return _sonos_ausfuehren(lambda: engine().boxen_setzen(liste))


@router.post("/suchen")
async def suchen(request: Request) -> Dict[str, Any]:
    """Sonos-Boxen im WLAN suchen (Multi-Interface-SSDP + TCP + /24-Fallback) und optional direkt speichern."""
    speichern = True
    try:
        roh = await request.body()
        if roh and roh.strip():
            daten = await request.json()
            if isinstance(daten, dict) and isinstance(daten.get("speichern"), bool):
                speichern = daten["speichern"]
    except Exception:
        pass

    aktuell = engine()
    params = inspect.signature(sd.boxen_suchen).parameters
    if "bekannte_ips" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        ergebnis = sd.boxen_suchen(bekannte_ips=aktuell.boxen)
    else:
        ergebnis = sd.boxen_suchen()

    if not isinstance(ergebnis, dict):
        return {"ok": False, "boxen": [], "gespeichert": False}

    gefunden = [
        str(ip).strip()
        for ip in (ergebnis.get("boxen") or [])
        if sd._ist_lokale_ip(str(ip).strip())
    ]
    if speichern and ergebnis.get("ok") and gefunden:
        aktuell.boxen_setzen(gefunden)
        aktuell.fehler = None
        ergebnis = {
            **ergebnis,
            "boxen": list(aktuell.boxen),
            "gespeichert": True,
            "meldung": f"{len(aktuell.boxen)} Box(en) automatisch gefunden und verbunden.",
            "stand": aktuell.stand(erfrischen=True),
        }
    else:
        ergebnis = {**ergebnis, "gespeichert": False}
    return ergebnis


@router.post("/transport")
async def transport(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    aktion = _pflicht_str(daten, "aktion", "play|pause|toggle|stop|next|previous|stop_now")
    ziel = daten.get("ziel")
    if ziel is not None and not isinstance(ziel, str):
        raise HTTPException(status_code=400, detail="Feld 'ziel' muss eine Zeichenkette sein.")
    return _sonos_ausfuehren(lambda: engine().transport_steuern(aktion, ziel=ziel))


@router.post("/lautstaerke")
async def lautstaerke(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    wert = _pflicht_zahl(daten, "wert")
    ziel = daten.get("ziel")
    if ziel is not None and not isinstance(ziel, str):
        raise HTTPException(status_code=400, detail="Feld 'ziel' muss eine Zeichenkette sein.")
    return _sonos_ausfuehren(lambda: engine().gruppe_lautstaerke(ziel, wert))


@router.post("/paar/lautstaerke")
async def paar_lautstaerke(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    pair_key = _pflicht_str(daten, "pair_key", "Kennung des Stereopaars")
    wert = _pflicht_zahl(daten, "wert")
    return _sonos_ausfuehren(lambda: engine().paar_lautstaerke(pair_key, wert))


@router.post("/paar/balance")
async def paar_balance(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    pair_key = _pflicht_str(daten, "pair_key", "Kennung des Stereopaars")
    links = _pflicht_zahl(daten, "links")
    rechts = _pflicht_zahl(daten, "rechts")
    return _sonos_ausfuehren(lambda: engine().paar_balance(pair_key, links, rechts))


@router.post("/paar/probe")
async def paar_probe(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    pair_key = _pflicht_str(daten, "pair_key", "Kennung des Stereopaars")
    seite = _pflicht_str(daten, "seite", "L oder R")
    sekunden = daten.get("sekunden", 3.0)
    if isinstance(sekunden, bool) or not isinstance(sekunden, (int, float)):
        raise HTTPException(status_code=400, detail="Feld 'sekunden' muss eine Zahl sein.")
    return _sonos_ausfuehren(
        lambda: engine().seiten_probe(pair_key, seite, sekunden=float(sekunden))
    )


@router.post("/blinken")
async def blinken(request: Request) -> Dict[str, Any]:
    daten = await _koerper(request)
    ip = _pflicht_str(daten, "ip", "private Box-IP")
    anzahl = daten.get("anzahl", 3)
    if isinstance(anzahl, bool) or not isinstance(anzahl, (int, float)):
        raise HTTPException(status_code=400, detail="Feld 'anzahl' muss eine Zahl sein.")
    return _sonos_ausfuehren(lambda: engine().led_blinken(ip, anzahl=int(anzahl)))
