"""#861: OrbitDesk löscht nur nachweislich fertige Branches. Mit echten Git-Repos im Testordner, GitHub ist ein nacktes Repo."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import branch_aufraeumen as ba, leitwarte_daten as ld, leitwarte_technik as lt, orbi_chronik as oc

B = "feat/orbitdesk-karte-8"


class Welt:
    """Haupt-Repo mit stehendem Arbeitsordner, dazu ein zweiter Rechner (`fremd`). `B` ist hochgeladen und gemergt."""

    def __init__(self, ordner: Path):
        self.fern, self.repo, self.baum, self.fremd = (ordner / n for n in ("fern.git", "haupt", "wt-orbitdesk", "fremd"))
        self.prs, self.gebraucht, self.arbeitet, self.befehle, self.vor, self.zeit = [], set(), set(), [], {}, time.time() + 3600

    def git(self, *a, ort=None):
        return subprocess.run(["git", *a], cwd=ort or self.repo, check=True, capture_output=True, encoding="utf-8").stdout.strip()

    def commit(self, text, ort=None):
        self.git("commit", "-q", "--allow-empty", "-m", text, ort=ort)
        return self.git("rev-parse", "HEAD", ort=ort)

    def anlegen(self):
        self.git("init", "-q", "--bare", "-b", "main", str(self.fern), ort=self.fern.parent)
        self.git("clone", "-q", str(self.fern), str(self.repo), ort=self.fern.parent)
        self.git("switch", "-q", "-c", "main")
        self.commit("start")
        self.git("push", "-q", "-u", "origin", "main")
        self.git("worktree", "add", "-q", "--detach", str(self.baum))
        self.branch()
        self.git("clone", "-q", "-b", B, str(self.fern), str(self.fremd), ort=self.fern.parent)

    def branch(self, name=B, merge="merge"):
        """Ein Branch mit einem Commit, hochgeladen und auf Wunsch gemergt. Danach steht der Arbeitsordner frei."""
        self.git("switch", "-q", "-c", name, "--no-track", "origin/main", ort=self.baum)
        (self.baum / f"{name[-1]}.txt").write_text(name, encoding="utf-8")
        self.git("add", ".", ort=self.baum)
        sha = self.commit("Arbeit an " + name, self.baum)
        self.git("push", "-q", "-u", "origin", name, ort=self.baum)
        self.git("switch", "-q", "--detach", "origin/main", ort=self.baum)
        if merge:
            self.git("merge", "-q", *(["--squash"] if merge == "squash" else ["--no-ff", "-m", "Merge"]), name)
            if merge == "squash":
                self.commit("Squash")
            self.git("push", "-q", "origin", "main")
        return sha

    def pr(self, sha, name=B, **mehr):
        self.prs.append(dict(number=9, headRefName=name, headRefOid=sha, baseRefName="main", isCrossRepository=False, **mehr))

    def run(self, befehl, ort):
        self.befehle.append(befehl)
        art = " ".join(befehl[:2])
        if (tun := self.vor.pop(art, None)):
            tun()
        return ba._ausfuehren(befehl, ort)

    def lauf(self):
        return ba.durchgang(self.repo, lambda: self.zeit, self.run, lambda *_: (self.prs, self.gebraucht), lambda: self.arbeitet)

    def da(self, name=B):
        """(auf dem PC, auf GitHub)"""
        return tuple(bool(self.git("for-each-ref", "refs/heads/" + name, ort=o)) for o in (self.repo, self.fern))


@pytest.fixture(scope="module")
def vorlage(tmp_path_factory):
    """Einmal aufbauen und je Test kopieren, denn jeder Git-Aufruf kostet auf Windows spürbar Zeit."""
    ordner = tmp_path_factory.mktemp("vorlage")
    (ordner / "gitconfig").write_text("[user]\nname = Test\nemail = test@example.invalid\n[core]\nautocrlf = false\n", encoding="utf-8")
    with pytest.MonkeyPatch.context() as m:
        m.setenv("GIT_CONFIG_GLOBAL", str(ordner / "gitconfig"))
        m.setenv("GIT_CONFIG_NOSYSTEM", "1")
        Welt(ordner).anlegen()
    return ordner


@pytest.fixture()
def welt(tmp_path, monkeypatch, vorlage):
    ordner = tmp_path / "w"
    shutil.copytree(vorlage, ordner)
    for datei in ("haupt/.git/config", "fremd/.git/config", "wt-orbitdesk/.git", "haupt/.git/worktrees/wt-orbitdesk/gitdir"):
        text = (ordner / datei).read_text(encoding="utf-8")
        for alt, neu in ((str(vorlage), ordner.as_posix()), (str(vorlage).replace("\\", "\\\\"), ordner.as_posix()), (vorlage.as_posix(), ordner.as_posix())):
            text = text.replace(alt, neu)
        assert vorlage.name not in text.replace(ordner.as_posix(), "")
        with open(ordner / datei, "r+", encoding="utf-8", newline="\n") as f:      # „.git“ ist versteckt, Windows verbietet dort nur das Neuanlegen
            f.truncate()
            f.write(text.replace("\\", "/"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(vorlage / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setattr(ba, "_stand", {"naechster": 0.0, "gruende": {}, "versucht": {}})
    w = Welt(ordner)
    w.sha = w.git("rev-parse", B)
    w.pr(w.sha)
    return w


def _protokoll():
    return [(e["stand"], e["ort"], e["commit"]) for e in ba.eintraege()]


def test_fertiger_branch_geht_hier_und_auf_github_und_laesst_sich_zurueckholen(welt):
    sha = welt.sha
    assert welt.lauf() == {} and welt.da() == (False, False)
    assert _protokoll() == [("beginnt", "PC", sha), ("geloescht", "PC", sha), ("beginnt", "GitHub", sha), ("geloescht", "GitHub", sha)]
    assert {(e["branch"], e["pr"], e["projekt"]) for e in ba.eintraege()} == {(B, 9, "orbitdesk")}
    loeschend = [b for b in welt.befehle if b[1] in ("update-ref", "push")]
    assert loeschend == [["git", "update-ref", "-d", f"refs/heads/{B}", sha], ["git", "push", f"--force-with-lease=refs/heads/{B}:{sha}", "origin", "--delete", f"refs/heads/{B}"]]
    welt.git("branch", B, sha)
    welt.git("push", "-q", "origin", f"{sha}:refs/heads/{B}")
    assert welt.da() == (True, True)


def test_nicht_gemergt_bleibt(welt):
    neu = "feat/orbitdesk-offen-5"
    sha = welt.branch(neu, merge="")
    assert "gehört keiner zu ihm" in welt.lauf()[neu]
    welt.pr(sha, neu)      # GitHub sagt gemergt, in main steht aber nichts davon
    assert "nicht in main nachweisbar" in welt.lauf()[neu]
    assert welt.da(neu) == (True, True) and all(c != sha for _, _, c in _protokoll())


def test_squash_bleibt(welt):
    neu = "feat/orbitdesk-squash-5"
    welt.pr(welt.branch(neu, merge="squash"), neu)
    assert "Squash-Merge" in welt.lauf()[neu] and welt.da(neu) == (True, True)


def test_ausgecheckt_bleibt(welt):
    welt.git("switch", "-q", B, ort=welt.baum)
    assert "Arbeitsordner wt-orbitdesk" in welt.lauf()[B] and welt.da() == (True, True)


def test_erst_im_letzten_moment_ausgecheckt_bleibt(welt):
    welt.vor["git update-ref"] = lambda: welt.git("switch", "-q", B, ort=welt.baum)
    assert "gerade in einem Arbeitsordner geöffnet" in welt.lauf()[B] and welt.da() == (True, True)
    assert [s for s, _, _ in _protokoll()] == ["beginnt", "geblieben"]
    assert welt.git("rev-parse", "HEAD", ort=welt.baum) == welt.sha and welt.git("status", "--porcelain", ort=welt.baum) == ""


def test_neuer_commit_genau_vor_dem_loeschen_bleibt(welt):
    neu = welt.git("commit-tree", welt.sha + "^{tree}", "-p", welt.sha, "-m", "Noch etwas")
    welt.vor["git update-ref"] = lambda: welt.git("update-ref", "refs/heads/" + B, neu)      # hochgeladen: `branch -d` hätte ihn gelöscht
    assert "gerade geändert" in welt.lauf()[B] and welt.da() == (True, True)
    assert welt.git("rev-parse", B) == neu and _protokoll()[-1] == ("geblieben", "PC", welt.sha)


def _weiterschieben(welt):
    neu = welt.commit("Noch etwas", welt.fremd)
    welt.git("push", "-q", "origin", B, ort=welt.fremd)
    return neu


def test_weitergeschobener_remote_bleibt_ganz(welt):
    _weiterschieben(welt)
    assert "anderer Stand" in welt.lauf()[B] and welt.da() == (True, True)


def test_remote_schiebt_genau_vor_dem_loeschen_weiter(welt):
    neu = []
    welt.vor["git push"] = lambda: neu.append(_weiterschieben(welt))
    assert "GitHub hat ihn nicht gelöscht" in welt.lauf()[B]
    assert welt.git("rev-parse", "refs/heads/" + B, ort=welt.fern) == neu[0]
    assert "anderer Stand" in welt.lauf()[B] and _protokoll()[-1][:2] == ("geblieben", "GitHub")


def test_auch_der_server_prueft_den_commit(welt):
    """Schiebt jemand nach dem Abgleich, aber vor dem Löschen weiter, lehnt der Server ab: Git schickt den alten Stand mit."""
    haken = welt.repo / ".git" / "hooks-test"
    haken.mkdir()
    datei = haken / "pre-push"      # läuft nach dem Abgleich mit GitHub und vor dem Versand
    datei.write_bytes(b"#!/bin/sh\ncat >/dev/null\nunset GIT_DIR\ngit -C '" + welt.fremd.as_posix().encode() + b"' push -q origin " + B.encode() + b"\n")
    os.chmod(datei, 0o755)
    neu = welt.commit("Noch etwas", welt.fremd)
    welt.git("config", "core.hooksPath", str(haken))
    assert "GitHub hat ihn nicht gelöscht" in welt.lauf()[B]
    assert welt.git("rev-parse", "refs/heads/" + B, ort=welt.fern) == neu


@pytest.mark.parametrize("vorher", [True, False])
def test_abbruch_zwischen_pc_und_github_wird_nachgeholt(welt, vorher):
    sha = welt.sha

    def aus():
        if not vorher:      # GitHub hat gelöscht, die Antwort kam nicht an
            welt.git("update-ref", "-d", "refs/heads/" + B, ort=welt.fern)
        raise subprocess.TimeoutExpired("git push", 60)
    welt.vor["git push"] = aus
    assert "unterbrochen" in welt.lauf()[B] and welt.da() == (False, vorher)
    assert _protokoll()[-1] == ("beginnt", "GitHub", sha)
    assert welt.lauf() == {} and welt.da() == (False, False) and _protokoll()[-1] == ("geloescht", "GitHub", sha)
    assert sum(s == "geloescht" for s, _, _ in _protokoll()) == 2


def test_eigene_commits_auf_dem_pc_bleiben_und_ein_aelterer_stand_dort_nicht(welt):
    alt = welt.sha
    welt.git("switch", "-q", B, ort=welt.baum)
    welt.commit("Nur hier", welt.baum)
    welt.git("switch", "-q", "--detach", "origin/main", ort=welt.baum)
    assert "nicht im zusammengeführten Pull Request" in welt.lauf()[B] and welt.da() == (True, True)
    # „Branch aktualisieren“ auf GitHub: Dort ist der Branch weiter als auf dem PC, alles davon ist gemergt.
    welt.git("branch", "-f", B, alt)
    neu = _weiterschieben(welt)
    welt.git("fetch", "-q", "origin")
    welt.git("merge", "-q", "--no-ff", "-m", "Merge 2", neu)
    welt.git("push", "-q", "origin", "main")
    welt.prs[0]["headRefOid"] = neu
    assert welt.lauf() == {} and welt.da() == (False, False)
    assert [(o, c) for s, o, c in _protokoll() if s == "geloescht"] == [("PC", alt), ("GitHub", neu)]


def test_fremde_muster_und_main_nie(welt):
    namen = ["backup", "claude/orbitdesk-karte-8", "feat/niemand-karte-8", "feat/orbitdesk-8", "feat/orbitdesk-karte"]
    for n in namen:
        welt.git("branch", n, welt.sha)
        welt.pr(welt.sha, n)
    welt.git("push", "-q", "origin", *namen)
    gruende = welt.lauf()
    assert sorted(gruende) == namen and all("folgt nicht dem Muster" in g for g in gruende.values())
    assert set(welt.git("for-each-ref", "--format=%(refname:short)", "refs/heads", ort=welt.fern).split()) == {*namen, "main"}


def test_offener_pull_request_fremder_fork_und_anderes_ziel_halten_ihn(welt):
    welt.gebraucht = {B}
    assert "offener Pull Request" in welt.lauf()[B]
    welt.gebraucht = set()
    for feld, wert in (("isCrossRepository", True), ("baseRefName", "feat/orbitdesk-anders-3")):
        gut = welt.prs[0][feld]
        welt.prs[0][feld] = wert
        assert "gehört keiner zu ihm" in welt.lauf()[B]
        welt.prs[0][feld] = gut
    assert welt.da() == (True, True)


def test_nie_waehrend_gearbeitet_oder_aufgeraeumt_wird(welt):
    for wer, text in (({"orbitdesk"}, "arbeitet gerade ein Agent"), ({ba.UNBEKANNT}, "ohne erkennbares Projekt")):
        welt.arbeitet = wer
        assert text in welt.lauf()[B]
    welt.arbeitet = {"typefree"}
    welt.zeit = time.time() + 60      # der Ordner wurde gerade erst umgestellt, so sieht `auftrag.py fertig` von außen aus
    assert "wartet zehn Minuten" in welt.lauf()[B]
    welt.zeit += 3600
    sperre = Path(welt.git("rev-parse", "--path-format=absolute", "--git-path", "index.lock", ort=welt.baum))
    sperre.write_text("")
    assert "wartet zehn Minuten" in welt.lauf()[B]
    sperre.unlink()
    welt.arbeitet = None      # nicht prüfbar
    assert "kann gerade nicht prüfen" in welt.lauf()[B] and welt.da() == (True, True)


def test_beginnt_zwischendurch_ein_agent_bleibt_github_liegen(welt):
    welt.vor["git update-ref"] = lambda: welt.arbeitet.add("orbitdesk")
    assert "arbeitet gerade ein Agent" in welt.lauf()[B] and welt.da() == (False, True)


def test_ohne_protokoll_keine_loeschung(welt, monkeypatch):
    monkeypatch.setattr(ba, "datei", lambda: welt.repo)      # ein Ordner lässt sich nicht beschreiben
    assert "unterbrochen" in welt.lauf()[B] and welt.da() == (True, True)


def test_hoechstens_zwei_je_durchgang_und_ohne_github_gar_nichts(welt):
    namen = [f"fix/orbitdesk-teil-{n}" for n in (1, 2, 3)]
    welt.git("update-ref", "-d", "refs/heads/" + B)
    welt.git("push", "-q", "origin", *(f"{welt.sha}:refs/heads/{n}" for n in namen), ":refs/heads/" + B)      # nur noch auf GitHub
    for n in namen:
        welt.pr(welt.sha, n)
    gruende = welt.lauf()
    assert list(gruende) == [namen[2]] and "nächsten Durchgänge" in gruende[namen[2]]
    welt.git("remote", "set-url", "origin", str(welt.fern) + "-weg")
    with pytest.raises(subprocess.CalledProcessError):
        welt.lauf()
    assert welt.da(namen[2]) == (False, True)


def test_takt_nur_alle_fuenf_minuten_und_nur_auf_main(welt):
    quellen = dict(run=welt.run, prs_fn=lambda *_: (welt.prs, set()), arbeitende_fn=lambda: {"orbitdesk"})
    ba.takt(welt.repo, lambda: welt.zeit, darf=lambda: False, **quellen)
    assert ba.gruende() == {} and welt.befehle == []
    ba.takt(welt.repo, lambda: welt.zeit, **quellen)
    assert ba.gruende() == {}      # noch im selben Takt
    ba.takt(welt.repo, lambda: welt.zeit + 301, **quellen)
    assert "arbeitet gerade ein Agent" in ba.gruende()[B]


def test_github_listen_auch_unvollstaendig():
    def run(befehl, _repo):
        assert befehl[:3] == ["gh", "pr", "list"]
        return json.dumps(offen if "open" in befehl else [dict(number=9)])
    offen = [dict(headRefName="feat/a-b-1", baseRefName="feat/a-c-2")]
    assert ba._prs(Path("."), run) == ([dict(number=9)], {"feat/a-b-1", "feat/a-c-2"})
    offen = offen * ba.PRS_MAX
    with pytest.raises(ValueError):
        ba._prs(Path("."), run)


@pytest.fixture()
def quellen(monkeypatch, tmp_path):
    """Leere Ablagen aller vier Programme."""
    (tmp_path / "status").mkdir()
    (tmp_path / "codex").mkdir()
    monkeypatch.setattr(ba.signale, "daten_ordner", lambda: tmp_path)
    monkeypatch.setattr(ba.chat_discovery, "codex_sessions_ordner", lambda: tmp_path / "codex")
    monkeypatch.setattr(ba.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"detail": "Bereit für Eingabe"})
    monkeypatch.setattr(ba.chat_discovery, "antigravity_db_pfad", lambda: tmp_path / "agy.db")
    monkeypatch.setattr(ba.chat_discovery, "hermes_db_pfad", lambda: tmp_path / "hermes.db")

    def hermes(*zeilen):
        with sqlite3.connect(tmp_path / "hermes.db") as con:
            con.execute("create table if not exists sessions (title text, last_activity_at real)")
            con.executemany("insert into sessions values (?, ?)", zeilen)
        con.close()
    return tmp_path, hermes


def test_unvollstaendige_chatliste_haelt_das_loeschen_auf(quellen, monkeypatch):
    ordner, hermes = quellen
    monkeypatch.setattr(ba.chat_inspektor, "wer_rechnet_gerade", lambda: [])
    alt = time.time() - 7200
    for n in range(14):      # zehn sind frisch, das fasst die Liste noch
        (ordner / "codex" / f"rollout-{n}.jsonl").write_text("{}", encoding="utf-8")
        if n > 9:
            os.utime(ordner / "codex" / f"rollout-{n}.jsonl", (alt, alt))
    hermes(("Alt", alt), (None, alt), ("Neu", time.time() - 1200), (None, time.time() - 900))      # ohne Titel ist dort der Normalfall
    with sqlite3.connect(ordner / "agy.db") as con:
        con.execute("create table conversation_summaries (title text, last_modified_time text)")
        con.execute("insert into conversation_summaries values ('Neu', ?)", ((datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(" "),))
    con.close()
    assert ba.arbeitende() == set()
    (ordner / "codex" / "alt.json").write_text("{}", encoding="utf-8")      # beide Ablagen teilen sich die zehn Plätze der Liste
    with pytest.raises(ValueError, match="zu viele"):
        ba.arbeitende()


@pytest.mark.parametrize("wie", ["ohne Titel", "keine Datenbank", "frisch benutzt", "Codex unlesbar"])
def test_unlesbares_programm_haelt_das_loeschen_auf(quellen, monkeypatch, wie):
    ordner, hermes = quellen
    monkeypatch.setattr(ba.chat_inspektor, "wer_rechnet_gerade", lambda: [])
    if wie == "ohne Titel":
        hermes((None, time.time() - 60))
    elif wie == "frisch benutzt":      # ob er ruht, ließe sich bei einem Lesefehler nicht erkennen
        hermes(("Neu", time.time() - 60))
    elif wie == "Codex unlesbar":
        (ordner / "codex" / "rollout-1.jsonl").write_text("{}", encoding="utf-8")
        monkeypatch.setattr(ba.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"detail": "Keine Session-Datei"})
    else:
        (ordner / "hermes.db").write_text("keine Datenbank, nur Text " * 50, encoding="utf-8")
    with pytest.raises((ValueError, sqlite3.Error)):
        ba.arbeitende()


def test_aufraeumen_haelt_den_folgedienst_nie_auf(monkeypatch):
    beginnt, weiter, laeufe = threading.Event(), threading.Event(), []

    def langsam(*_a, **_k):
        laeufe.append(1)
        beginnt.set()
        weiter.wait(10)
    monkeypatch.setattr(ba, "_stand", {"naechster": 0.0, "gruende": {}, "versucht": {}})
    monkeypatch.setattr(ba, "_faden", None)
    monkeypatch.setattr(ba, "takt", langsam)
    ab = time.monotonic()
    ba.anstossen(Path("."))
    assert beginnt.wait(5)
    ba.anstossen(Path("."))      # der erste Lauf hängt noch
    assert time.monotonic() - ab < 5 and laeufe == [1]
    weiter.set()
    ba._faden.join(5)
    assert not ba._faden.is_alive()


def test_wer_arbeitet_wird_am_thema_oder_am_ordner_erkannt(monkeypatch):
    chats = [dict(thema="weiterbildung", harness="Claude", session_id="a"), dict(thema="", harness="Codex", session_id="b"), dict(thema="", harness="Codex", session_id="c")]
    monkeypatch.setattr(ba, "_liste_vollstaendig", lambda: None)
    monkeypatch.setattr(ba.chat_inspektor, "wer_rechnet_gerade", lambda: chats)
    monkeypatch.setattr(ba.la, "protokoll_finden", lambda _h, s: Path(s))
    monkeypatch.setattr(ba.la, "arbeitsordner", lambda p: "C:/x/wt-typefree/src" if p.name == "b" else "C:/x")
    assert ba.arbeitende() == {"examtrainer", "typefree", ba.UNBEKANNT}


def test_grund_steht_am_gelandeten_eintrag(monkeypatch, tmp_path):
    monkeypatch.setattr(ba, "_stand", {"naechster": 0.0, "gruende": {B: "Darum."}, "versucht": {}})
    monkeypatch.setattr(ld, "_cache", {})

    def runner(befehl, _repo):
        if befehl[:3] == ["gh", "pr", "list"] and "merged" in befehl:
            return json.dumps([dict(number=9, title="Karte", headRefName=B, mergedAt="2026-12-29T08:00:00Z"), dict(number=7, title="Alt", headRefName="feat/orbitdesk-alt-6")])
        return B + "\n" if befehl[:2] == ["git", "for-each-ref"] else "[]" if befehl[0] == "gh" else ""
    gelandet = ld.board_daten(tmp_path, themen_fn=list, runner=runner, wechsel_fn=list, gelandet=True)["gelandet"]
    assert [(p["aufzuraeumen"], p.get("liegt_grund")) for p in gelandet] == [(True, "Darum."), (False, None)]
    assert "liegt_grund" in lt.GELANDET


def test_ablauf_nennt_jede_loeschung_einmal():
    jetzt = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)

    def vermerken(name, ort, minute):
        ba._vermerken("geloescht", dict(branch=name, commit="a" * 40, ort=ort, pr=9, projekt="orbitdesk"), lambda: (jetzt + timedelta(minutes=minute)).timestamp())
    pr = dict(nummer=900, branch=B, projekt="orbitdesk", ci="gruen", pr_commit="a", merge="bereit", landung=dict(frei=False), rot=[])
    oc.fortschreiben({"prs": [dict(pr, nummer=1, branch="feat/orbitdesk-alt-1")]}, jetzt)
    oc.fortschreiben({"prs": [pr]}, jetzt)
    vermerken(B, "PC", 1)
    weg = {"gelandet": [dict(nummer=900, branch=B, projekt="orbitdesk", titel="Karte", gemergt="", aufzuraeumen=False)]}
    oc.fortschreiben(weg, jetzt + timedelta(minutes=1, seconds=5))
    assert not any("elöscht" in e["text"] or "Aufgeräumt" in e["text"] for e in oc.alle())      # GitHub kommt noch
    vermerken(B, "GitHub", 1)
    vermerken("fix/orbitdesk-rest-7", "GitHub", 1)
    for minute in (3, 4, 30):
        oc.fortschreiben(weg, jetzt + timedelta(minutes=minute))
    assert [e["text"] for e in oc.alle() if "elöscht" in e["text"] or "Aufgeräumt" in e["text"]] == [
        "orbitdesk #8: OrbitDesk hat den fertigen Branch auf dem PC und auf GitHub gelöscht. Seine Arbeit ist in main.",
        "orbitdesk #7: OrbitDesk hat den fertigen Branch auf GitHub gelöscht. Seine Arbeit ist in main."]


def test_karte_zeigt_den_grund():
    from test_leitwarte_vorlesen import _js
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    fn = js[js.index("function gelandetKarte("):js.index("// #756: „Erledigt“ nach Projekten")]
    erg = _js(fn + """var k = []; karte = function () { k.push(arguments); }; harnessVon = function () { return ""; };
var aufgabeNr = function () { return "#8"; }, datum = function () { return "heute"; };
gelandetKarte({}, { nummer: 9, titel: "Karte", branch: "b", gemergt: "", aufzuraeumen: true, liegt_grund: "Darum." });
gelandetKarte({}, { nummer: 9, titel: "Karte", branch: "b", gemergt: "", aufzuraeumen: true });
console.log(JSON.stringify(k.map(function (a) { return [a[2], a[8].zeilen.length]; })));""")
    assert erg[0][0].endswith("Bleibt liegen: Darum.") and erg[0][1] == 4 and "liegen" not in erg[1][0] and erg[1][1] == 3
