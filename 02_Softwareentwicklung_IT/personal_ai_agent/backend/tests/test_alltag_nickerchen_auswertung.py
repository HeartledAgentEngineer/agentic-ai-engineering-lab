"""Nickerchen im Alltagsprotokoll auswerten (10.11.2026). Nur erfundene Daten.

Ein Nickerchen zählt zu dem Tag, an dem es endet. Verglichen wird die Nacht danach (Dauer und
Einschlafzeit) und die Stimmung des Tages mit Tagen ohne Nickerchen.
"""
from __future__ import annotations

from app.services import alltag_auswertung as aw


def _stunde(tag: str, stimmung: int):
    return {"art": "stunde", "von": f"{tag}T10:00:00+01:00", "bis": f"{tag}T11:00:00+01:00",
            "stimmung": stimmung}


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


def test_vergleich_nacht_und_stimmung():
    assert aw.nickerchen_text(*_daten()) == (
        "Nickerchen: 3 im Zeitraum, im Schnitt 40 Min. "
        "Nacht nach einem Nickerchen im Schnitt 6 Std., eingeschlafen um 00:00 (3 Nächte); "
        "nach Tagen ohne 8 Std., um 23:00 (5 Nächte). "
        "Stimmung an Tagen mit Nickerchen im Schnitt 2,0 (3 Tage), sonst 4,0 (5 Tage). "
        "Nur ein Zusammenhang, kein Beweis.")


def test_ohne_nickerchen_schweigt():
    naechte, stunden = _daten()
    nur_naechte = [n for n in naechte if not n["quelle_kennung"].startswith("nick-")]
    assert aw.nickerchen_text(nur_naechte, stunden) is None


def test_zu_wenige_tage_fuer_einen_vergleich():
    naechte = [_nickerchen("2026-11-02"), _schlaf("n", "2026-11-02T23:00", "2026-11-03T07:00")]
    assert aw.nickerchen_text(naechte, [_stunde("2026-11-02", 3)]) == (
        "Nickerchen: 1 im Zeitraum, im Schnitt 40 Min. Für einen Vergleich mit Tagen ohne "
        "Nickerchen zu wenige Tage (mindestens 3 je Gruppe).")


def test_tag_ohne_uhrdaten_zaehlt_nicht_als_tag_ohne_nickerchen():
    # Ohne Nacht und ohne Nickerchen der Uhr ist unbekannt, ob geschlafen wurde: kein Vergleichstag.
    naechte = [_nickerchen(t) for t in NICKER_TAGE]
    stunden = [_stunde(f"2026-11-{n:02d}", 2 if f"2026-11-{n:02d}" in NICKER_TAGE else 4) for n in range(1, 9)]
    assert "zu wenige Tage" in aw.nickerchen_text(naechte, stunden)


def test_stimmung_ohne_folgende_naechte():
    # Ohne die Nächte danach kein Nachtvergleich, die Stimmung lässt sich trotzdem vergleichen.
    # Es bleiben die Nacht zum 01.11. und die Nächte nach den Nickerchen (zum 03., 05., 07.11.).
    naechte, stunden = _daten()
    behalten = {"n-2026-11-01", "n-2026-11-03", "n-2026-11-05", "n-2026-11-07"}
    teil = [n for n in naechte if n["quelle_kennung"].startswith("nick-") or n["quelle_kennung"] in behalten]
    text = aw.nickerchen_text(teil, stunden)
    assert "Nacht nach einem Nickerchen" not in text
    # Ohne Nickerchen erfasst: 01., 03., 05., 07.11. (der 08.11. hat keine Uhrdaten mehr).
    assert "Stimmung an Tagen mit Nickerchen im Schnitt 2,0 (3 Tage), sonst 4,0 (4 Tage)." in text


def test_nacht_am_tag_ist_kein_nickerchen():
    # Vier Stunden ab 10 Uhr sind laut Regel kein Nickerchen (unter 3 Std. und Beginn 9–19 Uhr).
    lang = _schlaf("lang", "2026-11-02T10:00", "2026-11-02T14:00")
    assert aw.nickerchen_text([lang], [_stunde("2026-11-02", 3)]) is None


def test_kaputte_eintraege_brechen_nichts():
    naechte, stunden = _daten()
    assert aw.nickerchen_text(naechte + [None, {"beginn": "kaputt"}], stunden + [None, {"art": "stunde"}])


def test_zeitraum_im_chat_nennt_nickerchen():
    naechte, stunden = _daten()
    assert "Nickerchen: 3 im Zeitraum" in aw.protokoll_text(stunden, naechte, None, einzeln=False)


def test_werkzeug_beschreibung_nennt_nickerchen():
    from app.services.werkzeuge import REGISTER
    assert "Nickerchen" in REGISTER["alltag_abfragen"].beschreibung
