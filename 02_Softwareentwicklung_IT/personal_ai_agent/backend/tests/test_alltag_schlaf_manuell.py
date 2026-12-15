"""Tests für manuelles Nachtragen, Bearbeiten und Löschen von Schlaf (Issue #184)."""
from __future__ import annotations

from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.router import alltag
from app.services import alltag_speicher, werkzeuge


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: [])
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


def test_manuell_schlaf_speichern_ohne_phasen(client):
    res = client.post("/api/alltag/schlaf/manuell", json={
        "datum": "2026-11-26",
        "einschlafen": "23:15",
        "aufwachen": "06:45",
        "notiz": "Uhr lag auf dem Tisch",
    })
    assert res.status_code == 200
    daten = res.json()
    assert daten["ok"] is True
    eintrag = daten["eintrag"]
    assert eintrag["quelle"] == "manuell"
    assert eintrag["phasen"] == []
    assert eintrag["beginn"].startswith("2026-11-25T23:15")
    assert eintrag["ende"].startswith("2026-11-26T06:45")

    tag = client.get("/api/alltag/tag?datum=2026-11-26").json()
    assert tag["ok"] is True
    assert len(tag["schlaf"]) == 1
    b = tag["schlaf"][0]
    assert b["id"] == eintrag["id"]
    assert b["quelle"] == "manuell"
    assert b["phasen_bekannt"] is False
    assert b["schlaf_min"] == 450


def test_manuell_schlaf_patch_und_delete(client):
    erstellt = client.post("/api/alltag/schlaf/manuell", json={
        "beginn": "2026-11-25T23:30:00+01:00",
        "ende": "2026-11-26T06:30:00+01:00",
    }).json()
    kennung = erstellt["eintrag"]["id"]

    # Bearbeiten auf 23:00 - 07:30 (510 Min.)
    patch_res = client.patch(f"/api/alltag/schlaf/{kennung}", json={
        "beginn": "2026-11-25T23:00:00+01:00",
        "ende": "2026-11-26T07:30:00+01:00",
    })
    assert patch_res.status_code == 200
    neu_id = patch_res.json()["eintrag"]["id"]
    assert neu_id != kennung

    tag = client.get("/api/alltag/tag?datum=2026-11-26").json()
    assert len(tag["schlaf"]) == 1
    assert tag["schlaf"][0]["id"] == neu_id
    assert tag["schlaf"][0]["schlaf_min"] == 510

    # Löschen über alte oder neue ID: neue ID entfernt aktiv
    del_res = client.delete(f"/api/alltag/schlaf/{neu_id}")
    assert del_res.status_code == 200
    assert del_res.json()["ok"] is True

    tag_danach = client.get("/api/alltag/tag?datum=2026-11-26").json()
    assert tag_danach["schlaf"] == []


def test_manuell_schlaf_ungueltig_und_404(client):
    bad = client.post("/api/alltag/schlaf/manuell", json={
        "beginn": "2026-11-26T08:00:00+01:00",
        "ende": "2026-11-26T07:00:00+01:00",
    })
    assert bad.status_code == 400

    zu_lang = client.post("/api/alltag/schlaf/manuell", json={
        "beginn": "2026-11-24T08:00:00+01:00",
        "ende": "2026-11-26T08:00:00+01:00",
    })
    assert zu_lang.status_code == 400

    miss_patch = client.patch("/api/alltag/schlaf/unbekannt", json={
        "beginn": "2026-11-25T23:00:00+01:00",
        "ende": "2026-11-26T07:00:00+01:00",
    })
    assert miss_patch.status_code == 404

    miss_del = client.delete("/api/alltag/schlaf/unbekannt")
    assert miss_del.status_code == 404


@pytest.mark.parametrize("uhr", ["2026-12-04T08:00:00+01:00", "2026-12-04T14:00:00+01:00"])
def test_manueller_schlaf_schliesst_tageseintrag_an(client, monkeypatch, uhr):
    """#226: feste Uhr über `alltag._jetzt()` (wie #167), sonst vor 07:15 rot.

    Ein Nachtrag ohne Zeitangabe nimmt die aktuelle Uhrzeit; sie muss nach dem
    Aufwachen (07:15) liegen, damit der Eintrag am Aufwachen ansetzt.
    """
    fest = datetime.fromisoformat(uhr).astimezone()
    monkeypatch.setattr(alltag, "_jetzt", lambda: fest)
    res_s = client.post("/api/alltag/schlaf/manuell", json={
        "beginn": "2026-11-25T23:00:00+01:00",
        "ende": "2026-11-26T07:15:00+01:00",
    })
    assert res_s.status_code == 200
    assert str(alltag_speicher.aufwachzeit_fuer_tag("2026-11-26")).startswith("2026-11-26T07:15")

    res_e = client.post("/api/alltag/eintrag", json={
        "datum": "2026-11-26",
        "text": "Frühstück",
        "quelle": "tastatur",
    })
    assert res_e.status_code == 200
    assert res_e.json()["eintrag"]["von"].startswith("2026-11-26T07:15")


def test_patch_notiz_leeren(client):
    erstellt = client.post("/api/alltag/schlaf/manuell", json={
        "beginn": "2026-11-25T23:00:00+01:00",
        "ende": "2026-11-26T07:00:00+01:00",
        "notiz": "Kurze Notiz",
    })
    assert erstellt.status_code == 200
    kennung = erstellt.json()["eintrag"]["id"]
    assert erstellt.json()["eintrag"]["notiz"] == "Kurze Notiz"

    geleert = client.patch(f"/api/alltag/schlaf/{kennung}", json={"notiz": ""})
    assert geleert.status_code == 200
    assert "notiz" not in geleert.json()["eintrag"]

    tag = client.get("/api/alltag/tag?datum=2026-11-26").json()
    assert len(tag["schlaf"]) == 1
    assert tag["schlaf"][0]["notiz"] is None
