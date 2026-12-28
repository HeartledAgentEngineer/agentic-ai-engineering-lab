"""#647: Am Shuttle steht das Programm, das gerade arbeitet oder den Zweig gestartet hat."""
import json
import shutil
import subprocess

import pytest

from orbitdesk import folge_dienst, leitwarte_bindung as lb, leitwarte_daten as ld, leitwarte_live as live, leitwarte_ui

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


def test_landendes_shuttle_behaelt_sein_programm():
    """#751: Der Ordner ist schon frei, das Shuttle fliegt als `landung-7` oder `pr-7` weiter und wird nicht grau."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js nicht installiert")
    js = leitwarte_ui.render_js()
    start = js.index("  function letzterChatBeleg(")
    code = """var plaetze = {}, board = {letzte:{branches:{"fix/a-1":{harness:"Codex"}}, projekte:{alpha:{harness:"Antigravity"}}}};
function belegung(p) { return plaetze[p] || null; } function projektKey(p) { return p; }
""" + js[start:js.index("  // #647, #654", start)] + """
function wer(n, b) { var z = letzterChatBeleg({name:n, branch:b, projekt:"alpha"}); return z ? z.harness + (z.projektweit ? "*" : "") : ""; }
var erg = [wer("landung-7", "fix/a-1"), wer("pr-8", "fix/a-2"), wer("pr-9", "dependabot/pip/x")];
plaetze.alpha = {branch:"fix/a-3", worktree:"wt-alpha", zuletzt:{harness:"Claude"}};
erg.push(wer("wt-alpha", "fix/a-3"), wer("landung-6", "fix/a-2"));
plaetze.alpha = {branch:"", worktree:"", status:"mehrdeutig"}; erg.push(wer("wt-alpha", "fix/a-3")); console.log(JSON.stringify(erg));"""
    lauf = subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(lauf.stdout) == ["Codex", "Antigravity*", "", "Claude", "Antigravity*", "Antigravity*"]


def test_letzter_stand_bleibt_nach_dem_aufraeumen(monkeypatch):
    from orbitdesk import leitwarte_live as ll
    monkeypatch.setattr(ll.chat_inspektor, "ist_sensibles_thema", lambda t: t in gesperrt)
    gesperrt, wann = {"geheim"}, ["2026-12-28T03:00:00+00:00"]
    s = ll.Signale(dict, uebernahmen=lambda: {t: {"harness": "Claude", "zeit": wann[0]} for t in ("alpha", "beta", "geheim")})
    spur = {"harness": "Codex", "zeit": "2026-12-28T10:00:00+00:00"}
    s._letzte_merken({"alpha": {"branch": "fix/a-1", "zuletzt": dict(spur, quelle="fremd")}})      # fremdes Thema wird nicht gemerkt
    danach = s._letzte_merken({})
    assert danach["branches"] == {"fix/a-1": spur} and danach["projekte"]["alpha"] == spur
    assert danach["projekte"]["beta"]["harness"] == "Claude" and "geheim" not in danach["projekte"]
    wann[0] = "2026-12-28T11:00:00+00:00"      # später übernommen
    assert s._letzte_merken({"beta": {"branch": "", "zuletzt": spur}})["projekte"]["alpha"]["harness"] == "Claude"
    gesperrt.add("alpha")                      # nachträglich gesperrt
    assert s._letzte_merken({}) == {"projekte": {"beta": {"harness": "Claude", "zeit": wann[0]}}, "branches": {}}


def test_neuer_zweig_faerbt_das_landende_shuttle_nicht_um():
    """#751: Im selben Ordner arbeitet schon ein anderes Programm an der nächsten Aufgabe."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js nicht installiert")
    js = leitwarte_ui.render_js()
    code = """var board = {}, a = {status:"aktiv", worktree:"wt-alpha", branch:"fix/a-2", harness:"Claude"};
function anzeigeAlt() { return false; } function belegung() { return a; }
""" + js[js.index("  function taetigkeitVon("):js.index("  function signalZeit(")] + """
var wer = b => (taetigkeitVon("alpha", "wt-alpha", b) || {}).harness || "";
var erg = [wer("fix/a-1"), wer("fix/a-2"), wer()]; a.branch = ""; erg.push(wer("fix/a-1")); console.log(JSON.stringify(erg));"""
    lauf = subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(lauf.stdout) == ["", "Claude", "Claude", "Claude"]
