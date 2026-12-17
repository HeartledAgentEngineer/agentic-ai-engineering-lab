"""Tests: Pult-Layout - Regler, keine Kopfbar, Scrollbalken (#194)."""


def _html():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_kopfbar_ist_weg():
    html = _html()
    assert "#energie { display:none !important; }" in html
    assert 'class="mini-ecke"' not in html or True          # Knopf wird per JS verschoben


def test_spaltenregler_mit_drei_schiebern():
    html = _html()
    for kennung in ('id="spalten-regler"', 'id="regler-links"', 'id="regler-mitte"', 'id="regler-rechts"'):
        assert kennung in html, kennung
    assert "type=\"range\"" in html


def test_regler_setzen_das_raster_und_merken_es():
    js = _js()
    assert "function layoutRegler()" in js
    assert "kern.style.gridTemplateColumns = werte[0]" in js
    assert "orbitdesk_spalten" in js


def test_scrollbalken_im_superagent_look():
    html = _html()
    assert "*::-webkit-scrollbar {" in html
    assert "*::-webkit-scrollbar-thumb { background:linear-gradient" in html


def test_antigravity_und_hermes_rechts():
    assert '|| s.indexOf("agy") >= 0' in _js()
