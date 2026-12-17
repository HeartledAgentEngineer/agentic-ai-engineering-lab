"""Tests: Shuttle fliegt nur mit Issue oder PR (#197)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_nur_arbeit_mit_issue_oder_pr_fliegt():
    js = _js()
    assert "function issueVon(w)" in js
    assert "if (!pr && !issueVon(w)) { return; }" in js


def test_issue_wird_aus_dem_branch_ende_gelesen():
    js = _js()
    assert '/-(\\d+)$/.exec(String(w.branch || ""))' in js
