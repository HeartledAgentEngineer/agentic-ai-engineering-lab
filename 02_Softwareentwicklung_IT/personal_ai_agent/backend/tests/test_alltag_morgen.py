"""Tests für Morgen-Erkenntnis (1/3): GET /api/alltag/morgen (Issue #168)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.router import alltag
from app.services import alltag_auswertung as aw
from app.services import alltag_speicher, statsfm_service, werkzeuge


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: [])
    monkeypatch.setattr(statsfm_service, "benutzer_laden", lambda: "")
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


def _uhr_nacht(vortag: str, aufwachtag: str, ein: str = "23:00", auf: str = "06:30") -> dict:
    return {
        "quelle_kennung": f"u-{aufwachtag}",
        "beginn": f"{vortag}T{ein}:00+01:00",
        "ende": f"{aufwachtag}T{auf}:00+01:00",
        "phasen": [],
    }


def test_morgen_leer_wenn_letzte_nacht_fehlt(client):
    res = client.get("/api/alltag/morgen?datum=2026-11-26")
    assert res.status_code == 200
    daten = res.json()
    assert daten["ok"] is True
    assert daten["vorhanden"] is False
    assert daten["saetze"] == []
    assert daten["text"] == ""


def test_morgen_ungueltiges_datum_gibt_400(client):
    assert client.get("/api/alltag/morgen?datum=heute").status_code == 400


def test_morgen_liefert_vergleich_und_maximal_zwei_verknuepfungen(client):
    # 4 Vergleichsnächte mit je 7h30 (23:00 -> 06:30) und niedriger Abend-Anspannung (20)
    naechte = [
        _uhr_nacht("2026-11-20", "2026-11-21", "23:00", "06:30"),
        _uhr_nacht("2026-11-21", "2026-11-22", "23:00", "06:30"),
        _uhr_nacht("2026-11-22", "2026-11-23", "23:00", "06:30"),
        _uhr_nacht("2026-11-23", "2026-11-24", "23:00", "06:30"),
        # 2 kurze Nächte in Folge, zweite deutlich kürzer & nach Mitternacht eingeschlafen (01:00 -> 06:00 = 5h)
        _uhr_nacht("2026-11-24", "2026-11-25", "23:15", "05:30"),
        _uhr_nacht("2026-11-26", "2026-11-26", "01:00", "06:00"),
    ]
    alltag_speicher.schlafnaechte_uebernehmen(naechte)

    for tag in ("2026-11-21", "2026-11-22", "2026-11-23", "2026-11-24"):
        alltag_speicher.eintrag_anhaengen({
            "art": "stunde",
            "von": f"{tag}T19:00:00+01:00",
            "bis": f"{tag}T20:00:00+01:00",
            "anspannung": 20,
            "aktivitaet": "Testabend mit Lena",
            "quelle": "tastatur",
        })
    # Gestern Abend (25.11.) hohe Anspannung (75)
    alltag_speicher.eintrag_anhaengen({
        "art": "stunde",
        "von": "2026-11-25T19:30:00+01:00",
        "bis": "2026-11-25T20:30:00+01:00",
        "anspannung": 75,
        "aktivitaet": "Stressiges Projekt mit Lena",
        "quelle": "tastatur",
    })

    res = client.get("/api/alltag/morgen?datum=2026-11-26")
    assert res.status_code == 200
    daten = res.json()
    assert daten["ok"] is True
    assert daten["vorhanden"] is True
    assert 1 <= len(daten["saetze"]) <= 3
    assert len(daten["saetze"]) == 3  # 1 Kernsatz + max 2 Verknüpfungen
    assert "Letzte Nacht:" in daten["saetze"][0]
    assert "Lena" not in daten["text"]  # keine Klarnamen


def test_morgen_ohne_vergleich_trotzdem_ein_satz_und_abendmusik_ohne_titel():
    naechte = [
        {"art": "schlafnacht", "beginn": "2026-11-25T23:10:00+01:00", "ende": "2026-11-26T06:40:00+01:00", "phasen": []},
    ]
    erg = aw.morgen_erkenntnis(
        naechte,
        [],
        "2026-11-26",
        abend_musik={"mit_musik": True, "abend_min": 42, "beim_einschlafen": True},
    )
    assert erg["vorhanden"] is True
    assert len(erg["saetze"]) == 2
    assert "23:10–06:40" in erg["saetze"][0]
    assert "42 Min." in erg["saetze"][1]
    assert "direkt beim Einschlafen" in erg["saetze"][1]


def test_morgen_abendmusik_opt_in_end_to_end(client, monkeypatch):
    alltag_speicher.schlafnaechte_uebernehmen([
        _uhr_nacht("2026-11-25", "2026-11-26", "23:00", "06:30"),
    ])
    monkeypatch.setattr(statsfm_service, "benutzer_laden", lambda: "testnutzer")
    monkeypatch.setattr(
        statsfm_service,
        "streams_im_zeitraum",
        lambda after_ms, before_ms, benutzer=None, **kw: {
            "ok": True,
            "streams": [
                {
                    "ende": datetime(2026, 11, 25, 22, 50, tzinfo=timezone(timedelta(hours=1))),
                    "minuten": 35.0,
                    "track": "Geheimer Track Name",
                }
            ],
        },
    )
    res = client.get("/api/alltag/morgen?datum=2026-11-26")
    assert res.status_code == 200
    daten = res.json()
    assert daten["ok"] is True
    assert daten["vorhanden"] is True
    assert any("Abendmusik (35 Min.)" in s for s in daten["saetze"])
    assert "Geheimer Track Name" not in daten["text"]


def test_morgen_geteilte_nacht_abendmusik_nimmt_ersten_beginn(client, monkeypatch):
    # Geteilte Nacht: Teil 1 (22:00-23:30) + Wachlücke (>3h) + Teil 2 (03:00-06:30)
    alltag_speicher.schlafnaechte_uebernehmen([
        {
            "quelle_kennung": "u-teil1",
            "beginn": "2026-11-25T22:00:00+01:00",
            "ende": "2026-11-25T23:30:00+01:00",
            "phasen": [],
        },
        {
            "quelle_kennung": "u-teil2",
            "beginn": "2026-11-26T03:00:00+01:00",
            "ende": "2026-11-26T06:30:00+01:00",
            "phasen": [],
        },
    ])
    monkeypatch.setattr(statsfm_service, "benutzer_laden", lambda: "testnutzer")
    monkeypatch.setattr(
        statsfm_service,
        "streams_im_zeitraum",
        lambda after_ms, before_ms, benutzer=None, **kw: {
            "ok": True,
            "streams": [
                # Musik vor Teil 1 (21:45) zaehlt; Musik in Wachluecke (01:30) danach nicht
                {"ende": datetime(2026, 11, 25, 21, 45, tzinfo=timezone(timedelta(hours=1))), "minuten": 20.0},
                {"ende": datetime(2026, 11, 26, 1, 30, tzinfo=timezone(timedelta(hours=1))), "minuten": 40.0},
            ],
        },
    )
    res = client.get("/api/alltag/morgen?datum=2026-11-26")
    assert res.status_code == 200
    daten = res.json()
    assert daten["ok"] is True
    assert daten["vorhanden"] is True
    assert any("Abendmusik (20 Min.)" in s for s in daten["saetze"])
    assert not any("40 Min." in s for s in daten["saetze"])
