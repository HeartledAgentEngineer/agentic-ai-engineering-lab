"""Tests: Orbi-Gehrin nach Harness waehlbar (#198)."""
from master_schalter import anzeige, orbi_brain


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_harness_profile_sind_hinterlegt():
    for schluessel in ("antigravity", "codex", "hermes"):
        assert schluessel in orbi_brain.BRAIN_PROFILE
    assert orbi_brain.BRAIN_PROFILE["codex"] == ("openai", "gpt-6-sol")


def test_anzeige_nimmt_die_neuen_modi_an():
    for schluessel in ("antigravity", "codex", "hermes"):
        assert schluessel in anzeige.BRAIN_MODI


def test_auswahl_zeigt_die_harness_namen():
    js = _js()
    assert "Antigravity · Gemini" in js
    assert "Codex · gpt-6-sol" in js
    assert "Hermes · DeepSeek" in js
    assert "Automatik (stärkstes frei)" in js
