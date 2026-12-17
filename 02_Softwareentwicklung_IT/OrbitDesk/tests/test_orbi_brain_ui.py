"""Tests: Orbi-Gehrin waehlbar (#198)."""
from pathlib import Path


def _html():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_auswahl_im_orbi_kasten():
    assert 'id="orbi-brain"' in _html()
    assert "for=\"orbi-brain\"" in _html()


def test_auswahl_laedt_und_setzt_das_profil():
    js = _js()
    assert "function orbiBrainLaden()" in js
    assert '"/api/orbi/brain"' in js
    assert "Gemini (Free)" in js and "Codex Luna" in js and "DeepSeek (OpenRouter)" in js


def test_server_hat_get_und_post_route():
    import master_schalter.mobile_server as ms
    text = Path(ms.__file__).read_text(encoding="utf-8")
    assert text.count('"/api/orbi/brain"') >= 2
    assert "anzeige.brain_modus_setzen" in text
    assert "orbi_brain.BRAIN_PROFILE" in text
