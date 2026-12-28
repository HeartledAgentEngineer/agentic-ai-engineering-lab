"""#647: Am Shuttle steht das Programm, das gerade arbeitet oder den Zweig gestartet hat."""
from orbitdesk import folge_dienst, leitwarte_bindung as lb, leitwarte_daten as ld, leitwarte_live as live

ALT, START, NEU = (f"2026-03-15T{h}:00:00+00:00" for h in ("04", "12", "13"))


def test_start_aus_der_git_konfiguration(tmp_path):
    zeilen = f"branch.fix/alpha-x-7.gestartet codex {START}\nbranch.fix/beta-8.gestartet geheim {START}\nbranch.a.gestartet claude gestern"
    assert ld.gestartet_lesen(tmp_path, lambda *a: zeilen) == {"fix/alpha-x-7": {"harness": "Codex", "zeit": START}}

    def nichts(*_a):
        raise OSError
    assert ld.gestartet_lesen(tmp_path, nichts) == {}


def test_start_schlaegt_aeltere_spur_und_weicht_neuer_arbeit():
    def zuletzt(platz):
        platz = dict(worktree="wt-alpha", branch="fix/alpha-7", status="unbekannt", **platz)
        live.starts_eintragen({"alpha": platz}, [dict(name="wt-alpha", branch="fix/alpha-7", gestartet={"harness": "Codex", "zeit": START})])
        return platz.get("zuletzt")
    neu = {"harness": "Codex", "zeit": START, "ruht": True, "gestartet": True}
    assert zuletzt({}) == zuletzt({"zuletzt": {"harness": "Claude", "zeit": ALT}}) == neu
    assert zuletzt({"zuletzt": {"harness": "Claude", "zeit": NEU}})["harness"] == "Claude"


def test_workspace_gehoert_zum_chat_portfolio_optimierung(monkeypatch):
    from orbitdesk import issue_thema
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    baum = dict(name="wt-agentic-engineering", branch="docs/workspace-probe-9", projekt="workspace")
    board = dict(worktrees=[baum], issues=[dict(nummer=9, labels=["projekt:workspace"])], prs=[],
                 aktivitaet=[dict(thema="portfolio-optimierung", harness="Claude", art="testen", text="testet", zeit=START, worktree="")])
    platz = lb.belegungen(board)["workspace"]
    assert platz["status"] == "aktiv" and platz["harness"] == "Claude" and platz["quelle"] == "portfolio-optimierung"
    assert lb.arbeitsplatz("workspace", [dict(baum, branch="detached", projekt="")]) == ""
    assert folge_dienst._ordner("workspace", [baum]).name == "wt-agentic-engineering"


def test_startfarbe_nur_bis_jemand_arbeitet():
    import json
    import shutil
    import subprocess

    import pytest

    from orbitdesk import leitwarte_ui
    node = shutil.which("node")
    if not node:
        pytest.skip("Für die Anzeige wird Node.js benötigt.")
    js = leitwarte_ui.render_js()
    start = js.index("  function startHarness(")
    code = js[start:js.index("\n  }", start) + 4] + """
var z; function letzterChatBeleg() { return z; } function harnessSchluessel(x) { return x.toLowerCase(); }
function bei(minuten, gestartet) { z = {harness:"Codex", zeit:new Date(Date.now() - minuten * 60000).toISOString(), gestartet:gestartet}; return startHarness({}); }
var erg = [bei(1, true), bei(11, true), bei(1)]; z = null; erg.push(startHarness({}));
console.log(JSON.stringify(erg));"""
    lauf = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert lauf.returncode == 0, lauf.stderr
    assert json.loads(lauf.stdout) == ["codex", "", "", ""]
