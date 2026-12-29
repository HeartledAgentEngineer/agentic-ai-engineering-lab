"""Tests für statsfm_service, /api/musik-Router und Chat-Werkzeuge (21.11.2026).

Vollständig offline mit synthetischen Fake-Daten und einspielbaren Transport-Attrappen
(kein echtes Netz, kein echter Benutzername im Repository).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from app.router import musik as musik_router
from app.services import erzaehl_service, faehigkeiten, statsfm_service, werkzeuge
from app.routen import alle_routen


@pytest.fixture(autouse=True)
def _isolierte_umgebung(tmp_path, monkeypatch):
    statsfm_service.cache_leeren()
    monkeypatch.delenv("STATSFM_USER", raising=False)
    monkeypatch.setattr(settings, "statsfm_user", "")
    monkeypatch.setenv("HEYAGENT_STATSFM_JSON", str(tmp_path / "statsfm.json"))
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(tmp_path / "ereignisse.jsonl"))
    monkeypatch.setenv("ERZAEHL_GESCHICHTEN_PFAD", str(tmp_path / "geschichten.jsonl"))
    yield
    statsfm_service.cache_leeren()


# ── Reine Helfer ─────────────────────────────────────────────────────────────

def test_bereich_normalisieren():
    assert statsfm_service.bereich_normalisieren("wochen") == "weeks"
    assert statsfm_service.bereich_normalisieren("4w") == "weeks"
    assert statsfm_service.bereich_normalisieren("Monate") == "months"
    assert statsfm_service.bereich_normalisieren("allzeit") == "lifetime"
    assert statsfm_service.bereich_normalisieren("gesamt") == "lifetime"
    assert statsfm_service.bereich_normalisieren("2024") is None


def test_zeitraum_zu_ms_tag_monat_jahr_und_fehler():
    heute = date(2026, 11, 21)

    a, b, txt, err = statsfm_service.zeitraum_zu_ms("gestern", heute=heute)
    assert err == "" and txt == "20.11.2026"
    assert a == int(datetime(2026, 11, 20, 0, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    assert b > a

    # Schaltjahr Februar 2024 -> 29 Tage
    a2, b2, txt2, err2 = statsfm_service.zeitraum_zu_ms("2024-02")
    assert err2 == "" and txt2 == "02/2024"
    assert datetime.fromtimestamp(b2 / 1000, tz=timezone.utc).day == 29

    # ISO-Timestamp-Prefix am Tag
    _, _, txt3, err3 = statsfm_service.zeitraum_zu_ms("2025-07-15T14:30:00")
    assert err3 == "" and txt3 == "15.07.2025"

    # Jahr
    _, _, txt4, err4 = statsfm_service.zeitraum_zu_ms("2025")
    assert err4 == "" and txt4 == "2025"

    # Ungültige Eingaben & von > bis
    assert statsfm_service.zeitraum_zu_ms("2025-13-40")[3] != ""
    assert statsfm_service.zeitraum_zu_ms("02.10.2003")[3] != ""
    assert statsfm_service.zeitraum_zu_ms("2025-08-01", "2025-07-01")[3] != ""


def test_benutzer_gueltig_und_pfad_traversal_schutz():
    assert statsfm_service.benutzer_gueltig("demo_user-01") is True
    assert statsfm_service.benutzer_gueltig("max.muster") is True
    for kaputt in ("", "   ", "../etc", "a/b", "..", "user?x=1", "mit leerzeichen", None):
        assert statsfm_service.benutzer_gueltig(kaputt) is False


def test_spotify_track_uri_nur_gueltige_ids():
    sid, uri = statsfm_service._spotify_track_uri({"externalIds": {"spotify": ["5pKCDm2fw4k6D6C5Rk646C"]}})
    assert sid == "5pKCDm2fw4k6D6C5Rk646C" and uri == "spotify:track:5pKCDm2fw4k6D6C5Rk646C"
    assert statsfm_service._spotify_track_uri({"externalIds": {"spotify": ["javascript:alert(1)"]}}) == ("", "")
    assert statsfm_service._spotify_track_uri({"externalIds": {"spotify": ["kurz"]}}) == ("", "")


# ── Konfiguration ────────────────────────────────────────────────────────────

def test_benutzer_laden_prioritaet_und_ohne_konfig(tmp_path, monkeypatch):
    # Ohne Einrichtung -> "" und aktuell_laeuft ohne Netzaufruf
    assert statsfm_service.benutzer_laden() == ""
    res = statsfm_service.aktuell_laeuft()
    assert res["ok"] is True and res["eingerichtet"] is False and "noch nicht eingerichtet" in res["hinweis"]

    # JSON-Datei
    assert statsfm_service.benutzer_speichern("json_nutzer")["ok"] is True
    assert statsfm_service.benutzer_laden() == "json_nutzer"

    # Settings schlägt JSON
    monkeypatch.setattr(settings, "statsfm_user", "cfg_nutzer")
    assert statsfm_service.benutzer_laden() == "cfg_nutzer"

    # Env schlägt Settings
    monkeypatch.setenv("STATSFM_USER", "env_nutzer")
    assert statsfm_service.benutzer_laden() == "env_nutzer"

    # Ungültiges Speichern wird abgelehnt
    assert statsfm_service.benutzer_speichern("../boese")["ok"] is False


# ── Service-Abfragen (Fake-Transport & simulierte HTTP-Fehler) ───────────────

def _track(name: str, artist: str, sid: str = "5pKCDm2fw4k6D6C5Rk646C") -> Dict[str, Any]:
    return {
        "name": name,
        "durationMs": 210000,
        "artists": [{"name": artist}],
        "albums": [{"name": "Test-Album"}],
        "externalIds": {"spotify": [sid]},
    }


def test_aktuell_laeuft_spielt_pausiert_und_leer():
    # Aktiv spielend
    def fake_spielt(pfad, params):
        assert pfad == "/users/demo_user/streams/current"
        return {"item": {"isPlaying": True, "progressMs": 45000, "deviceName": "Handy", "track": _track("Numb", "Band Alpha")}}

    a = statsfm_service.aktuell_laeuft("demo_user", abruf=fake_spielt)
    assert a["ok"] is True and a["laeuft"] is True
    assert a["track"]["titel"] == "Numb"
    assert a["track"]["ist_pausiert"] is False
    assert a["track"]["spotify_uri"] == "spotify:track:5pKCDm2fw4k6D6C5Rk646C"

    # Pausiert
    def fake_pause(pfad, params):
        return {"item": {"isPlaying": False, "track": _track("Pause Song", "Band Beta")}}

    p = statsfm_service.aktuell_laeuft("demo_user", abruf=fake_pause)
    assert p["ok"] is True and p["laeuft"] is True and p["track"]["ist_pausiert"] is True

    # Nichts läuft
    l = statsfm_service.aktuell_laeuft("demo_user", abruf=lambda p, pr: {"item": None})
    assert l["ok"] is True and l["laeuft"] is False and l["track"] is None


def test_http_fehler_ergeben_ehrliche_meldungen(monkeypatch):
    class FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code

        def json(self):
            return {}

    monkeypatch.setattr(httpx, "get", lambda *a, **kw: FakeResp(403))
    r403 = statsfm_service._http_abruf("/users/x/streams/current")
    assert r403["ok"] is False and "privat" in r403["fehler"]

    monkeypatch.setattr(httpx, "get", lambda *a, **kw: FakeResp(404))
    r404 = statsfm_service._http_abruf("/users/x/streams/current")
    assert r404["ok"] is False and "nicht gefunden" in r404["fehler"]

    def wirft_timeout(*a, **kw):
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(httpx, "get", wirft_timeout)
    r_to = statsfm_service._http_abruf("/users/x/streams/current")
    assert r_to["ok"] is False and "Zeitüberschreitung" in r_to["fehler"]


def test_top_abrufen_alle_vier_arten_und_genres():
    aufrufe: List[Tuple[str, Optional[Dict[str, Any]]]] = []

    def fake(pfad, params):
        aufrufe.append((pfad, params))
        if pfad.endswith("/top/artists"):
            return {"items": [{"position": 1, "streams": 42, "playedMs": 9000000, "artist": {"name": "Band Eins"}}]}
        if pfad.endswith("/top/tracks"):
            return {"items": [{"position": 1, "streams": 15, "playedMs": 3000000, "track": _track("Lied Eins", "Band Eins")}]}
        if pfad.endswith("/top/albums"):
            return {"items": [{"position": 1, "streams": 22, "playedMs": 4200000, "album": {"name": "Album Eins", "artists": [{"name": "Band Eins"}]}}]}
        if pfad.endswith("/top/genres"):
            return {"items": [{"position": 1, "streams": 120, "playedMs": 24000000, "genre": {"tag": "rock"}, "previewArtists": [{"artist": {"name": "Band Eins"}}]}]}
        return {"items": []}

    k = statsfm_service.top_abrufen("kuenstler", zeitraum="wochen", limit=5, benutzer="demo", abruf=fake)
    assert k["ok"] is True and k["eintraege"][0]["name"] == "Band Eins" and k["eintraege"][0]["minuten"] == 150

    t = statsfm_service.top_abrufen("tracks", zeitraum="2025", limit=5, benutzer="demo", abruf=fake)
    assert t["ok"] is True and t["eintraege"][0]["spotify_uri"] == "spotify:track:5pKCDm2fw4k6D6C5Rk646C"
    assert "after" in (aufrufe[-1][1] or {})

    al = statsfm_service.top_abrufen("alben", benutzer="demo", abruf=fake)
    assert al["ok"] is True and al["eintraege"][0]["name"] == "Album Eins"

    g = statsfm_service.top_abrufen("genres", zeitraum="allzeit", benutzer="demo", abruf=fake)
    assert g["ok"] is True and g["art"] == "genres"
    assert g["eintraege"][0]["name"] == "rock"
    assert g["eintraege"][0]["streams"] == 120
    assert g["eintraege"][0]["minuten"] == 400
    assert aufrufe[-1][0] == "/users/demo/top/genres"


def test_musik_im_zeitraum_vor_2013_und_tag_puffer():
    aufrufe: List[str] = []

    def fake_vor_2013(pfad, params):
        aufrufe.append(pfad)
        return {}

    alt = statsfm_service.musik_im_zeitraum("2003-07-01", benutzer="demo", abruf=fake_vor_2013)
    assert alt["ok"] is True and alt["verfuegbar"] is False and "vor 2013" in alt["hinweis"]
    assert aufrufe == []  # Kein unnötiger Netzaufruf vor 2013

    # Leerer Einzeltag fällt auf ±3-Tage-Umfeld zurück
    after_tag, _, _, _ = statsfm_service.zeitraum_zu_ms("2025-07-15")

    def fake_puffer(pfad, params):
        if pfad.endswith("/streams/stats"):
            # Exakter Tag hat after == after_tag -> 0 Streams; Umfeld hat früheres after -> 12 Streams
            if params and params["after"] == after_tag:
                return {"items": {"count": 0, "durationMs": 0}}
            return {"items": {"count": 12, "durationMs": 2400000}}
        if pfad.endswith("/top/tracks"):
            return {"items": [{"position": 1, "streams": 4, "playedMs": 800000, "track": _track("Sommerlied", "Band Sommer")}]}
        if pfad.endswith("/top/artists"):
            return {"items": [{"position": 1, "streams": 6, "playedMs": 1200000, "artist": {"name": "Band Sommer"}}]}
        return {"items": []}

    erw = statsfm_service.musik_im_zeitraum("2025-07-15", puffer_bei_leer=3, benutzer="demo", abruf=fake_puffer)
    assert erw["ok"] is True and erw["verfuegbar"] is True and erw["streams"] == 12
    assert "Umfeld ±3 Tage" in erw["hinweis"]
    assert erw["tracks"][0]["name"] == "Sommerlied"


# ── Router-Tests via TestClient ──────────────────────────────────────────────

def test_router_alle_fuenf_routen_und_api_key_schutz(monkeypatch):
    app = FastAPI()
    app.include_router(musik_router.router)
    client = TestClient(app)

    # Einstellungen speichern & lesen
    assert client.post("/api/musik/einstellungen", data="kaputt").status_code == 400
    assert client.post("/api/musik/einstellungen", json={}).status_code == 400
    assert client.post("/api/musik/einstellungen", json={"benutzer": "../x"}).status_code == 400
    r_ok = client.post("/api/musik/einstellungen", json={"benutzer": "demo_user"})
    assert r_ok.status_code == 200 and r_ok.json()["eingerichtet"] is True
    assert client.get("/api/musik/einstellungen").json()["benutzer"] == "demo_user"

    # Fake HTTP in statsfm_service
    monkeypatch.setattr(statsfm_service, "_http_abruf", lambda p, params=None: (
        {"ok": True, "daten": {"item": {"isPlaying": True, "track": _track("Live", "Band")}}}
        if p.endswith("/streams/current")
        else {"ok": True, "daten": {"items": {"count": 50, "durationMs": 6000000, "cardinality": {"tracks": 10, "artists": 5, "albums": 7}}}}
        if p.endswith("/streams/stats")
        else {"ok": True, "daten": {"items": [{"position": 1, "streams": 10, "playedMs": 1800000, "artist": {"name": "Band"}, "track": _track("Song", "Band")}]}}
    ))

    r_akt = client.get("/api/musik/aktuell")
    assert r_akt.status_code == 200 and r_akt.json()["laeuft"] is True

    r_stat = client.get("/api/musik/statistiken?art=kuenstler&zeitraum=allzeit")
    assert r_stat.status_code == 200 and r_stat.json()["uebersicht"]["streams"] == 50

    # Ereignis fehlt -> HTTP 200 ok=false
    r_fehlt = client.get("/api/musik/anlass/k-gibtsnicht")
    assert r_fehlt.status_code == 200 and r_fehlt.json()["ok"] is False

    # Ereignis existiert
    with open(erzaehl_service.ereignisse_pfad(), "w", encoding="utf-8") as f:
        f.write(json.dumps({"kennung": "k1", "datum": "2024-07-01", "event": "Sommerfest"}) + "\n")
    r_anl = client.get("/api/musik/anlass/k1")
    assert r_anl.status_code == 200 and r_anl.json()["verfuegbar"] is True

    # Haupt-App schützt /api/musik/... über require_api_key
    from app import main as app_main
    routen = [r for r in alle_routen(app_main.app) if getattr(r, "path", "").startswith("/api/musik")]
    assert len(routen) >= 5
    for r in routen:
        deps = [getattr(d.dependency, "__name__", "") for d in r.dependencies]
        assert "require_api_key" in deps


# ── Chat-Werkzeuge & Fähigkeiten ─────────────────────────────────────────────

def test_chat_werkzeuge_und_namensschwaerzung(monkeypatch):
    assert werkzeuge.pruefe_register() == []
    assert "musik_aktuell" in werkzeuge.REGISTER
    assert "musik_statistiken" in werkzeuge.REGISTER
    assert "musik_zu_anlass" in werkzeuge.REGISTER
    assert "Anlass" in werkzeuge.argument_detail("musik_zu_anlass", {"ereignis_kennung": "k-geheim"})
    assert "k-geheim" not in werkzeuge.argument_detail("musik_zu_anlass", {"ereignis_kennung": "k-geheim"})

    statsfm_service.benutzer_speichern("demo_user")
    with open(erzaehl_service.ereignisse_pfad(), "w", encoding="utf-8") as f:
        f.write(json.dumps({"kennung": "k1", "datum": "2024-07-01", "event": "Urlaub mit Testperson"}) + "\n")

    monkeypatch.setattr(statsfm_service, "_http_abruf", lambda p, params=None: (
        {"ok": True, "daten": {"items": {"count": 10, "durationMs": 1200000}}}
        if p.endswith("/streams/stats")
        else {"ok": True, "daten": {"items": [{"position": 1, "streams": 4, "playedMs": 600000, "artist": {"name": "Band"}, "track": _track("Track 1", "Band")}]}}
    ))

    # Mit Namensliste: Titel geschwärzt
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: ["Testperson"])
    res_mit = werkzeuge.ausfuehren("musik_zu_anlass", {"ereignis_kennung": "k1"})
    assert res_mit.ok is True
    assert "Testperson" not in res_mit.text
    assert "[Name]" in res_mit.text

    # Ohne Namensliste: Titel komplett ausgeblendet
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: None)
    res_ohne = werkzeuge.ausfuehren("musik_zu_anlass", {"ereignis_kennung": "k1"})
    assert res_ohne.ok is True
    assert "Urlaub" not in res_ohne.text and "Testperson" not in res_ohne.text
    assert "Titel ausgeblendet" in res_ohne.text

    # Fähigkeiten-Manifest: Normale Musik-/Spotify-Fragen gehen NICHT an Hermes
    assert "musik_statistiken" in faehigkeiten.FAEHIGKEITEN["kann"]
    assert faehigkeiten.stoesst_an_grenze("Was war mein Lieblingskünstler 2024 auf Spotify?") is False
    assert faehigkeiten.stoesst_an_grenze("Was läuft gerade auf Spotify?") is False
