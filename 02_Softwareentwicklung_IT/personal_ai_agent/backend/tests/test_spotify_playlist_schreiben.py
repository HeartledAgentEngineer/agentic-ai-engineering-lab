"""Synthetische Offline-Tests für Spotify-Playlist-Erstellung & -Änderung (#68 Teil 3).

Kein Netz, keine echten Tokens; alle HTTP-Aufrufe laufen über einspielbare Attrappen.
"""
from __future__ import annotations

import json
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import concertify as concertify_router
from app.services import spotify_service as sp
from app.services import werkzeuge as wz

TRACK_1 = "spotify:track:1111111111111111111111"
TRACK_2 = "spotify:track:2222222222222222222222"
PLAYLIST_ID = "3333333333333333333333"


def _fake_cache(tmp_path, monkeypatch, *, scope="playlist-modify-private playlist-read-private"):
    cache = tmp_path / ".cache"
    cache.write_text(
        json.dumps({
            "access_token": "tok_test_synthetisch",
            "refresh_token": "ref_test_synthetisch",
            "expires_at": int(time.time()) + 3600,
            "scope": scope,
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("SPOTIFY_CACHE", str(cache))
    return cache


def test_ohne_bestaetigung_kein_schreibaufruf(tmp_path, monkeypatch):
    _fake_cache(tmp_path, monkeypatch)
    gesendet = []

    def senden(m, url, tok, payload):
        gesendet.append((m, url, payload))
        return {"status": 201, "daten": {"id": PLAYLIST_ID}, "fehler": ""}

    e1 = sp.playlist_erstellen("Testliste", bestaetigt=False, senden=senden)
    assert e1["ok"] is True and e1["status"] == "bestaetigung_noetig"
    assert gesendet == []

    e2 = sp.playlist_tracks_aendern(PLAYLIST_ID, "hinzufuegen", [TRACK_1], bestaetigt=False, senden=senden)
    assert e2["ok"] is True and e2["status"] == "bestaetigung_noetig"
    assert gesendet == []


def test_ungueltige_uri_und_aktion_abgelehnt(tmp_path, monkeypatch):
    _fake_cache(tmp_path, monkeypatch)
    e1 = sp.playlist_tracks_aendern(PLAYLIST_ID, "hinzufuegen", ["spotify:track:zu_kurz"], bestaetigt=True)
    assert e1["ok"] is False and e1["status"] == "ungueltig"

    e2 = sp.playlist_tracks_aendern(PLAYLIST_ID, "loeschen_alles", [TRACK_1], bestaetigt=True)
    assert e2["ok"] is False and e2["status"] == "ungueltig"


def test_erstellen_hinzufuegen_entfernen_und_403_hinweis(tmp_path, monkeypatch):
    _fake_cache(tmp_path, monkeypatch)
    aufrufe = []

    def abruf(url, tok, params):
        if url.endswith("/me"):
            return {"status": 200, "daten": {"id": "user_synth_1"}, "fehler": ""}
        if "/search" in url:
            return {
                "status": 200,
                "daten": {"tracks": {"items": [{"uri": TRACK_1, "name": "Nordlicht", "artists": [{"name": "Band A"}]}]}},
                "fehler": "",
            }
        return {"status": 404, "daten": None, "fehler": ""}

    def senden(methode, url, tok, payload):
        aufrufe.append((methode, url, payload))
        if url.endswith("/users/user_synth_1/playlists"):
            return {"status": 201, "daten": {"id": PLAYLIST_ID, "name": payload["name"], "public": False}, "fehler": ""}
        if url.endswith(f"/playlists/{PLAYLIST_ID}/items"):
            return {"status": 201, "daten": {"snapshot_id": "snap1"}, "fehler": ""}
        return {"status": 403, "daten": None, "fehler": ""}

    suche = sp.track_suchen("Nordlicht", abruf=abruf)
    assert suche["ok"] is True and suche["tracks"][0]["uri"] == TRACK_1

    erstellt = sp.playlist_erstellen("Konzert 2027", beschreibung="Synthetisch", bestaetigt=True, abruf=abruf, senden=senden)
    assert erstellt["ok"] is True and erstellt["status"] == "erstellt"
    assert erstellt["playlist"]["id"] == PLAYLIST_ID

    dazu = sp.playlist_tracks_aendern(PLAYLIST_ID, "hinzufuegen", [TRACK_1, TRACK_2], bestaetigt=True, senden=senden)
    assert dazu["ok"] is True and dazu["anzahl_tracks"] == 2
    assert aufrufe[-1][0] == "POST" and aufrufe[-1][2] == {"uris": [TRACK_1, TRACK_2]}

    weg = sp.playlist_tracks_aendern(PLAYLIST_ID, "entfernen", [TRACK_1], bestaetigt=True, senden=senden)
    assert weg["ok"] is True and weg["aktion"] == "entfernen"
    assert aufrufe[-1][0] == "DELETE" and aufrufe[-1][2] == {"items": [{"uri": TRACK_1}]}

    # 403 liefert klaren Scope-Hinweis
    def senden_403(m, u, t, p):
        return {"status": 403, "daten": None, "fehler": ""}

    verweigert = sp.playlist_erstellen("Gesperrt", bestaetigt=True, abruf=abruf, senden=senden_403)
    assert verweigert["ok"] is False and "Schreibrechten" in verweigert["fehler"]

    # Schreib-Scope-Pruefung
    sc = sp.schreib_scope_vorhanden()
    assert sc["ok"] is True and sc["schreibrecht"] is True


def test_router_und_werkzeug_spotify_playlist_aendern(tmp_path, monkeypatch):
    _fake_cache(tmp_path, monkeypatch)

    app = FastAPI()
    app.include_router(concertify_router.router)
    client = TestClient(app)

    # Router ohne bestaetigt=true -> nur Vorschau, kein Netz
    r1 = client.post("/api/concertify/spotify/playlist/erstellen", json={"name": "Probe", "bestaetigt": False})
    assert r1.status_code == 200 and r1.json()["status"] == "bestaetigung_noetig"

    r2 = client.post(
        "/api/concertify/spotify/playlist/aendern",
        json={"playlist": PLAYLIST_ID, "aktion": "hinzufuegen", "track_uris": ["ungueltig"], "bestaetigt": False},
    )
    assert r2.status_code == 400

    # Chat-Werkzeug ohne bestaetigt=true -> fragt um Bestaetigung
    e_wz = wz.ausfuehren("spotify_playlist_aendern", {"aktion": "erstellen", "playlist": "Konzertabend"})
    assert e_wz.ok and "Bestätigung nötig" in e_wz.text
