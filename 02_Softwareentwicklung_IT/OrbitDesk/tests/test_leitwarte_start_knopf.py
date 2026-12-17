"""Tests: Start-Knopf fuer jedes Issue, nicht nur fuer zugeordnete (#235)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_startleiste_haengt_an_jeder_issue_karte():
    js = _js()
    assert "startLeiste(k, e.i.nummer);" in js
    assert "if (thema) { startLeiste(k, e.i.nummer); }" not in js


def test_start_schickt_issue_und_harness():
    js = _js()
    assert '"/api/orbi/starten"' in js
    assert "auftragStarten(nummer, wahl.value)" in js
