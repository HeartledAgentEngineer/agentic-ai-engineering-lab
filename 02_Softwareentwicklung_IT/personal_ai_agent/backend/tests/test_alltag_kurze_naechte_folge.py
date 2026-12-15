"""Mehrere kurze Nächte in Folge und Stimmung (11.11.2026). Nur erfundene Daten.

Vergleich: Tage nach zwei kurzen Nächten hintereinander (Nacht zum Tag und Nacht davor je unter
dem eigenen Median) gegen Tage nach einer Nacht im Median oder länger.
"""
from __future__ import annotations

from datetime import date, timedelta

from app.services import alltag_auswertung as aw

START = date(2026, 11, 1)


def _tag(i: int) -> str:
    return (START + timedelta(days=i)).isoformat()


def _nacht(i: int, stunden_schlaf: float):
    """Nacht zum Tag i: Aufwachen 07:00, Beginn entsprechend früher."""
    ende = f"{_tag(i)}T07:00"
    minuten = int(stunden_schlaf * 60)
    beginn_h, beginn_m = divmod(7 * 60 - minuten, 60)
    if beginn_h < 0:
        beginn = f"{_tag(i - 1)}T{beginn_h + 24:02d}:{beginn_m:02d}"
    else:
        beginn = f"{_tag(i)}T{beginn_h:02d}:{beginn_m:02d}"
    return {"quelle_kennung": f"n{i}", "beginn": f"{beginn}:00+01:00", "ende": f"{ende}:00+01:00", "phasen": []}


def _stunde(i: int, stimmung: int, anspannung=None):
    e = {"art": "stunde", "von": f"{_tag(i)}T10:00:00+01:00", "bis": f"{_tag(i)}T11:00:00+01:00",
         "stimmung": stimmung, "explizite_zeit": True}
    if anspannung is not None:
        e["anspannung"] = anspannung
    return e


# Tage 0–13: lang (8 Std.) oder kurz (5 Std.). Kurze Paare: 1+2, 5+6, 9+10 -> Folge an Tag 2, 6, 10.
# 8 lange, 6 kurze Nächte: Median 8 Std.
SCHLAF = [8, 5, 5, 8, 8, 5, 5, 8, 8, 5, 5, 8, 8, 8]
NAECHTE = [_nacht(i, s) for i, s in enumerate(SCHLAF)]


def _stunden(folge_stimmung=2, normal_stimmung=4, mit_anspannung=False):
    return [_stunde(i, folge_stimmung if i in (2, 6, 10) else normal_stimmung,
                    (70 if i in (2, 6, 10) else 30) if mit_anspannung else None)
            for i in range(len(SCHLAF))]


def test_vergleich_nach_mehreren_kurzen_naechten():
    text = aw.kurze_naechte_folge_text(NAECHTE, _stunden())
    assert text.startswith("Kurze Nächte in Folge und Stimmung (11 Tage): ")
    assert "Nach zwei kurzen Nächten hintereinander (je kürzer als dein üblicher Schlaf von 8 Std.)" in text
    assert "lag die Stimmung im Schnitt bei 2,0 (3 Tage)" in text
    assert "nach einer Nacht im üblichen Bereich oder länger bei 4,0 (8 Tage)" in text
    assert text.endswith("Nur ein Zusammenhang, kein Beweis.")


def test_einzelne_kurze_nacht_zaehlt_in_keiner_gruppe():
    # Tag 1, 5, 9: kurze Nacht, aber die Nacht davor war lang -> weder Folge noch normal.
    stunden = _stunden()
    for e in stunden:
        if e["von"].startswith((_tag(1), _tag(5), _tag(9))):
            e["stimmung"] = 1
    assert "bei 2,0 (3 Tage)" in aw.kurze_naechte_folge_text(NAECHTE, stunden)


def test_anspannung_wird_mitgenannt():
    text = aw.kurze_naechte_folge_text(NAECHTE, _stunden(mit_anspannung=True))
    assert "Anspannung im Schnitt 70 gegenüber 30." in text


def test_fehlende_nacht_davor_ist_keine_folge():
    # Ohne die Nacht zum Tag 1 kann Tag 2 keine Folge sein: nur noch 2 Folge-Tage -> zu wenig.
    naechte = [n for n in NAECHTE if n["quelle_kennung"] != "n1"]
    assert aw.kurze_naechte_folge_text(naechte, _stunden()) is None


def test_zu_wenige_folge_tage():
    stunden = [e for e in _stunden() if not e["von"].startswith(_tag(10))]
    assert aw.kurze_naechte_folge_text(NAECHTE, stunden) is None


def test_ohne_kurze_naechte_kein_text():
    naechte = [_nacht(i, 8) for i in range(len(SCHLAF))]
    assert aw.kurze_naechte_folge_text(naechte, _stunden()) is None


def test_mittelwert_ist_der_median_der_naechte():
    # Mehr kurze als lange Nächte: Median 5 Std., dann ist keine Nacht kürzer -> kein Text.
    naechte = [_nacht(i, 5 if s == 5 or i in (12, 13, 0) else 8) for i, s in enumerate(SCHLAF)]
    assert aw.kurze_naechte_folge_text(naechte, _stunden()) is None


def test_genau_median_ist_nicht_kurz():
    # Nacht zum Tag 2 genau im Median -> Tag 2 gehört zu "normal", nicht zur Folge.
    schlaf = list(SCHLAF)
    schlaf[2] = 8
    naechte = [_nacht(i, s) for i, s in enumerate(schlaf)]
    # Nur noch Folgen an Tag 6 und 10 -> zu wenig.
    assert aw.kurze_naechte_folge_text(naechte, _stunden()) is None


def test_im_chat_protokoll():
    text = aw.protokoll_text(_stunden(), NAECHTE, schwaerzen=lambda t: t, einzeln=False)
    assert "Kurze Nächte in Folge und Stimmung (11 Tage)" in text


def test_in_der_wochenuebersicht():
    # Woche bis Tag 11: Tage 5–11, Folge an Tag 6 und 10 -> nur 2, also nicht in der Woche.
    w = aw.woche(_stunden(), NAECHTE, _tag(11))
    assert not any(t.startswith("Kurze Nächte in Folge") for t in w["erkenntnisse"])
    # Eigene Woche: Nächte zu Tag 4–7 kurz, 8–11 lang, davor lange Nächte als Grundlage (Median 8 Std.).
    # Im Fenster Tag 5–11: Folge an 5, 6, 7; normal an 8, 9, 10, 11.
    naechte = [_nacht(i, 5 if 4 <= i <= 7 else 8) for i in range(-6, 12)]
    stunden = [_stunde(i, 2 if i in (5, 6, 7) else 4) for i in range(5, 12)]
    w = aw.woche(stunden, naechte, _tag(11))
    treffer = [t for t in w["erkenntnisse"] if t.startswith("Kurze Nächte in Folge")]
    assert len(treffer) == 1 and "bei 2,0 (3 Tage)" in treffer[0] and "bei 4,0 (4 Tage)" in treffer[0]
