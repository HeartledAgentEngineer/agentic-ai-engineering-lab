"""#872: Tests von einem fremden Prüfer. Der Prüfer ist hier erfunden, kein Programm wird gefragt."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fremdtest as ft  # noqa: E402
import testbereiche  # noqa: E402

ALT = "def teile(a, b):\n    return a / b\n"
NEU = "def teile(a, b):\n    if b == 0:\n        return None\n    return a / b\n\n\ndef unbenutzt():\n    return 1\n"
CODE = '''from orbitdesk import rechner


def test_durch_null_ergibt_nichts():
    assert rechner.teile(1, 0) is None


def test_teilen_bleibt():
    assert rechner.teile(4, 2) == 2
'''


def _antwort(code=CODE):
    return f"```python\n{code}\n```"


@pytest.fixture
def projekt(tmp_path, monkeypatch):
    """Ein erfundenes Projekt: ein Commit, danach eine offene Änderung."""
    w = tmp_path / "OrbitDesk"
    for ordner in ("src/orbitdesk", "tests"):
        (w / ordner).mkdir(parents=True)
    (w / "src/orbitdesk/__init__.py").write_text("", encoding="utf-8")
    (w / "src/orbitdesk/rechner.py").write_text(ALT, encoding="utf-8")
    (w / "tests/conftest.py").write_text("", encoding="utf-8")

    def git(*a):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false", *a], cwd=w, check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "alt")
    (w / "src/orbitdesk/rechner.py").write_text(NEU, encoding="utf-8")
    monkeypatch.setattr(ft, "WURZEL", w)
    return w


def test_pruefer_bekommt_ziel_und_aenderung_aber_nicht_die_tests_des_entwicklers(projekt):
    (projekt / "tests/test_rechner.py").write_text("# Gedanken des Entwicklers\n", encoding="utf-8")
    gesehen = []
    ft.schreiben(7, "HEAD", "codex", frage=lambda wer, t: gesehen.append((wer, t)) or _antwort(), zieltext="Durch null teilen ergibt nichts")
    wer, text = gesehen[0]
    assert wer == "codex" and "Durch null teilen ergibt nichts" in text and "+    if b == 0:" in text and "Gedanken" not in text


def test_nur_was_ohne_die_aenderung_rot_ist_gilt_als_neu(projekt):
    ft.schreiben(7, "HEAD", "codex", frage=lambda *_: _antwort(), zieltext="x")
    a = ft.auswerten(7, "HEAD")
    assert a.neu == ["test_durch_null_ergibt_nichts"] and a.absicherung == ["test_teilen_bleibt"] and a.ok and not a.modul_neu
    text = ft.bericht(7, a)
    assert "Eigene Tests vom Prüfer: 2 bestanden" in text and "Codex (`gpt-6-sol`)" in text and "Ohne die Änderung rot: 1." in text
    if a.abdeckung:      # `coverage` ist eine freiwillige Zugabe
        assert a.abdeckung == (3, 4)      # `unbenutzt` wird nie aufgerufen


def test_roter_test_geht_an_den_entwickler_zurueck(projekt):
    ft.schreiben(7, "HEAD", "codex", frage=lambda *_: _antwort(CODE.replace("== 2", "== 3")), zieltext="x")
    a = ft.auswerten(7, "HEAD")
    assert not a.ok and list(a.rot) == ["test_teilen_bleibt"] and "Rot: `test_teilen_bleibt`" in ft.bericht(7, a)


def test_neues_modul_zaehlt_als_ohne_aenderung_rot(projekt):
    (projekt / "src/orbitdesk/frisch.py").write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(ft.Fehler, match="git add"):
        ft.aenderung("HEAD")
    subprocess.run(["git", "add", "src"], cwd=projekt, check=True, capture_output=True)
    ft.schreiben(7, "HEAD", "claude", frage=lambda *_: _antwort("from orbitdesk import frisch\n\n\ndef test_wert_ist_eins():\n    assert frisch.X == 1\n"), zieltext="x")
    a = ft.auswerten(7, "HEAD")
    assert a.modul_neu and a.neu == ["test_wert_ist_eins"] and a.ok


def test_abschwaechen_faellt_auf_und_eine_begruendung_macht_es_sichtbar(projekt):
    ft.schreiben(7, "HEAD", "codex", frage=lambda *_: _antwort(), zieltext="x")
    pfad = ft.datei(7)
    assert ft.pruefen() == []
    pfad.write_bytes(pfad.read_bytes().replace(b"\n", b"\r\n"))      # andere Zeilenenden sind keine Änderung
    assert ft.pruefen() == []
    text = pfad.read_text(encoding="utf-8").replace("is None", "is not True")
    pfad.write_text(text, encoding="utf-8")
    assert "geändert" in ft.pruefen()[0]
    with pytest.raises(ft.Fehler, match="geändert"):
        ft.auswerten(7, "HEAD")
    ft.anpassen(7, "Rückgabe heißt seit #9 anders")
    assert ft.pruefen() == [] and "Vom Entwickler angepasst: Rückgabe" in ft.bericht(7, ft.Auswertung(neu=["a"]))
    begruendet = pfad.read_text(encoding="utf-8")
    pfad.write_text(begruendet.replace("== 2", "> 0"), encoding="utf-8")      # die alte Begründung deckt keine neue Änderung
    assert "geändert" in ft.pruefen()[0]
    ft.anpassen(7, "Rundung ist seit #10 erlaubt")
    assert ft.pruefen() == [] and ft.bericht(7, ft.Auswertung(neu=["a"])).count("angepasst") == 2
    pfad.write_text("import os\n" + begruendet, encoding="utf-8")      # Code über der Kennzeile
    assert "Kennzeile" in ft.pruefen()[0]
    pfad.write_text(begruendet.replace(ft._HINWEIS, "# coding: latin-1"), encoding="utf-8")
    assert "Kennzeile" in ft.pruefen()[0]
    pfad.write_text(CODE, encoding="utf-8")
    assert "Kennzeile" in ft.pruefen()[0]


def _commit(w):
    for befehl in (["add", "."], ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"]):
        subprocess.run(["git", *befehl], cwd=w, check=True, capture_output=True)


def test_loeschen_und_neu_unterschreiben_fallen_gegen_den_alten_stand_auf(projekt):      # Befunde von Codex
    ft.schreiben(7, "HEAD", "codex", frage=lambda *_: _antwort(), zieltext="x")
    pfad, liste = ft.datei(7), projekt / "tests" / ft.ENTFERNT
    _commit(projekt)
    assert ft.pruefen("HEAD") == []
    pfad.write_text(ft.zusammensetzen(7, "codex", 1, ["rechner"], CODE.replace("is None", "is not True")), encoding="utf-8")
    assert ft.pruefen() == [] and "Kennzeile" in ft.pruefen("HEAD")[0]
    pfad.unlink()
    assert "gelöscht" in ft.pruefen("HEAD")[0]
    liste.write_text("test_fremd_7.py: nö\n", encoding="utf-8")
    assert ft.pruefen("HEAD")
    liste.write_text("test_fremd_7.py: Den Rechner gibt es seit #11 nicht mehr\n", encoding="utf-8")
    assert ft.pruefen("HEAD") == []


def test_fehlt_ein_test_am_alten_stand_beweist_das_nichts():
    a = ft.einordnen({"test_a[1]": ("grün", "")}, {"test_a[2]": ("grün", "")})
    assert not a.ok and a.absicherung == ["test_a[2]"]


def test_fremder_code_schreibt_nur_in_die_kopie(projekt):
    code = CODE + "\n\ndef test_schreibt():\n    from pathlib import Path\n    Path('src/orbitdesk/rechner.py').write_text('kaputt')\n"
    ft.schreiben(7, "HEAD", "codex", frage=lambda *_: _antwort(code), zieltext="x")
    with pytest.raises(ft.Fehler, match="rechner.py"):
        ft.auswerten(7, "HEAD")
    assert (projekt / "src/orbitdesk/rechner.py").read_text(encoding="utf-8") == NEU


def test_nur_ein_fehlender_import_zeigt_dass_es_den_teil_vorher_nicht_gab():
    neu = {"test_a": ("grün", "")}
    assert ft.einordnen({"d": ("import", "")}, neu).neu == ["test_a"]
    assert ft.einordnen({"d": ("laden", "")}, neu).absicherung == ["test_a"]      # etwa ein `assert` auf Modulebene


def test_widerspruch_nur_einmal_und_nie_nach_handarbeit(projekt):
    ft.schreiben(7, "HEAD", "codex", frage=lambda *_: _antwort(CODE.replace("== 2", "== 3")), zieltext="x")
    gesehen = []
    ft.nachbessern(7, "HEAD", "4 durch 2 ist 2", frage=lambda wer, t: gesehen.append(t) or _antwort(), zieltext="x")
    assert "4 durch 2 ist 2" in gesehen[0] and "== 3" in gesehen[0] and ft.auswerten(7, "HEAD").ok
    with pytest.raises(ft.Fehler, match="Nachprüfung gab es schon"):
        ft.nachbessern(7, "HEAD", "noch einmal", frage=lambda *_: pytest.fail("keine dritte Runde"), zieltext="x")
    with pytest.raises(ft.Fehler, match="gibt es schon"):
        ft.schreiben(7, "HEAD", "codex", frage=lambda *_: pytest.fail("nicht überschreiben"), zieltext="x")


@pytest.mark.parametrize("code, grund", [
    ("import subprocess\n\ndef test_a(): pass\n", "Import"), ("from urllib import request\n\ndef test_a(): pass\n", "Import"),
    ("import os\n\ndef test_a(): pass\n", "Import"), ("from . import conftest\n\ndef test_a(): pass\n", "Import"),
    ("def test_a():\n    eval('1')\n", "Aufruf"), ("from pathlib import Path\n\ndef test_a():\n    Path.home()\n", "Aufruf"),
    ("def test_a(:\n", "kein gültiges Python"), ("x = 1\n", "es kamen 0"), ("".join(f"def test_{i}(): pass\n" for i in range(9)), "es kamen 9")])
def test_unerlaubter_testcode_wird_nie_ausgefuehrt(code, grund):
    with pytest.raises(ft.Fehler, match=grund):
        ft.testcode(_antwort(code))


def test_antwort_ohne_genau_einen_block_wird_abgelehnt():
    with pytest.raises(ft.Fehler, match="genau ein"):
        ft.testcode("Alles gut, keine Tests nötig.")


def test_auftrag_mit_benutzerpfad_oder_schluessel_wird_nicht_verschickt():
    for boese in ("C:" + "\\Users\\" + "beispiel", "sk-" + "or-v1-abc"):
        with pytest.raises(ft.Fehler, match="nicht verschickt"):
            ft.auftrag("Ziel", f"+x = '{boese}'", ["a"])


def test_testlauf_sieht_weder_schluessel_noch_benutzerordner(projekt, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "erfunden")
    monkeypatch.setenv("GEHEIM", "erfunden")
    (projekt / "tests/test_umgebung.py").write_text(
        "import os\nfrom pathlib import Path\n\ndef test_u():\n    assert 'OPENROUTER_API_KEY' not in os.environ and 'GEHEIM' not in os.environ\n"
        f"    assert str(Path.home()) != {str(Path.home())!r} and 'fremdlauf-' in str(Path.home())\n", encoding="utf-8")
    assert ft._pytest(projekt, ["tests/test_umgebung.py"])["test_u"][0] == "grün"


def test_kurztest_nimmt_die_tests_des_pruefers_zum_geaenderten_modul_mit(tmp_path):
    w = tmp_path / "OrbitDesk"
    (w / "tests").mkdir(parents=True)
    (w / "tests/test_fremd_7.py").write_text(ft.zusammensetzen(7, "codex", 1, ["rechner", "anderes"], CODE), encoding="utf-8")
    assert testbereiche.passende(["02_Softwareentwicklung_IT/OrbitDesk/src/orbitdesk/rechner.py"], w) == ["tests/test_fremd_7.py"]
    assert testbereiche.passende(["02_Softwareentwicklung_IT/OrbitDesk/src/orbitdesk/ganzanders.py"], w) == []


def test_tests_der_pruefer_im_projekt_sind_unveraendert():
    assert ft.pruefen() == []
