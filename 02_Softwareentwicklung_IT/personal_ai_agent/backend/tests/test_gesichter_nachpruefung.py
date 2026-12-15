"""Nachprüfung auffälliger Gesichter (12.11.2026): Vorschau, Kandidaten, Zähler.

Synthetisch; Datenbasis über GRUPPEN_QUIZ_BASIS in tmp_path. Keine echten Daten.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import gruppen as gruppen_router
from app.services import gesichter_nachpruefung, gruppen_quiz


@pytest.fixture()
def basis(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gruppen_quiz._CACHE.clear()
    (tmp_path / gruppen_quiz.UNTERORDNER).mkdir()
    yield tmp_path
    gruppen_quiz._CACHE.clear()


def _zuordnung(basis, zeilen):
    (basis / gruppen_quiz.UNTERORDNER / gruppen_quiz.ZUORDNUNG_DATEINAME).write_text(
        "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")
    gruppen_quiz._CACHE.clear()


def _z(bid, kennung="Person_1001", bbox=(10, 10, 300, 400), score=0.9, **rest):
    zeile = {"bild_id": str(bid), "index": 0, "kennung": kennung,
             "bbox": list(bbox) if bbox is not None else None, "score": score}
    zeile.update(rest)
    return zeile


def test_kandidaten_klein_und_unsicher(basis):
    _zuordnung(basis, [
        _z(100),                                    # groß + sicher -> kein Kandidat
        _z(101, bbox=(10, 10, 60, 50)),             # klein, sicher -> nein
        _z(102, score=0.4),                         # groß, unsicher -> nein
        _z(103, bbox=(10, 10, 60, 50), score=0.4),  # klein UND unsicher -> Kandidat
    ])
    erg = gesichter_nachpruefung.vorschau()
    assert erg["ok"] is True
    assert erg["gesamt"] == 4 and erg["klein"] == 2 and erg["unsicher"] == 2
    assert erg["kandidaten"] == 1 and erg["foto_kandidaten"] == 1 and erg["video_kandidaten"] == 0
    assert erg["beispiele"][0]["gid"] == "103:0"
    assert erg["beispiele"][0]["px"] == 60


def test_grenzen_sind_streng_und_unlesbares_zaehlt_nicht(basis):
    _zuordnung(basis, [
        _z(100, bbox=(10, 10, 80, 80), score=0.7),   # exakt auf der Grenze -> kein Kandidat
        _z(101, bbox=None, score=0.1),               # ohne Maß -> raus
        _z(102, bbox=(1, 1, 10, 10), score="viel"),  # unlesbarer Score -> raus
        _z(103, bbox=(1, 1, 79, 10), score=0.69),    # knapp drunter -> Kandidat
    ])
    erg = gesichter_nachpruefung.vorschau()
    assert erg["kandidaten"] == 1 and erg["beispiele"][0]["gid"] == "103:0"


def test_video_zaehlt_getrennt(basis):
    _zuordnung(basis, [
        _z(200, kennung="Person_1002", bbox=(1, 1, 30, 30), score=0.5, video_id="200"),
        _z(201, kennung="Person_1002", bbox=(1, 1, 30, 30), score=0.5),
    ])
    erg = gesichter_nachpruefung.vorschau()
    assert erg["kandidaten"] == 2 and erg["video_kandidaten"] == 1 and erg["foto_kandidaten"] == 1
    assert erg["je_kennung"] == [{"kennung": "Person_1002", "anzahl": 2}]


def test_schwellen_sind_einstellbar(basis):
    _zuordnung(basis, [_z(100, bbox=(1, 1, 60, 60), score=0.5)])
    assert gesichter_nachpruefung.vorschau()["kandidaten"] == 1
    assert gesichter_nachpruefung.vorschau(max_px=50)["kandidaten"] == 0
    assert gesichter_nachpruefung.vorschau(score_unter=0.4)["kandidaten"] == 0


def test_vorschau_aendert_nichts(basis):
    _zuordnung(basis, [_z(100, bbox=(1, 1, 30, 30), score=0.5)])
    pfad = basis / gruppen_quiz.UNTERORDNER / gruppen_quiz.ZUORDNUNG_DATEINAME
    vorher = pfad.read_text(encoding="utf-8")
    gesichter_nachpruefung.vorschau()
    assert pfad.read_text(encoding="utf-8") == vorher


def test_route_liefert_zahlen_und_prueft_grenzen(basis):
    _zuordnung(basis, [_z(100, bbox=(1, 1, 30, 30), score=0.5)])
    app = FastAPI()
    app.include_router(gruppen_router.router)
    client = TestClient(app)
    r = client.get("/api/gruppen/nachpruefung")
    assert r.status_code == 200 and r.json()["kandidaten"] == 1
    assert client.get("/api/gruppen/nachpruefung", params={"score_unter": 7}).status_code == 422


def test_ohne_datei_ehrlicher_hinweis(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gruppen_quiz._CACHE.clear()
    erg = gesichter_nachpruefung.vorschau()
    assert erg["ok"] is False and erg.get("fehler")
