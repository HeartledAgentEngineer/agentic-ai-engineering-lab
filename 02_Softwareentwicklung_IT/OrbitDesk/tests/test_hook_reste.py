"""#472: Nur eigene, verwaiste und nie gestartete Hook-Prozesse gelten als Rest. Beendet wird erst nach einem Ja."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from orbitdesk import hook_reste as hr, leitwarte_steuerung as ls

EIGEN = "\"python.exe\" -c \"import sys,os,runpy;runpy.run_module('master_schalter.claude_hook',run_name='__main__')\""
REST = hr.Prozess(7, EIGEN, 1000.0, 0.0, False)


def test_nur_was_alle_merkmale_traegt_ist_ein_rest():
    assert hr.ist_rest(REST, 2000) and hr.ist_rest(replace(REST, befehl="python.exe -m orbitdesk.claude_hook"), 2000)
    for anders in (dict(eltern_leben=True), dict(rechenzeit=0.02), dict(gestartet=1500.0), dict(befehl=""),
                   dict(befehl='python.exe "C:/projekt/anderes/claude_hook.py"'), dict(befehl="python.exe -m orbitdesk.leitwarte")):
        assert not hr.ist_rest(replace(REST, **anders), 2000), anders


@pytest.mark.skipif(os.name != "nt", reason="angehaltene Prozesse dieser Art gibt es nur unter Windows")
def test_echter_angehaltener_prozess_wird_gefunden_und_erst_auf_ansage_beendet(monkeypatch):
    """Ein Zwischenprozess startet ihn angehalten und endet, wie bei einem abgebrochenen Hook."""
    starten = ("import subprocess,sys;p=subprocess.Popen([sys.executable,'-m','orbitdesk.claude_hook'],creationflags=0x4,"
               "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);print(p.pid);p.returncode=0")
    pid = int(subprocess.run([sys.executable, "-c", starten], capture_output=True, text=True, check=True).stdout)
    alle = hr._liste
    monkeypatch.setattr(hr, "_liste", lambda k: {n: z for n, z in alle(k).items() if n == pid})      # nie fremde Prozesse anfassen
    spaeter = lambda: time.time() + 1000      # noqa: E731
    try:
        assert hr.aufraeumen(uhr=time.time) == []      # zu jung
        assert hr.aufraeumen(uhr=spaeter) == [pid] and pid in alle(hr._api())      # nur nachgesehen
    finally:
        assert hr.aufraeumen(True, spaeter) == [pid]
    for _ in range(50):
        if pid not in alle(hr._api()):
            break
        time.sleep(0.1)
    assert pid not in alle(hr._api())


def test_einstellungen_fragen_erst_und_beenden_dann(monkeypatch):
    rufe = []
    monkeypatch.setattr(ls.hook_reste, "aufraeumen", lambda beenden=False: rufe.append(beenden) or [1, 2])
    erst = ls.ausfuehren({"art": "hook_reste"}, lambda: SimpleNamespace())
    assert erst["wartet"] and erst["frage"].startswith("2 hängende") and rufe == [False]
    fertig = ls.ausfuehren({"art": "hook_reste", "bestaetigt": True}, lambda: SimpleNamespace())
    assert fertig["ok"] and "2 hängende" in fertig["text"] and rufe[-1] is True


def test_ohne_reste_gibt_es_keine_frage(monkeypatch):
    monkeypatch.setattr(ls.hook_reste, "aufraeumen", lambda beenden=False: [])
    with pytest.raises(ls.SteuerFehler, match="Keine hängenden"):
        ls.ausfuehren({"art": "hook_reste"}, lambda: SimpleNamespace())


def test_hook_ohne_antwort_endet_von_selbst():
    """Künstliche Sitzung, die ihre Eingabe nie schließt."""
    p = subprocess.Popen([sys.executable, "-c", "from orbitdesk import claude_hook as h;h.HOECHSTENS_S=0.5;h.wachhund();h.main()"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         cwd=Path(__file__).resolve().parents[1] / "src")      # sonst lädt der Prozess die installierte Fassung
    try:
        assert p.wait(20) == 0 and p.stdout.read() == b"" and p.stderr.read() == b""
    finally:
        p.kill()
        for kanal in (p.stdin, p.stdout, p.stderr):
            kanal.close()
