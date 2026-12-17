"""Tests: Orbi kompakter, Wellenform scharf, Schaufenster mini (#194)."""


def _html():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_html()


def test_wellenform_hat_feste_kleine_groesse():
    html = _html()
    assert 'id="wellenform" width="240" height="36"' in html
    assert "#wellenform { flex:0 0 120px; width:120px; height:18px" in html


def test_schaufenster_ist_kompakt():
    html = _html()
    assert "padding:6px 8px; border-radius:9px" in html
    assert "#schaufenster-box .sf-titel { font-size:.74rem" in html


def test_orbi_ueberschriften_kleiner():
    html = _html()
    assert "#orbi .kappe { font-size:.78rem; }" in html
    assert "#orbi .schnell button { font-size:.72rem" in html
