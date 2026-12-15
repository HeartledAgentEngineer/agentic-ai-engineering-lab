"""Tests für Mitternachts-Nachtrag nach 00:00 für einen vergangenen Zieltag (Issue #171)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.router import alltag
from app.services import alltag_speicher, alltag_struktur, werkzeuge

TZ = timezone(timedelta(hours=1))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: [])
    # Kein externes Sprachmodell in Tests: Strukturierer gibt deterministisch Fallback zurück.
    monkeypatch.setattr(
        alltag_struktur,
        "strukturieren",
        lambda text, *, quelle, jetzt, namen, anschluss_von=None: {
            "ok": True,
            "eintrag": alltag_struktur.nur_originalworte(
                text, quelle, jetzt=jetzt, anschluss_von=anschluss_von
            ),
        },
    )
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


def test_mitternacht_0019_vergangener_tag_ohne_schlaf_landet_am_tagesende(client, monkeypatch):
    monkeypatch.setattr(alltag, "_jetzt", lambda: datetime(2026, 11, 13, 0, 19, tzinfo=TZ))
    res = client.post("/api/alltag/eintrag", json={
        "datum": "2026-11-12",
        "text": "Gelesen vor dem Schlafen",
        "quelle": "tastatur",
    })
    assert res.status_code == 200
    eintrag = res.json()["eintrag"]
    assert eintrag["von"].startswith("2026-11-12T22:59")
    assert eintrag["bis"].startswith("2026-11-12T23:59")


def test_mitternacht_0019_kappt_am_einschlafen_des_zieltags(client, monkeypatch):
    alltag_speicher.schlafnaechte_uebernehmen([{
        "quelle_kennung": "u1",
        "beginn": "2026-11-12T22:40:00+01:00",
        "ende": "2026-11-13T06:30:00+01:00",
        "phasen": [],
    }])
    monkeypatch.setattr(alltag, "_jetzt", lambda: datetime(2026, 11, 13, 0, 19, tzinfo=TZ))
    res = client.post("/api/alltag/eintrag", json={
        "datum": "2026-11-12",
        "text": "Noch Tee getrunken",
        "quelle": "tastatur",
    })
    assert res.status_code == 200
    eintrag = res.json()["eintrag"]
    assert eintrag["von"].startswith("2026-11-12T21:40")
    assert eintrag["bis"].startswith("2026-11-12T22:40")


def test_mitternacht_0019_mit_expliziter_zeit_bleibt_exakt(client, monkeypatch):
    monkeypatch.setattr(alltag, "_jetzt", lambda: datetime(2026, 11, 13, 0, 19, tzinfo=TZ))
    res = client.post("/api/alltag/eintrag", json={
        "datum": "2026-11-12",
        "zeit": "14:30",
        "text": "Spaziergang",
        "quelle": "tastatur",
    })
    assert res.status_code == 200
    eintrag = res.json()["eintrag"]
    assert eintrag["bis"].startswith("2026-11-12T14:30")


def test_mitternacht_0019_fuer_heute_bleibt_bei_aktueller_zeit(client, monkeypatch):
    monkeypatch.setattr(alltag, "_jetzt", lambda: datetime(2026, 11, 13, 0, 19, tzinfo=TZ))
    res = client.post("/api/alltag/eintrag", json={
        "datum": "2026-11-13",
        "text": "Spät wach",
        "quelle": "tastatur",
    })
    assert res.status_code == 200
    eintrag = res.json()["eintrag"]
    assert eintrag["bis"].startswith("2026-11-13T00:19")
