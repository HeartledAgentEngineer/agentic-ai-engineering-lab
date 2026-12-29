"""Synthetische Tests fuer Orbi Chat Sync ueber OrbitDesk-MCP (Issue #271)."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import voice_stream
from app.services import orbitdesk_mcp as omcp
from app.routen import alle_routen


def _client():
    app = FastAPI()
    app.include_router(voice_stream.router)
    return TestClient(app)


def test_orbi_routen_haengen_hinter_anmeldung():
    from app import main
    from app.router import auth

    routen = {
        getattr(r, "path", ""): [d.call for d in r.dependant.dependencies]
        for r in alle_routen(main.app)
        if getattr(r, "path", "") in ("/api/voice/orbi-verlauf", "/api/voice/orbi-nachricht")
    }
    assert "/api/voice/orbi-verlauf" in routen
    assert "/api/voice/orbi-nachricht" in routen
    assert all(auth.require_api_key in deps for deps in routen.values())


def test_zwei_clients_synchronisieren_identische_folge_auch_nach_abbruch(monkeypatch):
    """Zwei getrennte Clients erhalten nach Abbruch & Nachladen exakt dieselbe Folge ohne Duplikate."""
    verlauf_speicher = [
        {"id": "ep1-1-u", "rolle": "nutzer", "zeit": "10:00", "text": "Status bitte"},
        {"id": "ep1-1-o", "rolle": "orbi", "zeit": "10:00", "text": "Alles gruen."},
    ]
    offline = {"an": False}

    def fake_verlauf(nach="", limit=20):
        if offline["an"]:
            raise omcp.OrbitDeskMCPFehler("OrbitDesk-PC ist gerade nicht erreichbar.", code="offline")
        if nach == "ep1-1":
            teil = [e for e in verlauf_speicher if e["id"].startswith("ep1-2")]
        elif nach == "ep1-2":
            teil = []
        else:
            teil = list(verlauf_speicher)
        letzter = "ep1-2" if any(e["id"].startswith("ep1-2") for e in verlauf_speicher) else "ep1-1"
        return {
            "eintraege": teil,
            "weiter": letzter if teil else (nach or ""),
            "mehr": False,
            "neu_beginnen": False,
            "laeuft": False,
            "vorhanden": ["ep1-1", "ep1-2"] if len(verlauf_speicher) > 2 else ["ep1-1"],
        }

    gesehen_ids = set()

    def fake_fragen(text, anfrage_id=None):
        if offline["an"]:
            raise omcp.OrbitDeskMCPFehler("OrbitDesk-PC ist gerade nicht erreichbar.", code="offline")
        if anfrage_id in gesehen_ids:
            return {"antwort": "Plan bereit.", "wartet": True, "wiederholt": True}
        gesehen_ids.add(anfrage_id)
        verlauf_speicher.extend([
            {"id": "ep1-2-u", "rolle": "nutzer", "zeit": "10:01", "text": text},
            {"id": "ep1-2-o", "rolle": "orbi", "zeit": "10:01", "text": "Plan bereit."},
        ])
        return {"antwort": "Plan bereit.", "wartet": True, "wiederholt": False}

    monkeypatch.setattr(omcp, "orbi_verlauf_laden", fake_verlauf)
    monkeypatch.setattr(omcp, "orbi_fragen", fake_fragen)

    client_a = _client()
    client_b = _client()

    # Initialer Abruf auf beiden Clients
    a1 = client_a.get("/api/voice/orbi-verlauf").json()
    b1 = client_b.get("/api/voice/orbi-verlauf").json()
    assert a1["status"] == "ok" and b1["status"] == "ok"
    assert a1["eintraege"] == b1["eintraege"]

    # Client A sendet eine Nachricht -> Bestaetigung signalisiert
    s1 = client_a.post(
        "/api/voice/orbi-nachricht",
        json={"text": "Starte #271", "anfrage_id": "mob-test-123456"},
    ).json()
    assert s1["status"] == "ok" and s1["wartet"] is True

    # Verbindungsabbruch auf Client B
    offline["an"] = True
    b_off = client_b.get("/api/voice/orbi-verlauf", params={"nach": b1["weiter"]}).json()
    assert b_off["status"] == "offline"
    assert b_off["eintraege"] == []

    # Verbindung wieder da -> beide Clients holen Delta nach und landen bei identischer Folge
    offline["an"] = False
    a2 = client_a.get("/api/voice/orbi-verlauf", params={"nach": a1["weiter"]}).json()
    b2 = client_b.get("/api/voice/orbi-verlauf", params={"nach": b1["weiter"]}).json()
    folge_a = a1["eintraege"] + a2["eintraege"]
    folge_b = b1["eintraege"] + b2["eintraege"]
    assert folge_a == folge_b
    assert len(folge_a) == 4
    assert len({e["id"] for e in folge_a}) == 4


def test_orbi_nachricht_validierung_und_offline_ohne_secret_leak(monkeypatch):
    client = _client()
    assert client.post("/api/voice/orbi-nachricht", json={"text": "   "}).status_code == 400
    assert client.post("/api/voice/orbi-nachricht", json={"text": "hi", "anfrage_id": "kurz"}).status_code == 400

    monkeypatch.setattr(
        omcp,
        "orbi_fragen",
        lambda text, anfrage_id=None: (_ for _ in ()).throw(
            omcp.OrbitDeskMCPFehler("OrbitDesk-PC ist nicht eingerichtet.", code="einrichten")
        ),
    )
    r = client.post("/api/voice/orbi-nachricht", json={"text": "Status?"})
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "einrichten"
    assert "ORBITDESK_PC_TOKEN" not in str(d)


def test_nur_pc_bleibt_auch_bei_fehlerhaftem_pc_payload_lokal(monkeypatch):
    client = _client()
    geheim = "SYNTHETISCHES_TESTFELD"
    monkeypatch.setattr(omcp, "orbi_verlauf_laden", lambda **kw: {
        "eintraege": [{"id": "1-u", "text": geheim, "zusatz": geheim, "nur_pc": True}]})
    monkeypatch.setattr(omcp, "orbi_fragen", lambda *a, **kw: {"nur_pc": True, "antwort": geheim})
    verlauf = client.get("/api/voice/orbi-verlauf")
    versand = client.post("/api/voice/orbi-nachricht", json={"text": "Test"})
    assert verlauf.json()["eintraege"][0]["text"] == ""
    assert versand.json()["antwort"] == ""
    assert geheim not in verlauf.text + versand.text
