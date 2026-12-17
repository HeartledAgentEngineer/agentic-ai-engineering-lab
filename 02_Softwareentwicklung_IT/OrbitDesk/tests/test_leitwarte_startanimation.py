"""Tests: Startanimation des Ladeshuttles (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_animation_haengt_an_neuem_shuttle():
    js = _js()
    assert "var ladestart = 0;" in js
    assert "if (!alt && !ersterBau) { ladestart =" in js


def test_ladeshuttle_waechst_und_hebt_ab():
    js = _js()
    assert 'var sk = 1 + 0.45 * ladep, lift = 46 * ladep * ladep;' in js
    assert "cx.globalAlpha = 1 - 0.9 * ladep;" in js
