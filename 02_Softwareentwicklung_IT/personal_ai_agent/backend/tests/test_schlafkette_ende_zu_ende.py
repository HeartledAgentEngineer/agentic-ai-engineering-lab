"""Schlafkette Ende-zu-Ende: App-Format -> POST /api/alltag/schlaf -> Protokoll -> Werkzeug.

Die Android-App liest die Nächte der Uhr aus Health Connect (``SchlafLeser.kt``), baut daraus
mit ``SchlafUebertragung.json()`` genau dieses JSON und gibt es an ``schlaf.js``, das es an
``POST /api/alltag/schlaf`` schickt. Danach muss die Nacht über die Werkzeuge abfragbar sein,
die Chat und Orbi nutzen („Wie habe ich geschlafen?“). Daten erfunden.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import werkzeuge


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    app = FastAPI()
    app.include_router(alltag.router)
    return TestClient(app)


def _app_nacht(aufwachtag: date) -> dict:
    """Eine Nacht im Format von SchlafUebertragung.json() (Stufen aus SchlafUebertragung.stufe)."""
    vorher = (aufwachtag - timedelta(days=1)).isoformat()
    tag = aufwachtag.isoformat()
    return {
        "quelle_kennung": "hc-erfunden-1",
        "beginn": f"{vorher}T23:10:00+01:00",
        "ende": f"{tag}T06:40:00+01:00",
        "app": "com.erfunden.uhr",
        "phasen": [
            {"stufe": "leicht", "beginn": f"{vorher}T23:10:00+01:00", "ende": f"{tag}T01:00:00+01:00"},
            {"stufe": "tief", "beginn": f"{tag}T01:00:00+01:00", "ende": f"{tag}T02:30:00+01:00"},
            {"stufe": "rem", "beginn": f"{tag}T02:30:00+01:00", "ende": f"{tag}T03:30:00+01:00"},
            {"stufe": "wach", "beginn": f"{tag}T03:30:00+01:00", "ende": f"{tag}T03:40:00+01:00"},
            {"stufe": "leicht", "beginn": f"{tag}T03:40:00+01:00", "ende": f"{tag}T06:40:00+01:00"},
        ],
    }


def test_uhrnacht_landet_im_protokoll_und_ist_abfragbar(client):
    heute = date.today()
    antwort = client.post("/api/alltag/schlaf", json={"naechte": [_app_nacht(heute)]})
    assert antwort.status_code == 200 and antwort.json()["neu"] == 1

    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert erg.ok
    assert heute.strftime("%d.%m.%Y") in erg.text
    assert "Keine Schlafdaten" not in erg.text


def test_nacht_erscheint_im_alltagsprotokoll_des_tages(client):
    heute = date.today()
    client.post("/api/alltag/schlaf", json={"naechte": [_app_nacht(heute)]})
    erg = werkzeuge.ausfuehren("alltag_abfragen", {"datum": "heute"})
    assert erg.ok
    assert heute.strftime("%d.%m.%Y") in erg.text
    assert "Noch keine Stundeneinträge" in erg.text


def test_ohne_uebertragung_meldet_das_werkzeug_den_weg(client):
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert "Keine Schlafdaten" in erg.text and "Health Connect" in erg.text


def test_erneutes_oeffnen_der_app_doppelt_nichts(client):
    heute = date.today()
    client.post("/api/alltag/schlaf", json={"naechte": [_app_nacht(heute)]})
    zweite = client.post("/api/alltag/schlaf", json={"naechte": [_app_nacht(heute)]})
    assert zweite.json()["unveraendert"] == 1
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"tage": 3})
    assert "Schnitt über" not in erg.text  # nur eine Nacht, kein Schnitt über mehrere
