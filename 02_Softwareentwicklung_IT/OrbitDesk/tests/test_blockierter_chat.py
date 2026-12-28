"""#694: Hängt der Claude-Chat an einer Frage, startet ein anderes Programm. Ein liegen gebliebener Auftrag wird vorher zurückgezogen."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import chat_nachricht, fortsetzen as fo, geparkt as gp
from test_fortsetzen import welt  # noqa: F401
from test_geparkt import welt as parkwelt  # noqa: F401

SITZUNG = "11111111-2222-4333-8444-555555555555"


@pytest.fixture()
def haengt(welt, monkeypatch):  # noqa: F811
    welt.chats[("alpha", "claude")] = SITZUNG
    welt.lage = "wartet"
    monkeypatch.setattr(fo.claude_wecken, "lage", lambda s: welt.lage if s == SITZUNG else "ruht")

    def liegt(minuten=5):
        nid = fo.av.neue_id()
        ordner = chat_nachricht._sitzung_ordner("claude", SITZUNG)
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / f"{nid}.json").write_text(json.dumps({"id": nid, "nachricht": "x", "zeit": fo._jetzt()}), encoding="utf-8")
        zeit = (datetime.now(timezone.utc) - timedelta(minutes=minuten)).isoformat()
        fo._merken("alpha", dict(zeit=zeit, programm="claude", branch="", status="gesendet", nid=nid, sitzung=SITZUNG, nummer=12))
        return ordner, nid
    welt.liegt = liegt
    return welt


def test_eine_neue_aufgabe_weicht_aus_und_sagt_es(haengt):
    e = fo.karte("alpha", 12, "Bitte übernimm Issue #12")
    assert e.ziel == "codex" and "wartet auf eine Antwort von dir" in fo.karte_text(e)
    e = fo.karte("alpha", 12, "Bitte übernimm Issue #12", "claude")      # ausdrücklich Claude: nicht still ein anderes
    assert "wartet auf eine Antwort" in e.grund and "nichts gestartet" in fo.karte_text(e)
    haengt.lage = "ruht"
    assert fo.karte("alpha", 12, "Bitte übernimm Issue #12").ziel == "claude"


def test_ein_liegender_auftrag_wird_zurueckgezogen_bevor_ein_anderer_startet(haengt):
    haengt.lage = "unbekannt"
    ordner, nid = haengt.liegt()
    assert "#12" in fo.liegen_geblieben()["alpha"]["text"]
    ok, text = fo.karte_starten("alpha", 12, "Bitte übernimm Issue #12")
    assert ok and [s[0] for s in haengt.gesendet] == ["codex"], text
    assert not (ordner / f"{nid}.json").exists() and (ordner / chat_nachricht.ERLEDIGT / f"{nid}.json").exists()
    assert not fo.liegen_geblieben()


def test_ein_abgeholter_auftrag_startet_nicht_doppelt(haengt, monkeypatch):
    ordner, nid = haengt.liegt()
    monkeypatch.setattr(chat_nachricht, "beanspruchen", lambda *a: [])      # der Hook war im selben Moment schneller
    ok, text = fo.karte_starten("alpha", 12, "Bitte übernimm Issue #12")
    assert not ok and "abgeholt" in text and not haengt.gesendet


def test_frische_auftraege_gelten_nicht_als_liegen_geblieben(haengt):
    haengt.liegt(minuten=1)
    assert not fo.liegen_geblieben()
    ok, text = fo.karte_starten("alpha", 12, "Bitte übernimm Issue #12")
    assert not ok and "kein zweiter Start" in text


def test_der_auftrag_einer_anderen_aufgabe_bleibt_liegen(haengt):
    ordner, nid = haengt.liegt()
    ok, text = fo.karte_starten("alpha", 13, "Bitte übernimm Issue #13")
    assert not ok and "#12" in text and not haengt.gesendet and (ordner / f"{nid}.json").exists()


@pytest.mark.parametrize("programm", ["codex", "claude"])
@pytest.mark.parametrize("ort, aktiv, startet", [("erledigt", False, False), ("unterwegs", False, False), ("begonnen", True, False), ("begonnen", False, True)])
def test_auch_ein_alter_abgeholter_auftrag_startet_nicht_doppelt(haengt, monkeypatch, ort, aktiv, startet, programm):
    ordner, nid = haengt.liegt(minuten=40)
    ziel = ordner / (chat_nachricht.UNTERWEGS if ort == "unterwegs" else chat_nachricht.ERLEDIGT)
    ziel.mkdir(exist_ok=True)
    (ordner / f"{nid}.json").replace(ziel / (f"{nid}.1.1.json" if ort == "unterwegs" else f"{nid}.json"))
    monkeypatch.setattr(chat_nachricht, "_arbeit_begonnen", lambda *a: ort == "begonnen")
    monkeypatch.setattr(fo.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": aktiv})
    haengt.lage = "ruht"
    ok, text = fo.karte_starten("alpha", 12, "Bitte übernimm Issue #12", programm)
    assert ok is startet and len(haengt.gesendet) == int(startet), text


def test_gestartet_wird_nur_das_angesagte_programm(haengt, monkeypatch):
    from orbitdesk import orbi_sitzung
    monkeypatch.setattr(orbi_sitzung.sprach_agent, "kontext_neu_anstossen", lambda: None)
    monkeypatch.setattr("orbitdesk.leitwarte_bindung.startsperre", lambda *a: "")
    sitzung = orbi_sitzung.Sitzung()
    monkeypatch.setattr(sitzung, "_themen", lambda: ["alpha"])
    roh = [{"werkzeug": "auftrag_delegieren", "args": {"thema": "alpha", "nachricht": "Bitte übernimm Issue #12"}}]
    d = sitzung.plan_vorschlagen("Starte Issue #12 in alpha mit dem Harness, der Kapazität hat.", roh, lambda s: None)
    assert d["wartet"] and "Codex" in d["antwort"]
    haengt.lage = "ruht"      # inzwischen wäre Claude wieder frei
    plan = sitzung.ausstehend[0]
    assert plan.startprogramm == "codex"


@pytest.mark.parametrize("branch, gemergt, phase, frage", [
    ("detached", 9e9, None, False), ("feat/alpha-probe-7", 9e9, None, False), ("feat/alpha-probe-7", 1, "gebeten", False),
    ("feat/alpha-neu-9", 0, None, True), ("detached", 0, "gebeten", False), ("feat/alpha-probe-7", 0, "gebeten", False)])
def test_die_parkbitte_endet_wenn_der_chat_weiterzieht(parkwelt, monkeypatch, tmp_path, branch, gemergt, phase, frage):  # noqa: F811
    from orbitdesk import orbi_anstoss as oa
    monkeypatch.setattr(gp.projekt_folge, "weiter", lambda *a: [])
    monkeypatch.setattr(gp.ld, "worktrees_lesen", lambda _: [dict(name="wt-alpha", branch=branch, pfad="")])
    parkwelt.bitten()
    wann = datetime.fromtimestamp(gemergt, timezone.utc).isoformat().replace("+00:00", "Z")
    gp.takt(tmp_path, run=lambda b, o: json.dumps([{"mergedAt": wann}] if gemergt else []))
    assert parkwelt.phase() == phase
    assert ("alpha" in oa._zeilen() and oa._zeilen()["alpha"]["phase"] == "nutzer") is frage


def test_nach_einer_pause_kommt_eine_gemergte_frage_nicht_zurueck(parkwelt, monkeypatch, tmp_path):  # noqa: F811
    from orbitdesk import orbi_anstoss as oa
    monkeypatch.setattr(gp.projekt_folge, "weiter", lambda *a: [])
    parkwelt.bitten()
    gp.takt(tmp_path, uhr=lambda: 9e9, run=lambda b, o: json.dumps([{"mergedAt": "2099-01-01T00:00:00Z"}]))
    assert parkwelt.phase() is None and "alpha" not in oa._zeilen()
