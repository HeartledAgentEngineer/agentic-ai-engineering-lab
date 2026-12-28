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


def test_farbe_bleibt_bis_ein_anderes_programm_uebernimmt():
    import json
    import shutil
    import subprocess

    import pytest

    from orbitdesk import leitwarte_ui
    node = shutil.which("node")
    if not node:
        pytest.skip("Für die Anzeige wird Node.js benötigt.")
    js = leitwarte_ui.render_js()
    start = js.index("  function letzterHarness(")
    code = js[start:js.index("\n  }", start) + 4] + """
var z; function letzterChatBeleg() { return z; } function harnessSchluessel(x) { return x.toLowerCase(); }
function bei(minuten) { z = {harness:"Codex", zeit:new Date(Date.now() - minuten * 60000).toISOString()}; return letzterHarness({}); }
var erg = [bei(1), bei(29), bei(3000)]; z = null; erg.push(letzterHarness({}));
console.log(JSON.stringify(erg));"""
    lauf = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert lauf.returncode == 0, lauf.stderr
    assert json.loads(lauf.stdout) == ["codex", "codex", "codex", ""]


def test_zuletzt_auch_wenn_der_chat_woanders_schreibt(monkeypatch):
    """#654: Der Chat des Projekts arbeitet in einem fremden Ordner. Am Shuttle steht trotzdem, wer zuletzt daran war."""
    from orbitdesk import chat_inspektor, issue_thema
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda _t: False)
    basis = dict(worktrees=[dict(name="wt-agentic-engineering", branch="docs/workspace-probe-9", projekt="workspace")], prs=[], fehler=[],
                 issues=[dict(nummer=9, labels=["projekt:workspace"])], aktivitaet=[], stand_alter_s=1)
    basis["belegungen"] = lb.belegungen(basis)
    chats = [dict(harness=h, thema=t, worktree="wt-woanders", aktiv=False, zeit=z, geschrieben=z, sitzung="s")
             for h, t, z in (("Codex", "portfolio-optimierung", ALT), ("Claude", "portfolio-optimierung", START), ("Codex", "beta", NEU))]
    platz = live.Signale(lambda: basis, lambda _p: [], erkannt=lambda: chats).board()["belegungen"]["workspace"]
    assert platz["zuletzt"] == {"harness": "Claude", "zeit": START, "ruht": True, "quelle": "portfolio-optimierung"}


def test_nach_einem_neustart_nennt_die_besitzdatei_das_programm(tmp_path, monkeypatch):
    """#654: Noch ist nichts gemessen. Das Shuttle ist trotzdem nicht farblos."""
    from orbitdesk import chat_inspektor, issue_thema
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda _t: False)
    (tmp_path / "alpha.master").write_text(f"claude {START} modus alpha", encoding="utf-8")
    (tmp_path / "beta.master").write_text("unlesbar", encoding="utf-8")
    liste = live.uebernahmen(tmp_path)
    assert liste == {"alpha": {"harness": "Claude", "zeit": START, "ruht": True, "uebernommen": True}}
    basis = dict(worktrees=[dict(name="wt-alpha", branch="fix/alpha-7", projekt="alpha")], prs=[], fehler=[], aktivitaet=[], stand_alter_s=1,
                 issues=[dict(nummer=7, labels=["projekt:alpha"])])
    basis["belegungen"] = lb.belegungen(basis)
    def zuletzt(chats):
        stand = live.Signale(lambda: basis, lambda _p: [], erkannt=lambda: chats, uebernahmen=lambda: liste).board()
        return stand["belegungen"]["alpha"]["zuletzt"]
    assert zuletzt([]) == liste["alpha"]
    chat = dict(harness="Codex", thema="alpha", worktree="wt-alpha", aktiv=False, sitzung="s")
    assert zuletzt([dict(chat, zeit=ALT, geschrieben=ALT)]) == liste["alpha"]           # Übernahme ist neuer als die letzte Arbeit
    assert zuletzt([dict(chat, zeit=NEU, geschrieben=NEU)])["harness"] == "Codex"       # danach gearbeitet: die Arbeit zählt
