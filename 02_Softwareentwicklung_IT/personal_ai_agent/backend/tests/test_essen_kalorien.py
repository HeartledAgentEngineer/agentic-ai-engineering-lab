"""Kalorienschätzer (13.11.2026, Sebastians Wunsch) — nur erfundene Testdaten.

Der Modellaufruf wird durch eine Attrappe ersetzt; nichts geht nach außen.
"""
from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import essen_kalorien


class AttrappenClient:
    """Ein einspielbarer Client, der eine feste JSON-Antwort liefert."""

    def __init__(self, inhalt: str = None, fehler: Exception = None):
        self.inhalt = inhalt
        self.fehler = fehler
        self.aufrufe = []

    def chat_completion(self, nachrichten, **kwargs):
        self.aufrufe.append((nachrichten, kwargs))
        if self.fehler:
            raise self.fehler
        return {"choices": [{"message": {"content": self.inhalt}}],
                "usage": {"cost": 0.000123}}


def test_schaetzen_mappt_kcal_in_reihenfolge():
    client = AttrappenClient(json.dumps({"posten": [{"kcal": 250}, {"kcal": 90}]}))
    ergebnis = essen_kalorien.schaetzen(["Brötchen mit Käse", "Kaffee"], client=client)
    assert ergebnis["ok"] is True
    assert [(s["text"], s["kcal"]) for s in ergebnis["schaetzungen"]] == [
        ("Brötchen mit Käse", 250), ("Kaffee", 90)]
    assert ergebnis["kosten_usd"] == 0.000123
    assert "Schätzung" in ergebnis["hinweis"]


def test_schaetzen_unlesbare_antwort_ist_ehrlich():
    client = AttrappenClient("Ich schätze mal so 300 Kalorien.")
    ergebnis = essen_kalorien.schaetzen(["Brötchen"], client=client)
    assert ergebnis["ok"] is False
    assert "nicht lesbar" in ergebnis["grund"]


def test_schaetzen_fehlende_posten_werden_none():
    client = AttrappenClient(json.dumps({"posten": [{"kcal": 250}]}))
    ergebnis = essen_kalorien.schaetzen(["Brötchen", "Kaffee"], client=client)
    assert ergebnis["ok"] is True
    assert ergebnis["schaetzungen"][0]["kcal"] == 250
    assert ergebnis["schaetzungen"][1]["kcal"] is None


def test_schaetzen_unsinnige_kcal_werden_none():
    client = AttrappenClient(json.dumps({"posten": [{"kcal": -5}, {"kcal": "viel"}, {"kcal": 9000}]}))
    ergebnis = essen_kalorien.schaetzen(["A", "B", "C"], client=client)
    assert [s["kcal"] for s in ergebnis["schaetzungen"]] == [None, None, None]


def test_schaetzen_leere_liste():
    ergebnis = essen_kalorien.schaetzen([])
    assert ergebnis["ok"] is False


def test_schaetzen_netzfehler_ist_ehrlich():
    import httpx
    client = AttrappenClient(fehler=httpx.ConnectError("kein Netz"))
    ergebnis = essen_kalorien.schaetzen(["Brötchen"], client=client)
    assert ergebnis["ok"] is False
    assert "nicht erreichbar" in ergebnis["grund"]


# ── Route ─────────────────────────────────────────────────────────────────

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


def _mahlzeit_zeile(tmp_path, zeit: str, was: str):
    heute = date.today().isoformat()
    zeile = {"id": f"test-{zeit}-{was}", "art": "stunde",
             "erfasst_um": f"{heute}T{zeit}:00+01:00", "von": f"{heute}T{zeit}:00+01:00",
             "bis": f"{heute}T{zeit}:30+01:00", "essen": was, "quelle": "test"}
    with open(tmp_path / "eintraege.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=False) + "\n")


def test_route_kalorien_summiert_je_tag(client, tmp_path, monkeypatch):
    _mahlzeit_zeile(tmp_path, "08:00", "Brötchen")
    _mahlzeit_zeile(tmp_path, "12:30", "Nudeln")
    monkeypatch.setattr(essen_kalorien, "schaetzen",
                        lambda texte, **k: {"ok": True, "schaetzungen": [
                            {"text": t, "kcal": 300 if t == "Brötchen" else 600} for t in texte],
                            "hinweis": "Grobe Schätzung — keine medizinische Angabe.",
                            "modell": "test", "kosten_usd": 0.0001})
    daten = client.post("/api/alltag/essen/kalorien?tage=1").json()
    assert daten["ok"] is True
    tag = daten["tage"][0]
    assert tag["gesamt_kcal"] == 900
    assert [p["kcal"] for p in tag["posten"]] == [300, 600]
    assert daten["summe_kcal"] == 900


def test_route_kalorien_ohne_mahlzeiten_ist_ehrlich(client):
    daten = client.post("/api/alltag/essen/kalorien?tage=1").json()
    assert daten["ok"] is False
    assert "keine Mahlzeiten" in daten["grund"]


def test_route_kalorien_modellfehler_wird_durchgereicht(client, tmp_path, monkeypatch):
    _mahlzeit_zeile(tmp_path, "08:00", "Brötchen")
    monkeypatch.setattr(essen_kalorien, "schaetzen",
                        lambda texte, **k: {"ok": False, "grund": "Kein OpenRouter-Schlüssel eingerichtet — es wurde nichts angefragt."})
    daten = client.post("/api/alltag/essen/kalorien?tage=1").json()
    assert daten["ok"] is False
    assert "Schlüssel" in daten["grund"]


def test_fehlende_schaetzen_schaetzt_nur_ohne_kalorien(client, tmp_path, monkeypatch):
    """Automatik (15.11.2026): nur Mahlzeiten OHNE Kalorien werden geschaetzt und
    als neue Fassung gespeichert — nichts wird ueberschrieben."""
    _mahlzeit_zeile(tmp_path, "08:00", "Kaffee")
    _mahlzeit_zeile(tmp_path, "12:30", "Nudeln")
    # Eine davon hat schon Kalorien (neue Fassung mit kalorien-Feld)
    from app.services import alltag_speicher
    treffer = [e for e in alltag_speicher.eintraege(art="stunde") if e.get("essen") == "Kaffee"]
    alltag_speicher.korrigieren(treffer[0]["id"], {"kalorien": 90})
    gerufen = []
    def attrappe(texte, **k):
        gerufen.append(list(texte))
        return {"ok": True, "schaetzungen": [{"text": x, "kcal": 600} for x in texte],
                "modell": "test", "kosten_usd": 0.0001, "hinweis": "Grobe Schätzung — keine medizinische Angabe."}
    monkeypatch.setattr(essen_kalorien, "schaetzen", attrappe)
    daten = client.post("/api/alltag/essen/schaetzen?tage=1").json()
    assert daten["ok"] is True and daten["geschaetzt"] == 1
    assert gerufen == [["Nudeln"]]  # Kaffee war ausgenommen
    nachher = [e for e in alltag_speicher.eintraege(art="stunde") if e.get("essen") == "Nudeln"]
    assert nachher and nachher[0].get("kalorien") == 600


def test_fehlende_schaetzen_ohne_offene(client, tmp_path, monkeypatch):
    daten = client.post("/api/alltag/essen/schaetzen?tage=1").json()
    assert daten["ok"] is True and daten["geschaetzt"] == 0
