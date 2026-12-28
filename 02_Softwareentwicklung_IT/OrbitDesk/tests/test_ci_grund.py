"""#677: Eine rote Prüfung nennt ihren Grund. Gelesen wird je Stand einmal, danach bleibt kurz stehen, was rot war."""
from __future__ import annotations

import json
import subprocess

import pytest

from orbitdesk import ci_grund as cg, leitwarte_daten as ld, leitwarte_ui

LINK = "https://github.com/x/y/actions/runs/1/job/22"
PROTOKOLL = """\ufeff2026-12-28T06:30:37.1Z tests/test_a.py ..F
2026-12-28T06:30:37.2Z \x1b[31mE       AssertionError: assert 1 == 2\x1b[0m
2026-12-28T06:30:37.3Z E         
2026-12-28T06:30:37.4Z FAILED tests/test_a.py::test_name_stimmt - AssertionError: assert 1 == 2
2026-12-28T06:30:37.5Z FAILED tests/test_a.py::test_zwei - x
2026-12-28T06:30:37.6Z ##[error]Process completed with exit code 1."""


def pr(ci="rot", oid="a" * 40, **k):
    return dict(nummer=7, branch="fix/alpha-x-3", ci=ci, oid=oid, fremd=False, rot=[{"name": "Tests", "link": LINK}] if ci == "rot" else []) | k


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(cg, "_datei", lambda: tmp_path / "ci.json")
    monkeypatch.setattr(cg.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    rufe = []

    def takt(prs, jetzt=1000.0, antwort=PROTOKOLL):
        def run(befehl, _ort):
            rufe.append(befehl)
            if isinstance(antwort, Exception):
                raise antwort
            return antwort
        cg.takt(tmp_path, uhr=lambda: jetzt, prs_fn=lambda: prs, run=run)
        return cg.status(prs, uhr=lambda: jetzt)
    takt.rufe = rufe
    return takt


def test_der_grund_steht_da_und_wird_nur_einmal_gelesen(welt):
    g = welt([pr()])["7"]
    assert (g["lage"], g["pruefung"], g["test"], g["datei"], g["weitere"]) == ("rot", "Tests", "test_name_stimmt", "test_a.py", 1)
    assert g["zeilen"] == ["AssertionError: assert 1 == 2"] and g["link"] == LINK
    welt([pr()], 5000.0)
    assert len(welt.rufe) == 1 and welt.rufe[0][-1] == "repos/x/y/actions/jobs/22/logs"
    welt([pr(oid="b" * 40)], 5000.0)
    assert len(welt.rufe) == 2      # neuer Stand, neuer Grund


def test_ohne_protokoll_bleibt_die_pruefung_genannt_und_es_hoert_auf(welt):
    for n in range(8):
        g = welt([pr()], 1000.0 + n * 200, OSError("weg"))["7"]
    assert g["pruefung"] == "Tests" and g["zeilen"] is None and len(welt.rufe) == cg.VERSUCHE


def test_nach_der_reparatur_bleibt_der_grund_kurz_stehen(welt):
    welt([pr()])
    assert welt([pr("laeuft", "b" * 40)], 1100.0) == {}
    g = welt([pr("gruen", "b" * 40)], 1200.0)["7"]
    assert g["lage"] == "war rot" and g["test"] == "test_name_stimmt"
    assert welt([pr("gruen", "b" * 40)], 1200.0 + cg.NACHKLANG_S + 1) == {}


def test_sensibles_und_fremdes_bleibt_aussen_vor(welt):
    assert welt([pr(branch="fix/geheim-x-3"), pr(fremd=True, nummer=8)]) == {} and not welt.rufe


def test_die_sammelpruefung_steht_hinten():
    rollup = [dict(name="A ok", conclusion="FAILURE", detailsUrl=LINK), dict(name="Tests", conclusion="FAILURE", detailsUrl="https://boese.example/x"),
              dict(name="Gut", conclusion="SUCCESS")]
    assert ld.rote_pruefungen(rollup) == [{"name": "Tests", "link": ""}, {"name": "A ok", "link": LINK}] and ld.rote_pruefungen(None) == []


def test_der_satz_nennt_pruefung_und_test():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function rotSatz("):js.index("  function rotDetail(")] + js[js.index("  function rotKurz("):js.index("  // #343: Plakette trennt")]
    aus = subprocess.run(["node", "-"], input="""var board = { ci_gruende: { 7: { lage: "rot", pruefung: "Tests", weitere_pruefungen: 1, test: "test_name_stimmt", weitere: 0 } } };
""" + teil + """console.log(JSON.stringify([rotSatz({ nummer: 7 }), rotSatz({ nummer: 8 }), rotKurz(board.ci_gruende[7])]));""",
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    assert json.loads(aus) == ["Die Prüfung „Tests“ ist fehlgeschlagen (und 1 weitere). Gescheitert ist der Test „name stimmt“.",
                               "Eine Prüfung auf GitHub ist fehlgeschlagen.", "name stimmt"]
