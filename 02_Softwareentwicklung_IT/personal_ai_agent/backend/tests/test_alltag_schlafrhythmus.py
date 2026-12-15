"""Schlafrhythmus (10.11.2026): wie regelmäßig Einschlafen und Aufwachen sind, Wochenende gegen
Wochentage. Nur erfundene Daten. Eine Nacht zählt zum Tag des Aufwachens; Wochenende sind die
Nächte zum Samstag und zum Sonntag. 02.11.2026 ist ein Montag, 07./08.11. sind Samstag/Sonntag.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services import alltag_auswertung as aw


def _schlaf(kennung: str, beginn: str, ende: str):
    return {"quelle_kennung": kennung, "beginn": f"{beginn}:00+01:00", "ende": f"{ende}:00+01:00", "phasen": []}


def _woche():
    """Nächte zum 02.–08.11.: unter der Woche 23:00–07:00, am Wochenende 00:30–09:30."""
    naechte = []
    for tag_nr in range(2, 9):
        tag, vortag = f"2026-11-{tag_nr:02d}", f"2026-11-{tag_nr - 1:02d}"
        if tag_nr >= 7:
            naechte.append(_schlaf(f"n{tag_nr}", f"{tag}T00:30", f"{tag}T09:30"))
        else:
            naechte.append(_schlaf(f"n{tag_nr}", f"{vortag}T23:00", f"{tag}T07:00"))
    return naechte


ERWARTET = ("Schlafrhythmus (7 Nächte): eingeschlafen im Schnitt um 23:26, meist ± 37 Min. "
            "(frühestens 23:00, spätestens 00:30); aufgewacht um 07:43, meist ± 61 Min. "
            "(frühestens 07:00, spätestens 09:30). Am Wochenende eingeschlafen um 00:30 und "
            "aufgewacht um 09:30, unter der Woche um 23:00 und 07:00.")


def test_rhythmus_einer_woche():
    assert aw.schlafrhythmus_text(_woche()) == ERWARTET


def test_zu_wenige_naechte_schweigt():
    assert aw.schlafrhythmus_text(_woche()[:3]) is None


def test_ohne_wochenende_kein_vergleich():
    text = aw.schlafrhythmus_text(_woche()[:5])
    assert text.startswith("Schlafrhythmus (5 Nächte): eingeschlafen im Schnitt um 23:00, meist ± 0 Min.")
    assert "Wochenende" not in text


def test_spaetes_aufwachen_kippt_den_schnitt_nicht():
    # Hermes-Einwand 10.11.: Ein Aufwachen um 18:40 (Nacht 10:00–18:40) darf den Schnitt nicht in die
    # Nacht ziehen. Drei Nächte bis 08:00 und eine bis 18:40 → Schnitt 10:40 (wie auf der Uhr gemittelt).
    naechte = [_schlaf(f"n{t}", f"2026-11-{t:02d}T00:00", f"2026-11-{t:02d}T08:00") for t in (2, 3, 4)]
    naechte.append(_schlaf("spaet", "2026-11-05T10:00", "2026-11-05T18:40"))
    assert ("aufgewacht um 10:40, meist ± 240 Min. (frühestens 08:00, spätestens 18:40)"
            in aw.schlafrhythmus_text(naechte))


def test_einschlafen_am_spaeten_abend_und_frueh_morgens():
    # Zeiten von 21:00 bis 03:00 liegen über Mitternacht beieinander: Schnitt 00:00, nicht 12:00.
    naechte = [_schlaf(f"n{t}", f"2026-11-{t - 1:02d}T21:00", f"2026-11-{t:02d}T06:00") for t in (2, 3)]
    naechte += [_schlaf(f"m{t}", f"2026-11-{t:02d}T03:00", f"2026-11-{t:02d}T10:00") for t in (4, 5)]
    assert ("eingeschlafen im Schnitt um 00:00, meist ± 180 Min. (frühestens 21:00, spätestens 03:00)"
            in aw.schlafrhythmus_text(naechte))


def test_nickerchen_zaehlt_nicht():
    nickerchen = _schlaf("nick", "2026-11-04T14:00", "2026-11-04T14:40")
    assert aw.schlafrhythmus_text(_woche() + [nickerchen]) == ERWARTET


def test_kaputte_eintraege_brechen_nichts():
    assert aw.schlafrhythmus_text(_woche() + [None, {"beginn": "kaputt"}]) == ERWARTET


def test_wochenuebersicht_nur_naechte_im_fenster():
    # Eine alte Nacht außerhalb der sieben Tage darf den Rhythmus nicht verschieben.
    alt = _schlaf("alt", "2026-10-20T03:00", "2026-10-20T11:00")
    assert ERWARTET in aw.woche([], _woche() + [alt], "2026-11-08")["erkenntnisse"]


@pytest.fixture
def _speicher(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    from app.services import alltag_speicher
    return alltag_speicher


def _nacht_zum(tag: date, kennung: str):
    vorher = tag - timedelta(days=1)
    return {"quelle_kennung": kennung, "beginn": f"{vorher.isoformat()}T23:00:00+01:00",
            "ende": f"{tag.isoformat()}T07:00:00+01:00", "phasen": []}


def test_chat_zeitraum_nennt_rhythmus(_speicher):
    from app.services import werkzeuge
    heute = date.today()
    _speicher.schlafnaechte_uebernehmen([_nacht_zum(heute - timedelta(days=i), f"n{i}") for i in range(5)])
    erg = werkzeuge.ausfuehren("schlaf_abfragen", {"tage": 7})
    assert "Schlafrhythmus (5 Nächte)" in erg.text


def test_chat_einzelne_nacht_ohne_rhythmus(_speicher):
    from app.services import werkzeuge
    heute = date.today()
    _speicher.schlafnaechte_uebernehmen([_nacht_zum(heute - timedelta(days=i), f"n{i}") for i in range(5)])
    assert "Schlafrhythmus" not in werkzeuge.ausfuehren("schlaf_abfragen", {"datum": "heute"}).text


def test_werkzeug_beschreibung_nennt_rhythmus():
    from app.services.werkzeuge import REGISTER
    assert "regelmäßig" in REGISTER["schlaf_abfragen"].beschreibung
