"""Tests fuer den Schaufenster-Export: Whitelist, Schutz, Idempotenz, Datenschutz-Scan."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import schaufenster_export as se  # noqa: E402

MANIFEST = """
[allgemein]
raus = ["**/__pycache__/**", "*.log", "README.md"]
geschuetzt = ["projects/*/README.md"]
verbotene_endungen = [".log", ".wav", ".db"]

[erlaubt]
treffer = ["pass@db.supabase.co"]  # pii-schranke: erlaubt

[[projekt]]
name = "Demo"
quelle = "src/demo"
ziel = "projects/demo"
rein = ["**/*"]
raus = ["daten_*.json"]

[[projekt]]
name = "Einzeldatei"
quelle = "sync.ps1"
ziel = "agent-setup"
rein = ["sync.ps1"]
"""


def git_versionieren(quelle: Path) -> None:
    """Quelle zum git-Repo machen und alles vormerken — der Export kopiert nur Versioniertes."""
    subprocess.run(["git", "init", "-q", str(quelle)], check=True)
    subprocess.run(["git", "-C", str(quelle), "add", "-A"], check=True)


@pytest.fixture
def aufbau(tmp_path: Path) -> tuple[Path, Path, Path]:
    quelle, ziel = tmp_path / "werkstatt", tmp_path / "schaufenster"
    demo = quelle / "src" / "demo"
    (demo / "pkg" / "__pycache__").mkdir(parents=True)
    (demo / "app.py").write_text("print('hallo')\n", encoding="utf-8")
    (demo / "pkg" / "kern.py").write_text("X = 1\n", encoding="utf-8")
    (demo / "pkg" / "__pycache__" / "kern.cpython-312.pyc").write_bytes(b"\x00\x01")
    (demo / "daten_konzerte.json").write_text("{}", encoding="utf-8")
    (demo / "lauf.log").write_text("log", encoding="utf-8")
    (demo / "README.md").write_text("# Deutsch", encoding="utf-8")
    (quelle / "sync.ps1").write_text("Write-Host ok\n", encoding="utf-8")
    git_versionieren(quelle)
    (ziel / "projects" / "demo").mkdir(parents=True)
    (ziel / "projects" / "demo" / "README.md").write_text("# English\n", encoding="utf-8")
    manifest = tmp_path / "manifest.toml"
    manifest.write_text(MANIFEST, encoding="utf-8")
    return quelle, ziel, manifest


def lauf(quelle: Path, ziel: Path, manifest: Path, *extra: str) -> int:
    return se.main(["--quelle", str(quelle), "--ziel", str(ziel), "--manifest", str(manifest),
                    "--blockliste", str(manifest.parent / "keine.txt"), *extra])


def ziel_dateien(ziel: Path) -> set[str]:
    return {p.relative_to(ziel).as_posix() for p in ziel.rglob("*") if p.is_file()}


def test_kopiert_nur_whitelist(aufbau):
    quelle, ziel, manifest = aufbau
    assert lauf(quelle, ziel, manifest) == 0
    assert ziel_dateien(ziel) == {
        "projects/demo/README.md", "projects/demo/app.py", "projects/demo/pkg/kern.py", "agent-setup/sync.ps1",
    }


def test_geschuetzte_readme_bleibt_englisch(aufbau):
    quelle, ziel, manifest = aufbau
    lauf(quelle, ziel, manifest)
    assert (ziel / "projects/demo/README.md").read_text(encoding="utf-8") == "# English\n"


def test_zweiter_lauf_schreibt_nichts(aufbau, capsys):
    quelle, ziel, manifest = aufbau
    lauf(quelle, ziel, manifest)
    capsys.readouterr()
    assert lauf(quelle, ziel, manifest) == 0
    assert "Kopieren: 0 Datei(en)" in capsys.readouterr().out


def test_geaenderte_quelle_wird_nachgezogen(aufbau):
    quelle, ziel, manifest = aufbau
    lauf(quelle, ziel, manifest)
    (quelle / "src/demo/app.py").write_text("print('neu')\n", encoding="utf-8")
    lauf(quelle, ziel, manifest)
    assert (ziel / "projects/demo/app.py").read_text(encoding="utf-8") == "print('neu')\n"


def test_verwaiste_datei_wird_gemeldet_nicht_geloescht(aufbau, capsys):
    quelle, ziel, manifest = aufbau
    alt = ziel / "projects/demo/alt.py"
    alt.write_text("Y = 2\n", encoding="utf-8")
    lauf(quelle, ziel, manifest)
    assert alt.exists()
    assert "verwaist  projects/demo/alt.py" in capsys.readouterr().out


def test_trocken_schreibt_nichts(aufbau):
    quelle, ziel, manifest = aufbau
    vorher = ziel_dateien(ziel)
    assert lauf(quelle, ziel, manifest, "--trocken") == 0
    assert ziel_dateien(ziel) == vorher


def test_fehlende_quelle_ist_aufruffehler(aufbau):
    quelle, ziel, manifest = aufbau
    (quelle / "sync.ps1").unlink()
    assert lauf(quelle, ziel, manifest) == 2


def test_fund_im_ziel_ergibt_exit_1(aufbau, capsys):
    quelle, ziel, manifest = aufbau
    (quelle / "src/demo/app.py").write_text('MAIL = "jemand@gmx.de"\n', encoding="utf-8")  # pii-schranke: erlaubt
    assert lauf(quelle, ziel, manifest) == 1
    assert "projects/demo/app.py:1: E-Mail: jemand@gmx.de" in capsys.readouterr().out  # pii-schranke: erlaubt


def test_nur_scan_kopiert_nicht(aufbau):
    quelle, ziel, manifest = aufbau
    assert lauf(quelle, ziel, manifest, "--nur-scan") == 0
    assert not (ziel / "projects/demo/app.py").exists()


def test_scan_ueberspringt_git_und_backup(aufbau):
    quelle, ziel, manifest = aufbau
    for ordner in (".git", ".backup"):
        (ziel / ordner).mkdir()
        (ziel / ordner / "x.txt").write_text("jemand@gmx.de", encoding="utf-8")  # pii-schranke: erlaubt
    assert lauf(quelle, ziel, manifest, "--nur-scan") == 0


def test_verbotene_endung_ist_treffer(aufbau):
    quelle, ziel, manifest = aufbau
    (ziel / "stimme.wav").write_bytes(b"RIFF")
    assert lauf(quelle, ziel, manifest, "--nur-scan") == 1


# ---------------------------------------------------------- Einzelmuster --

def arten(zeile: str, namen: list[str] | None = None, erlaubt: set[str] | None = None) -> list[str]:
    muster = [(n, se.re.compile(r"(?i)(?<!\w)" + se.re.escape(n) + r"(?!\w)")) for n in (namen or [])]
    return [art for art, _ in se.scanne_zeile(zeile, muster, erlaubt or set())]


@pytest.mark.parametrize("zeile, art", [
    ("kontakt: max.muster@outlook.de", "E-Mail"),  # pii-schranke: erlaubt
    (r'pfad = "C:\Users\sebas\Desktop\x"', "Privater Pfad"),  # pii-schranke: erlaubt
    ("cd /c/Users/sebas/projekt", "Privater Pfad"),  # pii-schranke: erlaubt
    ("KEY=sk-ant-api03-abcdefghijklmnop", "Schluessel Anthropic"),  # pii-schranke: erlaubt
    ("sk-or-v1-0123456789abcdef", "Schluessel OpenRouter"),  # pii-schranke: erlaubt
    ("token: ghp_" + "a" * 36, "Schluessel GitHub"),
    ("AIza" + "B" * 35, "Schluessel Google"),
    ("-----BEGIN RSA PRIVATE KEY-----", "Privater Schluessel"),  # pii-schranke: erlaubt
    ('api_key = "abcdef1234567890xyz"', "Geheimnis im Klartext"),
    ("Tel. +49 171 1234567", "Telefon"),
    ("mobil 0171 1234567", "Telefon"),
    ("host = 192.168.178.20", "IP-Adresse"),
])
def test_muster_findet(zeile, art):
    assert art in arten(zeile)


@pytest.mark.parametrize("zeile", [
    "max.mustermann@example.com",
    "geheimer-kontoname@example.invalid",   # RFC 2606: reservierte Domain
    "x@demo.test",
    "Co-Authored-By: Claude <noreply@anthropic.com>",
    "uvicorn.run(host='127.0.0.1')",
    "bind 0.0.0.0",
    r"C:\Users\<user>\AppData",
    "version = 1.2.3",
    "api_key = os.environ['OPENROUTER_API_KEY']",
])
def test_harmloses_bleibt_still(zeile):
    assert arten(zeile) == []


def test_erlaubte_fundstelle_bleibt_still():
    assert arten("postgresql://user:pass@db.supabase.co/db", erlaubt={"pass@db.supabase.co"}) == []  # pii-schranke: erlaubt


def test_blockliste_trifft_ganze_woerter_ohne_klartext_auszugeben():
    muster = [("Annegret", se.re.compile(r"(?i)(?<!\w)Annegret(?!\w)"))]
    funde = se.scanne_zeile("Fotos von annegret sortieren", muster, set())
    assert funde == [("Name aus Blockliste", "An…")]
    assert se.scanne_zeile("Annegretenweg", muster, set()) == []


def test_blockliste_ignoriert_kommentare(tmp_path):
    datei = tmp_path / "b.txt"
    datei.write_text("# Familie\nAnnegret\n\n", encoding="utf-8")
    assert se.lade_blockliste(datei) == ["Annegret"]
    assert se.lade_blockliste(tmp_path / "fehlt.txt") == []


def test_echtes_manifest_ist_gueltig():
    manifest = se.lade_manifest(se.STANDARD_MANIFEST)
    assert manifest.projekte and all(p.rein for p in manifest.projekte)
    assert "README.md" in manifest.geschuetzt


def test_quellen_des_echten_manifests_gibt_es():
    """Ein umbenannter Projektordner hat den Export fuer alle Projekte gesperrt (#644)."""
    fehlt = [p.quelle for p in se.lade_manifest(se.STANDARD_MANIFEST).projekte
             if not (se.STANDARD_QUELLE / p.quelle).exists()]
    assert fehlt == []


def test_ersetzen_je_projekt_und_nur_ein_projekt(aufbau, capsys):
    quelle, ziel, manifest = aufbau
    regel = '[[projekt.ersetzen]]\nmuster = "hallo"\ndurch = "hello"\n'
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'raus = ["daten_*.json"]\n', 'raus = ["daten_*.json"]\n' + regel), encoding="utf-8")
    (quelle / "sync.ps1").write_text("Write-Host hallo\n", encoding="utf-8")
    assert lauf(quelle, ziel, manifest, "--projekt", "Demo") == 0
    assert (ziel / "projects/demo/app.py").read_text(encoding="utf-8") == "print('hello')\n"
    assert not (ziel / "agent-setup/sync.ps1").exists()          # anderes Projekt bleibt liegen
    assert lauf(quelle, ziel, manifest) == 0
    assert "hallo" in (ziel / "agent-setup/sync.ps1").read_text(encoding="utf-8")   # Regel gilt dort nicht
    assert lauf(quelle, ziel, manifest, "--projekt", "Gibtsnicht") == 2
    assert "Unbekanntes Projekt" in capsys.readouterr().err


def test_erlaubt_gilt_fuer_vollen_schluessel_nicht_fuer_maske():
    echt = "sk-proj-" + "Z" * 30
    erlaubt = {"sk-proj-AbCdEf0123456789AbCdEf0123456789"}  # pii-schranke: erlaubt
    assert arten("key sk-proj-AbCdEf0123456789AbCdEf0123456789", erlaubt=erlaubt) == []  # pii-schranke: erlaubt
    assert arten(f"key {echt}", erlaubt=erlaubt) == ["Schluessel OpenAI/allg."]


def test_ersetzen_bereinigt_nur_die_kopie(aufbau):
    quelle, ziel, manifest = aufbau
    manifest.write_text(manifest.read_text(encoding="utf-8") + r'''
[[ersetzen]]
muster = "(?im)(users[\\\\/]+)sebas(?=[\\\\/\"']|$)"
durch = '\1<user>'
''', encoding="utf-8")
    (quelle / "src/demo/app.py").write_text('P = "C:/Users/sebas/x"\n', encoding="utf-8")  # pii-schranke: erlaubt
    assert lauf(quelle, ziel, manifest) == 0
    assert (ziel / "projects/demo/app.py").read_text(encoding="utf-8") == 'P = "C:/Users/<user>/x"\n'
    assert "sebas" in (quelle / "src/demo/app.py").read_text(encoding="utf-8")
    assert lauf(quelle, ziel, manifest, "--trocken") == 0   # zweiter Lauf: nichts zu tun


def test_ersetzen_laesst_binaerdateien_unberuehrt(tmp_path):
    datei = tmp_path / "icon.png"
    datei.write_bytes(b"\x89PNG\x00users/sebas/")
    assert se.inhalt(datei, [(se.re.compile("sebas"), "x")]) == datei.read_bytes()


def test_unversionierte_datei_wird_nicht_kopiert(aufbau):
    """Browserprofile, Kursdaten, Build-Ordner: was git nicht kennt, verlaesst die Werkstatt nicht."""
    quelle, ziel, manifest = aufbau
    profil = quelle / "src" / "demo" / "chrome_profile" / "Default"
    profil.mkdir(parents=True)
    (profil / "Cookies.txt").write_text("sitzung", encoding="utf-8")
    assert lauf(quelle, ziel, manifest) == 0
    assert not any("chrome_profile" in p for p in ziel_dateien(ziel))


def test_quelle_ohne_git_ist_aufruffehler(tmp_path):
    """Fail-closed: ohne git-Repo wuerde alles kopiert — also gar nicht kopieren."""
    quelle, ziel = tmp_path / "werkstatt", tmp_path / "schaufenster"
    (quelle / "src" / "demo").mkdir(parents=True)
    (quelle / "src" / "demo" / "app.py").write_text("X = 1\n", encoding="utf-8")
    (quelle / "sync.ps1").write_text("ok\n", encoding="utf-8")
    ziel.mkdir()
    manifest = tmp_path / "manifest.toml"
    manifest.write_text(MANIFEST, encoding="utf-8")
    assert lauf(quelle, ziel, manifest) == 2
    assert ziel_dateien(ziel) == set()


def test_datei_eines_unterprojekts_ist_nicht_verwaist(aufbau, capsys):
    """Liefert ein zweites Projekt in einen Unterordner, ist dessen Datei nicht verwaist."""
    quelle, ziel, manifest = aufbau
    (quelle / "extra_test.py").write_text("def test_x(): pass\n", encoding="utf-8")
    git_versionieren(quelle)
    manifest.write_text(MANIFEST + '''
[[projekt]]
name = "Unterordner"
quelle = "extra_test.py"
ziel = "projects/demo/tests"
rein = ["extra_test.py"]
''', encoding="utf-8")
    assert lauf(quelle, ziel, manifest) == 0
    capsys.readouterr()
    assert lauf(quelle, ziel, manifest, "--trocken") == 0
    assert "verwaist  projects/demo/tests/extra_test.py" not in capsys.readouterr().out


def test_global_ausgeschlossenes_artefakt_ist_nicht_verwaist(aufbau, capsys):
    """Build-Artefakte (z. B. __pycache__ aus einem Testlauf im Ziel) sind kein Whitelist-Rest."""
    quelle, ziel, manifest = aufbau
    cache = ziel / "projects" / "demo" / "pkg" / "__pycache__"
    cache.mkdir(parents=True)
    (cache / "kern.cpython-312.pyc").write_bytes(b"\x00")
    assert lauf(quelle, ziel, manifest, "--trocken") == 0
    assert "verwaist" not in capsys.readouterr().out.split("Kopieren:")[0]


def test_agentenanweisung_im_ziel_bleibt_als_verwaist_sichtbar(aufbau, capsys):
    """Global ausgeschlossene Markdown-Dateien (z. B. CLAUDE.md) sind kein Artefakt: melden."""
    quelle, ziel, manifest = aufbau
    manifest.write_text(MANIFEST.replace('"README.md"]', '"README.md", "CLAUDE.md"]', 1), encoding="utf-8")
    (ziel / "projects" / "demo" / "CLAUDE.md").write_text("intern", encoding="utf-8")
    assert lauf(quelle, ziel, manifest, "--trocken") == 0
    assert "verwaist  projects/demo/CLAUDE.md" in capsys.readouterr().out
