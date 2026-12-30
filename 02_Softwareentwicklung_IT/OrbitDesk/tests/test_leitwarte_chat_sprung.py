"""Tests: Chat aus dem Shuttle heraus im Terminal fortsetzen (#232)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_knopf_im_detail_wenn_sitzung_bekannt():
    js = _js()
    assert "if (AM_PC && flug && flug.issue && !daten.gelandet && !flug.nur_anzeige" in js
    assert "Chat fortsetzen (Terminal)" in js
    assert "pcTerminal(flug, chatRun)" in js and 'terminalPost("/api/terminal/pc", ziel)' in js
    assert "terminalMitResume(daten.harness, daten.sessionId)" not in js


def test_pc_weg_uebergibt_nur_auftrag():
    js = _js()
    assert "thema:flug.thema, issue:flug.issue, branch:flug.branch, worktree:flug.worktree" in js
    assert "resume: resumeId" not in js and "terminalMitResume(" not in js
