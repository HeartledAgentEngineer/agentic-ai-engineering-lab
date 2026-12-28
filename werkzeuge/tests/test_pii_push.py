"""Tests für den Push-Teil der PII-Schranke (`pii_schranke.py --push` und .githooks/pre-push, #581).

Echte `git push`-Läufe in ein leeres Repo auf der Platte, nur erfundene Daten. Verdächtige Werte werden zur
Laufzeit zusammengesetzt, damit diese Datei die Schranke selbst nicht auslöst.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
ADRESSE = "erfunden" + "@" + "firma-xy.de"
PFAD = "C" + ":/" + "Users" + "/erfundenername/x.txt"
NAME = "Quirlinde"


def git(repo: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", check=ok)


def commit(repo: Path, inhalt: str, datei: str = "a.txt", text: str = "aenderung", *extra: str) -> str:
    ziel = repo / datei
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(inhalt, encoding="utf-8")
    git(repo, "add", "-f", datei)
    git(repo, "commit", "-q", "-m", text, *extra)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """Arbeitsrepo mit den echten Hooks und einem Remote, dessen Pfad wie das Lab heißt."""
    lab = tmp_path / "agentic-ai-engineering-lab.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(lab)], check=True)
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    for name, wert in (("user.name", "tester"), ("user.email", "tester@example.com"),
                       ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        git(r, "config", name, wert)
    git(r, "remote", "add", "origin", lab.as_posix())
    wurzel = commit(r, "start\n", "README.md", "wurzel")
    git(r, "push", "-q", "origin", "main")          # noch ohne Hook: Ausgangsstand des Labs

    anlage = tmp_path / "anlage"
    (anlage / ".githooks").mkdir(parents=True)
    (anlage / "werkzeuge").mkdir()
    shutil.copy(WURZEL / ".githooks" / "pre-push", anlage / ".githooks" / "pre-push")
    (anlage / ".githooks" / "pre-push").chmod(0o755)
    (anlage / ".githooks" / "lab-wurzel.txt").write_text(wurzel + "\n", encoding="utf-8")
    shutil.copy(WURZEL / "werkzeuge" / "pii_schranke.py", anlage / "werkzeuge" / "pii_schranke.py")
    git(r, "config", "core.hooksPath", (anlage / ".githooks").as_posix())
    git(r, "checkout", "-q", "-b", "arbeit")
    return r


def im_lab(repo: Path, ref: str) -> bool:
    return bool(git(repo, "ls-remote", "origin", ref).stdout.strip())


def gesperrt(repo: Path, *refs: str) -> str:
    """Push muss scheitern, und keiner der Zweige darf angekommen sein."""
    erg = git(repo, "push", "origin", *refs, ok=False)
    assert erg.returncode != 0, erg.stderr
    assert "PII-SCHRANKE" in erg.stderr
    for ref in refs:
        assert not im_lab(repo, ref.split(":")[-1])
    return erg.stderr


def test_sauberer_push_und_folgepush_gehen_durch(repo: Path) -> None:
    commit(repo, "eins\n")
    assert git(repo, "push", "origin", "arbeit", ok=False).returncode == 0
    commit(repo, "zwei\n")
    assert git(repo, "push", "origin", "arbeit", ok=False).returncode == 0
    assert im_lab(repo, "arbeit")


def test_spaeter_entfernter_fund_sperrt(repo: Path) -> None:
    schuld = commit(repo, f"Kontakt {ADRESSE}\n")
    commit(repo, "sauber\n")
    ausgabe = gesperrt(repo, "arbeit")
    assert schuld[:10] in ausgabe and "a.txt:1" in ausgabe
    assert ADRESSE not in ausgabe


def test_fund_auf_schon_vorhandenem_zweig_sperrt_den_folgepush(repo: Path) -> None:
    alt = commit(repo, "eins\n")
    git(repo, "push", "-q", "origin", "arbeit")
    commit(repo, PFAD + "\n")
    commit(repo, "sauber\n")
    assert git(repo, "push", "origin", "arbeit", ok=False).returncode != 0
    assert git(repo, "ls-remote", "origin", "arbeit").stdout.split()[0] == alt


def test_mehrere_refs_ein_fund_sperrt_alle(repo: Path) -> None:
    commit(repo, "sauber\n")
    git(repo, "checkout", "-q", "-b", "zweiter")
    commit(repo, f"{ADRESSE}\n", "b.txt")
    gesperrt(repo, "arbeit", "zweiter")


def test_fund_im_commit_text_sperrt(repo: Path) -> None:
    commit(repo, "sauber\n", "a.txt", f"Rueckfrage an {ADRESSE}")
    ausgabe = gesperrt(repo, "arbeit")
    assert "Commit-Text" in ausgabe and ADRESSE not in ausgabe


def test_private_absenderadresse_sperrt(repo: Path) -> None:
    commit(repo, "sauber\n", "a.txt", "ok", f"--author=tester <{ADRESSE}>")
    ausgabe = gesperrt(repo, "arbeit")
    assert "Autor" in ausgabe and ADRESSE not in ausgabe


def test_text_eines_tags_wird_geprueft(repo: Path) -> None:
    git(repo, "tag", "-a", "v1", "-m", f"Dank an {ADRESSE}")
    assert ADRESSE not in gesperrt(repo, "v1")


def test_verbotene_datei_in_zwischenstand_sperrt(repo: Path) -> None:
    commit(repo, "X=1\n", ".env")
    git(repo, "rm", "-q", ".env")
    git(repo, "commit", "-q", "-m", "weg")
    assert "Verbotene Datei" in gesperrt(repo, "arbeit")


def _merge_mit_konflikt(repo: Path, aufloesung: str) -> None:
    commit(repo, "links\n")
    git(repo, "checkout", "-q", "-b", "seite", "main")
    commit(repo, "rechts\n")
    git(repo, "checkout", "-q", "arbeit")
    assert git(repo, "merge", "seite", ok=False).returncode != 0
    (repo / "a.txt").write_text(aufloesung, encoding="utf-8")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "merge seite")


def test_fund_nur_in_der_merge_aufloesung_sperrt(repo: Path) -> None:
    _merge_mit_konflikt(repo, f"links\n{ADRESSE}\nrechts\n")
    commit(repo, "sauber\n")
    assert "a.txt:2" in gesperrt(repo, "arbeit")


def test_saubere_merge_aufloesung_geht_durch(repo: Path) -> None:
    _merge_mit_konflikt(repo, "links und rechts\n")
    assert git(repo, "push", "origin", "arbeit", ok=False).returncode == 0


def test_schon_veroeffentlichtes_wird_nicht_erneut_beanstandet(repo: Path) -> None:
    """Ein Altfund im Lab darf neue Zweige und das Einmergen von main nicht sperren."""
    git(repo, "checkout", "-q", "main")
    commit(repo, f"{ADRESSE}\n", "alt.txt")
    git(repo, "push", "-q", "--no-verify", "origin", "main")
    git(repo, "checkout", "-q", "arbeit")
    commit(repo, "sauber\n")
    git(repo, "merge", "-q", "-m", "main holen", "main")
    assert git(repo, "push", "origin", "arbeit", ok=False).returncode == 0


def test_stand_eines_anderen_remotes_gilt_nicht_als_veroeffentlicht(repo: Path, tmp_path: Path) -> None:
    privat = tmp_path / "privat.git"
    subprocess.run(["git", "init", "-q", "--bare", str(privat)], check=True)
    git(repo, "remote", "add", "privat", privat.as_posix())
    commit(repo, f"{ADRESSE}\n")
    git(repo, "push", "-q", "privat", "arbeit")     # anderes Ziel: keine Prüfung
    gesperrt(repo, "arbeit")


def test_push_ueber_die_adresse_statt_den_remote_namen(repo: Path) -> None:
    url = git(repo, "remote", "get-url", "origin").stdout.strip()
    commit(repo, f"{ADRESSE}\n")
    assert git(repo, "push", url, "arbeit", ok=False).returncode != 0
    assert not im_lab(repo, "arbeit")


def test_loeschen_geht_auch_ohne_pruefer(repo: Path, tmp_path: Path) -> None:
    commit(repo, "sauber\n")
    git(repo, "push", "-q", "origin", "arbeit")
    (tmp_path / "anlage" / "werkzeuge" / "pii_schranke.py").rename(tmp_path / "weg.py")
    assert git(repo, "push", "origin", "--delete", "arbeit", ok=False).returncode == 0
    assert not im_lab(repo, "arbeit")


def test_loeschen_und_fund_im_selben_push_sperrt(repo: Path) -> None:
    commit(repo, "sauber\n")
    git(repo, "push", "-q", "origin", "arbeit")
    git(repo, "checkout", "-q", "-b", "neu")
    commit(repo, f"{ADRESSE}\n")
    assert git(repo, "push", "origin", ":arbeit", "neu", ok=False).returncode != 0
    assert im_lab(repo, "arbeit") and not im_lab(repo, "neu")


def test_fehlender_pruefer_sperrt(repo: Path, tmp_path: Path) -> None:
    commit(repo, "sauber\n")
    (tmp_path / "anlage" / "werkzeuge" / "pii_schranke.py").rename(tmp_path / "weg.py")
    gesperrt(repo, "arbeit")


def test_abstuerzender_pruefer_sperrt(repo: Path, tmp_path: Path) -> None:
    commit(repo, "sauber\n")
    (tmp_path / "anlage" / "werkzeuge" / "pii_schranke.py").write_text("raise SystemExit(7)\n", encoding="utf-8")
    assert "Exit 7" in gesperrt(repo, "arbeit")


def test_lokaler_name_sperrt_ohne_ihn_zu_nennen(repo: Path) -> None:
    (repo / ".githooks").mkdir()
    (repo / ".githooks" / "pii-namen.local.txt").write_text(NAME + "\n", encoding="utf-8")
    commit(repo, "sauber\n", "a.txt", f"Gruss an {NAME}")
    git(repo, "branch", "-m", f"fix/{NAME.lower()}-1")
    erg = git(repo, "push", "origin", f"HEAD:refs/heads/fix/{NAME.lower()}-1", ok=False)
    assert erg.returncode != 0
    schranke = [z for z in erg.stderr.splitlines() if "·" in z]
    assert len(schranke) == 2          # Commit-Text und Name des Zweigs
    assert not any(NAME.lower() in z.lower() for z in schranke)
