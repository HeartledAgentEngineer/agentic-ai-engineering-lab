"""Tests für Mahlzeiten-Mittelpunkt und unabhängige ``essen_zeit`` (Issue #185)."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.router import alltag
from app.services import alltag_mahlzeiten, alltag_speicher, werkzeuge


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: [])
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


def test_mehrstuendiger_tagesblock_nimmt_mitte(client):
    heute = date.today().isoformat()
    alltag_speicher.eintrag_anhaengen({
        "art": "stunde",
        "von": f"{heute}T11:00:00+01:00",
        "bis": f"{heute}T15:00:00+01:00",
        "aktivitaet": "Arbeit",
        "essen": "Suppe mit Brot",
        "quelle": "tastatur",
        "explizite_zeit": False,
    })

    liste = client.get(f"/api/alltag/mahlzeiten?bis={heute}&tage=1").json()
    assert liste["ok"] is True
    assert len(liste["mahlzeiten"]) == 1
    assert liste["mahlzeiten"][0]["zeit"] == "13:00"

    ausw = alltag_mahlzeiten.auswertung(1)
    assert ausw["tage"][0]["mahlzeiten"][0]["zeit"] == "13:00"


def test_kurzer_block_und_manuelle_mahlzeit_behalten_start(client):
    heute = date.today().isoformat()
    alltag_speicher.eintrag_anhaengen({
        "art": "stunde",
        "von": f"{heute}T08:00:00+01:00",
        "bis": f"{heute}T09:00:00+01:00",
        "aktivitaet": "Frühstück",
        "essen": "Haferflocken",
        "quelle": "tastatur",
        "explizite_zeit": True,
    })
    liste = client.get(f"/api/alltag/mahlzeiten?bis={heute}&tage=1").json()
    assert liste["mahlzeiten"][0]["zeit"] == "08:00"


def test_patch_essen_zeit_laesst_tagesblock_unberuehrt(client):
    heute = (date.today() - timedelta(days=1)).isoformat()
    gespeichert = alltag_speicher.eintrag_anhaengen({
        "art": "stunde",
        "von": f"{heute}T10:00:00+01:00",
        "bis": f"{heute}T16:00:00+01:00",
        "aktivitaet": "Fokusblock",
        "essen": "Nudeln",
        "quelle": "tastatur",
        "explizite_zeit": False,
    })
    kennung = gespeichert["eintrag"]["id"]

    # Ohne Override: Mitte von 10:00-16:00 -> 13:00
    vorher = client.get(f"/api/alltag/mahlzeiten?bis={heute}&tage=1").json()
    assert vorher["mahlzeiten"][0]["zeit"] == "13:00"

    # Unabhängige Mahlzeit-Uhrzeit setzen -> von/bis/explizite_zeit unverändert
    patch = client.patch(f"/api/alltag/eintrag/{kennung}", json={"essen_zeit": "14:20"})
    assert patch.status_code == 200
    neu = patch.json()["eintrag"]
    assert neu["von"] == f"{heute}T10:00:00+01:00"
    assert neu["bis"] == f"{heute}T16:00:00+01:00"
    assert neu["explizite_zeit"] is False
    assert neu["essen_zeit"] == "14:20"

    nachher = client.get(f"/api/alltag/mahlzeiten?bis={heute}&tage=1").json()
    assert nachher["mahlzeiten"][0]["zeit"] == "14:20"
    assert alltag_mahlzeiten.auswertung(2)["tage"][0]["mahlzeiten"][0]["zeit"] == "14:20"

    # Zurücksetzen per Leerstring fällt zurück auf Mitte 13:00
    reset = client.patch(f"/api/alltag/eintrag/{neu['id']}", json={"essen_zeit": ""})
    assert reset.status_code == 200
    wieder = client.get(f"/api/alltag/mahlzeiten?bis={heute}&tage=1").json()
    assert wieder["mahlzeiten"][0]["zeit"] == "13:00"


def test_patch_essen_zeit_ungueltig_gibt_400(client):
    heute = date.today().isoformat()
    gespeichert = alltag_speicher.eintrag_anhaengen({
        "art": "stunde",
        "von": f"{heute}T12:00:00+01:00",
        "bis": f"{heute}T14:00:00+01:00",
        "essen": "Salat",
        "quelle": "tastatur",
    })
    kennung = gespeichert["eintrag"]["id"]
    bad = client.patch(f"/api/alltag/eintrag/{kennung}", json={"essen_zeit": "25:99"})
    assert bad.status_code == 400
