"""Tests: Shuttle-Form im Star-Trek-Stil (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_2d_shuttle_hat_rumpf_und_zwei_gondeln():
    js = _js()
    assert "Star-Trek-Anmutung (#194): runder Rumpf mit zwei Plasma-Gondeln" in js
    assert "[-8.4, 8.4].forEach" in js
    assert "cx.ellipse(0, 0, 12 * g, 4.6 * g" in js


def test_3d_shuttle_hat_gondeln_mit_leuchtspitze():
    js = _js()
    assert "shuttleModell(THREE,true)" in js
    assert "shuttleModell(THREE,false)" in js
    assert "const z = s * 0.82" in js
    assert "[-1.00, -0.035, z, 0.23, 0.24]" in js
    assert "duesenPositionen(hangarModell.kamera, breite)" in js
    assert "emissive: 0x00b8e6" in js


def test_kein_flugzeug_mehr():
    js = _js()
    assert "kein Star-Trek-Nachbau" not in js
