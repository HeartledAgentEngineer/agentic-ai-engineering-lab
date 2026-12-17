"""Tests: Shuttle zeigt mit dem Triebwerk nach hinten (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_2d_triebwerk_leuchtet_hinten():
    js = _js()
    assert "cx.ellipse(-13.2 * g, gy * g" in js
    assert "cx.ellipse(0.4 * g, gy * g" not in js


def test_3d_triebwerk_leuchtet_hinten():
    js = _js()
    assert "spitze.position.set(-0.105, gy, 0)" in js
    assert "spitze.position.set(0.045, gy, 0)" not in js
