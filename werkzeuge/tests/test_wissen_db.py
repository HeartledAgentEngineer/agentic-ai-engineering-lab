"""Tests für werkzeuge/wissen_db.py.

Jeder Test arbeitet in einem temporären Git-Repo mit eigener DB. Verdächtige Werte werden
zur Laufzeit zusammengesetzt, damit diese Datei die PII-Schranke selbst nicht auslöst.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parents[1] / "wissen_db.py"


def umgebung() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k != "WISSEN_DB" and not k.startswith("GIT_")}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=umgebung())


def lauf(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SKRIPT), *args], cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8", env=umgebung())


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    return r


def add(repo: Path, db: Path, text: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return lauf(repo, "--db", str(db), "add", "--keine-lokalen-namen", *extra, text)


def test_speichern_und_wiederfinden(repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "w.db"
    r = add(repo, db, "Hook findet im Worktree kein venv", "--art", "lehre",
            "--thema", "portfolio-optimierung", "--projekt", "githooks", "--quelle", "#58")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "gespeichert: #1" in r.stdout
    s = lauf(repo, "--db", str(db), "suche", "venv")
    assert s.returncode == 0
    assert s.stdout.startswith("#1 ")
    assert "lehre portfolio-optimierung/githooks: Hook findet im Worktree kein venv  [#58]" in s.stdout


def test_umlaute_praefix_und_sonderzeichen(repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "w.db"
    assert add(repo, db, "Prüftor läuft im Arbeitsbaum", "--art", "lehre", "--thema", "t").returncode == 0
    for suchtext in ("pruftor", "Prüftor", "Arbeits*", "arbeit LAUF"):  # Präfix, Groß/klein egal
        s = lauf(repo, "--db", str(db), "suche", suchtext)
        assert "#1 " in s.stdout, suchtext
    # FTS5-Syntaxzeichen dürfen die Suche nicht abbrechen.
    s = lauf(repo, "--db", str(db), "suche", 'git\\bin:bash -x "OR" (')
    assert s.returncode == 0, s.stdout
    assert "keine Treffer" in s.stdout


def test_filter_und_json(repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "w.db"
    add(repo, db, "Gemini prüft frei", "--art", "pruefung", "--thema", "a")
    add(repo, db, "Gemini prüft mit Einwand", "--art", "pruefung", "--thema", "b")
    add(repo, db, "Entscheidung ohne Suchwort", "--art", "entscheidung", "--thema", "a")
    s = lauf(repo, "--db", str(db), "suche", "Gemini", "--thema", "b", "--json")
    daten = json.loads(s.stdout)
    assert [e["text"] for e in daten] == ["Gemini prüft mit Einwand"]
    # Ohne Suchtext: die neuesten zuerst, begrenzt und nach Art gefiltert.
    s = lauf(repo, "--db", str(db), "suche", "--art", "pruefung", "--limit", "1", "--json")
    assert [e["id"] for e in json.loads(s.stdout)] == [2]


def test_datenschutzfund_speichert_nichts(repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "w.db"
    pfad = "C:" + "\\" + "Users" + "\\" + "fremd" + "person\\notiz.txt"
    r = add(repo, db, f"Datei liegt unter {pfad}", "--art", "lehre", "--thema", "t")
    assert r.returncode == 1
    assert "nichts gespeichert" in r.stdout and "Windows-Benutzerpfad" in r.stdout
    assert "fremdperson" not in r.stdout  # Fund wird nur maskiert gezeigt

    namen = tmp_path / "namen.txt"
    namen.write_text("Quirin" + "ella\n", encoding="utf-8")
    r = add(repo, db, "Rückfrage an " + "Quirin" + "ella", "--art", "lehre", "--thema", "t",
            "--namen-aus", str(namen))
    assert r.returncode == 1
    assert "Personenname" in r.stdout

    s = lauf(repo, "--db", str(db), "suche")
    assert "keine Treffer" in s.stdout


def test_standard_db_liegt_im_hauptordner(repo: Path, tmp_path: Path) -> None:
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    git(repo, "add", "a.txt")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "a")
    baum = tmp_path / "baum"
    git(repo, "worktree", "add", "-q", str(baum))
    r = lauf(baum, "add", "--keine-lokalen-namen", "--art", "entscheidung", "--thema", "t",
             "Arbeitsbaum schreibt in die DB des Hauptordners")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (repo / ".hermes" / "wissen.db").is_file()
    assert not (baum / ".hermes").exists()


def test_bedienfehler(repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "w.db"
    assert add(repo, db, "x", "--art", "unbekannt", "--thema", "t").returncode == 2
    assert add(repo, db, "   ", "--art", "lehre", "--thema", "t").returncode == 2
    assert lauf(repo, "--db", str(db), "suche", "--limit", "0").returncode == 2
    assert lauf(tmp_path, "--db", str(db), "suche").returncode == 0  # Suche braucht kein Repo
