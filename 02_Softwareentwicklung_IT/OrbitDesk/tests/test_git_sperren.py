"""#789: Leseabfragen schreiben den Git-Index nicht neu, sonst bliebe bei einem Abbruch eine Sperrdatei liegen."""
from __future__ import annotations

import os
import subprocess

import pytest

from orbitdesk import geparkt, leitwarte_daten as ld, orbi_anstoss, uebergabe


@pytest.fixture
def baum(tmp_path):
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    git("add", "a.txt")
    git("commit", "-qm", "a")
    return tmp_path


@pytest.mark.parametrize("lesen", [
    orbi_anstoss._arbeitsstand,
    lambda p: ld._ausfuehren(["git", "status", "--porcelain"], p),
    lambda p: ld._git(p, "status", "--porcelain"),
    lambda p: geparkt._git(p)("status", "--porcelain"),
    lambda p: uebergabe._git(p, ["status", "--porcelain"]),
])
def test_lesen_schreibt_den_index_nicht(baum, lesen):
    index, datei = baum / ".git" / "index", baum / "a.txt"
    os.utime(index, (1_700_000_000, 1_700_000_000))      # Git frischt den Eintrag auf, wenn die Datei neuer aussieht
    os.utime(datei, (1_700_000_500, 1_700_000_500))
    vorher = index.read_bytes()
    lesen(baum)
    assert index.read_bytes() == vorher and index.stat().st_mtime == 1_700_000_000


def test_gegenprobe_ohne_die_optionen_wird_geschrieben(baum):
    index = baum / ".git" / "index"
    os.utime(index, (1_700_000_000, 1_700_000_000))
    os.utime(baum / "a.txt", (1_700_000_500, 1_700_000_500))
    subprocess.run(["git", "--no-optional-locks", "diff", "--shortstat"], cwd=baum, check=True, capture_output=True)
    assert index.stat().st_mtime != 1_700_000_000, "sonst prüft der Test oben nichts"
