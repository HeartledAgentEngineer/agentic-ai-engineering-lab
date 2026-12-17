"""Tests: stehende Schreibtische sind keine Shuttles (#176)."""


def test_detached_arbeitsbaeume_bleiben_aus_dem_orbit():
    from master_schalter import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert 'w.branch === "main" || w.branch === "detached"' in js
