"""Externe PC-Terminals mit erfundenen Bindungen und Fenstern (#583)."""
import pytest

from orbitdesk import pc_terminal as pc, orbi_app


@pytest.fixture
def stand(tmp_path, monkeypatch):
    platz = dict(thema="demo", issue=42, worktree="wt-demo", branch="fix/demo-42",
                 status="aktiv", harness="Codex", zuletzt={"harness": "Claude", "zeit": "12:00"})
    baum = dict(name="wt-demo", branch="fix/demo-42", projekt="demo", pfad=str(tmp_path))
    monkeypatch.setattr(pc.ld, "worktrees_lesen", lambda *a, **k: [baum])
    monkeypatch.setattr(pc.chat_inspektor, "ist_sensibles_thema", lambda t: False)
    monkeypatch.setattr(pc.chat_inspektor, "gebundene_sitzung", lambda t, harness: (harness, SID))
    monkeypatch.setattr(pc, "_anzeigen", lambda ziele, gruppe: ["geöffnet"] * len(ziele))
    return dict(stand_alter_s=1, belegungen={"demo": platz}), platz, baum


SID = "11111111-2222-4333-8444-555555555555"


@pytest.mark.parametrize("name,flag", [("Codex", "resume"), ("Claude", "--resume"),
                                       ("Antigravity", "--conversation"), ("Hermes", "--resume")])
def test_programm(stand, name, flag, monkeypatch):
    board, platz, baum = stand
    platz["harness"] = name
    monkeypatch.setattr(pc, "_programm", lambda h: [h + ".exe"])
    ziel = pc.ziel("demo", platz, [baum])
    assert ziel.befehl() == [("agy" if name == "Antigravity" else name.lower()) + ".exe", flag, SID]
    assert ziel.ordner == baum["pfad"]
    antwort = pc.oeffnen({"alle": True}, board)
    assert "geöffnet" in antwort and SID not in antwort and ziel.ordner not in antwort


def test_nur_letzter_desselben_auftrags(stand):
    board, platz, baum = stand
    platz.update(status="unbekannt", harness="", master="Codex")
    assert pc.ziel("demo", platz, [baum]).programm == "claude"
    platz["zuletzt"]["uebernommen"] = True
    assert "übersprungen" in pc.oeffnen({"alle": True}, board)


@pytest.mark.parametrize("fall", ["mehrdeutig", "fremd", "schutz", "veraltet", "nur_anzeige", "fehlt", "gesperrt", "branch", "gelandet", "signal"])
def test_keine_unsichere_fortsetzung(stand, monkeypatch, fall):
    board, platz, baum = stand
    if fall == "mehrdeutig":
        platz["status"] = fall
    elif fall == "fremd":
        platz["quelle"] = "fremd"
    elif fall == "schutz":
        monkeypatch.setattr(pc.chat_inspektor, "ist_sensibles_thema", lambda t: True)
    elif fall == "veraltet":
        board["stand_alter_s"] = 121
    elif fall == "gelandet":
        board["gelandet"] = [{"branch": platz["branch"]}]
    elif fall == "signal":
        board["signal_fehler"] = True
    elif fall == "fehlt":
        monkeypatch.setattr(pc.chat_inspektor, "gebundene_sitzung", lambda *a, **k: None)
    elif fall == "branch":
        baum["branch"] = "fix/demo-43"
    elif fall == "gesperrt":
        baum["gesperrt"] = True
    else:
        platz["nur_anzeige"] = True
    monkeypatch.setattr(pc, "_anzeigen", lambda *a: pytest.fail("kein Start"))
    assert "übersprungen" in pc.oeffnen({"alle": True}, board)


@pytest.mark.parametrize("n,spalten", list(enumerate([1, 2, 2, 2, 3, 3, 4, 4], 1)))
def test_raster(n, spalten):
    felder = pc.raster(n, (-1921, 10, 0, 1001))
    assert len(felder) == n and len({f[0] for f in felder}) == spalten
    assert len({f[1] for f in felder}) == (1 if n <= 2 else 2)
    assert max(x + b for x, y, b, h in felder) == 0
    assert max(y + h for x, y, b, h in felder) == 1001
    for i, (x, y, b, h) in enumerate(felder):
        assert x >= -1921 and y >= 10 and b > 0 and h > 0
        for u, v, w, z in felder[:i]:
            assert x >= u + w or u >= x + b or y >= v + z or v >= y + h


def test_nur_gezielter_wunsch():
    assert orbi_app.erkennen("Öffne alle Chats von laufenden Projekten")["args"]["ansicht"] == "pc_terminals"
    assert orbi_app.erkennen("Zeig mir alle aktiven Chats")["args"]["ansicht"] == "chats"
    assert not orbi_app.erkennen("Öffne alle Chats von laufenden Projekten und sende etwas")


def test_einzelaufruf_akzeptiert_nur_aktuellen_auftrag(stand):
    board, platz, _ = stand
    auswahl = {k: platz[k] for k in ("thema", "issue", "worktree", "branch")}
    assert "geöffnet" in pc.oeffnen(auswahl, board)
    for extra in ({"issue": 17}, {"branch": "old"}, {"cwd": "."}, {"resume": SID}, {"befehl": "test"}, {"alle": True}):
        with pytest.raises(pc.Halt):
            pc.oeffnen({**auswahl, **extra}, board)


def test_dieselbe_sitzung_nur_einmal(stand, monkeypatch):
    board, platz, baum = stand
    board["belegungen"]["demo2"] = dict(platz, thema="demo2", worktree="wt-demo2")
    monkeypatch.setattr(pc.ld, "worktrees_lesen", lambda *a, **k: [baum, dict(baum, name="wt-demo2", projekt="demo2")])
    text = pc.oeffnen({"alle": True}, board)
    assert text.count("geöffnet") == 1 and text.count("übersprungen") == 1


def test_keine_neue_sitzung_bei_fehlendem_programm(stand, monkeypatch):
    _, platz, baum = stand
    monkeypatch.setattr(pc, "_programm", lambda h: [])
    with pytest.raises(pc.Halt, match="Programm fehlt"):
        pc.ziel("demo", platz, [baum]).befehl()


def test_explizite_zuordnung_bleibt_am_auftrag(stand, monkeypatch):
    _, platz, baum = stand
    platz["zugeordnet"] = {"harness": "Codex", "aktiv": True, "id": "test"}
    alt = dict(platz, id="test", sitzung=SID)
    monkeypatch.setattr(pc.auftrag_chat, "laden", lambda: {"demo": alt})
    monkeypatch.setattr(pc.chat_inspektor, "gebundene_sitzung", lambda *a, **k: pytest.fail("keine andere Bindung"))
    assert pc.ziel("demo", platz, [baum]).sitzung == SID
    alt["issue"] = 43
    with pytest.raises(pc.Halt):
        pc.ziel("demo", platz, [baum])


def test_wiederverwenden_und_keine_fremden_fenster(monkeypatch):
    from orbitdesk import pc_fenster as f
    class TestDesktop:
        flaeche = (0, 0, 1000, 600)
        fenster = {"anderes": 11}
        bewegt = []

        def oeffnen(self, z):
            if z in self.fenster:
                return self.fenster[z], "wiederverwendet"
            self.fenster[z] = len(self.fenster) + 11
            return self.fenster[z], "geöffnet"

        def stellen(self, z, hwnd, feld):
            self.bewegt.append((hwnd, feld))

    monkeypatch.setattr(f, "Desktop", TestDesktop)
    ziele = [pc.Ziel("claude", "test1", "."), pc.Ziel("codex", SID, ".")]
    assert all("geöffnet" in t for t in f.anzeigen(ziele, True))
    assert all("wiederverwendet" in t for t in f.anzeigen(ziele, True))
    assert TestDesktop.bewegt == [(12, (0, 0, 500, 600)), (13, (500, 0, 500, 600))] * 2


@pytest.mark.nur_github
def test_browser_pc_freigabe_ohne_programm_oder_sitzungsdaten(tmp_path):
    import os
    from pathlib import Path
    import shutil
    import subprocess
    from orbitdesk import leitwarte_ui

    chrome = shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        kandidat = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
        if not kandidat.is_file():
            pytest.skip("Kein Chromium-Browser installiert")
        chrome = str(kandidat)
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function knoten("):js.index("  function leeren(")]
    teil += js[js.index("  async function pcTerminal("):js.index("  async function terminalStarten(")]
    seite = tmp_path / "terminal.html"
    seite.write_text("<meta charset=utf-8><title>Test</title><body><script>" + teil + """
      var AM_PC = true, sendungen = [], fokusProjekt = "demo";
      function belegung() {return {thema:"demo", issue:42, branch:"fix/demo-42", worktree:"wt-demo", harness:"Codex", session_id:"vertraulich"};}
      function blase(text) {return knoten("div", text, document.body);}
      function terminalPost(url, daten) {
        if (url === "/api/terminal/pc") sendungen.push(daten);
        return Promise.resolve({meldung:"wiederverwendet"});
      }
      pcAnbieten(true);
      if (sendungen.length) throw Error("Start vor Freigabe");
      document.querySelector("button").click();
      pcAnbieten(false);
      document.querySelectorAll("button")[1].click();
      AM_PC=false;
      pcAnbieten(true);
      if (document.querySelectorAll("button").length===2 && sendungen.length===2 && sendungen[0].alle
          && Object.keys(sendungen[1]).sort().join() === "branch,issue,thema,worktree" && sendungen[1].issue === 42)
        document.title="Freigabe ok";
    </script>""", encoding="utf-8")
    lauf = subprocess.run([chrome, "--headless=new", "--disable-background-networking", "--no-first-run",
                           "--user-data-dir=" + str(tmp_path / "profil"), "--dump-dom", seite.as_uri()],
                          capture_output=True, timeout=40, check=True)
    assert b"<title>Freigabe ok</title>" in lauf.stdout
