"""Tests: Schaufenster-Knopf im Projekt-Fokus (#193)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_knopf_im_fokus():
    js = _js()
    assert "Ins Schaufenster (Trockenlauf)" in js
    assert "function schaufensterTrockenlauf()" in js
    assert '"/api/schaufenster"' in js


def test_server_hat_die_route():
    from pathlib import Path
    import master_schalter.mobile_server as ms
    text = Path(ms.__file__).read_text(encoding="utf-8")
    assert '"/api/schaufenster"' in text
    assert "schaufenster_aktion.trockenlauf" in text
    assert "schaufenster_aktion.ziel_setzen" in text
