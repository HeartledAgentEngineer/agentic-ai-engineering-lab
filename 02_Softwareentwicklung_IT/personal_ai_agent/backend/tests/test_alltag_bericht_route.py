"""Bericht-Route für das Freitags-PDF (12.11.2026): GET /api/alltag/bericht.

Nur erfundene Einträge; Datenbasis über ALLTAGSPROTOKOLL_PFAD umgeleitet.
Beleg für den Bericht selbst: `test_alltag_export.py` (Generator).
"""
from __future__ import annotations

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import alltag_speicher
from app.routen import alle_routen


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    app = FastAPI()
    app.include_router(alltag.router)
    return TestClient(app)


def _stunde(tag, von="10:00", bis="11:00", **felder):
    return {"art": "stunde", "von": f"{tag}T{von}:00+01:00", "bis": f"{tag}T{bis}:00+01:00", **felder}


def test_drei_tage_mit_eintraegen(client):
    for tag in ("2026-11-03", "2026-11-04", "2026-11-05"):
        alltag_speicher.eintrag_anhaengen(_stunde(tag, aktivitaet="Spaziergang", essen="Suppe",
                                                  stimmung=4, anspannung=20))
    r = client.get("/api/alltag/bericht", params={"bis": "2026-11-05", "tage": 3})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    text = r.text
    for d in ("03.11.2026", "04.11.2026", "05.11.2026"):
        assert d in text
    assert "🍽 Suppe" in text
    assert "Alltagsprotokoll" in text
    assert "Spaziergang" in text


def test_sieben_tage_auch_ohne_eintraege(client):
    r = client.get("/api/alltag/bericht", params={"bis": "2026-11-07", "tage": 7})
    assert r.status_code == 200
    assert "01.11.2026" in r.text and "07.11.2026" in r.text
    assert "nicht erfasst" in r.text


def test_ungueltige_werte_ergeben_400(client):
    assert client.get("/api/alltag/bericht", params={"tage": 5}).status_code == 400
    assert client.get("/api/alltag/bericht", params={"tage": 0}).status_code == 400
    assert client.get("/api/alltag/bericht", params={"tage": 3, "bis": "05.11.2026"}).status_code == 400


def test_ohne_bis_zaehlt_bis_heute(client):
    r = client.get("/api/alltag/bericht", params={"tage": 3})
    assert r.status_code == 200
    assert date.today().strftime("%d.%m.%Y") in r.text


def test_route_haengt_hinter_der_anmeldung():
    from app import main
    from app.router import auth
    treffer = {}
    for route in alle_routen(main.app):
        if getattr(route, "path", "") == "/api/alltag/bericht":
            treffer[route.path] = [d.call for d in route.dependant.dependencies]
    assert "/api/alltag/bericht" in treffer
    assert all(auth.require_api_key in deps for deps in treffer.values())
