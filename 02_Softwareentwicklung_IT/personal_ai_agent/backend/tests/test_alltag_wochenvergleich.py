"""Diese Woche gegenüber der Woche davor (10.11.2026). Nur erfundene Daten.

Die sieben Tage bis ``bis`` gegen die sieben Tage davor: Stimmung und Anspannung (Schnitt der
Tagesschnitte) sowie Schlafdauer und Einschlafzeit der Nächte (Nacht zählt zum Tag des Aufwachens).
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services import alltag_auswertung as aw

BIS = "2026-11-14"  # diese Woche 08.–14.11., davor 01.–07.11.


def _stunde(tag: str, stimmung, anspannung):
    return {"art": "stunde", "von": f"{tag}T10:00:00+01:00", "bis": f"{tag}T11:00:00+01:00",
            "stimmung": stimmung, "anspannung": anspannung}


def _schlaf(kennung: str, beginn: str, ende: str):
    return {"quelle_kennung": kennung, "beginn": f"{beginn}:00+01:00", "ende": f"{ende}:00+01:00", "phasen": []}


def _tag(n: int) -> str:
    return (date(2026, 11, 1) + timedelta(days=n)).isoformat()


def _daten(tage_vorher=7):
    """Vorwoche: Stimmung 2, Anspannung 60, Nächte 00:00–06:00. Diese Woche: 4, 30, 23:00–07:00."""
    stunden, naechte = [], []
    for n in range(7 - tage_vorher, 7):
        stunden.append(_stunde(_tag(n), 2, 60))
        naechte.append(_schlaf(f"v{n}", f"{_tag(n)}T00:00", f"{_tag(n)}T06:00"))
    for n in range(7, 14):
        stunden.append(_stunde(_tag(n), 4, 30))
        naechte.append(_schlaf(f"d{n}", f"{_tag(n - 1)}T23:00", f"{_tag(n)}T07:00"))
    return stunden, naechte


ERWARTET = ("Diese Woche gegenüber der Woche davor: Stimmung im Schnitt 4,0 statt 2,0 (7 und 7 Tage), "
            "Anspannung 30 statt 60; Schlaf 8 Std. statt 6 Std., eingeschlafen um 23:00 statt 00:00 "
            "(7 und 7 Nächte).")


def test_vergleich_beider_wochen():
    assert aw.wochenvergleich_text(*_daten(), BIS) == ERWARTET


def test_zu_wenige_tage_in_der_vorwoche_schweigt():
    assert aw.wochenvergleich_text(*_daten(tage_vorher=2), BIS) is None


def test_nur_schlaf_wenn_die_eintraege_fehlen():
    stunden, naechte = _daten()
    text = aw.wochenvergleich_text([s for s in stunden if s["von"][:10] >= "2026-11-08"], naechte, BIS)
    assert text == ("Diese Woche gegenüber der Woche davor: Schlaf 8 Std. statt 6 Std., eingeschlafen um "
                    "23:00 statt 00:00 (7 und 7 Nächte).")


def test_aeltere_tage_zaehlen_nicht():
    stunden, naechte = _daten()
    stunden.append(_stunde("2026-10-20", 5, 0))
    naechte.append(_schlaf("alt", "2026-10-20T03:00", "2026-10-20T13:00"))
    assert aw.wochenvergleich_text(stunden, naechte, BIS) == ERWARTET


def test_nickerchen_und_kaputtes_zaehlen_nicht():
    stunden, naechte = _daten()
    naechte += [_schlaf("nick", "2026-11-10T14:00", "2026-11-10T14:40"), None, {"beginn": "kaputt"}]
    stunden += [None, {"art": "stunde", "von": "kaputt", "stimmung": 1}]
    assert aw.wochenvergleich_text(stunden, naechte, BIS) == ERWARTET


def test_wochenuebersicht_nennt_den_vergleich():
    w = aw.woche(*_daten(), BIS)
    assert ERWARTET in w["erkenntnisse"]
    # Die Tage der Übersicht bleiben die sieben Tage bis BIS.
    assert [t["datum"] for t in w["tage"]][0] == "2026-11-08"
    assert w["schnitt"]["stimmung"] == 4.0


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    from app.router import alltag
    app = FastAPI()
    app.include_router(alltag.router)
    return TestClient(app)


def test_router_laedt_die_vorwoche_mit(client):
    from app.services import alltag_speicher
    stunden, naechte = _daten()
    for s in stunden:
        assert alltag_speicher.eintrag_anhaengen(s)["ok"]
    alltag_speicher.schlafnaechte_uebernehmen(naechte)
    daten = client.get("/api/alltag/woche", params={"bis": BIS}).json()
    assert daten["ok"] and daten["von"] == "2026-11-08"
    assert ERWARTET in daten["erkenntnisse"]


def test_chat_zeitraum_nennt_den_vergleich(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    from app.services import alltag_speicher, werkzeuge
    heute = date.today()
    for n in range(14):
        tag = (heute - timedelta(days=n)).isoformat()
        # Ohne Nächte würde das Anschließen den Beginn auf das Ende des Vortags-Eintrags legen;
        # explizite_zeit hält die erfundenen Zeiten fest (wie eine selbst genannte Uhrzeit).
        eintrag = {**_stunde(tag, 4 if n < 7 else 2, 30), "explizite_zeit": True}
        assert alltag_speicher.eintrag_anhaengen(eintrag)["ok"]
    text = werkzeuge.ausfuehren("alltag_abfragen", {"tage": 7}).text
    assert "Diese Woche gegenüber der Woche davor: Stimmung im Schnitt 4,0 statt 2,0" in text


def test_werkzeug_beschreibung_nennt_den_vergleich():
    from app.services.werkzeuge import REGISTER
    assert "letzte Woche" in REGISTER["alltag_abfragen"].beschreibung
