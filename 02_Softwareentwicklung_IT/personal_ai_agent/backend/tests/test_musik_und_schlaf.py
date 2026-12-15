"""Musik und Schlaf verknüpfen (24.11.2026, Plan `.hermes/plans/musik-und-schlaf.md`).

Höre ich abends Musik, und wie schlafe ich danach? Einzelne stats.fm-Streams (Endzeit) neben den
Schlafnächten der Uhr. Nur erfundene Daten, Fake-Abruf, kein Netz.

Zeitzonen-fest: Nächte und Streams entstehen aus derselben lokalen Uhrzeit (``_lokal``), die Tests
laufen also auf jedem Rechner gleich, auch wenn er nicht auf deutscher Zeit steht.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.config import settings
from app.services import faehigkeiten, musik_schlaf, statsfm_service, werkzeuge


@pytest.fixture(autouse=True)
def _isolierte_umgebung(tmp_path, monkeypatch):
    statsfm_service.cache_leeren()
    monkeypatch.delenv("STATSFM_USER", raising=False)
    monkeypatch.setattr(settings, "statsfm_user", "")
    monkeypatch.setenv("HEYAGENT_STATSFM_JSON", str(tmp_path / "statsfm.json"))
    yield
    statsfm_service.cache_leeren()


def _lokal(text: str) -> datetime:
    """'2026-11-10T23:00' als lokale Zeit mit Offset (wie die Uhr sie liefert)."""
    return datetime.fromisoformat(text).astimezone()


def _schlaf(kennung: str, beginn: str, ende: str, tief_min: int = 0):
    b, e = _lokal(beginn), _lokal(ende)
    phasen = []
    if tief_min:
        mitte = b + (e - b) / 2
        phasen = [
            {"stufe": "leicht", "beginn": b.isoformat(), "ende": mitte.isoformat()},
            {"stufe": "tief", "beginn": mitte.isoformat(), "ende": (mitte + timedelta(minutes=tief_min)).isoformat()},
            {"stufe": "leicht", "beginn": (mitte + timedelta(minutes=tief_min)).isoformat(), "ende": e.isoformat()},
        ]
    return {"quelle_kennung": kennung, "beginn": b.isoformat(), "ende": e.isoformat(), "phasen": phasen}


def _stream(ende_lokal: str, minuten: float = 4.0):
    """stats.fm-Stream: endTime in UTC (Z), gespielte Dauer in ms."""
    ende_utc = _lokal(ende_lokal).astimezone(timezone.utc)
    return {"endTime": ende_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "playedMs": int(minuten * 60000),
            "trackName": "Erfundener Titel"}


def _stunde(tag: str, stimmung: int):
    return {"von": f"{tag}T10:00:00", "bis": f"{tag}T11:00:00", "stimmung": stimmung}


# ── 1. Abruf der Einzelstreams ──────────────────────────────────────────────

def test_streams_im_zeitraum_blaettert_und_prueft_das_fenster():
    after = int(_lokal("2026-11-10T20:00").timestamp() * 1000)
    before = int(_lokal("2026-11-11T01:00").timestamp() * 1000)
    seite1 = [_stream("2026-11-10T20:10"), _stream("2026-11-10T20:20")]
    seite2 = [_stream("2026-11-10T22:50"), _stream("2026-11-12T09:00")]   # letzter liegt außerhalb
    aufrufe = []

    def fake(pfad, params):
        aufrufe.append((pfad, dict(params or {})))
        return {"items": {0: seite1, 2: seite2}.get((params or {}).get("offset", 0), [])}

    res = statsfm_service.streams_im_zeitraum(after, before, benutzer="demo", abruf=fake, seite=2, max_seiten=5)
    assert res["ok"] is True and res["eingerichtet"] is True
    assert [p for p, _ in aufrufe] == ["/users/demo/streams"] * 3          # dritte Seite ist leer
    assert aufrufe[0][1] == {"after": after, "before": before, "limit": 2, "offset": 0, "order": "asc"}
    assert aufrufe[1][1]["offset"] == 2
    assert len(res["streams"]) == 3                                        # außerhalb verworfen
    assert res["verworfen"] == 1
    erster = res["streams"][0]
    assert erster["ende"].tzinfo is not None and erster["minuten"] == pytest.approx(4.0)


def test_streams_im_zeitraum_kappt_bei_max_seiten():
    after = int(_lokal("2026-11-10T20:00").timestamp() * 1000)
    before = int(_lokal("2026-11-11T01:00").timestamp() * 1000)
    voll = [_stream("2026-11-10T21:00")] * 2
    aufrufe = []

    def fake(pfad, params):
        aufrufe.append(params)
        return {"items": voll}

    res = statsfm_service.streams_im_zeitraum(after, before, benutzer="demo", abruf=fake, seite=2, max_seiten=3)
    assert len(aufrufe) == 3 and res["gekappt"] is True


def test_streams_im_zeitraum_nicht_eingerichtet_und_fehler():
    nicht = statsfm_service.streams_im_zeitraum(0, 1)
    assert nicht["eingerichtet"] is False and nicht["streams"] == []

    def kaputt(pfad, params):
        raise RuntimeError("weg")

    fehler = statsfm_service.streams_im_zeitraum(0, 10, benutzer="demo", abruf=kaputt)
    assert fehler["ok"] is False and fehler["streams"] == []


# ── 2. Rechnen je Nacht ─────────────────────────────────────────────────────

def test_abend_kennzahlen_ueber_mitternacht():
    einschlafen = datetime(2026, 11, 11, 0, 20)          # naive Ortszeit, wie alltag_auswertung rechnet
    streams = musik_schlaf.streams_lokal([
        _stream("2026-11-10T20:00", 10),   # 4 Std. 20 vorher: zählt nicht zum Abend
        _stream("2026-11-10T22:00", 5),
        _stream("2026-11-10T23:55", 3),    # 25 Min. vor dem Einschlafen
        _stream("2026-11-11T00:40", 4),    # 20 Min. nach dem Einschlafen: Musik beim Einschlafen
    ])
    k = musik_schlaf.abend_kennzahlen(einschlafen, streams)
    assert k["abend_min"] == pytest.approx(8.0)
    assert k["letzte_vor_min"] == 25
    assert k["beim_einschlafen"] is True
    assert k["mit_musik"] is True


def test_abend_kennzahlen_ohne_musik():
    k = musik_schlaf.abend_kennzahlen(datetime(2026, 11, 11, 23, 0), [])
    assert k == {"abend_min": 0.0, "letzte_vor_min": None, "beim_einschlafen": False, "mit_musik": False}


def test_musik_mehr_als_eine_stunde_vorher_zaehlt_nicht_als_mit_musik():
    streams = musik_schlaf.streams_lokal([_stream("2026-11-10T21:30", 30)])
    k = musik_schlaf.abend_kennzahlen(datetime(2026, 11, 10, 23, 0), streams)
    assert k["abend_min"] == pytest.approx(30.0) and k["letzte_vor_min"] == 90 and k["mit_musik"] is False


def test_grenzen_sind_inklusiv():
    """Ende genau 3 Std. vorher und genau beim Einschlafen zählt zum Abend; genau 30 Min. danach
    zählt als Musik beim Einschlafen; eine Minute später nicht mehr (Prüfhinweis Hermes 25.11.)."""
    einschlafen = datetime(2026, 11, 10, 23, 0)
    grenzen = musik_schlaf.streams_lokal([
        _stream("2026-11-10T20:00", 2),    # genau 3 Std. vorher
        _stream("2026-11-10T23:00", 3),    # genau beim Einschlafen
    ])
    k = musik_schlaf.abend_kennzahlen(einschlafen, grenzen)
    assert k["abend_min"] == pytest.approx(5.0) and k["letzte_vor_min"] == 0 and k["mit_musik"] is True
    assert k["beim_einschlafen"] is False

    genau_danach = musik_schlaf.streams_lokal([_stream("2026-11-10T23:30", 4)])
    assert musik_schlaf.abend_kennzahlen(einschlafen, genau_danach)["beim_einschlafen"] is True
    zu_spaet = musik_schlaf.streams_lokal([_stream("2026-11-10T23:31", 4), _stream("2026-11-10T19:59", 4)])
    k2 = musik_schlaf.abend_kennzahlen(einschlafen, zu_spaet)
    assert k2 == {"abend_min": 0.0, "letzte_vor_min": None, "beim_einschlafen": False, "mit_musik": False}


# ── 3. Vergleich und Text ───────────────────────────────────────────────────

def _zwei_wochen():
    """Nächte zum 02.–09.11.: Nächte mit Musik kurz vorher schlafen um 00:00 ein (6 Std.),
    Nächte ohne Musik um 23:00 (7 Std. 30). Stimmung danach 3 bzw. 4."""
    naechte, streams, stunden = [], [], []
    for nr in range(2, 10):
        tag = date(2026, 11, nr)
        vortag = tag - timedelta(days=1)
        if nr % 2 == 0:   # mit Musik
            naechte.append(_schlaf(f"n{nr}", f"{tag}T00:00", f"{tag}T06:00", tief_min=50))
            streams.append(_stream(f"{vortag}T23:40", 6))
            streams.append(_stream(f"{vortag}T23:50", 6))
            stunden.append(_stunde(tag.isoformat(), 3))
        else:             # ohne Musik
            naechte.append(_schlaf(f"n{nr}", f"{vortag}T23:00", f"{tag}T06:30", tief_min=90))
            stunden.append(_stunde(tag.isoformat(), 4))
    return naechte, stunden, streams


def test_vergleich_mit_und_ohne_musik():
    naechte, stunden, streams = _zwei_wochen()
    text = musik_schlaf.musik_und_schlaf_text(naechte, stunden, {"ok": True, "eingerichtet": True,
                                                                  "streams": musik_schlaf.streams_lokal(streams)})
    assert text.startswith("Musik und Schlaf (8 Nächte, davon 4 mit Musik in der letzten Stunde vor dem Einschlafen")
    assert "Mit Musik kurz vor dem Schlafen: im Schnitt 6 Std. Schlaf, eingeschlafen gegen 00:00" in text
    assert "ohne: 7 Std. 30 Min., gegen 23:00" in text
    assert "Tiefschlaf im Schnitt 50 Min. gegenüber 1 Std. 30 Min. Stimmung" in text   # kein „Min..“
    assert "Stimmung am Tag danach 3,0 gegenüber 4,0" in text
    assert text.endswith("Nur ein Zusammenhang, kein Beweis.")
    assert "Erfundener Titel" not in text                      # keine Songtitel (Plan E9)


def test_zu_wenige_naechte_je_gruppe_kein_vergleich():
    naechte, stunden, streams = _zwei_wochen()
    text = musik_schlaf.musik_und_schlaf_text(naechte[:4], stunden, {"ok": True, "eingerichtet": True,
                                                                      "streams": musik_schlaf.streams_lokal(streams)})
    assert "4 Nächte, davon 2 mit Musik" in text
    assert "Für einen Vergleich fehlen noch Nächte (je Gruppe mindestens 3)." in text
    assert "Mit Musik kurz vor dem Schlafen" not in text


def test_ohne_naechte_und_ohne_statsfm():
    assert musik_schlaf.musik_und_schlaf_text([], [], {"ok": True, "eingerichtet": True, "streams": []}) == \
        "Im Zeitraum gibt es keine Schlafnächte der Uhr."
    naechte, stunden, _ = _zwei_wochen()
    nicht = musik_schlaf.musik_und_schlaf_text(naechte, stunden, {"ok": True, "eingerichtet": False, "streams": []})
    assert "stats.fm ist noch nicht eingerichtet" in nicht
    fehler = musik_schlaf.musik_und_schlaf_text(naechte, stunden, {"ok": False, "fehler": "x", "streams": []})
    assert "Der Musikverlauf war gerade nicht abrufbar" in fehler


# ── 4. Chat-Werkzeug ────────────────────────────────────────────────────────

def test_werkzeug_registriert_und_in_den_faehigkeiten():
    namen = list(werkzeuge.REGISTER)
    assert "musik_und_schlaf" in namen
    assert "musik_und_schlaf" in faehigkeiten.FAEHIGKEITEN["kann"]


def test_werkzeug_holt_naechte_und_streams_im_passenden_fenster(monkeypatch):
    naechte, stunden, streams = _zwei_wochen()
    from app.services import alltag_speicher

    def eintraege(art, von=None, bis=None):
        return naechte if art == "schlafnacht" else stunden

    gerufen = {}

    def fake_streams(after_ms, before_ms, **kw):
        gerufen["fenster"] = (after_ms, before_ms)
        return {"ok": True, "eingerichtet": True, "streams": musik_schlaf.streams_lokal(streams)}

    monkeypatch.setattr(alltag_speicher, "eintraege", eintraege)
    monkeypatch.setattr(statsfm_service, "streams_im_zeitraum", fake_streams)
    erg = werkzeuge.ausfuehren("musik_und_schlaf", {"tage": 14})
    assert erg.ok is True
    assert "8 Nächte, davon 4 mit Musik" in erg.text
    after, before = gerufen["fenster"]
    erste = _lokal("2026-11-02T00:00") - timedelta(hours=3)          # frühester Einschlafbeginn − 3 Std.
    letzte = _lokal("2026-11-08T23:00") + timedelta(minutes=30)      # spätester Einschlafbeginn + 30 Min.
    assert after == int(erste.timestamp() * 1000)
    assert before == int(letzte.timestamp() * 1000)
