"""Tests: Projekt-Fokus in der Leitwarte (#160)."""


def test_html_hat_fokus_bereich():
    from master_schalter import leitwarte_ui
    html = leitwarte_ui.render_html()
    assert 'id="fokus"' in html
    assert 'id="fokus-zu"' in html
    assert 'aria-label="Projekt-Fokus"' in html


def test_fokus_js_baut_drei_spalten_und_schliesst():
    from master_schalter import leitwarte_ui
    js = leitwarte_ui.render_js()
    for teil in ("function fokusBauen", "function fokusZeigen", "function fokusSchliessen",
                 "document.body.classList.add(\"fokus\")", "document.body.classList.remove(\"fokus\")",
                 "knoten(\"h3\", \"Offene Issues\"", "knoten(\"h3\", \"In Arbeit · Worktrees\"",
                 "knoten(\"h3\", \"Pull Requests · CI\""):
        assert teil in js, teil


def test_fokus_wird_von_detailkarte_und_esc_bedient():
    from master_schalter import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert "Kanban + Terminal öffnen" in js
    assert "fokusZeigen(daten.thema, daten.harness, daten.sessionId)" in js
    assert "if (fokusProjekt) { fokusSchliessen(); return; }" in js
    assert "if (fokusProjekt) { fokusBauen(fokusProjekt); }" in js


def test_fokus_blendet_die_spalten_zurueck():
    from master_schalter import leitwarte_ui
    html = leitwarte_ui.render_html()
    assert "body.fokus #konsole" in html
