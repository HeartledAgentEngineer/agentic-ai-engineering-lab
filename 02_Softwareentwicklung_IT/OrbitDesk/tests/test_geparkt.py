"""#634: Eine offene Entscheidung hält nur ihre Aufgabe auf. Geparkt wird nur Gesichertes, nichts geht verloren."""
from __future__ import annotations

import json
import subprocess
import time
from types import SimpleNamespace

import pytest

from orbitdesk import folgestart as fs, geparkt as gp, issue_reihenfolge as ir


def g(ort, *args):
    return subprocess.run(["git", *args], cwd=ort, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(gp.chat_inspektor, "ist_sensibles_thema", lambda _: False)
    w = SimpleNamespace(gesendet=[], ok=True, issues={7: "Probe", 8: "Baut auf #7 auf", 9: "Frei"}, uhr=time.time)
    monkeypatch.setattr(gp.ld, "worktrees_lesen", lambda _: [])
    w.run = lambda befehl, _ort: json.dumps([dict(number=n, title=f"Alpha v0.{n}: X", labels=[{"name": "projekt:alpha"}], body=t)
                                             for n, t in w.issues.items()])
    monkeypatch.setattr(gp.naechste, "__defaults__", (w.run,))
    w.bitten = lambda nr=7: gp.bitten(tmp_path, "alpha", nr, f"feat/alpha-probe-{nr}", "Soll ich die Daten löschen?")
    w.phase = lambda nr=7: gp.offene("alpha").get(nr, {}).get("phase")
    return w


@pytest.fixture()
def baum(tmp_path, welt):
    fern, wt = tmp_path / "fern.git", tmp_path / "wt-alpha"
    g(tmp_path, "init", "-q", "--bare", "-b", "main", str(fern))
    g(tmp_path, "clone", "-q", str(fern), str(wt))
    for k, v in (("user.name", "Probe"), ("user.email", "probe@example.invalid"), ("core.hooksPath", str(tmp_path / "keine"))):
        g(wt, "config", k, v)
    (wt / "a.txt").write_text("eins\n")
    g(wt, "add", "a.txt")
    g(wt, "commit", "-qm", "Anfang")
    g(wt, "push", "-q", "origin", "HEAD:main")
    g(wt, "switch", "-qc", "feat/alpha-probe-7")
    (wt / "b.txt").write_text("Arbeit\n")
    g(wt, "add", "b.txt")
    g(wt, "commit", "-qm", "Arbeit")
    return wt


def test_die_bitte_nennt_die_naechste_unabhaengige_aufgabe(welt):
    text = welt.bitten()
    assert "Issue #9 von main" in text and "parken alpha 7" in text and "Verwirf nichts" in text      # 8 baut auf 7 auf
    assert welt.phase() == "gebeten" and not welt.bitten()      # nicht doppelt


def test_ohne_folgeaufgabe_oder_bei_zwei_geparkten_wartet_das_projekt(welt):
    welt.issues = {7: "", 8: "Baut auf #7 auf"}
    assert welt.bitten() == "" and welt.phase() is None
    welt.issues = {n: "" for n in (7, 8, 9, 10)}
    assert welt.bitten(7) and welt.bitten(8) and welt.bitten(9) == ""


def test_parken_und_zurueckholen_verliert_nichts(welt, baum, tmp_path):
    welt.bitten()
    with pytest.raises(fs.Warten, match="gepusht"):
        gp.parken(tmp_path, "alpha", 7, baum)
    g(baum, "push", "-q", "origin", "HEAD")
    (baum / "offen.txt").write_text("nicht gesichert\n")
    with pytest.raises(fs.Warten, match="Offene Änderungen"):
        gp.parken(tmp_path, "alpha", 7, baum)
    assert (baum / "offen.txt").exists() and g(baum, "branch", "--show-current") == "feat/alpha-probe-7"
    (baum / "offen.txt").unlink()
    gp.parken(tmp_path, "alpha", 7, baum)
    assert welt.phase() == "geparkt" and g(baum, "branch", "--show-current") == "" and not (baum / "b.txt").exists()
    assert gp.branches() == {"feat/alpha-probe-7"}
    with pytest.raises(fs.Warten, match="noch nicht beantwortet"):
        gp.holen(tmp_path, "alpha", 7, baum)
    # main wandert weiter, danach kommt die Aufgabe mit der Antwort zurück
    (baum / "c.txt").write_text("neu\n")
    g(baum, "add", "c.txt")
    g(baum, "commit", "-qm", "Andere Aufgabe")
    g(baum, "push", "-q", "origin", "HEAD:main")
    g(baum, "switch", "-q", "--detach", "origin/main")
    gp.antworten("alpha", 7, "Ja, lösche nur die Kopie.")
    gp.antworten("alpha", 7, "Nein, doch nicht.")      # anders entschieden, während der Auftrag schon unterwegs war
    text = gp.holen(tmp_path, "alpha", 7, baum)
    assert "main ist eingefügt" in text and "Nein, doch nicht." in text and "Kopie" not in text
    with pytest.raises(fs.Warten):      # ein zweiter, verspäteter Auftrag bewirkt nichts
        gp.holen(tmp_path, "alpha", 7, baum)
    assert (baum / "b.txt").exists() and (baum / "c.txt").exists() and welt.phase() is None


def test_konflikt_mit_main_bleibt_im_ordner_liegen(welt, baum, tmp_path):
    (baum / "a.txt").write_text("von der Aufgabe\n")
    g(baum, "commit", "-qam", "A geändert")
    g(baum, "push", "-q", "origin", "HEAD")
    welt.bitten()
    gp.parken(tmp_path, "alpha", 7, baum)
    (baum / "a.txt").write_text("von main\n")
    g(baum, "commit", "-qam", "A in main")
    g(baum, "push", "-q", "origin", "HEAD:main")
    gp.antworten("alpha", 7, "Ja")
    assert "Konflikt" in gp.holen(tmp_path, "alpha", 7, baum)
    assert g(baum, "branch", "--show-current") == "feat/alpha-probe-7" and "von der Aufgabe" in (baum / "a.txt").read_text()


def test_die_antwort_geht_genau_einmal_an_den_freien_chat(welt, baum, tmp_path, monkeypatch):
    g(baum, "push", "-q", "origin", "HEAD")
    welt.bitten()
    gp.parken(tmp_path, "alpha", 7, baum)
    monkeypatch.setattr(gp.projekt_folge, "weiter", lambda: {"alpha": ""})
    monkeypatch.setattr(gp.fd, "_bindung", lambda *a, **k: ("codex", "chat-1"))
    monkeypatch.setattr(gp.fd, "_ordner", lambda *a: baum)
    monkeypatch.setattr(gp.fd, "_chat", lambda p: p)
    monkeypatch.setattr(gp.fd, "_frei", lambda *a: None)
    monkeypatch.setattr(gp.fd, "_bereit", lambda *a: None)
    monkeypatch.setattr(gp.chat_nachricht, "senden", lambda h, s, t, text, **k: welt.gesendet.append(text) or SimpleNamespace(ok=welt.ok))
    gp.takt(tmp_path)
    assert not welt.gesendet      # noch keine Antwort
    gp.antworten("alpha", 7, "Nein, behalten.")
    g(baum, "switch", "-qc", "feat/alpha-andere-9")
    gp.takt(tmp_path)
    assert not welt.gesendet      # die laufende Aufgabe geht vor
    g(baum, "switch", "-q", "--detach", "origin/main")
    gp.takt(tmp_path)
    gp.takt(tmp_path)
    with pytest.raises(fs.Warten):      # solange der Chat zurückholt, startet nichts anderes
        gp.ohne_geparkte("alpha", [dict(number=n, body=t) for n, t in welt.issues.items()])
    assert len(welt.gesendet) == 1 and "Nein, behalten." not in welt.gesendet[0] and "holen alpha 7" in welt.gesendet[0]


@pytest.fixture()
def zwei(welt, tmp_path, monkeypatch):
    """Zwei beantwortete Aufgaben, der Chat ist frei."""
    welt.issues = {n: "" for n in (7, 8, 9)}
    for nr in (7, 8):
        welt.bitten(nr)
        gp._wechsel(gp.offene("alpha")[nr], "beantwortet", antwort="Ja", zeit=time.time() + nr)
    monkeypatch.setattr(gp.projekt_folge, "weiter", lambda: {"alpha": ""})
    monkeypatch.setattr(gp.fd, "_bindung", lambda *a, **k: ("codex", "chat-1"))
    monkeypatch.setattr(gp.fd, "_ordner", lambda *a: tmp_path)
    monkeypatch.setattr(gp, "_git", lambda _ort: lambda *a: "")
    monkeypatch.setattr(gp.fd, "_chat", lambda p: p)
    monkeypatch.setattr(gp.fd, "_frei", lambda *a: None)
    monkeypatch.setattr(gp.fd, "_bereit", lambda *a: None)
    monkeypatch.setattr(gp.chat_nachricht, "senden", lambda h, s, t, text, **k: welt.gesendet.append(text) or SimpleNamespace(ok=welt.ok))
    return welt


def test_zwei_beantwortete_kommen_nacheinander_zurueck(zwei, tmp_path):
    gp.takt(tmp_path)
    gp.takt(tmp_path)
    assert len(zwei.gesendet) == 1 and zwei.phase(7) == "versand" and zwei.phase(8) == "beantwortet"


def test_gescheiterter_oder_folgenloser_rueckruf_laesst_sich_wiederholen(zwei, tmp_path):
    zwei.ok = False
    gp.takt(tmp_path)
    assert zwei.phase(7) == "geparkt" and "noch einmal" in gp.status()["7"]["text"]
    zwei.ok, vorher = True, len(zwei.gesendet)
    gp.antworten("alpha", 7, "Ja, wirklich")
    gp._wechsel(gp.offene("alpha")[8], "fertig")
    gp.takt(tmp_path)
    assert zwei.phase(7) == "versand"
    gp.takt(tmp_path, lambda: time.time() + 1000)
    assert zwei.phase(7) == "geparkt" and len(zwei.gesendet) == vorher + 1      # von selbst geht nichts doppelt hinaus


def test_wechselt_die_zustaendigkeit_geht_nichts_hinaus(zwei, tmp_path, monkeypatch):
    besitzer = iter([("codex", "chat-1"), ("claude", "chat-9")] * 2)
    monkeypatch.setattr(gp.fd, "_bindung", lambda *a, **k: next(besitzer))
    gp.takt(tmp_path)
    assert not zwei.gesendet and zwei.phase(7) == "beantwortet"


def test_folgestart_laesst_geparktes_und_darauf_aufbauendes_aus(welt):
    welt.bitten()
    issues = [dict(number=n, body=t) for n, t in welt.issues.items()]
    assert [i["number"] for i in gp.ohne_geparkte("alpha", issues)] == [9]
    assert [i["number"] for i in gp.ohne_geparkte("alpha", issues[1:])] == [8, 9]      # 7 ist geschlossen: erledigt
    assert welt.phase() is None


def test_nicht_befolgte_bitte_verfaellt(welt, tmp_path):
    welt.bitten()
    gp.takt(tmp_path, lambda: time.time() + 3600)
    assert welt.phase() is None and not gp.status()


@pytest.mark.parametrize("nr, phase, frage, soll", [
    (7, "erledigt", "Soll ich die Daten löschen?", "Soll ich die Daten löschen?"), (7, "wartet", "", "Soll ich die Daten löschen?"),
    (9, "gesendet", "", "Zu Issue #7: Soll ich die Daten löschen?"),
    (7, "nutzer", "Welche Farbe?", "Welche Farbe? Noch offen: Soll ich die Daten löschen?")])
def test_die_frage_geht_nie_verloren(welt, tmp_path, monkeypatch, nr, phase, frage, soll):
    from orbitdesk import orbi_anstoss as oa
    monkeypatch.setattr(oa.chat_inspektor, "ist_sensibles_thema", lambda _: False)
    welt.bitten()
    oa._merken(dict(projekt="alpha", issue=nr, beleg="b", stand="s", frage=frage, antwort="", zeit=time.time(), phase=phase, zahl=0, gesamt=0))
    gp.takt(tmp_path, lambda: time.time() + 3600)
    assert oa._zeilen()["alpha"]["phase"] == "nutzer" and oa._zeilen()["alpha"]["frage"] == soll
    assert oa.status()["alpha"]["frage"] == soll


def test_leere_antwort_und_fremde_aufgabe_werden_abgelehnt(welt):
    for nr, text in ((7, "Ja"), (7, "  ")):
        with pytest.raises(ValueError):
            gp.antworten("alpha", nr, text)
