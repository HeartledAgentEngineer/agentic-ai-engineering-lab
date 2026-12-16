"""Tests: Layout-Umbau - Kontingente in den Ecken, schmales Pult, ein Orbi-Feed (#186)."""


def _html():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_kontingente_stehen_in_den_oberen_ecken():
    html = _html()
    assert 'id="leiste-links"' in html and 'id="leiste-rechts"' in html
    assert "#leiste-links, #leiste-rechts { position:fixed; top:8px" in html
    js = _js()
    assert 'var links = el("leiste-links"), rechts = el("leiste-rechts");' in js
    assert "function zielFuer(name)" in js


def test_projektzeile_und_reiter_sind_ausgeblendet():
    html = _html()
    assert "#baum { display:none; }" in html
    assert ".reiter { display:none; }" in html
    assert "#orbi-log { display:none !important; }" in html


def test_projekt_wahl_bleibt_fuer_die_drahtung_vorhanden():
    assert 'id="projekt-wahl"' in _html()
