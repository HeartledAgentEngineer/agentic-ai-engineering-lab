"""Tests: keine waagerechte Spiegelung mehr, Schweif hinter dem Shuttle (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_nase_zeigt_in_flugrichtung_ohne_waagerechte_spiegelung():
    js = _js()
    assert "cx.scale(-1, 1)" not in js
    assert "cx.scale(1, -1)" in js
    assert "cx.rotate(winkel - Math.PI)" not in js


def test_schweif_reicht_bis_zum_shuttle():
    js = _js()
    assert "var bis = Math.min(s.fort, 0.995)" in js
