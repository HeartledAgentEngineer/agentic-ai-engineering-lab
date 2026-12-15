"""Gesichter zu Personen verschieben, die nur per Rahmen am Handy existieren (09.11.2026).

Solche Personen haben keine benannte Gruppe. Eine feste Zuordnung würde den PC-Gruppierlauf
abbrechen („kein bestätigtes Ziel"), deshalb landet der Name in den Bildkorrekturen.
Nur erfundene Namen und Rahmen.
"""
from __future__ import annotations

import json

import pytest

from app.services import gruppen_quiz as gq

HAND = "Erfunden Rahmen"
QUELLE = "Erfunden Quelle"


def _zeile(kennung, bild_id, index=0):
    return {"kennung": kennung, "bild_id": str(bild_id), "index": index, "bbox": [100, 150, 200, 300],
            "breite": 1000, "hoehe": 750, "anteil": 0.1, "score": 0.9, "aufnahme": "2022-06-18T11:21:00"}


def _korrekturen(name=HAND, entfernt=()):
    return {"version": 1, "bilder": {"900": {"rahmen": {"1000": {
        "bbox_norm": [0.1, 0.1, 0.2, 0.2], "quelle": "hand", "name": name, "breite": 1000, "hoehe": 750}},
        "entfernt": list(entfernt)}}}


@pytest.fixture
def basis(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gq.invalidiere_cache()
    ordner = tmp_path / gq.UNTERORDNER
    ordner.mkdir()
    gruppe = {"kennung": "Person_Q", "groesse": 2, "bilder": 2, "videos": 0, "von": None, "bis": None,
              "zwilling_kandidaten": [], "beispiele": []}
    (ordner / gq.BEISPIELE_DATEINAME).write_text(json.dumps({"stand": "x", "gruppen": [gruppe]}), encoding="utf-8")
    zeilen = [_zeile("Person_Q", 100), _zeile("Person_Q", 101)]
    (ordner / gq.ZUORDNUNG_DATEINAME).write_text("\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")
    gq._bestaetigt_schreiben({"Person_Q": QUELLE})
    (tmp_path / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(_korrekturen()), encoding="utf-8")
    yield tmp_path
    gq.invalidiere_cache()


def _vorgaben(basis):
    pfad = basis / gq.VORGABEN_DATEINAME
    return json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {}


def _name_auf_bild(fileid):
    return gq.gesichter_auf_bild(fileid)["gesichter"][0]["name"]


def _verschieben(name=HAND, gid="100:0"):
    return gq.zuordnen(name, [{"kennung": "Person_Q", "gid": gid}])


def test_rahmen_person_steht_in_der_namensliste_und_suche(basis):
    assert HAND in gq.stand()["namen"]
    assert HAND in [p["name"] for p in gq.suche("Erfunden R")["personen"]]


def test_verschieben_klappt_und_zeigt_den_neuen_namen(basis):
    antwort = _verschieben()
    assert antwort == {"ok": True, "name": HAND, "zugeordnet": 1}
    assert _name_auf_bild("100") == HAND
    assert _name_auf_bild("101") == QUELLE


def test_gross_klein_egal(basis):
    assert _verschieben(HAND.upper())["name"] == HAND


def test_keine_feste_zuordnung_damit_der_pc_lauf_nicht_bricht(basis):
    _verschieben()
    assert not _vorgaben(basis).get("zugeordnet")
    assert not _vorgaben(basis).get("ausgeschlossen")


def test_gesicht_verschwindet_bei_der_alten_person(basis):
    _verschieben()
    gesichter = gq.gesichter_person(QUELLE)
    assert [g["gid"] for g in gesichter["gesichter"]] == ["101:0"]
    assert gesichter["gesamt"] == 1


def test_alte_person_zaehlt_das_verschobene_gesicht_nicht_mehr(basis):
    _verschieben()
    assert gq.person(QUELLE)["vorschlaege"][0]["groesse"] == 1
    gq.rueckgaengig()
    assert gq.person(QUELLE)["vorschlaege"][0]["groesse"] == 2


def test_personenliste_zaehlt_das_verschobene_gesicht_um(basis):
    def gesichter(name):
        return next(p for p in gq.personen()["personen"] if p["name"] == name)["gesichter"]

    vorher = gesichter(HAND)
    _verschieben()
    assert gesichter(QUELLE) == 1
    assert gesichter(HAND) == vorher + 1


def test_rahmen_mit_dem_eigenen_namen_zaehlt_weiter(basis):
    daten = _korrekturen()
    daten["bilder"]["100"] = {"rahmen": {"0": {"bbox_norm": [0.1, 0.2, 0.2, 0.4], "quelle": "erkennung",
                                               "name": QUELLE, "breite": 1000, "hoehe": 750}}, "entfernt": []}
    (basis / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(daten), encoding="utf-8")
    assert gq.person(QUELLE)["vorschlaege"][0]["groesse"] == 2


def test_rueckgaengig_stellt_einen_schon_vorhandenen_rahmen_exakt_her(basis):
    daten = _korrekturen()
    vorher = {"rahmen": {"0": {"bbox_norm": [0.3, 0.3, 0.1, 0.1], "quelle": "erkennung",
                               "name": "", "breite": 1000, "hoehe": 750}}, "entfernt": []}
    daten["bilder"]["100"] = vorher
    (basis / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(daten), encoding="utf-8")
    _verschieben()
    gq.rueckgaengig()
    gelesen = json.loads((basis / gq.KORREKTUREN_DATEINAME).read_text(encoding="utf-8"))
    assert gelesen["bilder"]["100"] == vorher


def test_gesicht_erscheint_bei_der_neuen_person(basis):
    _verschieben()
    assert gq.person(HAND)["vorschlaege"][0]["groesse"] == 2


def test_rueckgaengig_stellt_alles_wieder_her(basis):
    _verschieben()
    assert gq.rueckgaengig().get("ok") is not False
    assert _name_auf_bild("100") == QUELLE
    daten = json.loads((basis / gq.KORREKTUREN_DATEINAME).read_text(encoding="utf-8"))
    assert list(daten["bilder"]) == ["900"]
    assert len(gq.gesichter_person(QUELLE)["gesichter"]) == 2


def test_doppelt_verschieben_aendert_nichts(basis):
    _verschieben()
    assert _verschieben()["zugeordnet"] == 0


def test_fremdes_gesicht_wird_abgelehnt_und_nichts_geschrieben(basis):
    vorher = (basis / gq.KORREKTUREN_DATEINAME).read_text(encoding="utf-8")
    assert _verschieben(gid="555:0")["ok"] is False
    assert (basis / gq.KORREKTUREN_DATEINAME).read_text(encoding="utf-8") == vorher


def test_unbekannter_name_bleibt_ein_fehler(basis):
    assert _verschieben("Erfunden Niemand")["ok"] is False


def test_entfernter_rahmen_macht_keine_person(basis):
    (basis / gq.KORREKTUREN_DATEINAME).write_text(json.dumps(_korrekturen(entfernt=[1000])), encoding="utf-8")
    assert HAND not in gq.stand()["namen"]
    assert _verschieben()["ok"] is False


def test_benannte_person_geht_weiter_ueber_die_feste_zuordnung(basis):
    gq._bestaetigt_schreiben({"Person_Q": QUELLE, "Person_Z": "Erfunden Ziel"})
    gq.zuordnen("Erfunden Ziel", [{"kennung": "Person_Q", "gid": "100:0"}])
    assert _vorgaben(basis)["zugeordnet"][0]["name"] == "Erfunden Ziel"
