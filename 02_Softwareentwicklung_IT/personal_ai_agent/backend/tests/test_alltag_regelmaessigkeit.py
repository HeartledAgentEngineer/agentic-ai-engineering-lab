"""Regelmäßig eingeschlafen und die Stimmung danach (11.11.2026). Nur erfundene Daten.

Verglichen wird die Stimmung am Tag nach Nächten nahe der üblichen Einschlafzeit (höchstens
60 Min. Abweichung, früher wie später) mit Tagen nach Nächten mit mehr Abweichung.
"""
from __future__ import annotations

from datetime import date, timedelta

from app.services import alltag_auswertung as aw


def _stunde(tag: str, stimmung: int, anspannung=None):
    e = {"art": "stunde", "von": f"{tag}T10:00:00+01:00", "bis": f"{tag}T11:00:00+01:00",
         "stimmung": stimmung, "explizite_zeit": True}
    if anspannung is not None:
        e["anspannung"] = anspannung
    return e


def _nacht(tag: str, einschlafen: str):
    """Nacht zum ``tag``: ab ``einschlafen`` (vor Mitternacht am Vortag), Aufwachen 07:30."""
    tag_d = date.fromisoformat(tag)
    beginn_tag = tag_d - timedelta(days=1) if einschlafen >= "12:00" else tag_d
    return {"quelle_kennung": f"n-{tag}", "beginn": f"{beginn_tag.isoformat()}T{einschlafen}:00+01:00",
            "ende": f"{tag}T07:30:00+01:00", "phasen": []}


SPAET = (3, 6, 9)


def _daten(anspannung: bool = False):
    """01.–09.11.: sonst um 23:30 eingeschlafen und Stimmung 4, an den Tagen 3, 6, 9 erst um
    01:30 und Stimmung 2. Übliche Einschlafzeit damit 00:10 (über Mitternacht)."""
    naechte, stunden = [], []
    for nr in range(1, 10):
        tag = f"2026-11-{nr:02d}"
        spaet = nr in SPAET
        naechte.append(_nacht(tag, "01:30" if spaet else "23:30"))
        stunden.append(_stunde(tag, 2 if spaet else 4, (70 if spaet else 30) if anspannung else None))
    return naechte, stunden


def test_vergleich_ueber_mitternacht():
    assert aw.regelmaessigkeit_text(*_daten()) == (
        "Regelmäßig eingeschlafen und Stimmung (9 Tage): Nach Nächten nahe der üblichen Einschlafzeit "
        "(00:10 ± 60 Min.) lag die Stimmung im Schnitt bei 4,0 (6 Tage), nach Nächten mit mehr "
        "Abweichung bei 2,0 (3 Tage). Nur ein Zusammenhang, kein Beweis.")


def test_genau_60_minuten_gilt_als_nah():
    """Hermes R1: Die Grenze „höchstens 60 Min.“ muss getestet sein. Symmetrische Nächte halten die
    übliche Zeit exakt bei 00:10: je 3× 23:10 und 01:10 (genau 60 Min.), je 2× 22:00 und 02:20."""
    zeiten = ["22:00", "22:00", "23:10", "23:10", "23:10", "01:10", "01:10", "01:10", "02:20", "02:20"]
    naechte, stunden = [], []
    for nr, zeit in enumerate(zeiten, start=1):
        tag = f"2026-11-{nr:02d}"
        naechte.append(_nacht(tag, zeit))
        stunden.append(_stunde(tag, 4 if zeit in ("23:10", "01:10") else 2))
    assert aw.regelmaessigkeit_text(naechte, stunden) == (
        "Regelmäßig eingeschlafen und Stimmung (10 Tage): Nach Nächten nahe der üblichen Einschlafzeit "
        "(00:10 ± 60 Min.) lag die Stimmung im Schnitt bei 4,0 (6 Tage), nach Nächten mit mehr "
        "Abweichung bei 2,0 (4 Tage). Nur ein Zusammenhang, kein Beweis.")


def test_anspannung_kommt_dazu():
    text = aw.regelmaessigkeit_text(*_daten(anspannung=True))
    assert "Anspannung im Schnitt 30 gegenüber 70." in text
    assert text.endswith("Nur ein Zusammenhang, kein Beweis.")


def test_frueher_zaehlt_auch_als_abweichung():
    naechte, stunden = _daten()
    # Statt 01:30 an den späten Tagen nun 21:30 – zwei Stunden zu früh.
    naechte = [_nacht(n["quelle_kennung"][2:], "21:30") if int(n["quelle_kennung"][-2:]) in SPAET else n
               for n in naechte]
    text = aw.regelmaessigkeit_text(naechte, stunden)
    assert "(6 Tage)" in text and "bei 2,0 (3 Tage)" in text


def test_alle_regelmaessig_schweigt():
    naechte = [_nacht(f"2026-11-{nr:02d}", "23:30") for nr in range(1, 10)]
    stunden = [_stunde(f"2026-11-{nr:02d}", 4) for nr in range(1, 10)]
    assert aw.regelmaessigkeit_text(naechte, stunden) is None


def test_zu_wenige_tage_schweigt():
    naechte, stunden = _daten()
    assert aw.regelmaessigkeit_text(naechte[:3], stunden[:3]) is None


def test_zu_wenige_abweichende_naechte_schweigt():
    naechte, stunden = _daten()
    # Nur noch zwei späte Nächte (Tag 9 fällt weg) – unter 3 je Gruppe.
    assert aw.regelmaessigkeit_text(naechte[:8], stunden[:8]) is None


def test_ohne_stimmung_zaehlt_der_tag_nicht():
    naechte, stunden = _daten()
    # Tag 2 (regelmäßig) ohne Stimmung: fällt aus dem Vergleich, die späte Gruppe bleibt bei 3.
    stunden = [dict(s, stimmung=None) if s["von"].startswith("2026-11-02") else s for s in stunden]
    text = aw.regelmaessigkeit_text(naechte, stunden)
    assert text.startswith("Regelmäßig eingeschlafen und Stimmung (8 Tage)")
    assert "bei 4,0 (5 Tage)" in text


def test_woche_zeigt_den_vergleich():
    naechte, stunden = _daten()
    erkenntnisse = aw.woche(stunden, naechte, "2026-11-09")["erkenntnisse"]
    treffer = [e for e in erkenntnisse if e.startswith("Regelmäßig eingeschlafen")]
    fenster = [s for s in stunden if s["von"][:10] >= "2026-11-03"]
    assert treffer == [aw.regelmaessigkeit_text(naechte, fenster)]
    assert treffer[0].startswith("Regelmäßig eingeschlafen und Stimmung (7 Tage)")


def test_chat_zeitraum_enthaelt_den_vergleich():
    naechte, stunden = _daten()
    text = aw.protokoll_text(stunden, naechte, None, einzeln=False)
    assert aw.regelmaessigkeit_text(naechte, stunden) in text
