"""Tests: Shuttle-Detail oeffnet Kanban und Terminal (#232)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_fokus_kennt_harness_und_sitzung():
    js = _js()
    assert "function fokusZeigen(projekt, harness, sitzung)" in js
    assert 'if (harness && el("terminal-bereich")) { terminalMitResume(harness, sitzung || ""); }' in js


def test_knopf_oeffnet_kanban_mit_terminal():
    js = _js()
    assert "Kanban + Terminal öffnen" in js
    assert "fokusZeigen(daten.thema, daten.harness, daten.sessionId)" in js


def test_terminal_startet_auch_ohne_sitzung():
    js = _js()
    assert "terminalStarten(id || \"\")" in js
