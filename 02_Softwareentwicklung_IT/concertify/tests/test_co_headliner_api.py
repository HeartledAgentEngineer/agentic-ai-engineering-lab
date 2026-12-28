"""
tests/test_co_headliner_api.py
==============================
Endpunkt-Tests fuer /set_co_headliner, /get_support_acts, /add_support_act
und /remove_support_act mit isoliertem BASE_DIR (tmp_path).
"""

import json

import concertify


def _setup_concert_data(monkeypatch, tmp_path, payload):
    monkeypatch.setattr(concertify, "BASE_DIR", tmp_path)
    (tmp_path / "concert_data.json").write_text(json.dumps(payload), encoding="utf-8")
    return concertify.app.test_client()


def test_promote_get_and_demote_co_headliner_via_api(monkeypatch, tmp_path):
    client = _setup_concert_data(monkeypatch, tmp_path, {
        "support_acts": {"Band Alpha": {"2026-11-28": ["Band Beta", "Opener Gamma"]}},
    })

    # Promote Band Beta -> Co-Headliner
    resp = client.post("/set_co_headliner", json={
        "artist": "Band Alpha",
        "date": "2026-11-28",
        "act": "Band Beta",
        "enabled": True,
    })
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True
    assert body["acts"] == ["Opener Gamma"]
    assert body["co_headliners"] == ["Band Beta"]

    # /get_support_acts liefert beide Listen sauber getrennt
    get_resp = client.get("/get_support_acts?artist=Band+Alpha&date=2026-11-28")
    assert get_resp.status_code == 200
    assert get_resp.get_json() == {
        "acts": ["Opener Gamma"],
        "co_headliners": ["Band Beta"],
    }

    # Erneutes /add_support_act fuer bestehenden Co-Headliner dupliziert nicht
    dup = client.post("/add_support_act", json={
        "artist": "Band Alpha",
        "date": "2026-11-28",
        "act": "band beta",
    })
    assert dup.status_code == 200
    assert client.get("/get_support_acts?artist=Band+Alpha&date=2026-11-28").get_json()["acts"] == ["Opener Gamma"]

    # Demote Band Beta -> Support Act
    demote = client.post("/set_co_headliner", json={
        "artist": "Band Alpha",
        "date": "2026-11-28",
        "act": "Band Beta",
        "enabled": False,
    })
    assert demote.status_code == 200
    demote_body = demote.get_json()
    assert demote_body["acts"] == ["Opener Gamma", "Band Beta"]
    assert demote_body["co_headliners"] == []


def test_remove_support_act_also_removes_co_headliner(monkeypatch, tmp_path):
    client = _setup_concert_data(monkeypatch, tmp_path, {
        "co_headliners": {"Band Alpha": {"2026-11-28": ["Band Beta"]}},
    })
    resp = client.post("/remove_support_act", json={
        "artist": "Band Alpha",
        "date": "2026-11-28",
        "act": "Band Beta",
    })
    assert resp.status_code == 200
    get_resp = client.get("/get_support_acts?artist=Band+Alpha&date=2026-11-28")
    assert get_resp.get_json() == {"acts": [], "co_headliners": []}


def test_set_co_headliner_rejects_invalid_requests(monkeypatch, tmp_path):
    client = _setup_concert_data(monkeypatch, tmp_path, {})
    bad = client.post("/set_co_headliner", json={
        "artist": "Band Alpha",
        "date": "2026-11-28",
        "act": "Band Alpha",
        "enabled": True,
    })
    assert bad.status_code == 400
    assert bad.get_json() == {"ok": False, "error": "same as headliner"}
