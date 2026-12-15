"""Schlafeffizienz (16.11.2026): Anteil der Zeit vom Einschlafen bis zum Aufwachen, die du
wirklich geschlafen hast. Nur erfundene Daten.

Angezeigt nur mit Wachdaten der Uhr (Phasen oder Wachzeit), sonst wären es immer 100 %.
Nickerchen bekommen keine Effizienz.
"""
from __future__ import annotations

from app.services import alltag_rechnen as rr


def _p(stufe, beginn, ende):
    return {"stufe": stufe, "beginn": beginn, "ende": ende}


# 23:10–06:40 = 450 Min., davon 25 Min. wach -> 425 Min. Schlaf -> 94 %.
NACHT = {
    "quelle_kennung": "hc-1",
    "beginn": "2026-11-02T23:10:00+01:00",
    "ende": "2026-11-03T06:40:00+01:00",
    "phasen": [
        _p("leicht", "2026-11-02T23:10:00+01:00", "2026-11-03T01:00:00+01:00"),
        _p("tief", "2026-11-03T01:00:00+01:00", "2026-11-03T02:30:00+01:00"),
        _p("wach", "2026-11-03T02:30:00+01:00", "2026-11-03T02:45:00+01:00"),
        _p("rem", "2026-11-03T02:45:00+01:00", "2026-11-03T04:00:00+01:00"),
        _p("leicht", "2026-11-03T04:00:00+01:00", "2026-11-03T06:30:00+01:00"),
        _p("wach", "2026-11-03T06:30:00+01:00", "2026-11-03T06:40:00+01:00"),
    ],
}

# 23:00–06:30 = 450 Min., 45 Min. wach beim Einschlafen -> 405 Min. Schlaf -> 90 %.
ZWEITE = {
    "quelle_kennung": "hc-2",
    "beginn": "2026-11-03T23:00:00+01:00",
    "ende": "2026-11-04T06:30:00+01:00",
    "phasen": [
        _p("wach", "2026-11-03T23:00:00+01:00", "2026-11-03T23:45:00+01:00"),
        _p("leicht", "2026-11-03T23:45:00+01:00", "2026-11-04T06:30:00+01:00"),
    ],
}

OHNE_PHASEN = {"quelle_kennung": "hc-3", "beginn": "2026-11-04T23:00:00+01:00",
               "ende": "2026-11-05T06:00:00+01:00", "phasen": []}


def _block(nacht):
    (block,) = rr.schlafbloecke([nacht])
    return block


def test_effizienz_aus_schlaf_und_dauer():
    assert rr.schlafeffizienz(_block(NACHT)) == 94
    assert rr.schlafeffizienz(_block(ZWEITE)) == 90


def test_nachtzeile_nennt_die_effizienz_hinter_den_wachphasen():
    text = _block(NACHT)["text"]
    assert text.endswith("· 1 Wachphase, 25 Min. wach · Schlafeffizienz 94 %")


def test_ohne_wachdaten_keine_effizienz():
    block = _block(OHNE_PHASEN)
    assert rr.schlafeffizienz(block) is None
    assert "Schlafeffizienz" not in block["text"]


def test_nickerchen_ohne_effizienz():
    nickerchen = {**NACHT, "quelle_kennung": "nap", "beginn": "2026-11-03T14:00:00+01:00",
                  "ende": "2026-11-03T14:40:00+01:00",
                  "phasen": [_p("leicht", "2026-11-03T14:00:00+01:00", "2026-11-03T14:30:00+01:00"),
                             _p("wach", "2026-11-03T14:30:00+01:00", "2026-11-03T14:40:00+01:00")]}
    block = _block(nickerchen)
    assert block["nickerchen"] is True
    assert rr.schlafeffizienz(block) is None and "Schlafeffizienz" not in block["text"]


def test_schnitt_nennt_die_effizienz_der_naechte_mit_wachdaten():
    text = rr.schlaf_text([NACHT, ZWEITE, OHNE_PHASEN])
    assert text.endswith("Schlafeffizienz im Schnitt 92 % (2 Nächte mit Wachdaten).")


def test_schnitt_mit_einer_nacht_mit_wachdaten_in_der_einzahl():
    assert rr.schlaf_text([NACHT, OHNE_PHASEN]).endswith("Schlafeffizienz im Schnitt 94 % (1 Nacht mit Wachdaten).")


def test_schnitt_ohne_wachdaten_ohne_effizienzsatz():
    zweite_ohne = {**OHNE_PHASEN, "quelle_kennung": "hc-4", "beginn": "2026-11-05T23:00:00+01:00",
                   "ende": "2026-11-06T06:00:00+01:00"}
    text = rr.schlaf_text([OHNE_PHASEN, zweite_ohne])
    assert "Schnitt über 2 Nächte" in text and "Schlafeffizienz" not in text
