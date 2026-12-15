"""Tests: Aufnahmedatum je Bild — lesen, korrigieren, Stapel-Übertrag (Paket 5, 08.11.2026).

Erfundene Kennungen und Daten in ``tmp_path``. Geprüft: Priorität App-Korrektur >
Bestand (``life_archive.db``), Reset per leerem Datum, Formate und deutsche
Fehlertexte, Anzeigeform, Stapel-Übertrag „basis" (alle Bilder erhalten das
Datum) und „jahr" (Jahresverschiebung; 29.02. wird bei Bedarf zum 28.02.).
Nie echte Daten, nie Schreibzugriff auf den Bestand.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import pytest  # noqa: E402

from app.services import bild_datum  # noqa: E402


def _ereignis(tmp_path: Path) -> Path:
    pfad = tmp_path / "ereignisse.jsonl"
    pfad.write_text(
        "\n".join(json.dumps(z, ensure_ascii=False) for z in [
            {"kennung": "E-1", "event": "Testausflug", "datum": "2015-06-01",
             "datei_kennungen": [1, 2, 3]},
            {"kennung": "E-2", "event": "Leer", "datum": "2015-06-02",
             "datei_kennungen": [4]},
            {"kennung": "E-4", "event": "Gemischt", "datum": "2015-06-04",
             "datei_kennungen": [1, 4]},
        ]) + "\n",
        encoding="utf-8",
    )
    return pfad


def _bestand(tmp_path: Path, zeilen) -> Path:
    """Minimale ``life_archive.db`` mit nur der photos-Tabelle (synthetisch)."""
    pfad = tmp_path / "life_archive.db"
    with sqlite3.connect(str(pfad)) as conn:
        conn.execute(
            "CREATE TABLE photos (fileid INTEGER PRIMARY KEY, datei TEXT, jahr INTEGER, "
            "monat INTEGER, tag INTEGER, aufnahme_zeit TEXT)"
        )
        conn.executemany(
            "INSERT INTO photos (fileid, datei, jahr, monat, tag, aufnahme_zeit) VALUES (?,?,?,?,?,?)",
            zeilen,
        )
    return pfad


def _umgebung(tmp_path, monkeypatch, mit_bestand=True):
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(_ereignis(tmp_path)))
    monkeypatch.setenv("ERZAEHL_GESCHICHTEN_PFAD", str(tmp_path / "geschichten.jsonl"))
    monkeypatch.delenv("ERZAEHL_BILD_DATUM_PFAD", raising=False)
    if mit_bestand:
        _bestand(tmp_path, [
            (1, "a.jpg", 2011, 7, 15, "2011-07-15T14:30:00"),
            (2, "b.jpg", 2011, 7, 15, "2011-07-15T18:05:00"),
            (3, "c.jpg", 2011, 7, 16, None),
            (4, "d.jpg", None, None, None, None),
        ])


# ── Lesen & Priorität ────────────────────────────────────────────────────────

def test_bestand_liefert_datum_und_uhrzeit(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    stand = bild_datum.datum_fuer(1)
    assert stand["datum"] == "2011-07-15"
    assert stand["uhrzeit"] == "14:30"
    assert stand["quelle"] == "bestand"
    assert stand["lesbar"] == "15. Juli 2011, 14:30 Uhr"


def test_bestand_ohne_uhrzeit(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    stand = bild_datum.datum_fuer(3)
    assert stand["datum"] == "2011-07-16"
    assert stand["uhrzeit"] is None
    assert stand["lesbar"] == "16. Juli 2011"


def test_ohne_jedes_datum_none(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    assert bild_datum.datum_fuer(4) is None
    assert bild_datum.datum_fuer(999) is None


def test_app_korrektur_gewinnt_vor_bestand(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    erg = bild_datum.datum_setzen(1, "2012-07-15")
    assert erg["ok"] and erg["stand"]["datum"] == "2012-07-15" and erg["stand"]["quelle"] == "app"
    stand = bild_datum.datum_fuer(1)
    assert stand["datum"] == "2012-07-15"
    assert stand["uhrzeit"] == "14:30"                 # Uhrzeit bleibt aus dem Bestand
    assert stand["quelle"] == "app"


def test_leeres_datum_hebt_korrektur_auf(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    bild_datum.datum_setzen(1, "2012-07-15")
    erg = bild_datum.datum_setzen(1, "")
    assert erg["ok"]
    stand = bild_datum.datum_fuer(1)
    assert stand["datum"] == "2011-07-15" and stand["quelle"] == "bestand"


def test_korrektur_ohne_bestand_bleibt_lesbar(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch, mit_bestand=False)
    bild_datum.datum_setzen(7, "2009-03")
    stand = bild_datum.datum_fuer(7)
    assert stand["datum"] == "2009-03" and stand["quelle"] == "app"
    assert stand["lesbar"] == "März 2009"


# ── Eingabe-Prüfung ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("wert", ["2012-13-01", "2012-02-30", "abc", "12-07", "2012-7-15x", "20120"])
def test_ungueltige_daten_werden_abgewiesen(tmp_path, monkeypatch, wert):
    _umgebung(tmp_path, monkeypatch)
    with pytest.raises(bild_datum.BildDatumFehler):
        bild_datum.datum_setzen(1, wert)


@pytest.mark.parametrize("wert,lesbar", [
    ("2012", "im Jahr 2012"),
    ("2012-07", "Juli 2012"),
    ("2012-07-15", "15. Juli 2012, 14:30 Uhr"),   # Uhrzeit bleibt aus dem Bestand
])
def test_lesbare_formate(tmp_path, monkeypatch, wert, lesbar):
    _umgebung(tmp_path, monkeypatch)
    bild_datum.datum_setzen(1, wert)
    assert bild_datum.datum_fuer(1)["lesbar"] == lesbar


# ── Stapel-Übertrag ──────────────────────────────────────────────────────────

def test_stapel_basis_setzt_datum_auf_alle_bilder(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    erg = bild_datum.anlass_datum_uebertragen("E-1", "basis", datum="2012-07-20")
    assert erg["ok"] and erg["geaendert"] == 3 and erg["ohne_datum"] == 0
    for fid in (1, 2, 3):
        stand = bild_datum.datum_fuer(fid)
        assert stand["datum"] == "2012-07-20" and stand["quelle"] == "app"
    assert bild_datum.datum_fuer(1)["uhrzeit"] == "14:30"   # Uhrzeit bleibt je Bild


def test_stapel_jahr_verschiebt_nur_das_jahr(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    erg = bild_datum.anlass_datum_uebertragen("E-1", "jahr", zieljahr=2021)
    assert erg["ok"] and erg["referenzjahr"] == 2011 and erg["delta"] == 10
    assert erg["geaendert"] == 3
    assert bild_datum.datum_fuer(1)["datum"] == "2021-07-15"
    assert bild_datum.datum_fuer(2)["datum"] == "2021-07-15"
    assert bild_datum.datum_fuer(3)["datum"] == "2021-07-16"
    assert bild_datum.datum_fuer(1)["uhrzeit"] == "14:30"


def test_stapel_jahr_schaltjahr_wird_28_februar(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch, mit_bestand=False)
    _bestand(tmp_path, [(5, "e.jpg", 2004, 2, 29, "2004-02-29T09:00:00")])
    pfad = tmp_path / "ereignisse.jsonl"
    pfad.write_text(json.dumps(
        {"kennung": "E-3", "event": "Schaltjahr", "datei_kennungen": [5]}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    erg = bild_datum.anlass_datum_uebertragen("E-3", "jahr", zieljahr=2005)
    assert erg["geaendert"] == 1
    assert bild_datum.datum_fuer(5)["datum"] == "2005-02-28"


def test_stapel_basis_setzt_auch_ohne_bestandsdatum(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    erg = bild_datum.anlass_datum_uebertragen("E-2", "basis", datum="2012-07-20")
    assert erg["ok"] and erg["geaendert"] == 1 and erg["ohne_datum"] == 0
    assert bild_datum.datum_fuer(4)["datum"] == "2012-07-20"


def test_stapel_jahr_zaehlt_bilder_ohne_datum_getrennt(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    erg = bild_datum.anlass_datum_uebertragen("E-4", "jahr", zieljahr=2021)
    assert erg["ok"] and erg["geaendert"] == 1 and erg["ohne_datum"] == 1
    assert bild_datum.datum_fuer(1)["datum"] == "2021-07-15"
    assert bild_datum.datum_fuer(4) is None          # kein Bestandsdatum -> nicht erfunden


def test_stapel_unbekannter_anlass_ist_fehler(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    with pytest.raises(bild_datum.BildDatumFehler):
        bild_datum.anlass_datum_uebertragen("E-9", "basis", datum="2012-07-20")


def test_stapel_jahr_ohne_referenz_ist_fehler(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    with pytest.raises(bild_datum.BildDatumFehler):
        bild_datum.anlass_datum_uebertragen("E-2", "jahr", zieljahr=2021)      # keins der Bilder hat ein Jahr


# ── Korrektur-Datei ──────────────────────────────────────────────────────────

def test_korrektur_datei_ist_anhaengend_und_nachvollziehbar(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    bild_datum.datum_setzen(1, "2012-07-15")
    bild_datum.datum_setzen(1, "2013-01-01")
    pfad = tmp_path / bild_datum.KORREKTUR_DATEINAME
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    assert len(zeilen) == 2                                        # nichts überschrieben (Rückweg)
    assert zeilen[0]["vorher"] == "2011-07-15"                     # Bestand als Vorher-Wert
    assert zeilen[0]["datum"] == "2012-07-15" and zeilen[1]["datum"] == "2013-01-01"
    assert bild_datum.datum_fuer(1)["datum"] == "2013-01-01"       # neueste Zeile gewinnt


# ── Bilder-Info enthält das Datum (für die Anzeige) ─────────────────────────

def test_bilder_info_enthaelt_datum_je_bild(tmp_path, monkeypatch):
    from app.services import erzaehl_service
    _umgebung(tmp_path, monkeypatch)
    info = erzaehl_service.bilder_info("E-1")
    assert info["bilder"]["1"]["datum"]["datum"] == "2011-07-15"
    assert info["bilder"]["1"]["datum"]["quelle"] == "bestand"
    assert info["mit_datum"] == 3
    bild_datum.datum_setzen(1, "2012-07-15")
    info2 = erzaehl_service.bilder_info("E-1")
    assert info2["bilder"]["1"]["datum"]["quelle"] == "app"
    assert info2["bilder"]["1"]["datum"]["lesbar"] == "15. Juli 2012, 14:30 Uhr"


# ── Router (S2) ──────────────────────────────────────────────────────────────

def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.router import erzaehlen as erzaehlen_router
    app = FastAPI()
    app.include_router(erzaehlen_router.router)
    return TestClient(app)


def test_route_datum_lesen_und_setzen(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    client = _client()
    r = client.get("/api/erzaehlen/bilder/1/datum")
    assert r.status_code == 200
    assert r.json()["ok"] is True and r.json()["datum"]["datum"] == "2011-07-15"

    r2 = client.post("/api/erzaehlen/bilder/1/datum", json={"datum": "2012-07-15"})
    assert r2.status_code == 200
    assert r2.json()["stand"]["datum"] == "2012-07-15"

    r3 = client.post("/api/erzaehlen/bilder/1/datum", json={"datum": "kaputt"})
    assert r3.status_code == 400 and "Form" in r3.json()["detail"]

    r4 = client.post("/api/erzaehlen/bilder/1/datum", json={"datum": ""})
    assert r4.status_code == 200 and r4.json()["stand"]["quelle"] == "bestand"

    leer = client.get("/api/erzaehlen/bilder/4242/datum")
    assert leer.status_code == 200 and leer.json()["ok"] is True and leer.json()["datum"] is None


def test_route_stapel_uebertragen(tmp_path, monkeypatch):
    _umgebung(tmp_path, monkeypatch)
    client = _client()
    r = client.post("/api/erzaehlen/ereignisse/E-1/datum-uebertragen",
                    json={"modus": "jahr", "zieljahr": 2021})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] and body["delta"] == 10 and body["geaendert"] == 3

    r2 = client.post("/api/erzaehlen/ereignisse/E-1/datum-uebertragen",
                     json={"modus": "basis", "datum": "2012-07-20"})
    assert r2.status_code == 200 and r2.json()["geaendert"] == 3

    r3 = client.post("/api/erzaehlen/ereignisse/E-9/datum-uebertragen",
                     json={"modus": "basis", "datum": "2012-07-20"})
    assert r3.status_code == 404

    r4 = client.post("/api/erzaehlen/ereignisse/E-1/datum-uebertragen",
                     json={"modus": "falsch"})
    assert r4.status_code == 422                    # Modus-Muster wird von Pydantic geprüft