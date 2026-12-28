"""Offline-Tests fuer pc_bridge_service, PC-Werkzeuge und Voice-PC-Routen (21.11.2026)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.services import auftrag_service as auftrag_mod
from app.services import faehigkeiten, pc_bridge_service
from app.services import werkzeuge as wz


def test_ist_lokale_pc_url_ssrf_schutz():
    erlaubt = (
        "http://127.0.0.1:8765",
        "http://localhost:8765",
        "http://192.168.178.20:8765",
        "http://100.80.12.5:8765",
        "https://mein-pc.tailba05b5.ts.net",
    )
    for url in erlaubt:
        assert pc_bridge_service._ist_lokale_pc_url(url) is True, url

    verboten = (
        "",
        "http://8.8.8.8:8765",
        "https://evil.example.com/api",
        "http://0.0.0.0:8765",
        "ftp://127.0.0.1:8765",
        "http://user:pw@127.0.0.1:8765",
        "https://.ts.net",
    )
    for url in verboten:
        assert pc_bridge_service._ist_lokale_pc_url(url) is False, url


def test_pc_jobs_status_lokaler_orbitdesk_ordner_und_sensibel_filter(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.setattr(settings, "auftraege_datei", str(tmp_path / "auftraege.json"))
    monkeypatch.setattr(auftrag_mod.auftrag_service, "_pfad", tmp_path / "auftraege.json")

    (tmp_path / "paare.json").write_text(json.dumps([
        {"thema": "personal-ai-agent", "codex_thread": "11111111-1111-1111-1111-111111111111", "laufend": ".hermes/uebergabe/laufend/personal-ai-agent.md", "aktiv": True},
        {"thema": "privat-tagebuch", "codex_thread": "22222222-2222-2222-2222-222222222222", "laufend": ".hermes/uebergabe/laufend/privat-tagebuch.md", "aktiv": True},
    ]), encoding="utf-8")
    (tmp_path / "themenmodi.json").write_text(json.dumps({
        "version": 2,
        "themen": {
            "personal-ai-agent": {"master": "agy", "worker": "codex", "modell": "gpt-6-luna"},
            "privat-tagebuch": {"master": "hermes", "worker": "hermes", "modell": "deepseek/deepseek-v4.1-flash"},
        },
    }), encoding="utf-8")
    ziele_dir = tmp_path / "ziele"
    ziele_dir.mkdir()
    (ziele_dir / "personal-ai-agent.json").write_text(json.dumps({
        "thema": "personal-ai-agent",
        "revision": 2,
        "titel": "Vollduplex Voice Engine",
        "status": "in_arbeit",
        "laufende_arbeit": "Baut Paket 3",
        "naechster_schritt": "Tests abschließen",
        "wartegrung": None,
    }), encoding="utf-8")
    (ziele_dir / "privat-tagebuch.json").write_text(json.dumps({
        "thema": "privat-tagebuch",
        "revision": 1,
        "titel": "Geheimer Tagebuch-Eintrag",
        "status": "in_arbeit",
        "laufende_arbeit": "Geheime Details",
        "wartegrung": "Streng geheim",
    }), encoding="utf-8")

    daten = pc_bridge_service.pc_jobs_status()
    assert daten["quelle"] == "orbitdesk_lokal"
    by_name = {t["thema"]: t for t in daten["themen"]}
    assert by_name["personal-ai-agent"]["titel"] == "Vollduplex Voice Engine"
    assert by_name["personal-ai-agent"]["master"] == "agy"
    assert by_name["privat-tagebuch"]["sensibel"] is True
    assert by_name["privat-tagebuch"]["titel"] == "[Persönliches Thema]"
    assert "Geheim" not in pc_bridge_service.pc_jobs_text(daten)

    # Filter nach einzelnem Thema
    gefiltert = pc_bridge_service.pc_jobs_status(thema="personal-ai")
    assert len(gefiltert["themen"]) == 1 and gefiltert["themen"][0]["thema"] == "personal-ai-agent"


def test_pc_jobs_status_remote_und_ssrf_block(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATA_DIR", str(tmp_path / "fehlt"))
    monkeypatch.setattr(auftrag_mod.auftrag_service, "_pfad", tmp_path / "auftraege.json")

    monkeypatch.setenv("ORBITDESK_PC_URL", "http://8.8.8.8:8765")
    blockiert = pc_bridge_service.pc_jobs_status(abruf=lambda *a: pytest.fail("Darf bei öffentlicher IP nicht aufrufen"))
    assert "blockiert" in (blockiert["remote_fehler"] or "")

    aufrufe = []

    def fake_abruf(methode, url, payload):
        aufrufe.append((methode, url))
        return {"themen": [{"thema": "orbitdesk", "master": "codex", "worker": "agy", "status": "in_arbeit", "laufende_arbeit": "MCP-Server"}]}

    monkeypatch.setenv("ORBITDESK_PC_URL", "http://127.0.0.1:8765")
    ok = pc_bridge_service.pc_jobs_status(abruf=fake_abruf)
    assert ok["quelle"] == "orbitdesk_remote"
    assert aufrufe == [("GET", "http://127.0.0.1:8765/api/status")]
    assert "orbitdesk" in pc_bridge_service.pc_jobs_text(ok, kurz_fuer_sprache=True)


def test_pc_job_delegieren_prioritaet_und_validierung(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATA_DIR", str(tmp_path / "fehlt"))
    monkeypatch.setattr(auftrag_mod.auftrag_service, "_pfad", tmp_path / "auftraege.json")
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "base_url", "")
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "api_key", "")

    with pytest.raises(ValueError):
        pc_bridge_service.pc_job_delegieren("")
    with pytest.raises(ValueError):
        pc_bridge_service.pc_job_delegieren("Test", ziel_harness="unbekannt")
    with pytest.raises(ValueError):
        pc_bridge_service.pc_job_delegieren("Test", thema="privat-tagebuch")

    # 1. OrbitDesk-Remote
    monkeypatch.setenv("ORBITDESK_PC_URL", "http://127.0.0.1:8765")
    res_remote = pc_bridge_service.pc_job_delegieren(
        "Fixe Test X",
        ziel_harness="codex",
        thema="personal-ai-agent",
        abruf=lambda m, u, p: {"ok": True, "job_id": "rem-42"},
    )
    assert res_remote["quelle"] == "orbitdesk_pc" and res_remote["job_id"] == "rem-42"

    # 2. PC-Hermes-Gateway wenn OrbitDesk ausfällt und Hermes online ist
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "base_url", "http://192.168.1.50:9000")
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "api_key", "k")
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "is_online", lambda: True)
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "sende_auftrag", lambda txt: "Uebergeben")
    res_hermes = pc_bridge_service.pc_job_delegieren("Prüfe CI", ziel_harness="hermes")
    assert res_hermes["quelle"] == "hermes_pc"

    # 3. Auftragsbuch-Fallback wenn offline
    monkeypatch.setattr(pc_bridge_service.hermes_gateway, "is_online", lambda: False)
    res_buch = pc_bridge_service.pc_job_delegieren("Baue Report", ziel_harness="claude", thema="typefree")
    assert res_buch["quelle"] == "auftragsbuch_warteschlange"
    alle = auftrag_mod.auftrag_service.alle()
    assert len(alle) == 1 and alle[0]["kategorie"] == "pc_remote"


def test_pc_werkzeuge_und_routen_geschuetzt(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATA_DIR", str(tmp_path / "fehlt"))
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.setattr(auftrag_mod.auftrag_service, "_pfad", tmp_path / "auftraege.json")

    assert "pc_jobs_status" in wz.REGISTER and "pc_job_delegieren" in wz.REGISTER
    st = wz.REGISTER["pc_jobs_status"].ausfuehren({"erfrischen": True})
    assert st.ok is True
    dl = wz.REGISTER["pc_job_delegieren"].ausfuehren({"auftrag": "Teste Build", "ziel_harness": "codex"})
    assert dl.ok is True and "Auftragsbuch" in dl.text
    assert "Codex" in wz.argument_detail("pc_job_delegieren", {"ziel_harness": "codex", "thema": "typefree"}) or "codex" in wz.argument_detail("pc_job_delegieren", {"ziel_harness": "codex", "thema": "typefree"})

    assert faehigkeiten.stoesst_an_grenze("Was läuft auf meinem PC für Jobs?") is False
    assert faehigkeiten.stoesst_an_grenze("Führe einen git commit und push aus") is True

    from app.main import app
    monkeypatch.setattr(settings, "api_key", "geheim-pc-key")
    c = TestClient(app)
    assert c.get("/api/voice/pc-jobs").status_code == 401
    r_jobs = c.get("/api/voice/pc-jobs", headers={"X-API-Key": "geheim-pc-key"})
    assert r_jobs.status_code == 200 and r_jobs.json()["ok"] is True

    r_del = c.post(
        "/api/voice/pc-delegieren",
        json={"auftrag": "Laufenden PR mergen", "ziel_harness": "codex"},
        headers={"X-API-Key": "geheim-pc-key"},
    )
    assert r_del.status_code == 200 and r_del.json()["ok"] is True
    assert c.post("/api/voice/pc-delegieren", json={"auftrag": ""}, headers={"X-API-Key": "geheim-pc-key"}).status_code == 400


def test_alter_auftrag_und_fehlende_verbindung_gelten_nicht_als_aktueller_stand(tmp_path, monkeypatch):
    """Issue #760: Ein liegengebliebener Eintrag wurde als offener PC-Auftrag gemeldet."""
    from datetime import datetime, timedelta

    alt = (datetime.now().astimezone() - timedelta(days=9)).isoformat(timespec="seconds")
    neu = datetime.now().astimezone().isoformat(timespec="seconds")
    monkeypatch.setenv("ORBITDESK_DATA_DIR", str(tmp_path / "fehlt"))
    monkeypatch.setenv("ORBITDESK_PC_URL", "http://127.0.0.1:8765")
    monkeypatch.setattr(pc_bridge_service.laufende_arbeiten, "alles", lambda: {"arbeiten": []})
    eintraege = [{"id": "alt1", "status": "offen", "erstellt": alt, "auftrag": "Alter Auftrag"}]
    monkeypatch.setattr(auftrag_mod.auftrag_service, "alle", lambda limit: eintraege)

    def weg(*a):
        raise OSError("weg")

    daten = pc_bridge_service.pc_jobs_status(abruf=weg)
    assert (daten["offene_auftraege"], daten["alte_auftraege"]) == ([], 1)
    text = pc_bridge_service.pc_jobs_text(daten)
    assert text.startswith("Keine Verbindung zu OrbitDesk") and "Alter Auftrag" not in text
    assert "kein aktueller Stand" in text
    gesprochen = pc_bridge_service.pc_jobs_text(daten, kurz_fuer_sprache=True)
    assert gesprochen == "Keine Verbindung zu OrbitDesk. Was am PC läuft, ist gerade unbekannt."

    eintraege.append({"id": "neu1", "status": "offen", "erstellt": neu, "auftrag": "Neuer Auftrag"})
    assert "Neuer Auftrag" in pc_bridge_service.pc_jobs_text(pc_bridge_service.pc_jobs_status(abruf=weg))
    monkeypatch.delenv("ORBITDESK_PC_URL")
    assert "nicht eingerichtet" in pc_bridge_service.pc_jobs_text(pc_bridge_service.pc_jobs_status())


def test_werkzeuge_trennen_frueher_und_jetzt():
    """Issue #760: Fragen nach früherer Arbeit gehören ins Archiv, in Chat und Sprache."""
    from app.services import voice_session, werkzeuge as wz

    for name in ("pc_jobs_status", "orbitdesk_leitwarte"):
        assert "allein in archiv_suchen" in wz.REGISTER[name].beschreibung
    assert "quelle=agenten" in wz.REGISTER["archiv_suchen"].beschreibung
    assert "`archiv_suchen`" in voice_session.ORBI_VOICE_SYSTEM_PROMPT
