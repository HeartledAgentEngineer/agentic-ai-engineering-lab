"""Schlafbilanz (16.11.2026): „Wie viel Schlaf fehlt mir diese Woche?“. Nur erfundene Daten.

Bilanz = Summe der Abweichungen der Nächte im Zeitraum von deinem üblichen Schlaf. Üblich ist
der Median der Nächte in den 28 Tagen vor dem Zeitraum. Eine Nacht zählt zum Tag des Aufwachens.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.services import alltag_schlafbilanz as sb
from app.services import alltag_speicher, werkzeuge

VON, BIS = "2026-11-10", "2026-11-16"


def _nacht_zum(tag: date, minuten: int, kennung: str = ""):
    beginn = datetime.combine(tag - timedelta(days=1), datetime.min.time()) + timedelta(hours=23)
    ende = beginn + timedelta(minutes=minuten)
    return {"quelle_kennung": kennung or f"n{tag.isoformat()}", "beginn": beginn.isoformat() + "+01:00",
            "ende": ende.isoformat() + "+01:00", "phasen": []}


def _bezug(minuten: int = 420, anzahl: int = 28, bis: date = date(2026, 11, 9)):
    """``anzahl`` Nächte direkt vor dem Zeitraum (zum 09.11. rückwärts)."""
    return [_nacht_zum(bis - timedelta(days=i), minuten) for i in range(anzahl)]


def _woche(dauer):
    """Nächte zum 10.–16.11.; ``dauer(tag)`` in Minuten oder None (nicht erfasst)."""
    tage = [date(2026, 11, 10) + timedelta(days=i) for i in range(7)]
    return [_nacht_zum(t, dauer(t)) for t in tage if dauer(t) is not None]


def _kurze_woche(tag: date):
    if tag.day == 16:
        return None          # letzte Nacht fehlt
    return 300 if tag.day == 13 else 360


ERWARTET = ("Schlafbilanz 10.11.2026–16.11.2026 (6 von 7 Nächten erfasst): zusammen 7 Std. weniger "
            "als üblich (dein Median der 28 Tage davor: 7 Std., 28 Nächte). 6 Nächte unter dem "
            "Üblichen, die kürzeste zum 13.11. mit 5 Std. Keine medizinische Bewertung.")


def test_woche_mit_kurzen_naechten():
    assert sb.schlafbilanz_text(_bezug() + _woche(_kurze_woche), VON, BIS) == ERWARTET


def test_mehr_als_ueblich():
    text = sb.schlafbilanz_text(_bezug() + _woche(lambda t: 480), VON, BIS)
    assert "(7 von 7 Nächten erfasst): zusammen 7 Std. mehr als üblich" in text
    assert "Keine Nacht unter dem Üblichen." in text


def test_etwa_wie_ueblich():
    text = sb.schlafbilanz_text(_bezug() + _woche(lambda t: 425 if t.day == 10 else 420), VON, BIS)
    assert "zusammen etwa so viel wie üblich" in text


def test_eine_nacht_unter_dem_ueblichen_in_der_einzahl():
    text = sb.schlafbilanz_text(_bezug() + _woche(lambda t: 360 if t.day == 12 else 420), VON, BIS)
    assert "1 Nacht unter dem Üblichen, die kürzeste zum 12.11. mit 6 Std. Keine" in text
    assert ".." not in text


def test_ein_tag_in_der_einzahl():
    text = sb.schlafbilanz_text(_bezug() + _woche(lambda t: 360), BIS, BIS)
    assert text.startswith("Schlafbilanz 16.11.2026–16.11.2026 (1 von 1 Nacht erfasst): zusammen 1 Std. weniger")


def test_der_zeitraum_zaehlt_nicht_zum_ueblichen():
    # Nur 7 Bezugsnächte zu je 8 Std., dann eine Woche mit 6 Std.: üblich bleibt 8 Std.
    text = sb.schlafbilanz_text(_bezug(minuten=480, anzahl=7) + _woche(lambda t: 360), VON, BIS)
    assert "zusammen 14 Std. weniger als üblich (dein Median der 28 Tage davor: 8 Std., 7 Nächte)" in text


def test_zu_wenige_bezugsnaechte():
    text = sb.schlafbilanz_text(_bezug(anzahl=6) + _woche(lambda t: 360), VON, BIS)
    assert text == ("Schlafbilanz 10.11.2026–16.11.2026: Zu wenige Nächte vor dem Zeitraum für einen "
                    "Vergleich (6 von mindestens 7 in den 28 Tagen davor).")


def test_keine_nacht_im_zeitraum():
    text = sb.schlafbilanz_text(_bezug(), VON, BIS)
    assert text == "Schlafbilanz 10.11.2026–16.11.2026: Im Zeitraum ist keine Nacht erfasst."


def test_nickerchen_zaehlt_nicht():
    nickerchen = {"quelle_kennung": "nap", "beginn": "2026-11-12T13:00:00+01:00",
                  "ende": "2026-11-12T14:00:00+01:00", "phasen": []}
    assert sb.schlafbilanz_text(_bezug() + _woche(_kurze_woche) + [nickerchen], VON, BIS) == ERWARTET


# ── Chat-Werkzeug ``schlafbilanz_abfragen`` ─────────────────────────────────

@pytest.fixture
def _pfad(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))


def test_werkzeug_rechnet_die_letzten_tage(_pfad):
    heute = date.today()
    bezug = _bezug(bis=heute - timedelta(days=7))
    woche = [_nacht_zum(heute - timedelta(days=i), 360) for i in range(7)]
    alltag_speicher.schlafnaechte_uebernehmen(bezug + woche)
    erg = werkzeuge.ausfuehren("schlafbilanz_abfragen", {"tage": 7})
    assert erg.ok
    assert "(7 von 7 Nächten erfasst): zusammen 7 Std. weniger als üblich" in erg.text


def test_werkzeug_ist_registriert_und_beschrieben():
    assert "schlafbilanz_abfragen" in werkzeuge.REGISTER
    assert werkzeuge.pruefe_register() == []
    assert "wie viel Schlaf fehlt mir" in werkzeuge.REGISTER["schlafbilanz_abfragen"].beschreibung
