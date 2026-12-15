"""Schlafdauer je Wochentag (16.11.2026): „In welcher Nacht der Woche schlafe ich am wenigsten?“.

Nur erfundene Daten. Eine Nacht zählt zum Tag des Aufwachens, also ist die Nacht von Sonntag auf
Montag die „Nacht zum Montag“. 02.11.2026 ist ein Montag.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services import alltag_auswertung as aw
from app.services import alltag_speicher, werkzeuge


def _nacht_zum(tag: date, kennung: str, stunden: int):
    """Nacht von 23:00 am Vortag bis ``stunden`` Stunden später."""
    vorher = tag - timedelta(days=1)
    ende = f"{tag.isoformat()}T{stunden - 1:02d}:00:00+01:00"
    return {"quelle_kennung": kennung, "beginn": f"{vorher.isoformat()}T23:00:00+01:00", "ende": ende, "phasen": []}


def _dauer(tag: date) -> int:
    """Nacht zum Montag 5 Std., zum Samstag 9 Std., sonst 7 Std."""
    return {0: 5, 5: 9}.get(tag.weekday(), 7)


def _naechte(anzahl: int, erster=date(2026, 11, 2), dauer=_dauer):
    return [_nacht_zum(erster + timedelta(days=i), f"n{i}", dauer(erster + timedelta(days=i))) for i in range(anzahl)]


ERWARTET = ("Schlafdauer je Wochentag (14 Nächte; Nacht zum Wochentag, Schnitt, in Klammern die Nächte): "
            "Montag 5 Std. (2) · Dienstag 7 Std. (2) · Mittwoch 7 Std. (2) · Donnerstag 7 Std. (2) · "
            "Freitag 7 Std. (2) · Samstag 9 Std. (2) · Sonntag 7 Std. (2). "
            "Am kürzesten in der Nacht zum Montag, am längsten in der Nacht zum Samstag.")


def test_zwei_wochen_nennen_kuerzeste_und_laengste_nacht():
    assert aw.schlafdauer_wochentag_text(_naechte(14)) == ERWARTET


def test_wochentage_mit_nur_einer_nacht_fehlen():
    # 02.–10.11.: nur Montag und Dienstag kommen zweimal vor.
    text = aw.schlafdauer_wochentag_text(_naechte(9))
    assert text.startswith("Schlafdauer je Wochentag (4 Nächte;")
    assert "Montag 5 Std. (2) · Dienstag 7 Std. (2)." in text
    assert "Mittwoch" not in text


def test_eine_woche_reicht_nicht():
    # Jeder Wochentag genau einmal: kein Wochentag hat zwei Nächte.
    assert aw.schlafdauer_wochentag_text(_naechte(7)) is None


def test_ohne_naechte_schweigt():
    assert aw.schlafdauer_wochentag_text([]) is None


def test_kaum_unterschied_wird_so_benannt():
    text = aw.schlafdauer_wochentag_text(_naechte(14, dauer=lambda tag: 7))
    assert text.endswith("Kaum Unterschied zwischen den Wochentagen.")
    assert "Am kürzesten" not in text


def test_genau_zehn_minuten_gelten_als_unterschied():
    # Alle Nächte 7 Std., nur die Nacht zum Samstag 7 Std. 10 Min. (Ende 06:10 statt 06:00).
    naechte = _naechte(14, dauer=lambda tag: 7)
    for n in naechte:
        if date.fromisoformat(n["ende"][:10]).weekday() == 5:
            n["ende"] = n["ende"].replace("T06:00:00", "T06:10:00")
    text = aw.schlafdauer_wochentag_text(naechte)
    assert "Samstag 7 Std. 10 Min. (2)" in text
    assert text.endswith("am längsten in der Nacht zum Samstag.")
    assert "Kaum Unterschied" not in text


def test_gleichstand_nennt_alle_betroffenen_naechte():
    # Nacht zum Montag und zum Dienstag je 5 Std., zum Samstag 9 Std.
    text = aw.schlafdauer_wochentag_text(_naechte(14, dauer=lambda tag: {0: 5, 1: 5, 5: 9}.get(tag.weekday(), 7)))
    assert "Am kürzesten in den Nächten zum Montag und Dienstag, am längsten in der Nacht zum Samstag." in text


def test_nickerchen_zaehlt_nicht():
    naechte = _naechte(14)
    # Mittagsschlaf am Montag, 09.11., 13:00–14:00: darf die Nacht zum Montag nicht verändern.
    naechte.append({"quelle_kennung": "nap", "beginn": "2026-11-09T13:00:00+01:00",
                    "ende": "2026-11-09T14:00:00+01:00", "phasen": []})
    assert aw.schlafdauer_wochentag_text(naechte) == ERWARTET


# ── Chat-Werkzeug ``schlaf_abfragen`` ───────────────────────────────────────

@pytest.fixture
def _pfad(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))


def test_werkzeug_nennt_wochentage_im_zeitraum(_pfad):
    heute = date.today()
    alltag_speicher.schlafnaechte_uebernehmen(_naechte(14, erster=heute - timedelta(days=13)))
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"tage": 14})
    assert erg.ok
    assert "Schlafdauer je Wochentag (14 Nächte;" in erg.text
    assert "Am kürzesten in der Nacht zum Montag, am längsten in der Nacht zum Samstag." in erg.text


def test_werkzeug_ohne_wochentage_bei_einer_nacht(_pfad):
    heute = date.today()
    alltag_speicher.schlafnaechte_uebernehmen(_naechte(14, erster=heute - timedelta(days=13)))
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"})
    assert erg.ok and "Schlafdauer je Wochentag" not in erg.text


def test_werkzeugbeschreibung_nennt_die_frage():
    beschreibung = werkzeuge.REGISTER["schlaf_abfragen"].beschreibung
    assert "an welchem Wochentag schlafe ich am wenigsten" in beschreibung
