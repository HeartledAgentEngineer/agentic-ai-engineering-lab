"""Tests: Pultbreite und Flugbahnen im Fenster (#185)."""


def _html():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_pult_ist_so_breit_wie_der_hangar():
    assert "width:100vw" in _html()


def test_flugbahnen_bleiben_im_fenster():
    js = _js()
    assert "b.start = { x: b.x + b.w * 0.01" in js
    assert "b.lande = { x: b.x + b.w * 0.87" in js
