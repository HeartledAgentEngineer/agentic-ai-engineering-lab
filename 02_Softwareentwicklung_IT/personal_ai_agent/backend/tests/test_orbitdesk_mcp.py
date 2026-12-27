"""Synthetische Tests fuer den OrbitDesk-MCP-Client (/api/mcp, Issue #69)."""
from __future__ import annotations

import json

import httpx
import pytest

from app.services import orbitdesk_mcp as omcp
from app.services import werkzeuge as wz


def _rpc_ok(req_id: str, daten: dict) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {"content": [{"type": "text", "text": json.dumps(daten, ensure_ascii=False)}]},
    }


def _env_setzen(monkeypatch, url="http://100.80.1.2:8765", token="test-token-123"):
    monkeypatch.setenv("ORBITDESK_PC_URL", url)
    monkeypatch.setenv("ORBITDESK_PC_TOKEN", token)


def test_allowlist_sperrt_lokale_werkzeuge_fail_closed(monkeypatch):
    _env_setzen(monkeypatch)
    for verboten in ("orbitdesk_chat_wecken", "orbitdesk_goal_aktualisieren", "shell_exec", ""):
        with pytest.raises(omcp.OrbitDeskMCPFehler) as exc:
            omcp.mcp_aufrufen(verboten, {}, abruf=lambda *a: _rpc_ok("x", {}))
        assert exc.value.code == "nicht_erlaubt"


def test_ssrf_sperre_und_fehlende_konfig(monkeypatch):
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.delenv("ORBITDESK_PC_TOKEN", raising=False)
    with pytest.raises(omcp.OrbitDeskMCPFehler) as exc:
        omcp.leitwarte_abfragen(abruf=lambda *a: _rpc_ok("x", {}))
    assert exc.value.code == "einrichten"

    _env_setzen(monkeypatch, url="https://evil.example.com")
    with pytest.raises(omcp.OrbitDeskMCPFehler) as exc2:
        omcp.leitwarte_abfragen(abruf=lambda *a: _rpc_ok("x", {}))
    assert exc2.value.code == "gesperrt"


def test_sensibles_thema_wird_abgewiesen_und_in_board_gefiltert(monkeypatch):
    _env_setzen(monkeypatch)
    with pytest.raises(omcp.OrbitDeskMCPFehler) as exc:
        omcp.kosten_abfragen("privat-tagebuch", abruf=lambda *a: _rpc_ok("x", {}))
    assert exc.value.code == "sensibel"

    def fake_transport(methode, url, payload):
        assert methode == "POST"
        assert url.endswith("/api/mcp")
        return _rpc_ok(payload["id"], {
            "themen": [
                {"thema": "orbitdesk", "master": "agy", "status": "in_arbeit", "titel": "MCP"},
                {"thema": "privat-gesundheit", "master": "hermes", "status": "in_arbeit", "titel": "Geheim"},
            ],
            "issues": [
                {"nummer": 69, "titel": "MCP", "labels": ["projekt:personal_ai_agent"]},
                {"nummer": 999, "titel": "Privat", "labels": ["projekt:privat"]},
            ],
            "worktrees": [
                {"projekt": "personal_ai_agent", "branch": "feat/a-69"},
                {"projekt": "tagebuch", "branch": "feat/b-1"},
            ],
            "prs": [],
        })

    board = omcp.leitwarte_abfragen(abruf=fake_transport)
    assert len(board["issues"]) == 1 and board["issues"][0]["nummer"] == 69
    assert len(board["worktrees"]) == 1
    geheim = [t for t in board["themen"] if t["thema"] == "privat-gesundheit"][0]
    assert geheim["titel"] == "[Persönliches Thema]"


def test_offline_und_rpc_fehler_sauber_gemeldet(monkeypatch):
    _env_setzen(monkeypatch)

    def offline(*_a):
        raise httpx.ConnectError("offline")

    with pytest.raises(omcp.OrbitDeskMCPFehler) as exc:
        omcp.hinweise_abfragen(abruf=offline)
    assert exc.value.code == "offline"

    def rpc_err(_m, _u, payload):
        return {"jsonrpc": "2.0", "id": payload["id"], "error": {"code": -32000, "message": "Gesperrt"}}

    with pytest.raises(omcp.OrbitDeskMCPFehler) as exc2:
        omcp.hinweise_abfragen(abruf=rpc_err)
    assert exc2.value.code == "rpc_fehler"


def test_orbi_fragen_und_verlauf_ueber_attrappen_transport(monkeypatch):
    _env_setzen(monkeypatch)
    gesendet = []

    def fake_transport(_m, _u, payload):
        gesendet.append(payload)
        name = payload["params"]["name"]
        if name == "orbitdesk_orbi":
            return _rpc_ok(payload["id"], {"antwort": "Plan bereit.", "wartet_auf_bestaetigung": True})
        if name == "orbitdesk_orbi_verlauf":
            return _rpc_ok(payload["id"], {"eintraege": [{"rolle": "user", "text": "Status?"}], "weiter": "m2"})
        return _rpc_ok(payload["id"], {})

    ant = omcp.orbi_fragen("Starte #69", anfrage_id="req-12345678", abruf=fake_transport)
    assert ant["wartet_auf_bestaetigung"] is True
    assert "ja" in omcp.orbi_antwort_text(ant).lower()
    assert gesendet[0]["params"]["arguments"] == {"text": "Starte #69", "anfrage_id": "req-12345678"}

    verl = omcp.orbi_verlauf_laden(nach="m1", limit=10, abruf=fake_transport)
    assert verl["weiter"] == "m2"
    assert gesendet[1]["params"]["arguments"] == {"limit": 10, "nach": "m1"}


def test_chat_und_sprachwerkzeuge_orbitdesk_leitwarte_und_orbi(monkeypatch):
    _env_setzen(monkeypatch)
    monkeypatch.setattr(omcp, "hinweise_abfragen", lambda: {"hinweise": [{"titel": "Codex nahe Limit"}]})
    monkeypatch.setattr(omcp, "orbi_fragen", lambda text, anfrage_id=None: {"antwort": f"Orbi sah: {text}"})

    r1 = wz.ausfuehren("orbitdesk_leitwarte", {"bereich": "hinweise"})
    assert r1.ok is True and "Codex nahe Limit" in r1.text

    r2 = wz.ausfuehren("orbitdesk_orbi", {"text": "Was steht heute an?"})
    assert r2.ok is True and "Orbi sah: Was steht heute an?" in r2.text

    # Bestehende Werkzeuge bleiben unveraendert erhalten
    assert "pc_jobs_status" in wz.REGISTER
    assert "pc_job_delegieren" in wz.REGISTER
