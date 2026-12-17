"""Tests: Schaufenster-Export aus der Leitwarte (#193)."""
import pytest

from master_schalter import schaufenster_aktion as sa


def test_ziel_lesen_und_setzen(tmp_path):
    ablage = tmp_path / "schaufenster.json"
    assert sa.ziel_lesen(ablage) == ""
    ziel = tmp_path / "schaufenster-repo"
    ziel.mkdir()
    assert sa.ziel_setzen(str(ziel), pfad=ablage) == str(ziel)
    assert sa.ziel_lesen(ablage) == str(ziel)


def test_ziel_setzen_prueft_ordner(tmp_path):
    with pytest.raises(sa.SchaufensterFehler):
        sa.ziel_setzen(str(tmp_path / "gibt-es-nicht"), pfad=tmp_path / "s.json")
    with pytest.raises(sa.SchaufensterFehler):
        sa.ziel_setzen("   ", pfad=tmp_path / "s.json")


def test_trockenlauf_baut_den_befehl(tmp_path):
    werk = tmp_path / "werkzeuge" / "schaufenster"
    werk.mkdir(parents=True)
    (werk / "schaufenster_export.py").write_text("print('ok')\n", encoding="utf-8")
    gesehen = {}

    def lauf(befehl, cwd):
        gesehen["befehl"] = befehl
        return "Dateiliste ..."

    ergebnis = sa.trockenlauf(tmp_path, ziel=str(tmp_path), lauf=lauf)
    assert ergebnis["ok"] is True
    assert "--trocken" in gesehen["befehl"]
    assert gesehen["befehl"][gesehen["befehl"].index("--ziel") + 1] == str(tmp_path)
    assert ergebnis["ausgabe"] == "Dateiliste ..."


def test_ohne_ziel_nur_scan(tmp_path):
    werk = tmp_path / "werkzeuge" / "schaufenster"
    werk.mkdir(parents=True)
    (werk / "schaufenster_export.py").write_text("print('ok')\n", encoding="utf-8")
    gesehen = {}
    sa.trockenlauf(tmp_path, ziel="", lauf=lambda b, c: gesehen.setdefault("b", b) and "")
    assert "--nur-scan" in gesehen["b"]
