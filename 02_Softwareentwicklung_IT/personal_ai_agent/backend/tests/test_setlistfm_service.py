"""Tests für setlistfm_service (10.12.2026): Setlist.fm-Setlists, vollständig offline.

Fake-Transport mit erfundenen Setlists; kein Netz, kein echter Schlüssel im Repository.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.services import setlistfm_service as sf


def _abruf(daten, status=200, fehler=""):
    """Einspielbarer Transport: antwortet immer gleich, egal welche Anfrage."""
    def f(pfad, params):
        assert pfad == "/search/setlists"
        return {"status": status, "daten": daten, "fehler": fehler}
    return f


SETLIST_A = {
    "eventDate": "09-12-2026",
    "venue": {"name": "PreZero Arena", "city": {"name": "Gliwice", "country": {"name": "Poland"}}},
    "sets": {"set": [
        {"song": [{"name": "Metal Heart"}, {"name": "Breaker"}]},
        {"song": [{"name": "Balls to the Wall"}]},
    ]},
}
SETLIST_KOMMEND = {
    "eventDate": "12-12-2026",
    "venue": {"name": "Stadthalle", "city": {"name": "Offenbach am Main", "country": {"name": "Germany"}}},
    "sets": {},
}


# ── Suche & Auswertung ───────────────────────────────────────────────────────

def test_suche_liefert_vergangene_und_kommende(monkeypatch):
    monkeypatch.setenv("SETLISTFM_API_KEY", "x" * 20)
    daten = {"total": 1386, "setlist": [SETLIST_A, SETLIST_KOMMEND]}
    erg = sf.setlists_suchen("Accept", limit=5, abruf=_abruf(daten),
                             heute=date(2026, 12, 10))
    assert erg["ok"] is True
    assert erg["gesamt"] == 1386
    assert len(erg["setlists"]) == 1 and erg["setlists"][0]["datum"] == "09.12.2026"
    assert erg["setlists"][0]["lieder_anzahl"] == 3
    assert len(erg["kommende"]) == 1 and erg["kommende"][0]["stadt"] == "Offenbach am Main"


def test_text_nennt_datum_ort_lieder_und_kommendes(monkeypatch):
    monkeypatch.setenv("SETLISTFM_API_KEY", "x" * 20)
    daten = {"total": 2, "setlist": [SETLIST_A, SETLIST_KOMMEND]}
    erg = sf.setlists_suchen("Accept", abruf=_abruf(daten), heute=date(2026, 12, 10))
    text = sf.suchergebnis_text(erg)
    assert "Setlist.fm – Accept" in text
    assert "09.12.2026" in text and "PreZero Arena, Gliwice" in text
    assert "Metal Heart" in text and "3 Songs" in text
    assert "KOMMEND: 12.12.2026 Stadthalle, Offenbach am Main" in text


def test_limit_und_leere_antwort(monkeypatch):
    monkeypatch.setenv("SETLISTFM_API_KEY", "x" * 20)
    viele = [dict(SETLIST_A) for _ in range(9)]
    erg = sf.setlists_suchen("Accept", limit=3, abruf=_abruf({"total": 9, "setlist": viele}),
                             heute=date(2026, 12, 10))
    assert len(erg["setlists"]) == 3
    leer = sf.setlists_suchen("Niemand", abruf=_abruf({"total": 0, "setlist": []}))
    assert leer["ok"] is True
    assert "Dazu wurde nichts gefunden." in sf.suchergebnis_text(leer)


def test_kommendes_konzert_ohne_datum_sicher():
    s = sf.setlist_kuerzen({"eventDate": "", "venue": {}, "sets": {}})
    assert s["datum_iso"] == "" and s["kommend"] is False and s["lieder_anzahl"] == 0


# ── Fehlerwege: nie ein Wurf ────────────────────────────────────────────────

def test_schluessel_abgewiesen():
    erg = sf.setlists_suchen("Accept", abruf=_abruf(None, status=403))
    assert erg["ok"] is False and "weist den Schlüssel ab" in erg["fehler"]
    assert "weist den Schlüssel ab" in sf.suchergebnis_text(erg)


def test_drosselung_und_leerer_name():
    erg = sf.setlists_suchen("Accept", abruf=_abruf(None, status=429))
    assert erg["ok"] is False and "drosselt" in erg["fehler"]
    leer = sf.setlists_suchen("   ")
    assert leer["ok"] is False and "Künstlernamen" in leer["fehler"]


def test_abruf_wurf_wird_fehlerwert():
    def kaputt(pfad, params):
        raise RuntimeError("Netz weg")
    erg = sf.setlists_suchen("Accept", abruf=kaputt)
    assert erg["ok"] is False and "RuntimeError" in erg["fehler"]


# ── Schlüssel laden: Umgebung, JSON, Concertify-.env ────────────────────────

def test_schluessel_aus_json_datei(tmp_path, monkeypatch):
    monkeypatch.delenv("SETLISTFM_API_KEY", raising=False)
    ziel = tmp_path / "setlistfm.json"
    ziel.write_text('{"schluessel": "aus-der-json"}', encoding="utf-8")
    monkeypatch.setenv("HEYAGENT_SETLISTFM_JSON", str(ziel))
    monkeypatch.setenv("CONCERTIFY_ENV", str(tmp_path / "leer.env"))
    assert sf.schluessel_laden() == "aus-der-json"


def test_schluessel_aus_concertify_env(tmp_path, monkeypatch):
    monkeypatch.delenv("SETLISTFM_API_KEY", raising=False)
    monkeypatch.setenv("HEYAGENT_SETLISTFM_JSON", str(tmp_path / "fehlt.json"))
    env = tmp_path / "concertify.env"
    env.write_text('ANDERES=1\nSETLISTFM_API_KEY="aus-concertify"\n', encoding="utf-8")
    monkeypatch.setenv("CONCERTIFY_ENV", str(env))
    assert sf.schluessel_laden() == "aus-concertify"


def test_ohne_schluessel_ehrliche_meldung(tmp_path, monkeypatch):
    monkeypatch.delenv("SETLISTFM_API_KEY", raising=False)
    monkeypatch.setenv("HEYAGENT_SETLISTFM_JSON", str(tmp_path / "fehlt.json"))
    monkeypatch.setenv("CONCERTIFY_ENV", str(tmp_path / "fehlt.env"))
    assert sf.schluessel_laden() == ""
    erg = sf.setlists_suchen("Accept", abruf=None)  # echter Abruf, aber ohne Schlüssel
    assert erg["ok"] is False and "Schlüssel" in erg["fehler"]


def test_concertify_standardpfad_eine_ebene_hoeher():
    """Live-Fund 11.12.2026: Der Fallback zeigte auf personal_ai_agent/concertify
    (parents[3]) statt 02_Softwareentwicklung_IT/concertify (parents[4])."""
    import inspect
    quelle = inspect.getsource(sf._concertify_env_pfad)
    assert 'parents[4] / "concertify" / ".env"' in quelle
