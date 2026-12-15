"""Prüfungen für die Bild->Anlass-Rückwärtssuche (12.11.2026).

Synthetisch: temporäre Ereignis-Datei, erfundene Kennungen.

Aufruf:
    cd backend && .venv/Scripts/python -m pytest tests/test_bild_anlaesse.py -q
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services import erzaehl_service


@pytest.fixture()
def ereignis_datei(tmp_path, monkeypatch):
    ziel = tmp_path / "ereignisse.jsonl"
    ziel.write_text(json.dumps({
        "kennung": "E-urlaub", "datum": "2003-10-02", "titel": "Mallorca 2003",
        "datei_kennungen": [111, 222, 333],
    }, ensure_ascii=False) + "\n", encoding="utf-8")
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(ziel))
    return ziel


def test_bild_findet_seinen_anlass(ereignis_datei):
    treffer = erzaehl_service.anlaesse_zu_kennungen(["222"], limit=10)
    assert len(treffer) == 1 and treffer[0]["kennung"] == "E-urlaub"


def test_unbekanntes_bild_hat_keinen_anlass(ereignis_datei):
    assert erzaehl_service.anlaesse_zu_kennungen(["999"], limit=10) == []


def test_route_liefert_anlaesse(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.router import erzaehlen
    ziel = tmp_path / "ereignisse.jsonl"
    ziel.write_text(json.dumps({
        "kennung": "E-a", "datum": "2003-10-02", "titel": "Urlaub",
        "datei_kennungen": [427],
    }, ensure_ascii=False) + "\n", encoding="utf-8")
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(ziel))
    mini = FastAPI()
    mini.include_router(erzaehlen.router)
    client = TestClient(mini)
    antwort = client.get("/api/erzaehlen/bilder/427/anlaesse")
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["ok"] is True and daten["anlaesse"][0]["kennung"] == "E-a"
    leer = client.get("/api/erzaehlen/bilder/999/anlaesse").json()
    assert leer["anlaesse"] == []


def test_route_lehnt_kaputte_kennung_ab(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.router import erzaehlen
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(tmp_path / "leer.jsonl"))
    mini = FastAPI()
    mini.include_router(erzaehlen.router)
    client = TestClient(mini)
    assert client.get("/api/erzaehlen/bilder/" + "9" * 40 + "/anlaesse").status_code == 400
