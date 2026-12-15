"""Anspannung am Abend und die Nacht danach (10.11.2026). Nur erfundene Daten.

Abend heißt wie bei den Tageszeiten: Beginn des Eintrags 17–21 Uhr. Die Nacht danach ist die
Nacht zum Folgetag (``nacht_zum``). Geteilt wird am Median der Abend-Anspannung.
"""
from __future__ import annotations

from app.services import alltag_auswertung as aw


def _stunde(tag: str, von: str, anspannung, stimmung=3):
    return {"art": "stunde", "von": f"{tag}T{von}:00+01:00", "bis": f"{tag}T{von[:2]}:59:00+01:00",
            "anspannung": anspannung, "stimmung": stimmung}


def _schlaf(kennung: str, beginn: str, ende: str):
    return {"quelle_kennung": kennung, "beginn": f"{beginn}:00+01:00", "ende": f"{ende}:00+01:00", "phasen": []}


# Tag → (Abend-Anspannung, Nacht danach). Ruhige Abende: ab 23:00 acht Stunden, angespannte: ab 00:30 sechs.
TAGE = {"2026-11-01": 10, "2026-11-02": 80, "2026-11-03": 20, "2026-11-04": 70}


def _daten(tage=TAGE):
    stunden, naechte = [], []
    for tag, spannung in tage.items():
        folgetag = f"2026-11-{int(tag[-2:]) + 1:02d}"
        stunden.append(_stunde(tag, "19:00", spannung))
        if spannung < 50:
            naechte.append(_schlaf(f"n-{folgetag}", f"{tag}T23:00", f"{folgetag}T07:00"))
        else:
            naechte.append(_schlaf(f"n-{folgetag}", f"{folgetag}T00:30", f"{folgetag}T06:30"))
    return naechte, stunden


ERWARTET = ("Anspannung am Abend und die Nacht danach (4 Abende): Nach ruhigeren Abenden "
            "(Anspannung bis 20) dauerte die Nacht im Schnitt 8 Std., eingeschlafen um 23:00; "
            "nach angespannteren 6 Std., um 00:30. Nur ein Zusammenhang, kein Beweis.")


def test_ruhige_und_angespannte_abende():
    assert aw.abendanspannung_text(*_daten()) == ERWARTET


def test_zu_wenige_abende_schweigt():
    assert aw.abendanspannung_text(*_daten(dict(list(TAGE.items())[:3]))) is None


def test_eintraege_am_tag_und_in_der_nacht_zaehlen_nicht():
    naechte, stunden = _daten()
    # Hohe Anspannung morgens und ab 22 Uhr an den ruhigen Tagen darf die Einteilung nicht ändern.
    stunden += [_stunde("2026-11-01", "10:00", 95), _stunde("2026-11-03", "22:30", 95)]
    assert aw.abendanspannung_text(naechte, stunden) == ERWARTET


def test_mehrere_abendeintraege_werden_gemittelt():
    naechte, stunden = _daten()
    # 01.11.: 10 und 30 → 20; bleibt ein ruhiger Abend, die Grenze steigt nicht über 20.
    stunden.append(_stunde("2026-11-01", "21:00", 30))
    assert "(Anspannung bis 20)" in aw.abendanspannung_text(naechte, stunden)


def test_abend_ohne_folgende_nacht_faellt_heraus():
    naechte, stunden = _daten()
    stunden.append(_stunde("2026-11-05", "19:00", 99))
    assert aw.abendanspannung_text(naechte, stunden) == ERWARTET


def test_nickerchen_ist_keine_nacht_danach():
    naechte, stunden = _daten(dict(list(TAGE.items())[:3]))
    # Am 05.11. nur ein Nickerchen: kein vierter Abend mit Nacht danach.
    stunden.append(_stunde("2026-11-04", "19:00", 70))
    naechte.append(_schlaf("nick", "2026-11-05T14:00", "2026-11-05T14:40"))
    assert aw.abendanspannung_text(naechte, stunden) is None


def test_kaputte_eintraege_brechen_nichts():
    naechte, stunden = _daten()
    stunden += [None, {"art": "stunde", "von": "kaputt", "anspannung": 50},
                _stunde("2026-11-02", "18:00", "viel")]
    assert aw.abendanspannung_text(naechte + [None], stunden) == ERWARTET


def test_zeitraum_im_chat_nennt_abendanspannung():
    naechte, stunden = _daten()
    assert "Anspannung am Abend und die Nacht danach" in aw.protokoll_text(stunden, naechte, None, einzeln=False)


def test_wochenuebersicht_nennt_abendanspannung():
    naechte, stunden = _daten()
    assert ERWARTET in aw.woche(stunden, naechte, "2026-11-05")["erkenntnisse"]


def test_werkzeug_beschreibung_nennt_abendanspannung():
    from app.services.werkzeuge import REGISTER
    assert "abends angespannt" in REGISTER["alltag_abfragen"].beschreibung
