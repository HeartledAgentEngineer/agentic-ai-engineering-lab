"""#598: Auslastung von PC und GitHub messen, zusammenfassen und empfehlen."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime

import pytest

from orbitdesk import auslastung as al, leitwarte_ui, rechner, signale

JETZT = datetime(2026, 12, 28, 15, 0).timestamp()


@pytest.fixture(autouse=True)
def frisch(tmp_path, monkeypatch):
    monkeypatch.setattr(signale, "daten_ordner", lambda: tmp_path)
    monkeypatch.setattr(al, "_github_naechster", 0.0)
    al._pc.update(zeit=None, zaehler=None, speicher=None)
    al._pc["werte"].clear()


def _lauf(nr, status="completed", minuten=5):
    return dict(id=nr, status=status, run_started_at="2026-12-28T10:00:00Z", updated_at=f"2026-12-28T10:{minuten:02}:00Z")


def test_prozessor_wird_aus_zwei_messungen_berechnet_und_nicht_oefter_als_alle_drei_sekunden(monkeypatch):
    zaehler, gemessen = iter([(100, 1000), (150, 1200), (150, 1400)]), []
    monkeypatch.setattr(rechner, "prozessor_zaehler", lambda: gemessen.append(1) or next(zaehler))
    monkeypatch.setattr(rechner, "speicher_gb", lambda: (4.04, 16.0))
    assert al.status(lambda: JETZT)["pc"]["cpu"] is None and al.status(lambda: JETZT)["farbe"] == "grau"
    al.status(lambda: JETZT + 1)
    assert len(gemessen) == 1
    d = al.status(lambda: JETZT + 3)
    assert d["pc"] == dict(cpu=75, frei_gb=4.0, gesamt_gb=16.0) and d["farbe"] == "gruen"
    assert al.status(lambda: JETZT + 90)["pc"]["cpu"] is None      # lange Pause: der alte Wert zählt nicht mehr


def test_github_tagessumme_waechst_ohne_doppelt_zu_zaehlen_und_beginnt_taeglich_neu(tmp_path):
    seiten, befehle = [[_lauf(1), _lauf(2, "in_progress"), _lauf(3, "queued")], [_lauf(1), _lauf(2, minuten=10)], [_lauf(9, minuten=1)]], []
    def run(befehl, _repo):
        befehle.append(befehl)
        return json.dumps(dict(total_count=3, workflow_runs=seiten[len(befehle) - 1]))
    al.takt(tmp_path, lambda: JETZT, run)
    al.takt(tmp_path, lambda: JETZT + 60, run)
    assert len(befehle) == 1 and "per_page=100" in befehle[0][2]
    g = al.status(lambda: JETZT)["github"]
    assert (g["laufend"], g["wartend"], g["minuten"], g["erfasst"]) == (1, 1, 5, 1)
    al.takt(tmp_path, lambda: JETZT + 200, run)
    assert al.status(lambda: JETZT + 200)["github"]["minuten"] == 15
    assert al.status(lambda: JETZT + 2000)["github"]["alt"] is True
    assert al.status(lambda: JETZT + 86400)["github"] is None
    al.takt(tmp_path, lambda: JETZT + 86400, run)
    assert al.status(lambda: JETZT + 86400)["github"]["minuten"] == 1


@pytest.mark.parametrize("cpu,frei,wartend,farbe", [
    (None, 5, 0, "grau"), (20, 0.5, 0, "rot"), (95, 5, 0, "rot"), (20, 1.5, 0, "gelb"), (20, 5, 12, "gelb"), (20, 5, 0, "gruen")])
def test_empfehlung(cpu, frei, wartend, farbe):
    assert al.empfehlung(dict(cpu=cpu, frei_gb=frei), dict(wartend=wartend))[0] == farbe


def test_ohne_auskunft_des_systems_wird_nichts_behauptet(monkeypatch):
    monkeypatch.setattr(rechner.sys, "platform", "linux")
    assert rechner.prozessor_zaehler() is None and rechner.speicher_frei_gb() is None
    assert al.status(lambda: JETZT)["satz"] == "Wird gemessen."


def test_anzeige_nennt_werte_und_bleibt_eine_empfehlung():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function lastZeilen("):js.index("  function lastZeigen(")]
    aus = subprocess.run(["node", "-"], input=teil + """console.log(JSON.stringify([
      lastZeilen({ satz: "S", pc: { cpu: 40, frei_gb: 3.5, gesamt_gb: 16 }, github: { laufend: 2, wartend: 1, heute: 50, erfasst: 20, minuten: 180, zeit: "15:00" } }),
      lastZeilen({ satz: "S", pc: { cpu: null, frei_gb: null }, github: null })]));""",
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    voll, leer = json.loads(aus)
    assert "3,5 von 16 GB frei" in voll[2] and "2 laufende und 1 wartende" in voll[3] and "3 Stunden aus 20 erfassten" in voll[4]
    assert leer == ["S", "GitHub: noch kein Stand von heute", "Das ist eine Empfehlung. Starten kannst du immer."]
