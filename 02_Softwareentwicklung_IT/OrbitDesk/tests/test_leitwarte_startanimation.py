"""Tests: Startanimation des Ladeshuttles (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_animation_haengt_an_neuem_shuttle():
    js = _js()
    assert "!ersterBau && !bekannt.has(n.name)" in js
    assert "n.startZeit = alt.startZeit" in js
    assert "startFrei = n.startZeit + 2200" in js
    assert "prefers-reduced-motion: reduce" in js


def test_heck_schwebt_und_wird_mit_entfernung_kleiner():
    js = _js()
    assert "function shuttleHeck(" in js
    assert "heckDetails(cx, nah)" in js
    assert "breite / (1 + (breite / ende - 1) * distanz)" in js
    assert "schatten(1 - weich(t * 3))" in js
    assert "1 + 0.45 * ladep" not in js
