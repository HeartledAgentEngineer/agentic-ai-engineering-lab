"""Der API-Schutz wirkt wirklich (Issue #806): jede Route ohne Schlüssel aufgerufen, nicht nur die Verdrahtung gelesen."""
import re

import pytest
from fastapi.testclient import TestClient
from app.routen import alle_routen, ist_api_route
from starlette.websockets import WebSocketDisconnect
from test_datenschutz_waechter import ATTRAPPE_SCHLUESSEL, ERWARTETE_OFFENE_ROUTEN

from app.config import settings


@pytest.fixture
def client(monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "api_key", ATTRAPPE_SCHLUESSEL)
    return TestClient(app, client=("203.0.113.9", 50000)) if _kennt_client() else TestClient(app)


def _kennt_client() -> bool:
    import inspect

    return "client" in inspect.signature(TestClient).parameters


def _aufrufe():
    from app.main import app

    for route in alle_routen(app):
        if ist_api_route(route) and route.path.startswith("/api") and route.path not in ERWARTETE_OFFENE_ROUTEN:
            for methode in route.methods:
                yield methode, re.sub(r"\{[^}]+\}", "1", route.path)


def test_jede_geschuetzte_route_lehnt_ohne_schluessel_ab(client):
    aufrufe = sorted(set(_aufrufe()))
    assert len(aufrufe) > 100                    # sonst fände die Suche die Routen nicht und prüfte nichts
    offen = [(m, p) for m, p in aufrufe if client.request(m, p).status_code != 401]
    assert offen == []


def test_mit_falschem_schluessel_ebenso(client):
    assert client.get("/api/memory/papierkorb", headers={"X-API-Key": "falsch"}).status_code == 401


def test_sprachverbindung_ohne_schluessel_wird_abgelehnt(client):
    with pytest.raises(WebSocketDisconnect) as fehler:
        with client.websocket_connect("/api/voice/stream/synthetisch"):
            pass
    assert fehler.value.code == 1008
