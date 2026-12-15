"""Nickerchen auch in der Wochenübersicht (11.11.2026). Nur erfundene Daten.

Die Wochenübersicht bekommt seit dem Wochenvergleich 14 Tage Nächte. Die Nickerchen-Auswertung
darf dort nur die sieben Tage der Woche zählen, nicht die Woche davor.
"""
from __future__ import annotations

from app.services import alltag_auswertung as aw


def _stunde(tag: str, stimmung: int):
    return {"art": "stunde", "von": f"{tag}T10:00:00+01:00", "bis": f"{tag}T11:00:00+01:00",
            "stimmung": stimmung, "explizite_zeit": True}


def _schlaf(kennung: str, beginn: str, ende: str):
    return {"quelle_kennung": kennung, "beginn": f"{beginn}:00+01:00", "ende": f"{ende}:00+01:00", "phasen": []}


def _nickerchen(tag: str, von: str = "14:00", bis: str = "14:40"):
    return _schlaf(f"nick-{tag}", f"{tag}T{von}", f"{tag}T{bis}")


NICKER_TAGE = ("2026-11-02", "2026-11-04", "2026-11-06")


def _daten():
    """Tage 01.–08.11.: an Nickerchen-Tagen Stimmung 2 und danach eine Nacht ab 00:00 mit 6 Std.,
    sonst Stimmung 4 und eine Nacht ab 23:00 mit 8 Std. Dazu die Nacht zum 01.11."""
    naechte = [_schlaf("n-2026-11-01", "2026-10-31T23:00", "2026-11-01T07:00")]
    stunden = []
    for tag_nr in range(1, 9):
        tag = f"2026-11-{tag_nr:02d}"
        morgen = f"2026-11-{tag_nr + 1:02d}"
        if tag in NICKER_TAGE:
            naechte.append(_nickerchen(tag))
            naechte.append(_schlaf(f"n-{morgen}", f"{morgen}T00:00", f"{morgen}T06:00"))
            stunden.append(_stunde(tag, 2))
        else:
            naechte.append(_schlaf(f"n-{morgen}", f"{tag}T23:00", f"{morgen}T07:00"))
            stunden.append(_stunde(tag, 4))
    return naechte, stunden


def _tage(von: int, bis: int):
    return [f"2026-11-{t:02d}" for t in range(von, bis + 1)]


def test_fenster_zaehlt_nur_nickerchen_darin():
    naechte, stunden = _daten()
    text = aw.nickerchen_text(naechte, stunden, _tage(5, 8))
    assert text.startswith("Nickerchen: 1 im Zeitraum, im Schnitt 40 Min.")
    assert "zu wenige Tage" in text


def test_fenster_vergleicht_nur_tage_darin():
    naechte, stunden = _daten()
    # Fenster 02.–08.: Nickerchen am 02., 04., 06.; ohne Nickerchen 03., 05., 07., 08.
    assert aw.nickerchen_text(naechte, stunden, _tage(2, 8)) == (
        "Nickerchen: 3 im Zeitraum, im Schnitt 40 Min. "
        "Nacht nach einem Nickerchen im Schnitt 6 Std., eingeschlafen um 00:00 (3 Nächte); "
        "nach Tagen ohne 8 Std., um 23:00 (4 Nächte). "
        "Stimmung an Tagen mit Nickerchen im Schnitt 2,0 (3 Tage), sonst 4,0 (4 Tage). "
        "Nur ein Zusammenhang, kein Beweis.")


def test_ohne_fenster_unveraendert():
    naechte, stunden = _daten()
    assert aw.nickerchen_text(naechte, stunden, None) == aw.nickerchen_text(naechte, stunden)
    assert aw.nickerchen_text(naechte, stunden).startswith("Nickerchen: 3 im Zeitraum")


def test_fenster_ohne_nickerchen_schweigt():
    naechte, stunden = _daten()
    assert aw.nickerchen_text(naechte, stunden, _tage(7, 8)) is None


def test_woche_zeigt_nickerchen():
    naechte, stunden = _daten()
    erkenntnisse = aw.woche(stunden, naechte, "2026-11-08")["erkenntnisse"]
    treffer = [e for e in erkenntnisse if e.startswith("Nickerchen:")]
    assert treffer == [aw.nickerchen_text(naechte, stunden, _tage(2, 8))]


def test_woche_zaehlt_nickerchen_der_vorwoche_nicht():
    naechte, stunden = _daten()
    # Ein Nickerchen in der Woche davor: Es steht in den übergebenen 14 Tagen, gehört aber nicht zur Woche.
    naechte.append(_nickerchen("2026-10-28"))
    erkenntnisse = aw.woche(stunden, naechte, "2026-11-08")["erkenntnisse"]
    treffer = [e for e in erkenntnisse if e.startswith("Nickerchen:")]
    assert len(treffer) == 1 and treffer[0].startswith("Nickerchen: 3 im Zeitraum")


def test_woche_ohne_nickerchen_in_der_woche_schweigt():
    naechte, stunden = _daten()
    nur_alt = [n for n in naechte if not n["quelle_kennung"].startswith("nick-")] + [_nickerchen("2026-10-28")]
    erkenntnisse = aw.woche(stunden, nur_alt, "2026-11-08")["erkenntnisse"]
    assert not any(e.startswith("Nickerchen:") for e in erkenntnisse)
