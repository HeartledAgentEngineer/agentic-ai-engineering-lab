"""ShotReader.ps1: Syntax- und Parameter-Check (ohne Bildschirm, nur Windows)."""
import pathlib
import shutil
import subprocess
import sys

import pytest

PRUEFUNG = pathlib.Path(__file__).resolve().parent / 'ps1-pruefen.ps1'


def _powershell():
    return shutil.which('powershell') or shutil.which('pwsh')


@pytest.mark.skipif(sys.platform != 'win32', reason='PowerShell gibt es nur unter Windows')
def test_shotreader_ps1_syntax_und_parameter():
    powershell = _powershell()
    assert powershell, 'PowerShell nicht gefunden'
    ergebnis = subprocess.run(
        [powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(PRUEFUNG)],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    assert ergebnis.returncode == 0, ergebnis.stdout + ergebnis.stderr
    assert 'PS1 ok' in ergebnis.stdout


@pytest.mark.skipif(sys.platform != 'win32', reason='PowerShell gibt es nur unter Windows')
def test_ps1_pruefung_meldet_defekte_datei(tmp_path):
    powershell = _powershell()
    assert powershell, 'PowerShell nicht gefunden'
    defekt = tmp_path / 'defekt.ps1'
    defekt.write_text('function {\n', encoding='utf-8')
    ergebnis = subprocess.run(
        [powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(PRUEFUNG),
         '-Datei', str(defekt)],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    assert ergebnis.returncode != 0
