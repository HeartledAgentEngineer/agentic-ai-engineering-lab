"""„Wie war die letzte Nacht?“ mit Vergleich zum eigenen Schnitt (16.11.2026). Daten erfunden.

Die Tagesansicht zeigt seit #61 „X weniger/mehr als dein Schnitt der letzten N Nächte“. Im Chat fehlte
der Vergleich: ``schlaf_abfragen`` für eine Nacht nannte nur die Zahlen dieser Nacht.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services import alltag_auswertung as aw
from app.services import alltag_speicher, werkzeuge


@pytest.fixture(autouse=True)
def _pfad(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))


def _nacht_zum(tag: date, kennung: str, stunden: int):
    """Nacht zum ``tag``: Beginn 23:00 am Vortag, ``stunden`` Schlaf."""
    vorher = tag - timedelta(days=1)
    return {"quelle_kennung": kennung, "beginn": f"{vorher.isoformat()}T23:00:00+01:00",
            "ende": f"{tag.isoformat()}T{stunden - 1:02d}:00:00+01:00", "phasen": []}


def _speichern(tag: date, heute_stunden: int, davor: int, davor_stunden: int = 8):
    naechte = [_nacht_zum(tag, "heute", heute_stunden)]
    naechte += [_nacht_zum(tag - timedelta(days=i), f"d{i}", davor_stunden) for i in range(1, davor + 1)]
    alltag_speicher.schlafnaechte_uebernehmen(naechte)


# ── Text ────────────────────────────────────────────────────────────────────

def test_text_kuerzer():
    v = {"schlaf_min": 360, "schnitt_min": 480, "naechte": 5, "unterschied_min": -120}
    assert aw.nacht_vergleich_text(v) == "Im Vergleich: 2 Std. weniger als dein Schnitt der letzten 5 Nächte (8 Std.)."


def test_text_laenger_mit_minuten():
    v = {"schlaf_min": 505, "schnitt_min": 440, "naechte": 6, "unterschied_min": 65}
    assert aw.nacht_vergleich_text(v) == "Im Vergleich: 1 Std. 5 Min. mehr als dein Schnitt der letzten 6 Nächte (7 Std. 20 Min.)."


def test_text_fast_gleich_und_grenze():
    assert aw.nacht_vergleich_text({"schlaf_min": 445, "schnitt_min": 440, "naechte": 9, "unterschied_min": 5}) \
        == "Im Vergleich: etwa wie dein Schnitt der letzten 9 Nächte (7 Std. 20 Min.)."
    # Wie in der Tagesansicht: ab 10 Min. zählt der Unterschied.
    assert "10 Min. weniger" in aw.nacht_vergleich_text(
        {"schlaf_min": 430, "schnitt_min": 440, "naechte": 9, "unterschied_min": -10})


def test_text_ohne_vergleich_leer():
    assert aw.nacht_vergleich_text(None) == ""


# ── Werkzeug ────────────────────────────────────────────────────────────────

def test_letzte_nacht_mit_vergleich():
    heute = date.today()
    _speichern(heute, heute_stunden=6, davor=5)
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert erg.ok and heute.strftime("%d.%m.%Y") in erg.text
    assert "Im Vergleich: 2 Std. weniger als dein Schnitt der letzten 5 Nächte (8 Std.)." in erg.text
    # Die Nächte davor erscheinen nicht als eigene Zeilen.
    assert (heute - timedelta(days=1)).strftime("%d.%m.%Y") not in erg.text


def test_bestimmtes_datum_vergleicht_mit_den_naechten_davor():
    tag = date(2026, 10, 20)
    _speichern(tag, heute_stunden=9, davor=4, davor_stunden=7)
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "2026-10-20"})
    assert "Im Vergleich: 2 Std. mehr als dein Schnitt der letzten 4 Nächte (7 Std.)." in erg.text


def test_zu_wenige_naechte_davor_kein_vergleich():
    heute = date.today()
    _speichern(heute, heute_stunden=6, davor=3)
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert erg.ok and "Im Vergleich" not in erg.text


def test_naechte_ausserhalb_von_14_tagen_zaehlen_nicht():
    heute = date.today()
    alltag_speicher.schlafnaechte_uebernehmen(
        [_nacht_zum(heute, "heute", 6)] + [_nacht_zum(heute - timedelta(days=20 + i), f"alt{i}", 8) for i in range(5)])
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert "Im Vergleich" not in erg.text


def test_zeitraum_ohne_vergleichszeile():
    heute = date.today()
    _speichern(heute, heute_stunden=6, davor=5)
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"tage": 7})
    assert "Im Vergleich" not in erg.text


def test_ein_tag_zeitraum_ist_eine_nacht_mit_vergleich():
    # Hermes R1: tage=1 heißt von = bis = heute, also eine Nacht – der Vergleich gehört dazu.
    heute = date.today()
    _speichern(heute, heute_stunden=6, davor=5)
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"tage": 1})
    assert "Im Vergleich: 2 Std. weniger als dein Schnitt der letzten 5 Nächte (8 Std.)." in erg.text
    assert erg.text.startswith("Nacht zum")  # kein Rhythmus vorneweg


def test_ohne_nacht_kein_vergleich():
    heute = date.today()
    alltag_speicher.schlafnaechte_uebernehmen([_nacht_zum(heute - timedelta(days=i), f"d{i}", 8) for i in range(1, 6)])
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert "Im Vergleich" not in erg.text
