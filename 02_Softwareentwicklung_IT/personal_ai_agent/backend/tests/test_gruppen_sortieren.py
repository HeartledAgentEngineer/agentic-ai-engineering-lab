"""Offene Gesichtsgruppen neu sortieren (08.11.2026). Nur erfundene Gruppen und Vektoren.

Plan: .hermes/plans/gruppen-neu-sortieren.md
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import gruppen as gruppen_router
from app.services import gruppen_quiz as gq
from app.services import gruppen_sortieren as gs
from app.services import lebensabschnitte_service as la

GROSS = (10, 20, 120, 140)
KLEIN = (10, 20, 20, 24)

A = [1.0, 0.0, 0.0]
B = [0.0, 1.0, 0.0]
NAH_A = [0.9, 0.1, 0.0]        # klar bei A
ZWISCHEN = [0.7, 0.7, 0.0]     # ähnlich zu A und B, kein Abstand
SCHWACH_A = [0.5, 0.0, 0.8]    # nur "möglich" bei A
FREMD = [0.0, 0.0, 1.0]


def _beispiel(fileid, bbox=GROSS):
    return {"bild_id": str(fileid), "index": 0, "bbox": list(bbox), "breite": 1000, "hoehe": 750,
            "anteil": 0.01, "score": 0.9, "aufnahme": "2022-06-18T11:21:00"}


def _gruppe(kennung, groesse, *beispiele):
    return {"kennung": kennung, "groesse": groesse, "bilder": groesse, "videos": 0, "von": None, "bis": None,
            "zwilling_kandidaten": [], "beispiele": list(beispiele) or [_beispiel(100)]}


GRUPPEN = [
    _gruppe("Person_A1", 50, _beispiel(1)),
    _gruppe("Person_B1", 40, _beispiel(2)),
    _gruppe("Person_fremd_gross", 90, _beispiel(3)),
    _gruppe("Person_zwischen", 70, _beispiel(4)),
    _gruppe("Person_schwach", 60, _beispiel(5)),
    _gruppe("Person_nah_klein", 5, _beispiel(6)),
    _gruppe("Person_nah_gross", 30, _beispiel(7), _beispiel(8, KLEIN)),
    _gruppe("Person_winzig", 80, _beispiel(9, KLEIN)),
]
VEKTOREN = {"Person_A1": A, "Person_B1": B, "Person_fremd_gross": FREMD, "Person_zwischen": ZWISCHEN,
            "Person_schwach": SCHWACH_A, "Person_nah_klein": NAH_A, "Person_nah_gross": NAH_A,
            "Person_winzig": NAH_A}


@pytest.fixture
def basis(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gq.invalidiere_cache()
    ordner = tmp_path / gq.UNTERORDNER
    ordner.mkdir()
    (ordner / gq.BEISPIELE_DATEINAME).write_text(json.dumps({"stand": "2026-11-08", "gruppen": GRUPPEN}), encoding="utf-8")
    (ordner / "kennungen.json").write_text(
        json.dumps({"kennungen": [{"kennung": k, "mittelpunkt": v} for k, v in VEKTOREN.items()]}), encoding="utf-8")
    gq._bestaetigt_schreiben({"Person_A1": "Erfunden A", "Person_B1": "Erfunden B"})
    yield tmp_path
    gq.invalidiere_cache()


def test_mittelwert_gewichtet_nach_groesse_und_normiert():
    gruppen = [{"kennung": "g1", "groesse": 3}, {"kennung": "g2", "groesse": 1}, {"kennung": "g3", "groesse": 9}]
    mittel = gs.personen_mittelwerte(gruppen, {"g1": "P", "g2": "P"}, {"g1": [1.0, 0.0], "g2": [0.0, 1.0], "g3": [1.0, 1.0]})
    assert list(mittel) == ["P"]
    assert mittel["P"] == pytest.approx([0.9486833, 0.3162278], abs=1e-6)


def test_mittelwert_ueberspringt_gruppen_ohne_vektor():
    assert gs.personen_mittelwerte([{"kennung": "g1", "groesse": 2}], {"g1": "P"}, {}) == {}


@pytest.mark.parametrize("vektor,klasse,name", [
    (NAH_A, "klar", "A"), (SCHWACH_A, "moeglich", "A"), (ZWISCHEN, "moeglich", None), (FREMD, None, None), (None, None, None),
])
def test_einordnen(vektor, klasse, name):
    ergebnis = gs.einordnen(vektor, {"A": A, "B": B})
    if klasse is None:
        assert ergebnis is None
        return
    assert ergebnis["klasse"] == klasse
    if name:
        assert ergebnis["name"] == name


def test_kein_abstand_heisst_nicht_klar_auch_bei_hoher_aehnlichkeit():
    ergebnis = gs.einordnen([1.0, 0.0], {"A": [1.0, 0.0], "B": [0.99, 0.02]})
    assert ergebnis["klasse"] == "moeglich" and ergebnis["abstand"] < gs.ABSTAND_KLAR


def test_neu_sortieren_zaehlt_und_ordnet(basis):
    erg = gs.neu_sortieren()
    assert erg["ok"] is True
    assert (erg["gruppen"], erg["klar"], erg["moeglich"], erg["ohne"], erg["zu_klein"], erg["personen"]) == (5, 2, 2, 1, 1, 2)
    daten = json.loads((basis / gq.SORTIERUNG_DATEINAME).read_text(encoding="utf-8"))
    assert daten["reihe"] == ["Person_nah_gross", "Person_nah_klein", "Person_zwischen", "Person_schwach", "Person_fremd_gross"]
    assert daten["zu_klein"] == ["Person_winzig"]
    assert "Erfunden" not in erg["meldung"]


def test_neu_sortieren_loescht_und_benennt_nichts(basis):
    vorher = gq.bestaetigt_lesen()
    gs.neu_sortieren()
    assert gq.bestaetigt_lesen() == vorher
    assert len(gq._gruppen_laden()[0]) == len(GRUPPEN)


def test_naechste_folgt_der_neuen_reihe_und_nennt_vorschlag(basis):
    gs.neu_sortieren()
    antwort = gq.naechste(min_px=gq.MIN_GESICHT_PX)
    assert antwort["gruppe"]["kennung"] == "Person_nah_gross"
    vorschlag = antwort["gruppe"]["lebensabschnitt_vorschlag"]
    assert vorschlag["name"] == "Erfunden A" and vorschlag["sicherheit"] == 0.85


def test_naechste_ohne_sortierung_wie_bisher(basis):
    assert gq.naechste(min_px=gq.MIN_GESICHT_PX)["gruppe"]["kennung"] == "Person_fremd_gross"


def test_liste_offen_folgt_der_reihe(basis):
    gs.neu_sortieren()
    kennungen = [g["kennung"] for g in gq.liste("offen", min_px=gq.MIN_GESICHT_PX)["gruppen"]]
    assert kennungen == ["Person_nah_gross", "Person_nah_klein", "Person_zwischen", "Person_schwach", "Person_fremd_gross"]


def test_liste_ohne_sortierung_nach_groesse(basis):
    kennungen = [g["kennung"] for g in gq.liste("offen", min_px=gq.MIN_GESICHT_PX)["gruppen"]]
    assert kennungen[0] == "Person_fremd_gross"


def test_benannte_gruppe_faellt_aus_der_reihe(basis):
    gs.neu_sortieren()
    namen = gq.bestaetigt_lesen()
    namen["Person_nah_gross"] = "Erfunden A"
    gq._bestaetigt_schreiben(namen)
    gq._CACHE.clear()
    assert gq.naechste(min_px=gq.MIN_GESICHT_PX)["gruppe"]["kennung"] == "Person_nah_klein"


def test_kleine_beispiele_verschwinden_wenn_grosse_da_sind(basis):
    gs.neu_sortieren()
    beispiele = gq.naechste(min_px=gq.MIN_GESICHT_PX)["gruppe"]["beispiele"]
    assert [b["fileid"] for b in beispiele] == ["7"]


def test_ohne_mittelpunkte_klare_meldung_und_keine_datei(basis):
    (basis / gq.UNTERORDNER / "kennungen.json").unlink()
    la.invalidiere_cache()
    erg = gs.neu_sortieren()
    assert erg["ok"] is False and erg["fehler"]
    assert not (basis / gq.SORTIERUNG_DATEINAME).exists()


def test_kaputte_sortierdatei_stoert_das_quiz_nicht(basis):
    (basis / gq.SORTIERUNG_DATEINAME).write_text("{kaputt", encoding="utf-8")
    assert gq.naechste(min_px=gq.MIN_GESICHT_PX)["ok"] is True


def test_als_verschieden_markierte_person_wird_nicht_vorgeschlagen(basis):
    gq._vorgaben_schreiben({"gleich": [], "verschieden": [["Person_A1", "Person_nah_gross"]]})
    gs.neu_sortieren()
    daten = json.loads((basis / gq.SORTIERUNG_DATEINAME).read_text(encoding="utf-8"))
    assert daten["vorschlaege"].get("Person_nah_gross", {}).get("name") != "Erfunden A"


def test_aufgeloeste_gruppe_zaehlt_nicht_zum_mittelwert(basis):
    stand = {"spaeter": [], "unbekannt": [], "aufgeloest": ["Person_A1"]}
    (basis / gq.STAND_DATEINAME).write_text(json.dumps(stand), encoding="utf-8")
    assert gs.neu_sortieren()["personen"] == 1


def test_knopf_steht_im_quiz():
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    html = (frontend / "index.html").read_text(encoding="utf-8")
    start = html.index('id="gruppen-spaeter"')
    assert 'id="gruppen-quiz-neu-sortieren"' in html[start:html.index("</div>", start)]
    quelltext = (frontend / "gruppen_quiz.js").read_text(encoding="utf-8")
    assert "'gruppen-quiz-neu-sortieren'" in quelltext
    # Die Knöpfe riefen eine Funktion auf, die es nie gab; der Fehler sah aus wie „Server nicht erreichbar".
    assert "jsonFetch(" not in quelltext


def test_router_sortiert_wirklich(basis):
    app = FastAPI()
    app.include_router(gruppen_router.router)
    daten = TestClient(app).post("/api/gruppen/neu-vorsortieren").json()
    assert daten["ok"] is True and daten["klar"] == 2
    assert (basis / gq.SORTIERUNG_DATEINAME).exists()
