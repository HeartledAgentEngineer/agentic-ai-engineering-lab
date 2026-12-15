"""Tests für spotify_service (11.12.2026, #341): Playlists lesen, vollständig offline.

Token-Cache und Transports sind einspielbar; es gibt kein Netz, keine echten
Kontodaten und keine echten Tokens. Geprüft wird auch, dass der Cache im
spotipy-Format aktuell gehalten wird und Fehler ehrliche deutsche Sätze ergeben.
"""
from __future__ import annotations

import json
import time

import pytest

from app.services import spotify_service as sp


def _cache(tmp_path, *, gueltig=True, token="alt"):
    pfad = tmp_path / ".cache"
    pfad.write_text(json.dumps({
        "access_token": token,
        "expires_in": 3600,
        "expires_at": int(time.time()) + (3600 if gueltig else -10),
        "refresh_token": "refresh-1",
        "scope": "playlist-read-private playlist-modify-public",
        "token_type": "Bearer",
    }), encoding="utf-8")
    return pfad


def _refresher(status=200, token="frisch", neuer_refresh=None):
    def f(client_id, client_secret, refresh_token):
        daten = {"access_token": token, "expires_in": 3600}
        if neuer_refresh:
            daten["refresh_token"] = neuer_refresh
        return {"status": status, "daten": daten if status == 200 else None, "fehler": ""}
    return f


def _api(antworten):
    """antworten: Liste (url, token, params) -> dict, erste passende Regel gewinnt."""
    aufrufe = []

    def f(url, token, params):
        aufrufe.append((url, token))
        for pruefung, antwort in antworten:
            if pruefung(url):
                return antwort if not callable(antwort) else antwort(url, token)
        return {"status": 404, "daten": None, "fehler": ""}

    f.aufrufe = aufrufe
    return f


def playlist(name, pid, anzahl, oeffentlich=True, tracks_feld="tracks"):
    p = {"id": pid, "name": name, "public": oeffentlich, "owner": {"display_name": "Sebastian"}}
    p[tracks_feld] = {"total": anzahl}
    return p


# ── Token ───────────────────────────────────────────────────────────────────

def test_gueltiger_cache_token_ohne_refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CACHE", str(_cache(tmp_path, gueltig=True, token="gültig-1")))
    daten = sp.token_bereitstellen()
    assert daten["ok"] is True and daten["token"] == "gültig-1"


def test_abgelaufener_token_wird_erneuert_und_cache_aktualisiert(tmp_path, monkeypatch):
    pfad = _cache(tmp_path, gueltig=False)
    monkeypatch.setenv("SPOTIFY_CACHE", str(pfad))
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "cid")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "secret")
    daten = sp.token_bereitstellen(refresher=_refresher(neuer_refresh="refresh-2"))
    assert daten["ok"] is True and daten["token"] == "frisch"
    neu = json.loads(pfad.read_text(encoding="utf-8"))
    assert neu["access_token"] == "frisch" and neu["refresh_token"] == "refresh-2"
    assert "scope" in neu  # spotipy-Format bleibt erhalten


def test_refresh_scheitert_und_fehlende_zugangsdaten(tmp_path, monkeypatch):
    pfad = _cache(tmp_path, gueltig=False)
    monkeypatch.setenv("SPOTIFY_CACHE", str(pfad))
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "cid")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "secret")
    kaputt = sp.token_bereitstellen(refresher=_refresher(status=400))
    assert kaputt["ok"] is False and "neu starten" in kaputt["fehler"]
    monkeypatch.delenv("SPOTIFY_CLIENT_ID")
    monkeypatch.delenv("SPOTIFY_CLIENT_SECRET")
    monkeypatch.setenv("CONCERTIFY_ENV", str(tmp_path / "leer.env"))
    ohne = sp.token_bereitstellen(refresher=_refresher())
    assert ohne["ok"] is False and "Zugangsdaten fehlen" in ohne["fehler"]


def test_ohne_cache_ehrliche_meldung(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CACHE", str(tmp_path / "fehlt.cache"))
    monkeypatch.setenv("CONCERTIFY_ENV", str(tmp_path / "leer.env"))
    daten = sp.token_bereitstellen()
    assert daten["ok"] is False and "Kein Spotify-Login" in daten["fehler"]


def test_standard_pfade_zeigen_auf_concertify():
    """Der eingebaute Fallback muss exakt auf 02_Softwareentwicklung_IT/concertify zeigen
    (Fehler gefunden durch den Live-Lauf am 11.12.: eine Ebene zu tief)."""
    cache = str(sp._standard_cache_pfad()).replace("\\", "/")
    assert cache.endswith("02_Softwareentwicklung_IT/concertify/.cache"), cache
    env = sp._concertify_pfad
    # _concertify_pfad() liefert nur bei existierender Datei; hier zählt der Standardpfad im Quelltext:
    import inspect
    quelle = inspect.getsource(env)
    assert 'parents[4] / "concertify" / ".env"' in quelle


# ── Playlists ───────────────────────────────────────────────────────────────

def test_playlists_beide_feldnamen_und_pagination(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CACHE", str(_cache(tmp_path)))
    seite1 = {"items": [playlist("A", "p1", 12), playlist("B", "p2", 3, tracks_feld="items")],
              "total": 3,
              "next": sp.API_BASIS + "/me/playlists?limit=50&offset=50"}
    seite2 = {"items": [playlist("C", "p3", 7)], "next": None}
    abruf = _api([(lambda u: "offset=50" in u, {"status": 200, "daten": seite2, "fehler": ""}),
                  (lambda u: "/me/playlists" in u, {"status": 200, "daten": seite1, "fehler": ""})])
    daten = sp.playlists_holen(abruf=abruf)
    assert daten["ok"] is True and [p["name"] for p in daten["playlists"]] == ["A", "B", "C"]
    assert daten["playlists"][0]["lieder_anzahl"] == 12   # tracks.total
    assert daten["playlists"][1]["lieder_anzahl"] == 3    # items.total (neue API)
    assert daten["playlists"][1]["oeffentlich"] is True
    assert daten["gesamt"] == 3  # total der ersten Seite, nicht nur die geladene Anzahl


def test_max_playlists_grenze(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CACHE", str(_cache(tmp_path)))
    viele = {"items": [playlist(f"P{i}", f"id{i:02d}aaaaaaaaaaaaaaaaaaaa", i) for i in range(5)],
             "next": None}
    abruf = _api([(lambda u: "/me/playlists" in u, {"status": 200, "daten": viele, "fehler": ""})])
    daten = sp.playlists_holen(abruf=abruf, max_playlists=2)
    assert len(daten["playlists"]) == 2


# ── Songs einer Playlist ────────────────────────────────────────────────────

SONGS = {"items": [
    {"track": {"name": "Metal Heart", "artists": [{"name": "Accept"}]}},
    {"item": {"name": "Breaker", "artists": [{"name": "Accept"}]}},      # neue API
    {"track": None},                                                    # lokale Datei
    {"track": {"name": "Balls to the Wall", "artists": [{"name": "Accept"}, {"name": "Udo"}]}},
], "next": None}


def test_songs_per_name_ohne_gross_klein(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CACHE", str(_cache(tmp_path)))
    liste = {"items": [playlist("Accept – 11.12.2026", "p1", 3), playlist("Anderes", "p2", 1)], "next": None}
    abruf = _api([
        (lambda u: "/playlists/p1/items" in u, {"status": 200, "daten": SONGS, "fehler": ""}),
        (lambda u: "/me/playlists" in u, {"status": 200, "daten": liste, "fehler": ""}),
    ])
    daten = sp.playlist_lieder("accept", abruf=abruf)
    assert daten["ok"] is True
    assert daten["playlist"]["name"] == "Accept – 11.12.2026"
    assert [l["titel"] for l in daten["lieder"]] == ["Metal Heart", "Breaker", "Balls to the Wall"]
    assert daten["lieder"][2]["kuenstler"] == "Accept, Udo"


def test_songs_per_id_mit_tracks_fallback(tmp_path, monkeypatch):
    """Live-Befund 11.12.2026: /items ist der neue Weg; /tracks (403 hier) bleibt Rückfall."""
    monkeypatch.setenv("SPOTIFY_CACHE", str(_cache(tmp_path)))
    pid = "0123456789abcdefghijkl"
    abruf = _api([
        (lambda u: f"/playlists/{pid}/items" in u, {"status": 403, "daten": None, "fehler": ""}),
        (lambda u: f"/playlists/{pid}/tracks" in u, {"status": 200, "daten": SONGS, "fehler": ""}),
    ])
    daten = sp.playlist_lieder(pid, abruf=abruf)
    assert daten["ok"] is True and len(daten["lieder"]) == 3
    assert any("/tracks" in u for u, _t in abruf.aufrufe)  # Rückfall wurde genutzt


def test_unbekannte_playlist_ehrlich(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CACHE", str(_cache(tmp_path)))
    liste = {"items": [playlist("Anderes", "p2", 1)], "next": None}
    abruf = _api([(lambda u: "/me/playlists" in u, {"status": 200, "daten": liste, "fehler": ""})])
    daten = sp.playlist_lieder("gibtesnicht", abruf=abruf)
    assert daten["ok"] is False and "Keine Playlist mit" in daten["fehler"]


def test_401_mitten_im_abruf_wird_einmal_erneuert(tmp_path, monkeypatch):
    pfad = _cache(tmp_path, gueltig=True, token="alt")
    monkeypatch.setenv("SPOTIFY_CACHE", str(pfad))
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "cid")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "secret")
    zustand = {"erste": True}

    def abruf(url, token, params):
        if zustand["erste"]:
            zustand["erste"] = False
            return {"status": 401, "daten": None, "fehler": ""}
        return {"status": 200, "daten": {"items": [], "next": None}, "fehler": ""}

    daten = sp.playlists_holen(abruf=abruf, refresher=_refresher(token="frisch-401"))
    assert daten["ok"] is True
    assert json.loads(pfad.read_text(encoding="utf-8"))["access_token"] == "frisch-401"


# ── Ausgaben ────────────────────────────────────────────────────────────────

def test_ausgaben_deutsch(tmp_path, monkeypatch):
    liste = {"ok": True, "playlists": [
        {"id": "p1", "name": "Accept", "oeffentlich": False, "besitzer": "Sebastian", "lieder_anzahl": 3},
        {"id": "p2", "name": "Rock", "oeffentlich": True, "besitzer": "Sebastian", "lieder_anzahl": 40}],
        "gesamt": 2}
    text = sp.playlists_text(liste)
    assert "Spotify-Playlists (2)" in text and "Accept (3 Songs) (privat)" in text
    songs = {"ok": True, "playlist": {"id": "p1", "name": "Accept", "aehnliche": ["Setlist"]},
             "lieder": [{"titel": "Breaker", "kuenstler": "Accept"}], "gesamt": 1}
    t2 = sp.playlist_text(songs)
    assert "Playlist ‚Accept‘ (1 Songs)" in t2 and "1. Breaker – Accept" in t2
    assert "Ähnliche Playlists: Setlist" in t2
    assert "Kein Spotify-Login" in sp.playlists_text({"ok": False, "fehler": "Kein Spotify-Login gefunden"})
