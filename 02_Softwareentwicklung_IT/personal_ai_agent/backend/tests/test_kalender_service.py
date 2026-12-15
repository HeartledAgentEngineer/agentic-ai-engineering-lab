"""Tests für kalender_service (11.12.2026, Issue #358): ICS-Feeds, vollständig offline.

Synthetische Kalenderdaten (Google-/Outlook-Stilelemente); kein Netz, keine echten Termine.
"""
from __future__ import annotations

from datetime import datetime

import pytest

from app.services import kalender_service as ks

JETZT = datetime(2026, 12, 11, 9, 0)  # feste Uhr für das 7-Tage-Fenster (11.–18.12.)

ICS_GOOGLE = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Google Inc//Google Calendar 70.9054//EN
BEGIN:VEVENT
UID:termin-1@google
SUMMARY:Zahnarzt\\, Kontrolle
DTSTART;TZID=Europe/Berlin:20261215T100000
DTEND;TZID=Europe/Berlin:20261215T104500
LOCATION:Praxis Dr. Meyer
END:VEVENT
BEGIN:VEVENT
UID:termin-2@google
SUMMARY:Ein langer Titel der umgebrochen
  wird
DTSTART:20261212T160000Z
DTEND:20261212T170000Z
END:VEVENT
BEGIN:VEVENT
UID:termin-3@google
SUMMARY:Feiertagsbrunch
DTSTART;VALUE=DATE:20261213
DTEND;VALUE=DATE:20261214
END:VEVENT
BEGIN:VEVENT
UID:termin-4@google
SUMMARY:Abgesagt\\; faellt aus
STATUS:CANCELLED
DTSTART;TZID=Europe/Berlin:20261216T090000
DTEND;TZID=Europe/Berlin:20261216T100000
END:VEVENT
BEGIN:VEVENT
UID:termin-alt@google
SUMMARY:Vergangenes
DTSTART;TZID=Europe/Berlin:20261210T090000
DTEND;TZID=Europe/Berlin:20261210T100000
END:VEVENT
BEGIN:VEVENT
UID:termin-fern@google
SUMMARY:Weit in der Zukunft
DTSTART;TZID=Europe/Berlin:20261225T090000
DTEND;TZID=Europe/Berlin:20261225T100000
END:VEVENT
END:VCALENDAR
"""


def _abruf(text_oder_fehler, status=200):
    def f(url):
        if isinstance(text_oder_fehler, Exception):
            raise text_oder_fehler
        return {"status": status, "text": text_oder_fehler, "fehler": ""}
    return f


def _ein_feed(tmp_path, monkeypatch, ics, name="Privat"):
    import json
    ziel = tmp_path / "kalender.json"
    ziel.write_text(json.dumps({"feeds": [{"name": name, "url": "https://example.invalid/ics"}]}),
                    encoding="utf-8")
    monkeypatch.setenv("KALENDER_JSON", str(ziel))
    monkeypatch.delenv("KALENDER_ICS", raising=False)


# ── ICS-Parser ───────────────────────────────────────────────────────────────

def test_ics_parst_zeitformen_faltung_und_escapes():
    termine = ks.ics_termine(ICS_GOOGLE, quelle="Privat")
    je_uid = {t["kennung"]: t for t in termine}
    assert "termin-1@google" in je_uid
    zahnarzt = je_uid["termin-1@google"]
    assert zahnarzt["titel"] == "Zahnarzt, Kontrolle"        # \, entpackt
    assert zahnarzt["beginn"] == datetime(2026, 12, 15, 10, 0)
    assert zahnarzt["ort"] == "Praxis Dr. Meyer"
    assert not zahnarzt["ganztaegig"]
    # Gefaltete SUMMARY-Zeile wurde zusammengesetzt:
    assert je_uid["termin-2@google"]["titel"] == "Ein langer Titel der umgebrochen wird"
    # UTC-Z → Berliner Winterzeit (+1):
    assert je_uid["termin-2@google"]["beginn"] == datetime(2026, 12, 12, 17, 0)
    # Ganztägig:
    assert je_uid["termin-3@google"]["ganztaegig"] is True
    assert je_uid["termin-3@google"]["ende"] == datetime(2026, 12, 14)
    # Abgesagte Termine fallen raus:
    assert "termin-4@google" not in je_uid


def test_ics_leere_und_kaputte_eingaben():
    assert ks.ics_termine("") == []
    assert ks.ics_termine("BEGIN:VEVENT\nSUMMARY:ohne Datum\nEND:VEVENT") == []


# ── Termine im Fenster ──────────────────────────────────────────────────────

def test_fenster_sortierung_und_quelle(tmp_path, monkeypatch):
    _ein_feed(tmp_path, monkeypatch, ICS_GOOGLE)
    daten = ks.termine_holen(tage=7, abruf=_abruf(ICS_GOOGLE), jetzt=JETZT)
    assert daten["ok"] is True
    titel = [t["titel"] for t in daten["termine"]]
    # Nur 12.–15.12. im Fenster (vergangen und fern draußen), chronologisch:
    assert titel == ["Ein langer Titel der umgebrochen wird", "Feiertagsbrunch",
                     "Zahnarzt, Kontrolle"]
    assert all(t["quelle"] == "Privat" for t in daten["termine"])


def test_duplikat_uid_über_zwei_feeds_wird_einmal_gezeigt(tmp_path, monkeypatch):
    import json
    kennung = "termin-1@google"
    ziel = tmp_path / "kalender.json"
    ziel.write_text(json.dumps({"feeds": [
        {"name": "A", "url": "https://a.invalid/ics"},
        {"name": "B", "url": "https://b.invalid/ics"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("KALENDER_JSON", str(ziel))
    monkeypatch.delenv("KALENDER_ICS", raising=False)
    daten = ks.termine_holen(tage=7, abruf=_abruf(ICS_GOOGLE), jetzt=JETZT)
    assert len([t for t in daten["termine"] if t["kennung"] == kennung]) == 1


def test_kaputte_quelle_wird_gemeldet_andere_liefern_trotzdem(tmp_path, monkeypatch):
    import json
    ziel = tmp_path / "kalender.json"
    ziel.write_text(json.dumps({"feeds": [
        {"name": "Tot", "url": "https://tot.invalid/ics"},
        {"name": "Gut", "url": "https://gut.invalid/ics"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("KALENDER_JSON", str(ziel))
    monkeypatch.delenv("KALENDER_ICS", raising=False)

    def abruf(url):
        if "tot" in url:
            return {"status": 500, "text": None, "fehler": ""}
        return {"status": 200, "text": ICS_GOOGLE, "fehler": ""}

    daten = ks.termine_holen(tage=7, abruf=abruf, jetzt=JETZT)
    assert daten["ok"] is True and len(daten["termine"]) == 3
    assert "Tot" in daten["fehler"]
    text = ks.termine_text(daten)
    assert "(Nicht erreichbar:" in text and "Tot" in text


def test_abruf_wurf_wird_fehlerwert(tmp_path, monkeypatch):
    _ein_feed(tmp_path, monkeypatch, ICS_GOOGLE)
    daten = ks.termine_holen(tage=7, abruf=_abruf(RuntimeError("Netz weg")), jetzt=JETZT)
    assert daten["ok"] is False and "RuntimeError" in daten["fehler"]


# ── Quellen & Text ──────────────────────────────────────────────────────────

def test_ohne_quelle_ehrliche_meldung(tmp_path, monkeypatch):
    monkeypatch.delenv("KALENDER_ICS", raising=False)
    monkeypatch.setenv("KALENDER_JSON", str(tmp_path / "fehlt.json"))
    daten = ks.termine_holen(tage=7, jetzt=JETZT)
    assert daten["ok"] is False
    assert "Keine Kalender-Quelle eingerichtet" in daten["fehler"]
    assert "Keine Kalender-Quelle" in ks.termine_text(daten)


def test_env_url_zaehlt_als_quelle(tmp_path, monkeypatch):
    monkeypatch.setenv("KALENDER_ICS", "https://env.invalid/ics")
    monkeypatch.setenv("KALENDER_JSON", str(tmp_path / "fehlt.json"))
    daten = ks.termine_holen(tage=7, abruf=_abruf(ICS_GOOGLE), jetzt=JETZT)
    assert daten["ok"] is True and daten["termine"][0]["quelle"] == "Kalender"


def test_text_format(tmp_path, monkeypatch):
    _ein_feed(tmp_path, monkeypatch, ICS_GOOGLE)
    daten = ks.termine_holen(tage=7, abruf=_abruf(ICS_GOOGLE), jetzt=JETZT)
    text = ks.termine_text(daten)
    assert "Kalender (nächste 7 Tage):" in text
    assert "Sa 12.12. 17:00–18:00: Ein langer Titel der umgebrochen wird" in text
    assert "So 13.12. ganztägig: Feiertagsbrunch" in text
    assert "Di 15.12. 10:00–10:45: Zahnarzt, Kontrolle (Praxis Dr. Meyer)" in text


def test_leeres_fenster_sagt_es(tmp_path, monkeypatch):
    _ein_feed(tmp_path, monkeypatch, ICS_GOOGLE)
    daten = ks.termine_holen(tage=1, abruf=_abruf(ICS_GOOGLE), jetzt=JETZT)
    assert daten["ok"] is True and daten["termine"] == []
    assert "Keine Termine in diesem Zeitraum." in ks.termine_text(daten)
