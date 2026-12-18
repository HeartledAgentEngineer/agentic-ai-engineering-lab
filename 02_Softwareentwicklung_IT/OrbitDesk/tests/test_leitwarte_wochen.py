"""Abnahme #37: unabhängige Gruppenfenster in der Web-Leitwarte."""
import subprocess
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from master_schalter import agy_wochen, leitwarte_daten, uebersicht_modell as um

JETZT = datetime(2026, 12, 14, tzinfo=timezone.utc)


def daten(gruppe, **felder):
    buckets = [{"window": "5h", "remaining_fraction": 0.3}, {"window": "weekly", **felder}]
    return {"command": {"data": {"groups": [{"name": gruppe, "buckets": buckets}]}}}


@pytest.mark.parametrize("gruppe,name", agy_wochen.GRUPPEN.items())
@pytest.mark.parametrize("rest,verbrauch", [(0, 100), (1, 0), (0.25, 75)])
def test_wochenwerte(gruppe, name, rest, verbrauch):
    roh = daten(gruppe, remaining_fraction=rest, reset_time="2026-12-15T10:00:00Z")
    fenster = agy_wochen.auswerten(roh, JETZT)
    assert list(fenster) == [name]
    assert fenster[name].prozent == verbrauch
    assert fenster[name].reset == datetime(2026, 12, 15, 10, tzinfo=timezone.utc)


@pytest.mark.parametrize("gruppe", agy_wochen.GRUPPEN)
@pytest.mark.parametrize("felder", [
    {}, {"remaining_fraction": False}, {"remaining_fraction": 1.1},
    {"remaining_fraction": 0, "disabled": True},
    {"remaining_fraction": 0, "reset_time": "2026-12-13T23:59:59Z"},
])
def test_unbekannt_trotz_fuenfstundenwert(gruppe, felder):
    assert agy_wochen.auswerten(daten(gruppe, **felder), JETZT) == {}


def test_cli_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("agy", 15)

    monkeypatch.setattr(agy_wochen.shutil, "which", lambda name: name)
    monkeypatch.setattr(agy_wochen.subprocess, "run", timeout)
    assert agy_wochen.messen() == {}


def test_webkarte_mit_echter_datenfunktion(monkeypatch):
    abo = um.Abo("Gemini", (), "", None, None)
    monkeypatch.setattr(um, "aufnehmen", lambda: SimpleNamespace(abos=[abo]))
    werte = agy_wochen.auswerten(daten("Gemini Models", remaining_fraction=0), JETZT)
    monkeypatch.setattr(agy_wochen, "lesen", lambda: werte)
    karte, = leitwarte_daten.abos_lesen()
    assert [(b["fenster"], b["bekannt"], b["prozent"]) for b in karte["balken"]] == [
        ("Gemini 5h", False, 0), ("Gemini Woche", True, 100),
        ("GPT/Claude 5h", False, 0), ("GPT/Claude Woche", False, 0),
    ]
