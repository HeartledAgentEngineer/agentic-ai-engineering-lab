"""Letzte Nacht gegenüber dem eigenen Schnitt (11.11.2026). Nur erfundene Daten.

Die Nacht zum Tag wird mit dem Schnitt der bis zu 14 Nächte davor verglichen (ohne Nickerchen,
ohne die Nacht selbst). Ab 4 Nächten davor; sonst kein Vergleich.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import alltag_auswertung as aw
from app.services import alltag_speicher


def _nacht(zum: str, stunden: float, kennung: str = ""):
    """Nacht zum Tag ``zum``: Aufwachen 07:00, Einschlafen ``stunden`` vorher."""
    ende = date.fromisoformat(zum)
    minuten = round(stunden * 60)
    beginn_min = 7 * 60 - minuten
    beginn_tag = ende if beginn_min >= 0 else ende - timedelta(days=1)
    beginn_min %= 24 * 60
    return {"quelle_kennung": kennung or f"n-{zum}",
            "beginn": f"{beginn_tag.isoformat()}T{beginn_min // 60:02d}:{beginn_min % 60:02d}:00+01:00",
            "ende": f"{zum}T07:00:00+01:00", "phasen": []}


def _tage_vor(datum: str, anzahl: int):
    d = date.fromisoformat(datum)
    return [(d - timedelta(days=i)).isoformat() for i in range(anzahl, 0, -1)]


def test_kuerzer_als_der_schnitt():
    naechte = [_nacht(t, 8) for t in _tage_vor("2026-11-15", 6)] + [_nacht("2026-11-15", 7 + 1 / 3)]
    assert aw.nacht_vergleich(naechte, "2026-11-15") == {
        "schlaf_min": 440, "schnitt_min": 480, "naechte": 6, "unterschied_min": -40}


def test_nur_die_14_naechte_davor_zaehlen():
    alt = [_nacht(t, 4) for t in _tage_vor("2026-10-31", 5)]  # liegen vor dem Fenster
    davor = [_nacht(t, 7) for t in _tage_vor("2026-11-15", 14)]
    v = aw.nacht_vergleich(alt + davor + [_nacht("2026-11-15", 8)], "2026-11-15")
    assert v["naechte"] == 14 and v["schnitt_min"] == 420 and v["unterschied_min"] == 60


def test_spaetere_naechte_zaehlen_nicht():
    naechte = ([_nacht(t, 8) for t in _tage_vor("2026-11-15", 5)] + [_nacht("2026-11-15", 8)]
               + [_nacht("2026-11-16", 3)])
    assert aw.nacht_vergleich(naechte, "2026-11-15")["schnitt_min"] == 480


def test_nickerchen_zaehlen_nicht():
    naechte = [_nacht(t, 8) for t in _tage_vor("2026-11-15", 5)] + [_nacht("2026-11-15", 8)]
    naechte.append({"quelle_kennung": "nick", "beginn": "2026-11-13T14:00:00+01:00",
                    "ende": "2026-11-13T14:30:00+01:00", "phasen": []})
    v = aw.nacht_vergleich(naechte, "2026-11-15")
    assert v["naechte"] == 5 and v["schnitt_min"] == 480


def test_zu_wenige_naechte_davor():
    naechte = [_nacht(t, 8) for t in _tage_vor("2026-11-15", 3)] + [_nacht("2026-11-15", 6)]
    assert aw.nacht_vergleich(naechte, "2026-11-15") is None


def test_ohne_nacht_zum_tag():
    naechte = [_nacht(t, 8) for t in _tage_vor("2026-11-15", 6)]
    assert aw.nacht_vergleich(naechte, "2026-11-15") is None


def test_leer_und_kaputt():
    assert aw.nacht_vergleich([], "2026-11-15") is None
    assert aw.nacht_vergleich([{"quelle_kennung": "x", "beginn": "kaputt"}], "2026-11-15") is None


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    app = FastAPI()
    app.include_router(alltag.router)
    return TestClient(app)


def test_tag_liefert_den_vergleich(client):
    naechte = [_nacht(t, 8) for t in _tage_vor("2026-11-15", 14)] + [_nacht("2026-11-15", 7)]
    alltag_speicher.schlafnaechte_uebernehmen(naechte)
    daten = client.get("/api/alltag/tag", params={"datum": "2026-11-15"}).json()
    assert daten["nacht_vergleich"] == {
        "schlaf_min": 420, "schnitt_min": 480, "naechte": 14, "unterschied_min": -60}


def test_tag_ohne_genug_naechte_liefert_none(client):
    alltag_speicher.schlafnaechte_uebernehmen([_nacht("2026-11-15", 7)])
    daten = client.get("/api/alltag/tag", params={"datum": "2026-11-15"}).json()
    assert daten["nacht_vergleich"] is None
