"""Grundtest vor jedem Commit (#440): Jedes Modul ist gültiges Python und die Oberfläche gültiges JavaScript."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_ui


def test_alle_module_sind_gueltiges_python():
    ordner = Path(leitwarte_ui.__file__).parent
    for datei in sorted(ordner.rglob("*.py")):
        compile(datei.read_text(encoding="utf-8"), str(datei), "exec")


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_oberflaeche_ist_gueltiges_javascript(tmp_path):
    skript = tmp_path / "ui.js"
    skript.write_text(leitwarte_ui.render_js(), encoding="utf-8")
    lauf = subprocess.run(["node", "--check", str(skript)], capture_output=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]


def test_teile_der_oberflaeche_sind_vollstaendig_und_werden_ausgeliefert():      # 860
    teile = leitwarte_ui.SKRIPT_TEILE
    assert [int(t[:2]) for t in teile] == list(range(1, len(teile) + 1))      # die Nummer ist die Reihenfolge, keine fehlt, keine doppelt
    ordner = Path(leitwarte_ui.__file__).parent / "oberflaeche"
    assert {p.name for p in ordner.iterdir()} == {*teile, "seite.html", "stil.css"}
    assert all((ordner / t).read_text(encoding="utf-8").endswith("\n") for t in teile)
    assert "__STIL__" not in leitwarte_ui.render_html()
    projekt = Path(__file__).parents[1] / "pyproject.toml"
    assert '"oberflaeche/*"' in projekt.read_text(encoding="utf-8")
    assert "os.path.join('orbitdesk', 'oberflaeche')" in (projekt.parent / "orbitdesk.spec").read_text(encoding="utf-8")      # sonst startet die EXE nicht


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_jeder_teil_ist_fuer_sich_gueltig():      # 860: ein Schnitt mitten durch eine Funktion fiele hier auf
    ordner = Path(leitwarte_ui.__file__).parent / "oberflaeche"
    pruefer = """const fs = require("fs"), vm = require("vm");
for (const d of process.argv.slice(1)) new vm.Script("(function () {" + fs.readFileSync(d, "utf8") + "\\n})", { filename: d });"""
    lauf = subprocess.run(["node", "-e", pruefer, *(str(ordner / t) for t in leitwarte_ui.SKRIPT_TEILE)], capture_output=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
