"""Alltagsprotokoll S1: Speicher (append-only JSONL) inkl. Schlafnächte der Uhr (03.11.2026).

Alle Daten sind erfunden. Aufruf (aus backend/):
    .venv/Scripts/python.exe -m pytest tests/test_alltag_speicher.py -q
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from app.services import alltag_speicher as sp


@pytest.fixture(autouse=True)
def _pfad(tmp_path, monkeypatch):
    datei = tmp_path / "alltag" / "eintraege.jsonl"
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(datei))
    return datei


def _nacht(kennung="hc-1", beginn="2026-11-02T23:10:00+01:00", ende="2026-11-03T06:40:00+01:00",
           phasen=None):
    return {
        "quelle_kennung": kennung,
        "beginn": beginn,
        "ende": ende,
        "app": "com.beispiel.uhr",
        "phasen": phasen if phasen is not None else [
            {"stufe": "leicht", "beginn": "2026-11-02T23:10:00+01:00", "ende": "2026-11-03T01:00:00+01:00"},
            {"stufe": "tief", "beginn": "2026-11-03T01:00:00+01:00", "ende": "2026-11-03T02:30:00+01:00"},
            {"stufe": "wach", "beginn": "2026-11-03T02:30:00+01:00", "ende": "2026-11-03T02:45:00+01:00"},
            {"stufe": "rem", "beginn": "2026-11-03T02:45:00+01:00", "ende": "2026-11-03T06:40:00+01:00"},
        ],
    }


# ── Pfad ──────────────────────────────────────────────────────────────────

def test_pfad_aus_umgebung(_pfad):
    assert sp.speicher_pfad() == str(_pfad)


def test_standardpfad_im_home(monkeypatch):
    monkeypatch.delenv("ALLTAGSPROTOKOLL_PFAD", raising=False)
    pfad = sp.speicher_pfad()
    assert pfad.endswith("eintraege.jsonl") and "alltagsprotokoll" in pfad


# ── Schlafnächte übernehmen ───────────────────────────────────────────────

def test_neue_nacht_wird_gespeichert(_pfad):
    erg = sp.schlafnaechte_uebernehmen([_nacht()])
    assert erg == {"ok": True, "neu": 1, "aktualisiert": 0, "unveraendert": 0, "abgelehnt": 0}
    zeilen = [json.loads(z) for z in _pfad.read_text(encoding="utf-8").splitlines()]
    assert len(zeilen) == 1 and zeilen[0]["art"] == "schlafnacht" and zeilen[0]["quelle"] == "uhr"
    assert zeilen[0]["id"] and zeilen[0]["erfasst_um"]


def test_zweiter_abgleich_ist_unveraendert(_pfad):
    sp.schlafnaechte_uebernehmen([_nacht()])
    erg = sp.schlafnaechte_uebernehmen([_nacht()])
    assert erg["neu"] == 0 and erg["unveraendert"] == 1
    assert len(_pfad.read_text(encoding="utf-8").splitlines()) == 1


def test_geaenderte_nacht_wird_korrektur(_pfad):
    sp.schlafnaechte_uebernehmen([_nacht()])
    erg = sp.schlafnaechte_uebernehmen([_nacht(ende="2026-11-03T07:00:00+01:00", phasen=[])])
    assert erg["aktualisiert"] == 1
    aktuell = sp.eintraege(art="schlafnacht")
    assert len(aktuell) == 1 and aktuell[0]["ende"] == "2026-11-03T07:00:00+01:00"
    assert aktuell[0]["ersetzt"]


@pytest.mark.parametrize("kaputt", [
    {"beginn": "2026-11-03T06:00:00+01:00", "ende": "2026-11-02T23:00:00+01:00"},   # Ende vor Beginn
    {"beginn": "kein Datum"},
    {"beginn": "2026-11-01T06:00:00+01:00", "ende": "2026-11-03T06:00:00+01:00"},    # länger als 24 h
    {"quelle_kennung": ""},
])
def test_ungueltige_nacht_wird_abgelehnt(kaputt):
    erg = sp.schlafnaechte_uebernehmen([{**_nacht(), **kaputt}, _nacht("hc-2")])
    assert erg["abgelehnt"] == 1 and erg["neu"] == 1


def test_unbekannte_phase_wird_unbekannt_und_fremde_felder_fallen_weg():
    nacht = _nacht(phasen=[{"stufe": "traumland", "beginn": "2026-11-02T23:10:00+01:00",
                            "ende": "2026-11-03T06:40:00+01:00", "geheim": 1}])
    nacht["fremd"] = "weg"
    sp.schlafnaechte_uebernehmen([nacht])
    gespeichert = sp.eintraege(art="schlafnacht")[0]
    assert "fremd" not in gespeichert
    assert gespeichert["phasen"] == [{"stufe": "unbekannt", "beginn": "2026-11-02T23:10:00+01:00",
                                      "ende": "2026-11-03T06:40:00+01:00"}]


def test_keine_liste_ist_ehrlicher_fehler():
    assert sp.schlafnaechte_uebernehmen("nix")["ok"] is False


# ── Lesen, Korrigieren, Löschen ───────────────────────────────────────────

def test_eintrag_anhaengen_und_lesen():
    e = sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T09:00:00+01:00",
                              "bis": "2026-11-03T10:00:00+01:00", "aktivitaet": "Wäsche"})
    assert e["ok"] and sp.eintraege(art="stunde")[0]["aktivitaet"] == "Wäsche"


def test_unbekannte_art_wird_abgelehnt():
    assert sp.eintrag_anhaengen({"art": "quatsch"})["ok"] is False


def test_korrigieren_und_loeschen():
    e = sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T09:00:00+01:00",
                              "bis": "2026-11-03T10:00:00+01:00", "aktivitaet": "Wäsche"})
    k = sp.korrigieren(e["eintrag"]["id"], {"aktivitaet": "Kochen"})
    assert k["ok"] and [x["aktivitaet"] for x in sp.eintraege()] == ["Kochen"]
    assert sp.loeschen(k["eintrag"]["id"])["ok"]
    assert sp.eintraege() == []


def test_loeschen_unbekannter_id():
    assert sp.loeschen("gibt-es-nicht")["ok"] is False


def test_kaputte_zeilen_werden_uebersprungen(_pfad):
    sp.schlafnaechte_uebernehmen([_nacht()])
    with open(_pfad, "a", encoding="utf-8") as f:
        f.write("{kaputt\n[1,2]\n\n")
    assert len(sp.eintraege()) == 1


def test_zeitraum_filter_nach_ende():
    sp.schlafnaechte_uebernehmen([
        _nacht("a", "2026-10-30T23:00:00+01:00", "2026-10-31T07:00:00+01:00", []),
        _nacht("b", "2026-11-02T23:00:00+01:00", "2026-11-03T07:00:00+01:00", []),
    ])
    treffer = sp.eintraege(art="schlafnacht", von="2026-11-01", bis="2026-11-03")
    assert [t["quelle_kennung"] for t in treffer] == ["b"]


def test_fehlende_datei_ist_leer():
    assert sp.eintraege() == []


def test_aufwachzeit_fuer_tag():
    # Schlafnacht mit Aufwachen um 07:15
    sp.schlafnaechte_uebernehmen([_nacht("hc-1", "2026-11-02T23:00:00+01:00", "2026-11-03T07:15:00+01:00")])
    # Nickerchen tagsüber um 13:00 bis 14:00 (wird ignoriert)
    sp.schlafnaechte_uebernehmen([_nacht("hc-nap", "2026-11-03T13:00:00+01:00", "2026-11-03T14:00:00+01:00")])

    aufwach = sp.aufwachzeit_fuer_tag("2026-11-03")
    assert aufwach is not None
    assert "07:15:00" in aufwach

    # Schlaf-Ereignis "aufwachen" an anderem Tag
    sp.eintrag_anhaengen({"art": "schlaf", "ereignis": "aufwachen", "zeit": "2026-11-04T08:00:00+01:00"})
    assert "08:00:00" in sp.aufwachzeit_fuer_tag("2026-11-04")


def test_startzeit_anschluss_fuer_zeitpunkt():
    MEZ = timezone(timedelta(hours=1))
    sp.schlafnaechte_uebernehmen([_nacht("hc-1", "2026-11-02T23:00:00+01:00", "2026-11-03T06:30:00+01:00")])

    # 1. Erster Eintrag des Tages: liefert Aufwachzeit
    jetzt1 = datetime(2026, 11, 3, 10, 0, tzinfo=MEZ)
    anschluss1 = sp.startzeit_anschluss_fuer_zeitpunkt(jetzt1)
    assert anschluss1 is not None and "06:30:00" in anschluss1

    # Eintrag speichern
    e1 = sp.eintrag_anhaengen({"art": "stunde", "von": anschluss1, "bis": "2026-11-03T10:00:00+01:00",
                               "aktivitaet": "Frühstück und Mails"})
    assert e1["ok"]

    # 2. Zweiter Eintrag des Tages: liefert bis des vorigen Eintrags (10:00)
    jetzt2 = datetime(2026, 11, 3, 14, 0, tzinfo=MEZ)
    anschluss2 = sp.startzeit_anschluss_fuer_zeitpunkt(jetzt2)
    assert anschluss2 is not None and "10:00:00" in anschluss2


def test_startzeiten_rueckwirkend_anschliessen_und_backup(_pfad):
    # Schlafnacht um 06:45 aufgewacht
    sp.schlafnaechte_uebernehmen([_nacht("hc-1", "2026-11-02T23:00:00+01:00", "2026-11-03T06:45:00+01:00")])

    # Erzeuge Altdaten (ohne explizite_zeit), die noch die alten 1-Stunden-Defaults haben:
    # Eintrag 1: 09:00 bis 10:00 (sollte rückwirkend bei Aufwachzeit 06:45 beginnen)
    # Eintrag 2: 13:00 bis 14:00 (sollte rückwirkend beim Ende von Eintrag 1, also 10:00 beginnen)
    # Eintrag 3: 15:00 bis 16:00 mit explizite_zeit=True (darf NICHT verändert werden)
    # Eintrag 4: 17:00 bis 18:00 (sollte rückwirkend beim Ende von Eintrag 3, also 16:00 beginnen)
    sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T09:00:00+01:00",
                          "bis": "2026-11-03T10:00:00+01:00", "aktivitaet": "A"})
    sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T13:00:00+01:00",
                          "bis": "2026-11-03T14:00:00+01:00", "aktivitaet": "B"})
    sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T15:00:00+01:00",
                          "bis": "2026-11-03T16:00:00+01:00", "aktivitaet": "C", "explizite_zeit": True})
    sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T17:00:00+01:00",
                          "bis": "2026-11-03T18:00:00+01:00", "aktivitaet": "D"})

    aktuelle = sp.eintraege(art="stunde")
    assert len(aktuelle) == 4
    assert "06:45:00" in aktuelle[0]["von"] and "10:00:00" in aktuelle[0]["bis"]
    assert "10:00:00" in aktuelle[1]["von"] and "14:00:00" in aktuelle[1]["bis"]
    assert "15:00:00" in aktuelle[2]["von"] and "16:00:00" in aktuelle[2]["bis"]
    assert "16:00:00" in aktuelle[3]["von"] and "18:00:00" in aktuelle[3]["bis"]

    ordner = _pfad.parent
    backups = list(ordner.glob("eintraege.vor_startzeiten_anschluss.*.jsonl"))
    manifest_datei = ordner / "manifest_startzeiten.json"
    # Jede Änderung sichert, der Name ist sekundengenau: Die Anzahl hängt vom Takt ab.
    assert backups
    assert backups[0].is_file()
    assert manifest_datei.is_file()

    # Idempotenz: Zweiter Aufruf ändert nichts und erzeugt kein neues Backup
    lauf2 = sp.startzeiten_rueckwirkend_anschliessen()
    assert lauf2["ok"] is True
    assert lauf2["angepasst"] == 0
    assert len(list(ordner.glob("eintraege.vor_startzeiten_anschluss.*.jsonl"))) == len(backups)


def test_nachtraegliche_schlafnacht_passt_ersten_eintrag_an():
    # Zuerst Alltagseintrag ohne Schlafnacht
    sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T09:00:00+01:00",
                          "bis": "2026-11-03T10:00:00+01:00", "aktivitaet": "Arbeit"})
    assert "09:00:00" in sp.eintraege(art="stunde")[0]["von"]

    # Nachträglich trifft die Schlafnacht ein (Aufwachen um 06:15)
    erg = sp.schlafnaechte_uebernehmen([_nacht("hc-nachtraeglich", "2026-11-02T22:30:00+01:00",
                                               "2026-11-03T06:15:00+01:00")])
    assert erg["ok"] is True and erg["neu"] == 1

    # Der erste Eintrag wurde automatisch rückwirkend auf 06:15 angepasst
    neu_stunde = sp.eintraege(art="stunde")
    assert len(neu_stunde) == 1
    assert "06:15:00" in neu_stunde[0]["von"]
