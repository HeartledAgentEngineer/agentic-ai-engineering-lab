"""Tests für werkzeuge/pii_schranke.py.

Nur synthetische Daten in temporären Git-Repos. Verdächtige Werte werden zur
Laufzeit zusammengesetzt, damit diese Datei die Schranke selbst nicht auslöst.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parents[1] / "pii_schranke.py"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.name", "tester")
    git(r, "config", "user.email", "tester@example.com")
    git(r, "config", "core.autocrlf", "false")
    (r / "README.md").write_text("# start\n", encoding="utf-8")
    git(r, "add", "README.md")
    git(r, "commit", "-q", "-m", "init")
    return r


def lauf(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SKRIPT), *args],
        cwd=repo, capture_output=True, text=True, encoding="utf-8",
    )


def stage(repo: Path, name: str, inhalt: str | bytes) -> None:
    pfad = repo / name
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(inhalt, bytes):
        pfad.write_bytes(inhalt)
    else:
        pfad.write_text(inhalt, encoding="utf-8")
    git(repo, "add", name)


def pruefe_staged(repo: Path, zeile: str, name: str = "datei.txt"):
    stage(repo, name, zeile + "\n")
    return lauf(repo, "--staged")


# Bausteine (zusammengesetzt, damit keine echten Muster im Quelltext stehen)
USERS = "Users"
LAUFW = "C" + ":\\" + USERS + "\\"
SCHRAEG = "C" + ":/" + USERS + "/"
AT = "@"


# --- a) Benutzerpfade ---------------------------------------------------------------
@pytest.mark.parametrize("zeile", [
    "Pfad " + LAUFW + "erfunden123\\Desktop",
    "Pfad " + SCHRAEG + "erfunden123/Desktop",
    "Pfad " + "C" + ":\\\\" + USERS + "\\\\erfunden123\\\\x",
    "Pfad /c/" + USERS + "/erfunden123/x",
])
def test_benutzerpfad_wird_gefunden(repo: Path, zeile: str) -> None:
    erg = pruefe_staged(repo, zeile)
    assert erg.returncode == 1, erg.stdout
    assert "Windows-Benutzerpfad" in erg.stdout
    assert "erfunden123" not in erg.stdout  # maskiert


@pytest.mark.parametrize("name", [
    "<user>", "<benutzer>", "<Benutzer>", "testnutzer", "Public", "Default",
    "%USERNAME%", "$env:USERNAME", "${env:USERNAME}", "{user}", "{benutzer}",
])
def test_platzhalter_pfade_sind_erlaubt(repo: Path, name: str) -> None:
    erg = pruefe_staged(repo, "pfad " + LAUFW + name + "\\Desktop")
    assert erg.returncode == 0, erg.stdout


# --- b) E-Mail ----------------------------------------------------------------------
def test_fremde_email_wird_gefunden(repo: Path) -> None:
    erg = pruefe_staged(repo, "mail: erfunden" + AT + "firma-xyz.de")
    assert erg.returncode == 1
    assert "E-Mail-Adresse" in erg.stdout
    assert "firma-xyz" not in erg.stdout


@pytest.mark.parametrize("adresse", [
    "a" + AT + "example.com", "a" + AT + "example.org", "a" + AT + "example.net",
    "a" + AT + "beispiel.de", "123+x" + AT + "users.noreply.github.com",
    "x" + AT + "s.whatsapp.net", "noreply" + AT + "irgendwo.de", "git" + AT + "github.com",
    "x" + AT + "mail.example.com", "hooktest" + AT + "example.invalid",
])
def test_erlaubte_emails(repo: Path, adresse: str) -> None:
    assert pruefe_staged(repo, "mail " + adresse).returncode == 0


def test_erlaubt_liste_ist_erweiterbar(repo: Path) -> None:
    (repo / ".githooks").mkdir()
    (repo / ".githooks" / "pii-erlaubt.txt").write_text(
        "# Kommentar\ndomain:firma-xyz.de\nadresse:einzel" + AT + "fremd.org\n", encoding="utf-8")
    zeile = "a" + AT + "firma-xyz.de und einzel" + AT + "fremd.org, aber b" + AT + "fremd.org"
    erg = pruefe_staged(repo, zeile)
    assert erg.returncode == 1
    assert erg.stdout.count("E-Mail-Adresse") == 1


def test_paketversion_ist_keine_email(repo: Path) -> None:
    assert pruefe_staged(repo, "paket" + AT + "1.2.3 und actions/checkout" + AT + "v4").returncode == 0


# --- c) Schlüssel -------------------------------------------------------------------
@pytest.mark.parametrize("schluessel", [
    "sk-" + "a" * 24,
    "ghp_" + "A1" * 18,
    "gho_" + "A1" * 18,
    "ghs_" + "A1" * 18,
    "github_pat_" + "A1b2" * 6,
    "AIza" + "x" * 35,
    "AKIA" + "A" * 16,
    "xoxb-" + "1234567890-abc",
    "-----BEGIN " + "RSA PRIVATE KEY-----",
    "-----BEGIN " + "PRIVATE KEY-----",
])
def test_schluessel_werden_gefunden(repo: Path, schluessel: str) -> None:
    erg = pruefe_staged(repo, "key = " + schluessel)
    assert erg.returncode == 1, erg.stdout
    assert "Zugangsschluessel" in erg.stdout
    assert schluessel not in erg.stdout


def test_kurze_praefixe_sind_kein_schluessel(repo: Path) -> None:
    assert pruefe_staged(repo, "if t.startswith('sk-') or x == 'ghp_' or 'xoxb-'").returncode == 0


def test_auslassung_mit_anfuehrungszeichen_ist_platzhalter(repo: Path) -> None:
    assert pruefe_staged(repo, "# Beispiel (\u201e/c/Users/\u2026\u201c) im Kommentar").returncode == 0


# --- d) Mobilnummern ----------------------------------------------------------------
@pytest.mark.parametrize("nummer", [
    "+49 171 5551234", "+491715551234", "0049 160 5559876", "0171 5551234",  # pii-schranke: erlaubt (erfundene 555-Nummern)
    "0151-55512345", "+49 176 5552468",  # pii-schranke: erlaubt (erfundene 555-Nummern)
])
def test_mobilnummer_wird_gefunden(repo: Path, nummer: str) -> None:
    erg = pruefe_staged(repo, "tel: " + nummer)
    assert erg.returncode == 1, erg.stdout
    assert "Mobilnummer" in erg.stdout


@pytest.mark.parametrize("nummer", [
    "+4915100000001", "0171 1234567", "+49 171 0000000", "0171 *** 4567", "+49 171 ****",
    "030 1234 5678", "+49 40 5551234",
])
def test_mobilnummer_ausnahmen(repo: Path, nummer: str) -> None:
    assert pruefe_staged(repo, "tel: " + nummer).returncode == 0


# --- e) Dateiregeln -----------------------------------------------------------------
@pytest.mark.parametrize("pfad", [
    "a/personen.local.json", ".env", "x/.env", "alt.log", "d/daten.db", "d/x.sqlite",
    "chroma_data/x.bin", "p/chroma_data/y", "memory_store.json", "p/conversations.json",
    "p/referenzaudio/stimme.wav", "referenzaudio/a.mp3",
    "Chats von GPT, GEMINI, Claude/x.txt", "Bewerbungen/x.txt",
    "Bewerbungen & Weiterbildung/x.txt", ".githooks/pii-namen.local.txt",
])
def test_verbotene_dateien(repo: Path, pfad: str) -> None:
    stage(repo, pfad, b"\x00\x01binaer\x00" if pfad.endswith((".db", ".sqlite", ".wav", ".mp3", ".bin"))
          else "harmlos\n")
    erg = lauf(repo, "--staged")
    assert erg.returncode == 1, erg.stdout
    assert "Verbotene Datei" in erg.stdout


@pytest.mark.parametrize("pfad", [".env.example", "docs/notiz.md", "referenzaudio/readme.txt",
                                  "werkzeuge/x.py", ".githooks/pii-erlaubt.txt"])
def test_erlaubte_dateien(repo: Path, pfad: str) -> None:
    stage(repo, pfad, "harmlos\n")
    assert lauf(repo, "--staged").returncode == 0


def test_binaerinhalt_wird_uebersprungen(repo: Path) -> None:
    inhalt = b"\x00\x01 sk-" + b"a" * 30 + b"\x00"
    stage(repo, "blob.bin", inhalt)
    assert lauf(repo, "--staged").returncode == 0


# --- Markierung ---------------------------------------------------------------------
def test_markierung_ueberspringt_zeile(repo: Path) -> None:
    schluessel = "sk-" + "b" * 24
    stage(repo, "t.py", f'K = "{schluessel}"  # pii-schranke: erlaubt\nL = "{schluessel}"\n')
    erg = lauf(repo, "--staged")
    assert erg.returncode == 1
    assert "t.py:2 " in erg.stdout and "t.py:1 " not in erg.stdout


# --- Modi ---------------------------------------------------------------------------
def test_staged_prueft_index_nicht_arbeitsbaum(repo: Path) -> None:
    stage(repo, "a.txt", "sauber\n")
    (repo / "a.txt").write_text("sk-" + "c" * 24 + "\n", encoding="utf-8")  # nicht gestaged
    assert lauf(repo, "--staged").returncode == 0
    git(repo, "add", "a.txt")
    assert lauf(repo, "--staged").returncode == 1


def test_staged_meldet_zeilennummer(repo: Path) -> None:
    stage(repo, "z.txt", "eins\nzwei\n" + "sk-" + "d" * 24 + "\n")
    erg = lauf(repo, "--staged")
    assert "z.txt:3 " in erg.stdout


def test_diff_modus_prueft_nur_neue_zeilen(repo: Path) -> None:
    stage(repo, "alt.txt", "sk-" + "e" * 24 + "\n")
    git(repo, "commit", "-q", "-m", "alt mit fund")
    git(repo, "checkout", "-q", "-b", "feature")
    stage(repo, "neu.txt", "harmlos\n")
    git(repo, "commit", "-q", "-m", "neu sauber")
    assert lauf(repo, "--diff", "main").returncode == 0
    stage(repo, "neu2.txt", "sk-" + "f" * 24 + "\n")
    git(repo, "commit", "-q", "-m", "neu mit fund")
    erg = lauf(repo, "--diff", "main")
    assert erg.returncode == 1
    assert "neu2.txt:1 " in erg.stdout


def test_alles_prueft_alle_getrackten_dateien(repo: Path) -> None:
    stage(repo, "alt.txt", "sk-" + "g" * 24 + "\n")
    git(repo, "commit", "-q", "-m", "x")
    assert lauf(repo, "--alles").returncode == 1
    stage(repo, "alt.txt", "ersetzt\n")
    assert lauf(repo, "--alles").returncode == 0


def test_ungetrackte_dateien_zaehlen_nicht(repo: Path) -> None:
    (repo / "lose.txt").write_text("sk-" + "h" * 24 + "\n", encoding="utf-8")
    assert lauf(repo, "--alles").returncode == 0


def test_kein_git_repo_ist_fehler(tmp_path: Path) -> None:
    erg = lauf(tmp_path, "--alles")
    assert erg.returncode == 2
    assert "FEHLER" in erg.stdout


def test_ohne_modus_ist_fehler(repo: Path) -> None:
    assert lauf(repo).returncode == 2


# --- f) Namen -----------------------------------------------------------------------
def test_namen_werden_nie_ausgegeben(repo: Path, tmp_path: Path) -> None:
    namen = tmp_path / "namen.txt"
    namen.write_text("# Kommentar\nZyxwolf Quattro\nMaxine Testfrau\n", encoding="utf-8")
    stage(repo, "brief.txt", "Hallo maxine testfrau, wie geht es?\n")
    erg = lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen")
    assert erg.returncode == 1
    assert "Eintrag Nr. 2 der lokalen Liste" in erg.stdout
    gesamt = (erg.stdout + erg.stderr).lower()
    assert "maxine" not in gesamt and "testfrau" not in gesamt
    assert "hallo" not in gesamt and "zyxwolf" not in gesamt


def test_namen_nur_als_ganzes_wort(repo: Path, tmp_path: Path) -> None:
    namen = tmp_path / "namen.txt"
    namen.write_text("Anton\n", encoding="utf-8")
    assert lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen").returncode == 0
    stage(repo, "a.txt", "Antonie und Santonin\n")
    assert lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen").returncode == 0
    stage(repo, "a.txt", "Der Anton, ja.\n")
    assert lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen").returncode == 1


def test_vorname_allein_und_in_bezeichnern_wird_erkannt(repo: Path, tmp_path: Path) -> None:
    # Lücke vom 15.12.2026: Nur ganze Einträge wurden gesucht, ein Vorname allein oder in
    # JID_<NAME> rutschte durch. Teile ab 4 Zeichen und Nicht-Buchstaben-Grenzen schließen sie.
    namen = tmp_path / "namen.txt"
    namen.write_text("Zyxwolf Quattro\n", encoding="utf-8")
    stage(repo, "a.py", "JID_ZYXWOLF = 101\n")
    erg = lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen")
    assert erg.returncode == 1
    assert "zyxwolf" not in (erg.stdout + erg.stderr).lower()
    stage(repo, "a.py", "Gruss von Quattro.\n")
    assert lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen").returncode == 1
    stage(repo, "a.py", "Zyxwolfs und Quattrofisch bleiben frei.\n")
    assert lauf(repo, "--staged", "--namen-aus", str(namen), "--keine-lokalen-namen").returncode == 0


def test_namen_aus_personen_json_und_hinweis_ausnahme(tmp_path: Path) -> None:
    r = tmp_path / "r2"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.name", "t")
    git(r, "config", "user.email", "t@example.com")
    backend = r / "02_Softwareentwicklung_IT" / "personal_ai_agent" / "backend"
    backend.mkdir(parents=True)
    (backend / "personen.local.json").write_text(
        '{"_hinweis": "Hinweistext Zebrafink", "personen": [{"name": "Quentin Erfunden", '
        '"alias": ["Quenti"]}]}', encoding="utf-8")
    # Die lokale Datei selbst wird nicht gestaged; geprüft wird nur eine Textzeile.
    stage(r, "a.txt", "Zebrafink ist frei, Quenti nicht.\n")
    erg = lauf(r, "--staged")
    assert erg.returncode == 1
    assert "Eintrag Nr. 2 der lokalen Liste" in erg.stdout  # Quenti
    assert "Eintrag Nr. 1" not in erg.stdout
    assert "Quenti" not in erg.stdout and "Quentin" not in erg.stdout


def test_ohne_namensquelle_hinweis_und_kein_fehler(repo: Path) -> None:
    erg = lauf(repo, "--alles", "--keine-lokalen-namen")
    assert erg.returncode == 0
    assert "Namensprüfung (f) entfällt" in erg.stdout


def test_unlesbare_namensquelle_ist_fail_closed(repo: Path, tmp_path: Path) -> None:
    erg = lauf(repo, "--alles", "--namen-aus", str(tmp_path / "gibt-es-nicht.txt"))
    assert erg.returncode == 2


def test_abschlusszeile_nennt_no_verify(repo: Path) -> None:
    erg = pruefe_staged(repo, "key sk-" + "i" * 24)
    assert "1 Fund" in erg.stdout and "--no-verify" in erg.stdout
