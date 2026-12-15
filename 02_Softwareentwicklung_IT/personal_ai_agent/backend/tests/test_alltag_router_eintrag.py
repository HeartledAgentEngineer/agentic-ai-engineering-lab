"""Alltagsprotokoll S5, Teil 2 (03.11.2026): ``POST /api/alltag/eintrag`` — Satz → Struktur → gespeichert.

Plan S5 „Fertig": Router-Tests mit Attrappe; ohne Schlüssel ehrliche Meldung, nichts gespeichert,
was nicht strukturiert ist (Originalworte werden trotzdem gesichert). Alles erfunden, kein Netz.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import alltag_speicher, alltag_struktur, werkzeuge


class Attrappe:
    def __init__(self, antwort):
        self.antwort = antwort
        self.aufrufe = []

    def chat_completion(self, messages, model, temperature, max_tokens, extra_payload):
        self.aufrufe.append(messages)
        return {"choices": [{"message": {"content": json.dumps(self.antwort)}}], "usage": {"cost": 0.0001}}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: ["Testperson Lena"])
    app = FastAPI()
    app.include_router(alltag.router)
    return TestClient(app)


def _modell(monkeypatch, antwort):
    kasten = Attrappe(antwort)
    monkeypatch.setattr(alltag_struktur, "standard_client", lambda: kasten)
    monkeypatch.setattr(alltag_struktur, "_schluessel", lambda: "test-schluessel")
    return kasten


def test_satz_wird_strukturiert_und_gespeichert(client, monkeypatch):
    kasten = _modell(monkeypatch, {"art": "stunde", "stimmung": 4, "anspannung": 30,
                                   "gefuehle": ["Ärger"], "vorherrschend": "Ärger",
                                   "aktivitaet": "Wäsche mit [PERSON_01]"})
    r = client.post("/api/alltag/eintrag",
                    json={"text": "Wäsche mit Testperson Lena, gut, Anspannung 30, genervt", "quelle": "sprache"})
    daten = r.json()
    assert r.status_code == 200 and daten["ok"] is True, daten
    assert daten["fehlt"] == []
    assert "Testperson" not in json.dumps(kasten.aufrufe, ensure_ascii=False)
    gespeichert = alltag_speicher.eintraege(art="stunde")
    assert len(gespeichert) == 1 and gespeichert[0]["id"] == daten["eintrag"]["id"]
    assert gespeichert[0]["aktivitaet"] == "Wäsche mit Testperson Lena"
    assert gespeichert[0]["quelle"] == "sprache"


def test_schlaf_satz(client, monkeypatch):
    _modell(monkeypatch, {"art": "schlaf", "ereignis": "schlafen"})
    daten = client.post("/api/alltag/eintrag", json={"text": "Ich gehe schlafen"}).json()
    assert daten["ok"] and daten["eintrag"]["ereignis"] == "schlafen"
    assert len(alltag_speicher.eintraege(art="schlaf")) == 1


def test_ohne_schluessel_nur_originalworte(client, monkeypatch):
    monkeypatch.setattr(alltag_struktur, "_schluessel", lambda: "")
    daten = client.post("/api/alltag/eintrag", json={"text": "Gelesen, mittel", "quelle": "tastatur"}).json()
    assert daten["ok"] is False and "Schlüssel" in daten["grund"]
    e = daten["eintrag"]
    assert e["originalworte"] == "Gelesen, mittel" and e.get("stimmung") is None and e.get("aktivitaet") is None
    assert set(daten["fehlt"]) >= {"stimmung", "anspannung", "gefuehle", "aktivitaet"}
    assert [x["originalworte"] for x in alltag_speicher.eintraege(art="stunde")] == ["Gelesen, mittel"]


def test_ohne_namensliste_kein_modellaufruf(client, monkeypatch):
    kasten = _modell(monkeypatch, {"art": "stunde"})
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: None)
    daten = client.post("/api/alltag/eintrag", json={"text": "Kaffee getrunken"}).json()
    assert kasten.aufrufe == []
    assert daten["ok"] is False and "Namensliste" in daten["grund"]
    assert daten["eintrag"]["originalworte"] == "Kaffee getrunken"


def test_unbrauchbare_antwort_sichert_originalworte(client, monkeypatch):
    _modell(monkeypatch, {"art": "essen"})
    daten = client.post("/api/alltag/eintrag", json={"text": "Nudeln gegessen"}).json()
    assert daten["ok"] is False and daten["eintrag"]["originalworte"] == "Nudeln gegessen"


def test_namen_fuer_maskierung_behaelt_umlaute(monkeypatch):
    monkeypatch.setattr(werkzeuge, "_personen_namen_streng", lambda: ["Jürgen Testmüller", None, " "])
    monkeypatch.setattr(werkzeuge, "_kontakt_namen", lambda: ["Jürgen Testmüller", "Zoë Probe"])
    assert werkzeuge.namen_fuer_maskierung() == ["Jürgen Testmüller", "Zoë Probe"]


def test_namen_fuer_maskierung_sperrt_bei_fehler_und_leere(monkeypatch):
    def kaputt():
        raise ValueError("kaputt")
    monkeypatch.setattr(werkzeuge, "_kontakt_namen", lambda: [])
    monkeypatch.setattr(werkzeuge, "_personen_namen_streng", lambda: [])
    assert werkzeuge.namen_fuer_maskierung() is None
    monkeypatch.setattr(werkzeuge, "_personen_namen_streng", kaputt)
    assert werkzeuge.namen_fuer_maskierung() is None


def test_leerer_text_ist_400_und_speichert_nichts(client):
    assert client.post("/api/alltag/eintrag", json={"text": "  "}).status_code == 400
    assert client.post("/api/alltag/eintrag", json=["liste"]).status_code == 400
    assert alltag_speicher.eintraege() == []


def test_router_eintrag_schliesst_an_aufwachzeit_und_vorgaenger_an(client, monkeypatch):
    MEZ = timezone(timedelta(hours=1))
    class MockDatetime(datetime):
        _current = datetime(2026, 11, 3, 10, 0, tzinfo=MEZ)
        @classmethod
        def now(cls, tz=None):
            return cls._current

    monkeypatch.setattr(alltag, "datetime", MockDatetime)

    # Schlafnacht (Aufwachen um 06:45)
    alltag_speicher.schlafnaechte_uebernehmen([{
        "quelle_kennung": "hc-router-1",
        "beginn": "2026-11-02T23:00:00+01:00",
        "ende": "2026-11-03T06:45:00+01:00",
        "phasen": [],
        "quelle": "uhr",
    }])

    # 1. Erster Eintrag heute (um 10:00): schließt an 06:45 an
    _modell(monkeypatch, {"art": "stunde", "aktivitaet": "Frühstück"})
    r1 = client.post("/api/alltag/eintrag", json={"text": "Frühstück gemacht"})
    d1 = r1.json()
    assert d1["ok"] is True
    assert "06:45:00" in d1["eintrag"]["von"]
    assert "10:00:00" in d1["eintrag"]["bis"]

    # 2. Zweiter Eintrag heute (um 14:00): schließt an d1["eintrag"]["bis"] an
    MockDatetime._current = datetime(2026, 11, 3, 14, 0, tzinfo=MEZ)
    _modell(monkeypatch, {"art": "stunde", "aktivitaet": "Büro"})
    r2 = client.post("/api/alltag/eintrag", json={"text": "Im Büro gearbeitet"})
    d2 = r2.json()
    assert d2["ok"] is True
    assert d2["eintrag"]["von"] == d1["eintrag"]["bis"]
    assert "14:00:00" in d2["eintrag"]["bis"]


def test_router_rueckfall_schliesst_auch_an_vorgaenger_an(client, monkeypatch):
    MEZ = timezone(timedelta(hours=1))
    class MockDatetime(datetime):
        _current = datetime(2026, 11, 3, 10, 0, tzinfo=MEZ)
        @classmethod
        def now(cls, tz=None):
            return cls._current

    monkeypatch.setattr(alltag, "datetime", MockDatetime)

    # Erster Eintrag regulär gespeichert um 10:00
    _modell(monkeypatch, {"art": "stunde", "aktivitaet": "Lesen"})
    r1 = client.post("/api/alltag/eintrag", json={"text": "Gelesen"})
    bis1 = r1.json()["eintrag"]["bis"]
    assert "10:00:00" in bis1

    # Zweiter Eintrag um 14:00 ohne Schlüssel (Rückfall auf nur_originalworte)
    MockDatetime._current = datetime(2026, 11, 3, 14, 0, tzinfo=MEZ)
    monkeypatch.setattr(alltag_struktur, "_schluessel", lambda: "")
    r2 = client.post("/api/alltag/eintrag", json={"text": "Spaziert"})
    d2 = r2.json()
    assert d2["ok"] is False  # Ehrlicher Fehler ohne Schlüssel
    assert d2["eintrag"]["originalworte"] == "Spaziert"
    assert d2["eintrag"]["von"] == bis1  # Dennoch lückenlos an Vorgänger (10:00) angeschlossen!
    assert "14:00:00" in d2["eintrag"]["bis"]


def test_router_startzeiten_anschliessen_endpunkt(client):
    r = client.post("/api/alltag/startzeiten-anschliessen")
    assert r.status_code == 200
    daten = r.json()
    assert daten["ok"] is True
    assert "angepasst" in daten
