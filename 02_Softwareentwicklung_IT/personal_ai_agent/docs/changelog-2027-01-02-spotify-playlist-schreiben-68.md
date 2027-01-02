# Changelog 2027-01-02 — Spotify-Playlists erstellen & ändern mit Bestätigungspflicht (#68 Teil 3)

## Anlass
Teil 3 von **#68** (Concertify im Personal AI Agent): Playlists erstellen und ändern — erst nach ausdrücklicher Bestätigung durch den Nutzer, über Concertifys bestehenden Spotify-Login (ohne doppelte Fachlogik).

## Änderungen
- **`backend/app/services/spotify_service.py`:**
  - `schreib_scope_vorhanden()`: prüft rein lesend, ob der lokale Spotify-Cache `playlist-modify-private`/`public` enthält.
  - `track_suchen()`: rein lesende Songsuche (`GET /v1/search?type=track`) zum Auflösen von `spotify:track:...`-URIs vor der Bestätigung.
  - `playlist_erstellen()` & `playlist_tracks_aendern()`: strikte Bestätigungspflicht (`bestaetigt=False` liefert nur eine Vorschau ohne HTTP-Schreibaufruf), strikte URI-Prüfung (`^spotify:track:[A-Za-z0-9]{22}$`, max. 50 Tracks), 401-Refresh-Wiederholung, `/items`-Endpunkt mit `/tracks`-Rückfall und klare 403-Fehlermeldung bei fehlendem Schreib-Scope.
- **`backend/app/router/concertify.py`:** Neue Endpunkte `GET /api/concertify/spotify/suche`, `POST /api/concertify/spotify/playlist/erstellen` und `POST /api/concertify/spotify/playlist/aendern` (hinter `require_api_key`).
- **`backend/app/services/werkzeuge.py` & `sprach_ansage.py`:** Neues Werkzeug `spotify_playlist_aendern` (49 Werkzeuge) mit verbindlichem Bestätigungsschritt vor jeder Schreibaktion.
- **Neu `backend/tests/test_spotify_playlist_schreiben.py`** (+ Zähler-Updates in `test_werkzeuge.py`, `test_daten_aendern_werkzeuge.py`): Rein synthetische Offline-Tests ohne Netz und ohne echte Tokens.
