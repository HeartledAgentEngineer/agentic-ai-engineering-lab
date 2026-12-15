# -*- coding: utf-8 -*-
"""Tests für die Aggregation des Personen-Katalogs aus verschiedenen Quellen.

Verifiziert Paket 4 (08.11.2026):
- Personen aus bestaetigte_namen.json, zugeordnete_gesichter.json und bild_korrekturen.json
- Vorschau-Berechnung mit Pixel-BBox aus normierten Werten
- person(name) und umbenennen() für Personen ohne Quiz-Gruppen
"""

import json
import pytest
from app.services import gruppen_quiz as gq


@pytest.fixture
def basis_leer(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gq._CACHE.clear()
    ordner = tmp_path / gq.UNTERORDNER
    ordner.mkdir()
    (ordner / gq.BEISPIELE_DATEINAME).write_text(
        json.dumps({"stand": "2026-11-08T10:00:00", "verfahren": "mittelpunkt", "gruppen": []}),
        encoding="utf-8"
    )
    yield tmp_path
    gq._CACHE.clear()


def test_personen_aggregiert_bild_korrekturen_und_zugeordnete(basis_leer):
    """Personen aus bild_korrekturen und zugeordnet tauchen im Katalog mit korrekter BBox auf."""
    # 1. Korrektur-Datei mit Person "Daniel" (ohne Quiz-Gruppe) anlegen (fileid muss Ziffern sein)
    # bbox_norm: [0.1, 0.2, 0.5, 0.6], breite=1000, hoehe=800 -> bbox=[100, 160, 500, 480]
    korr_daten = {
        "version": 1,
        "bilder": {
            "101": {
                "rahmen": {
                    "0": {
                        "name": "Daniel",
                        "bbox_norm": [0.1, 0.2, 0.5, 0.6],
                        "breite": 1000,
                        "hoehe": 800,
                        "quelle": "hand"
                    }
                },
                "entfernt": []
            }
        }
    }
    (basis_leer / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(korr_daten), encoding="utf-8")

    # 2. Vorgaben-Datei mit Person "Oma Inge" in zugeordnet (bild_id muss Ziffern sein)
    vorgaben_daten = {
        "zugeordnet": [
            {"bild_id": "202", "index": 0, "name": "Oma Inge", "kennung": "Person_9999"}
        ]
    }
    (basis_leer / gq.VORGABEN_DATEINAME).write_text(json.dumps(vorgaben_daten), encoding="utf-8")

    # Katalog abrufen
    erg = gq.personen()
    assert erg["ok"] is True
    personen = erg["personen"]
    namen = {p["name"]: p for p in personen}

    # Daniel vorhanden?
    assert "Daniel" in namen
    daniel = namen["Daniel"]
    assert daniel["gesichter"] == 1
    assert daniel["vorschlaege"] == 0
    assert daniel["beispiel"] is not None
    assert daniel["beispiel"]["fileid"] == "101"
    assert daniel["beispiel"]["index"] == 0
    assert daniel["beispiel"]["bbox"] == [100, 160, 500, 480]
    assert daniel["beispiel"]["breite"] == 1000
    assert daniel["beispiel"]["hoehe"] == 800
    assert daniel["beispiel"]["aufnahme"] is None

    # Oma Inge vorhanden?
    assert "Oma Inge" in namen
    inge = namen["Oma Inge"]
    assert inge["gesichter"] == 1
    assert inge["vorschlaege"] == 0


def test_person_detail_fuer_bild_korrektur_person(basis_leer):
    """person(name) liefert Details und Vorschaubeispiele für Personen ohne Quiz-Gruppe."""
    korr_daten = {
        "version": 1,
        "bilder": {
            "303": {
                "rahmen": {
                    "0": {
                        "name": "Daniel",
                        "bbox_norm": [0.2, 0.2, 0.4, 0.4],
                        "breite": 500,
                        "hoehe": 500,
                        "quelle": "hand"
                    }
                }
            }
        }
    }
    (basis_leer / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(korr_daten), encoding="utf-8")

    erg = gq.person("Daniel")
    assert erg["ok"] is True
    assert erg["name"] == "Daniel"
    assert "profil" in erg
    assert len(erg["vorschlaege"]) == 1
    vorschlag = erg["vorschlaege"][0]
    assert vorschlag["kennung"] == "korrektur"
    assert vorschlag["groesse"] == 1
    assert len(vorschlag["beispiele"]) == 1
    beispiel = vorschlag["beispiele"][0]
    assert beispiel["fileid"] == "303"
    assert beispiel["bbox"] == [100, 100, 200, 200]


def test_umbenennen_fuer_bild_korrektur_person(basis_leer):
    """umbenennen(alt, neu) funktioniert auch für Personen, die nur in bild_korrekturen existieren."""
    korr_daten = {
        "version": 1,
        "bilder": {
            "404": {
                "rahmen": {
                    "0": {
                        "name": "Daniel Alt",
                        "bbox_norm": [0.1, 0.1, 0.3, 0.3],
                        "breite": 1000,
                        "hoehe": 1000,
                        "quelle": "hand"
                    }
                }
            }
        }
    }
    (basis_leer / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(korr_daten), encoding="utf-8")

    erg = gq.umbenennen("Daniel Alt", "Daniel Neu")
    assert erg["ok"] is True
    assert erg["name"] == "Daniel Neu"

    # Datei prüfen: Rahmen muss nun "Daniel Neu" heißen
    korr_nachher = json.loads((basis_leer / gq.KORREKTUREN_DATEINAME).read_text(encoding="utf-8"))
    rahmen = korr_nachher["bilder"]["404"]["rahmen"]["0"]
    assert rahmen["name"] == "Daniel Neu"

    # Umbenennen einer unbekannten Person wirft weiterhin GruppenFehler
    erg_unbekannt = gq.umbenennen("Gibt Es Nicht", "Jemand")
    assert erg_unbekannt["ok"] is False
    assert "Keine benannte Person mit diesem Namen." in erg_unbekannt["fehler"]
