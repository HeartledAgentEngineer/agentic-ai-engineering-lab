"""Tests für .githooks/pre-push (LAB-AHNEN-SCHRANKE), nur mit erfundenen Temp-Repos."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".githooks" / "pre-push"
LAB_URL = "https://github.com/beispiel/agentic-engineering-lab.git"
ALT_URL = "https://github.com/beispiel/altes-repo.git"
NULL = "0" * 40


def git(repo: Path, *args: str) -> str:
    erg = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return erg.stdout.strip()


def commit(repo: Path, datei: str, inhalt: str) -> str:
    (repo / datei).write_text(inhalt, encoding="utf-8")
    git(repo, "add", datei)
    git(repo, "commit", "-q", "-m", f"commit {datei}")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "test@example.com")
    git(r, "config", "user.name", "Test")
    git(r, "config", "commit.gpgsign", "false")
    return r


def hook_mit_wurzel(repo: Path, wurzel: str | None) -> Path:
    ziel = repo.parent / "hooks"
    ziel.mkdir(exist_ok=True)
    shutil.copy(HOOK, ziel / "pre-push")
    (repo.parent / "werkzeuge").mkdir(exist_ok=True)      # der Hook ruft danach die PII-Schranke daneben auf
    shutil.copy(HOOK.parents[1] / "werkzeuge" / "pii_schranke.py", repo.parent / "werkzeuge")
    if wurzel is not None:
        (ziel / "lab-wurzel.txt").write_text(wurzel + "\n", encoding="utf-8")
    return ziel / "pre-push"


def push(repo: Path, hook: Path, url: str, lokal_sha: str) -> subprocess.CompletedProcess[str]:
    zeile = f"refs/heads/x {lokal_sha} refs/heads/x {NULL}\n"
    return subprocess.run(["bash", str(hook), "origin", url], cwd=repo, input=zeile,
                          capture_output=True, text=True, check=False)


def test_nachfahre_der_wurzel_darf_ins_lab(repo: Path) -> None:
    wurzel = commit(repo, "a.txt", "a")
    spitze = commit(repo, "b.txt", "b")
    assert push(repo, hook_mit_wurzel(repo, wurzel), LAB_URL, spitze).returncode == 0


def test_fremde_historie_wird_gesperrt(repo: Path) -> None:
    alt = commit(repo, "alt.txt", "alt")
    git(repo, "checkout", "-q", "--orphan", "lab")
    git(repo, "rm", "-q", "-rf", ".")
    wurzel = commit(repo, "neu.txt", "neu")
    erg = push(repo, hook_mit_wurzel(repo, wurzel), LAB_URL, alt)
    assert erg.returncode == 1
    assert "LAB-AHNEN-SCHRANKE" in erg.stderr


def test_eingemergte_fremdhistorie_wird_gesperrt(repo: Path) -> None:
    commit(repo, "alt.txt", "alt")
    git(repo, "checkout", "-q", "--orphan", "lab")
    git(repo, "rm", "-q", "-rf", ".")
    wurzel = commit(repo, "neu.txt", "neu")
    git(repo, "merge", "-q", "--allow-unrelated-histories", "-m", "merge alt", "main")
    spitze = git(repo, "rev-parse", "HEAD")
    erg = push(repo, hook_mit_wurzel(repo, wurzel), LAB_URL, spitze)
    assert erg.returncode == 1
    assert "fremder Historie" in erg.stderr


def test_anderes_remote_bleibt_unberuehrt(repo: Path) -> None:
    alt = commit(repo, "alt.txt", "alt")
    assert push(repo, hook_mit_wurzel(repo, "f" * 40), ALT_URL, alt).returncode == 0


def test_fehlende_wurzeldatei_sperrt_lab_push(repo: Path) -> None:
    spitze = commit(repo, "a.txt", "a")
    erg = push(repo, hook_mit_wurzel(repo, None), LAB_URL, spitze)
    assert erg.returncode == 1
    assert "lab-wurzel.txt fehlt" in erg.stderr


def test_unbekannte_wurzel_sperrt_lab_push(repo: Path) -> None:
    spitze = commit(repo, "a.txt", "a")
    assert push(repo, hook_mit_wurzel(repo, "a" * 40), LAB_URL, spitze).returncode == 1


def test_loeschen_eines_branches_ist_erlaubt(repo: Path) -> None:
    wurzel = commit(repo, "a.txt", "a")
    assert push(repo, hook_mit_wurzel(repo, wurzel), LAB_URL, NULL).returncode == 0


@pytest.mark.parametrize("url", [
    LAB_URL,
    "https://example.invalid/team/agentic-ai-engineering-lab.git/",
    "git@example.invalid:team/AGENTIC-ENGINEERING-LAB",
    "git@example.invalid:team/AGENTIC-AI-ENGINEERING-LAB.git",
])
def test_lab_namen_pruefen_historie(repo: Path, url: str) -> None:
    alt = commit(repo, "alt.txt", "alt")
    git(repo, "checkout", "-q", "--orphan", "lab")
    wurzel = commit(repo, "neu.txt", "neu")
    hook = hook_mit_wurzel(repo, wurzel)
    assert push(repo, hook, url, wurzel).returncode == 0
    fehler = push(repo, hook, url, alt)
    assert fehler.returncode == 1
    assert "alte Historie" in fehler.stderr


@pytest.mark.parametrize("name", ["agentic-engineering-lab-backup", "mein-agentic-ai-engineering-lab"])
def test_aehnliche_namen_bleiben_unberuehrt(repo: Path, name: str) -> None:
    sha = commit(repo, "a.txt", "a")
    url = f"https://example.invalid/team/{name}.git"
    assert push(repo, hook_mit_wurzel(repo, None), url, sha).returncode == 0
