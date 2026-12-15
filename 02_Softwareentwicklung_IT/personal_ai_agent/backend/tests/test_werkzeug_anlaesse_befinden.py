"""Chat-Werkzeug ``anlaesse_befinden`` (09.11.2026): Schlaf rund um Anlässe. Daten erfunden."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.services import alltag_speicher, erzaehl_service, werkzeuge

TAG = date(2026, 10, 5)


@pytest.fixture(autouse=True)
def _pfade(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(tmp_path / "ereignisse.jsonl"))
    monkeypatch.setenv("ERZAEHL_GESCHICHTEN_PFAD", str(tmp_path / "geschichten.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: ["Testperson Erfunden"])


def _anlaesse(*zeilen):
    with open(erzaehl_service.ereignisse_pfad(), "w", encoding="utf-8") as datei:
        for nummer, (datum, titel) in enumerate(zeilen):
            datei.write(json.dumps({"kennung": f"k{nummer}", "datum": datum, "event": titel}) + "\n")


def _nacht_zum(tag: date, kennung: str, stunden: int = 7):
    vorher = tag - timedelta(days=1)
    return {"quelle_kennung": kennung, "beginn": f"{vorher.isoformat()}T23:00:00+01:00",
            "ende": f"{tag.isoformat()}T{stunden - 1:02d}:00:00+01:00", "phasen": []}


def _stunde(tag: date, stimmung: int = 4, anspannung: int = 30):
    t = tag.isoformat()
    alltag_speicher.eintrag_anhaengen({
        "art": "stunde", "von": f"{t}T09:00:00+01:00", "bis": f"{t}T10:00:00+01:00",
        "aktivitaet": "Gelesen", "stimmung": stimmung, "anspannung": anspannung, "quelle": "tastatur",
        "originalworte": "erfundener Originalsatz"})


def _fragen(**args):
    return werkzeuge.ausfuehren("anlaesse_befinden", args)


def test_werkzeug_ist_registriert_und_ausfuehrbar():
    assert "anlaesse_befinden" in werkzeuge.REGISTER
    assert werkzeuge.pruefe_register() == []


def test_ein_anlass_mit_nacht_davor_stimmung_und_nacht_danach():
    _anlaesse(("2026-10-05", "Grillabend"))
    alltag_speicher.schlafnaechte_uebernehmen([_nacht_zum(TAG, "a", 8), _nacht_zum(TAG + timedelta(days=1), "b", 6)])
    _stunde(TAG, stimmung=5, anspannung=20)
    erg = _fragen(datum="2026-10-05")
    assert erg.ok
    assert "„Grillabend“ am 05.10.2026" in erg.text
    assert "Nacht davor 8 Std." in erg.text
    assert "Stimmung 5,0" in erg.text
    assert "Anspannung 20" in erg.text
    assert "Nacht danach 6 Std." in erg.text


def test_fehlende_werte_werden_benannt():
    _anlaesse(("2026-10-05", "Grillabend"))
    erg = _fragen(datum="2026-10-05")
    assert erg.ok
    assert "Nacht davor nicht erfasst" in erg.text
    assert "Nacht danach nicht erfasst" in erg.text
    assert "kein Protokolleintrag" in erg.text


def test_name_im_titel_wird_geschwaerzt():
    _anlaesse(("2026-10-05", "Grillen mit Testperson"))
    erg = _fragen(datum="2026-10-05")
    assert "Testperson" not in erg.text
    assert "Grillen mit [Name]" in erg.text


def test_ohne_namensliste_kein_titel(monkeypatch):
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: None)
    _anlaesse(("2026-10-05", "Grillen mit Testperson"))
    alltag_speicher.schlafnaechte_uebernehmen([_nacht_zum(TAG, "a", 8)])
    erg = _fragen(datum="2026-10-05")
    assert erg.ok
    assert "Grillen" not in erg.text and "Testperson" not in erg.text
    assert "Nacht davor 8 Std." in erg.text
    assert "Titel ausgeblendet" in erg.text


def test_eigene_worte_und_kennungen_bleiben_draussen():
    _anlaesse(("2026-10-05", "Grillabend"))
    _stunde(TAG)
    erg = _fragen(datum="2026-10-05")
    assert "Originalsatz" not in erg.text and "k0" not in erg.text


def test_vergleich_tage_mit_und_ohne_anlass():
    heute = date.today()
    _anlaesse(*[((heute - timedelta(days=i)).isoformat(), f"Anlass {i}") for i in (1, 2, 3)])
    for i in (1, 2, 3):
        _stunde(heute - timedelta(days=i), stimmung=5)
    for i in (4, 5, 6):
        _stunde(heute - timedelta(days=i), stimmung=2)
    alltag_speicher.schlafnaechte_uebernehmen(
        [_nacht_zum(heute - timedelta(days=i), f"n{i}", 6 if i < 3 else 8) for i in range(6)])
    erg = _fragen(tage=30)
    assert "Stimmung an Tagen mit Anlass im Schnitt 5,0 (3 Tage), sonst 2,0 (3 Tage)" in erg.text
    assert "Nacht nach einem Anlass im Schnitt 6 Std. (3 Nächte), sonst 8 Std. (3 Nächte)" in erg.text
    assert "kein Beweis" in erg.text


def test_zu_wenige_tage_kein_vergleich():
    heute = date.today()
    _anlaesse(((heute - timedelta(days=1)).isoformat(), "Einzeln"))
    _stunde(heute - timedelta(days=1), stimmung=5)
    _stunde(heute - timedelta(days=2), stimmung=2)
    erg = _fragen(tage=30)
    assert "Zu wenige Tage" in erg.text
    assert "im Schnitt 5,0" not in erg.text


def test_ein_einzelner_tag_hat_keinen_vergleich():
    _anlaesse(("2026-10-05", "Grillabend"))
    erg = _fragen(datum="2026-10-05")
    assert "Zu wenige Tage" not in erg.text and "kein Beweis" not in erg.text


def test_lange_liste_wird_gedeckelt_und_neueste_zuerst():
    heute = date.today()
    _anlaesse(*[((heute - timedelta(days=i)).isoformat(), f"Anlass-{i:02d}") for i in range(20)])
    erg = _fragen(tage=30)
    assert "Anlass-00" in erg.text and "Anlass-14" in erg.text and "Anlass-15" not in erg.text
    assert erg.text.index("Anlass-00") < erg.text.index("Anlass-14")
    assert "und 5 weitere" in erg.text


def test_keine_anlaesse_ehrlicher_hinweis():
    erg = _fragen(tage=7)
    assert erg.ok and "Keine Anlässe" in erg.text


def test_falsches_datum():
    assert _fragen(datum="irgendwann").ok is False


def test_statuszeile_nennt_den_zeitraum():
    assert "letzte 30 Tage" in werkzeuge.status_text("anlaesse_befinden", {"tage": 30})
    assert "Tag 2026-10-05" in werkzeuge.status_text("anlaesse_befinden", {"datum": "2026-10-05"})


def test_zeitraum_nimmt_nur_vollstaendige_tagesdaten():
    _anlaesse(("2026-10-05T12:00:00", "Mit Uhrzeit"), ("2026-10-06", "Zu spaet"), ("2026", "Nur Jahr"),
              ("2026-10", "Nur Monat"), ("2026-10-04", "Zu frueh"))
    treffer = erzaehl_service.anlaesse_im_zeitraum("2026-10-05", "2026-10-05")
    assert treffer == [{"datum": "2026-10-05", "titel": "Mit Uhrzeit"}]


def test_zeitraum_mit_eigenem_titel_und_ohne_datei():
    assert erzaehl_service.anlaesse_im_zeitraum("2026-10-05", "2026-10-05") == []
    _anlaesse(("2026-10-05", "Automatisch"))
    erzaehl_service.titel_setzen("k0", "Selbst benannt")
    treffer = erzaehl_service.anlaesse_im_zeitraum("2026-10-05", "2026-10-05")
    assert treffer == [{"datum": "2026-10-05", "titel": "Selbst benannt"}]


def test_kaputtes_datum_im_zeitraum_wird_uebersprungen():
    _anlaesse(("2026-10-32", "Kaputt"), ("2026-10-05", "Heil"))
    treffer = erzaehl_service.anlaesse_im_zeitraum("2026-10-01", "2026-10-31")
    assert treffer == [{"datum": "2026-10-05", "titel": "Heil"}]
