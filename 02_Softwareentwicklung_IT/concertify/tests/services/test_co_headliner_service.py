"""
tests/services/test_co_headliner_service.py
===========================================
Tests fuer die reine Co-Headliner- / Doppel-Headliner-Logik (ohne Datei-IO).
"""

from services.co_headliner_service import (
    get_co_headliners,
    remove_co_headliner,
    set_co_headliner,
)


def test_promote_moves_support_act_to_co_headliners():
    cd = {"support_acts": {"Band Alpha": {"2026-11-28": ["Band Beta", "Opener Gamma"]}}}
    ok, err = set_co_headliner(cd, "Band Alpha", "2026-11-28", "Band Beta", enabled=True)
    assert ok is True
    assert err is None
    assert get_co_headliners(cd, "Band Alpha", "2026-11-28") == ["Band Beta"]
    assert cd["support_acts"]["Band Alpha"]["2026-11-28"] == ["Opener Gamma"]


def test_promote_is_case_insensitive_and_idempotent():
    cd = {"support_acts": {"Band Alpha": {"2026-11-28": ["Band Beta"]}}}
    ok1, _ = set_co_headliner(cd, "Band Alpha", "2026-11-28", "Band Beta", enabled=True)
    ok2, _ = set_co_headliner(cd, "Band Alpha", "2026-11-28", "band beta", enabled=True)
    assert ok1 is True and ok2 is True
    assert get_co_headliners(cd, "Band Alpha", "2026-11-28") == ["Band Beta"]
    assert "Band Alpha" not in cd.get("support_acts", {})


def test_demote_moves_co_headliner_back_to_support_acts():
    cd = {"co_headliners": {"Band Alpha": {"2026-11-28": ["Band Beta"]}}}
    ok, err = set_co_headliner(cd, "Band Alpha", "2026-11-28", "Band Beta", enabled=False)
    assert ok is True
    assert err is None
    assert get_co_headliners(cd, "Band Alpha", "2026-11-28") == []
    assert "Band Alpha" not in cd.get("co_headliners", {})
    assert cd["support_acts"]["Band Alpha"]["2026-11-28"] == ["Band Beta"]


def test_rejects_missing_fields_and_main_headliner_self():
    cd = {}
    assert set_co_headliner(cd, "", "2026-11-28", "Band Beta", enabled=True) == (False, "missing fields")
    assert set_co_headliner(cd, "Band Alpha", "2026-11-28", "band alpha", enabled=True) == (False, "same as headliner")


def test_remove_co_headliner_cleans_empty_dicts():
    cd = {"co_headliners": {"Band Alpha": {"2026-11-28": ["Band Beta"]}}}
    assert remove_co_headliner(cd, "Band Alpha", "2026-11-28", "band beta") is True
    assert get_co_headliners(cd, "Band Alpha", "2026-11-28") == []
    assert cd["co_headliners"] == {}
    assert remove_co_headliner(cd, "Band Alpha", "2026-11-28", "Band Beta") is False
