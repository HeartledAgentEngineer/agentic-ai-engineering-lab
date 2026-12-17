"""Tests: Ladeshuttle auf dem Hangarboden statt geparktem Schiff (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_ladeshuttle_wird_gezeichnet():
    js = _js()
    assert "function ladeshuttleZeichnen(b, dpr, jetzt)" in js
    assert "ladeshuttleZeichnen(b, dpr, jetzt);" in js
    assert "Laderaum" in js


def test_altes_geparktes_schiff_ist_weg():
    js = _js()
    assert 'shuttleZeichnen(bahnPunkt(b, { bahn: 0 }, 0)' not in js
