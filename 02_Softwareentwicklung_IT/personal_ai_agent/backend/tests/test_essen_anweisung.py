"""Mahlzeit per Sprache anpassen (15.11.2026, Sebastians Wunsch)."""
from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import alltag_speicher, essen_anweisung


class AttrappenClient:
    def __init__(self, inhalt: str = None, fehler: Exception = None):
        self.inhalt = inhalt
        self.fehler = fehler

    def chat_completion(self, nachrichten, **kwargs):
        if self.fehler:
            raise self.fehler
        return {"choices": [{"message": {"content": self.inhalt}}], "usage": {"cost": 0.0002}}


def test_anwenden_text_aendern():
    client = AttrappenClient(json.dumps({"essen": "Vollkornbrötchen", "kalorien": None, "loeschen": False}))
    erg = essen_anweisung.anwenden({"text": "Brötchen", "kalorien": 250}, "nenn es Vollkornbrötchen", client=client)
    assert erg["ok"] is True and erg["neu"] == {"essen": "Vollkornbrötchen"} and erg["loeschen"] is False


def test_anwenden_kalorien_setzen():
    client = AttrappenClient(json.dumps({"essen": None, "kalorien": 300, "loeschen": False}))
    erg = essen_anweisung.anwenden({"text": "Nudeln"}, "das waren 300 Kalorien", client=client)
    assert erg["ok"] is True and erg["neu"] == {"kalorien": 300}


def test_anwenden_loeschen():
    client = AttrappenClient(json.dumps({"essen": None, "kalorien": None, "loeschen": True}))
    erg = essen_anweisung.anwenden({"text": "Brötchen"}, "die Mahlzeit bitte löschen", client=client)
    assert erg["ok"] is True and erg["loeschen"] is True


def test_anwenden_nichts_eindeutig():
    client = AttrappenClient(json.dumps({"essen": None, "kalorien": None, "loeschen": False}))
    erg = essen_anweisung.anwenden({"text": "Brötchen"}, "hmm", client=client)
    assert erg["ok"] is False


def test_anwenden_unlesbare_antwort():
    client = AttrappenClient("Klar doch!")
    erg = essen_anweisung.anwenden({"text": "Brötchen"}, "ändere was", client=client)
    assert erg["ok"] is False and "nicht lesbar" in erg["grund"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


def _mahlzeit(tmp_path, zeit: str, was: str) -> str:
    heute = date.today().isoformat()
    zeile = {"id": f"mahl-{zeit}", "art": "stunde",
             "erfasst_um": f"{heute}T{zeit}:00+01:00", "von": f"{heute}T{zeit}:00+01:00",
             "bis": f"{heute}T{zeit}:30+01:00", "essen": was, "quelle": "test"}
    with open(tmp_path / "eintraege.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=False) + "\n")
    return zeile["id"]


def test_route_aendert_text(client, tmp_path, monkeypatch):
    kennung = _mahlzeit(tmp_path, "12:00", "Brötchen")
    monkeypatch.setattr(essen_anweisung, "anwenden",
                        lambda m, a, **k: {"ok": True, "neu": {"essen": "Vollkornbrötchen"}, "loeschen": False,
                                           "modell": "test", "kosten_usd": 0.0002})
    daten = client.post("/api/alltag/essen/anweisung", json={"id": kennung, "text": "nenn es Vollkorn"}).json()
    assert daten["ok"] is True
    assert daten["eintrag"]["essen"] == "Vollkornbrötchen"


def test_route_loescht(client, tmp_path, monkeypatch):
    kennung = _mahlzeit(tmp_path, "12:00", "Brötchen")
    monkeypatch.setattr(essen_anweisung, "anwenden",
                        lambda m, a, **k: {"ok": True, "neu": {}, "loeschen": True, "modell": "test"})
    daten = client.post("/api/alltag/essen/anweisung", json={"id": kennung, "text": "löschen"}).json()
    assert daten["ok"] is True and daten["geloescht"] is True
    assert not [e for e in alltag_speicher.eintraege(art="stunde") if e.get("essen") == "Brötchen"]


def test_route_unbekannte_kennung_404(client):
    res = client.post("/api/alltag/essen/anweisung", json={"id": "gibts-nicht", "text": "löschen"})
    assert res.status_code == 404


def test_route_ohne_felder_400(client):
    res = client.post("/api/alltag/essen/anweisung", json={"id": "", "text": ""})
    assert res.status_code == 400
