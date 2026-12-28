"""Tests für die Auskunft über das nächste freie Kontingent (`limit_waechter.py`)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
import pytest

from orbitdesk import limit_waechter, signale


@pytest.fixture
def test_umgebung(tmp_path, monkeypatch):
    daten_ordner = tmp_path / "daten"
    daten_ordner.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten_ordner))
    return daten_ordner


def test_naechster_limit_reset_bericht(monkeypatch):
    jetzt = datetime(2026, 11, 8, 4, 30, tzinfo=timezone.utc)
    reset_zeit = jetzt + timedelta(hours=1, minutes=15)

    fake_fenster = (
        signale.Fenster("5h", 95.0, reset=reset_zeit),
        signale.Fenster("Woche", 20.0, reset=jetzt + timedelta(days=2)),
    )
    fake_konti = [signale.Kontingent("Claude", fake_fenster, stand=jetzt)]
    monkeypatch.setattr(signale, "alle_lesen", lambda jetzt=None: fake_konti)

    res = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert res is not None
    harness, uhr, diff = res
    assert "Claude" in harness
    assert diff == 75 * 60

    bericht = limit_waechter.naechster_limit_reset_bericht(jetzt=jetzt)
    assert "Claude" in bericht or "Minute" in bericht or "Stunde" in bericht


@pytest.fixture
def messung(test_umgebung):
    jetzt = datetime(2026, 11, 8, 4, 30, tzinfo=timezone.utc)

    def schreiben(fenster, alter=timedelta(0)):
        signale.gemini_schreiben({n: {"used_percent": p, "resets_at": r and (jetzt + r).isoformat()} for n, (p, r) in fenster.items()},
                                 jetzt=jetzt - alter, datei=signale.gemini_datei())

    def probe(alter):
        (test_umgebung / "antigravity_probes.json").write_text(json.dumps(
            {"argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": (jetzt - alter).isoformat()}}), encoding="utf-8")
    return jetzt, schreiben, probe


def test_neuere_429_probe_schlaegt_eine_freie_messung(messung):
    """R127-2/R133 und R128/R133: auch bei alter Messung nie „alle Kontingente sind frei“."""
    jetzt, schreiben, probe = messung
    for messalter, probenalter in ((timedelta(minutes=2), timedelta(minutes=1)), (timedelta(hours=5), timedelta(hours=4))):
        schreiben({"Gemini Woche": (20.0, None)}, messalter)
        probe(probenalter)
        assert limit_waechter.naechster_limit_reset(jetzt=jetzt)[0] == "Antigravity"
    bericht = limit_waechter.naechster_limit_reset_bericht(jetzt=jetzt).lower()
    assert "alle kontingente sind frei" not in bericht and "re-probe" in bericht


def test_nebengruppe_im_limit_wird_genannt(messung):
    """R129: GPT/Claude 5h ist voll, obwohl die Gemini-Woche noch Platz hat."""
    jetzt, schreiben, _ = messung
    schreiben({"Gemini Woche": (83.3, timedelta(hours=3)), "GPT/Claude 5h": (100.0, timedelta(hours=2))})
    name, _uhr, sekunden = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert "GPT/Claude 5h" in name and sekunden is not None


def test_frueherer_antigravity_reset_schlaegt_spaeteren_claude_reset(messung, monkeypatch):
    """R130-1/R133."""
    jetzt, schreiben, _ = messung
    monkeypatch.setattr(signale, "alle_lesen", lambda *a, **k: [
        signale.Kontingent("Claude", (signale.Fenster("5h", 95.0, reset=jetzt + timedelta(minutes=75)),), stand=jetzt)])
    schreiben({"Gemini Woche": (100.0, timedelta(minutes=20))})
    name, _uhr, sekunden = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert (name, sekunden) == ("Antigravity Gemini Woche", 20 * 60)


def test_ohne_wochenquote_nie_alles_frei(messung):
    """R130-2/R131-2."""
    jetzt, schreiben, _ = messung
    schreiben({"Gemini 5h": (20.0, None), "Gemini Woche": (None, None)})
    bericht = limit_waechter.naechster_limit_reset_bericht(jetzt=jetzt).lower()
    assert "alle kontingente sind frei" not in bericht and "unbekannt" in bericht
