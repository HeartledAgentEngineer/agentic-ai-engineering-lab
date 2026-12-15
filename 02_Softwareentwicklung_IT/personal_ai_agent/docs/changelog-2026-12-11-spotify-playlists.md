# Changelog 11.12.2026 — Spotify-Playlists lesen (#341, Teil 2)

**Auslöser:** Sebastian: „Spotify-Schnittstelle, wo ich dann auf meine Playlists
zugreifen kann". Der Login ist **schon da** — Concertifys `.cache` enthält einen
gültigen User-Token mit `playlist-read-private` („nimm die von Concertify").

## Was neu ist

- **`backend/app/services/spotify_service.py` (neu):** rein lesender Zugriff.
  Token aus Concertifys Cache (Pfad per `SPOTIFY_CACHE`); bei Ablauf automatisch
  per Refresh-Token erneuert, der Cache bleibt dabei **im spotipy-Format**
  (Concertify funktioniert weiter). Bei 401 mitten im Abruf genau ein Retry mit
  frischem Token. Zugangsdaten: `SPOTIFY_CLIENT_ID/SECRET` oder Concertify-`.env`.
- **`playlists_holen()`** (alle Playlists, Seiten bis 60 geladen, Gesamtzahl
  vom Server) und **`playlist_lieder(name_oder_id)`** (Name ohne Groß/Klein oder
  22-stellige ID; ähnliche Namen werden genannt).
- **Chat-/Sprach-Werkzeug `spotify_playlists`** („meine Playlists", „was ist in
  der Playlist Accept") mit deutschen Ausgaben. REGISTER 29 → 30,
  Fähigkeiten-Stichwörter ergänzt.

## Live-Befunde (eingearbeitet, 11.12.2026)

1. **Spotify hat den alten Song-Endpoint abgeschaltet:** `/playlists/{id}/tracks`
   → **403 Forbidden**; der neue Weg `/playlists/{id}/items` → **200**. Der
   Dienst nutzt jetzt `/items` (mit `/tracks` als Rückfall) — per Debug-Lauf am
   echten Konto belegt.
2. **Feldname der Songzahl:** neuere API liefert `items.total` statt
   `tracks.total` — beide werden gelesen.
3. **Pfad-Fehler gefunden und behoben:** Der eingebaute Fallback zeigte eine
   Ebene zu tief (`parents[3]` → hätte `personal_ai_agent/concertify` gesucht);
   jetzt `parents[4]` → `02_Softwareentwicklung_IT/concertify` — mit
   Test `test_standard_pfade_zeigen_auf_concertify`, der genau das absichert.
   (Derselbe Fehler steckte im Setlist.fm-Dienst aus PR #360 — dort nachgezogen.)

## Belege

- Neu `backend/tests/test_spotify_service.py` (14 Tests, offline: Token gültig/
  abgelaufen/Refresh-Fehler/Cache-Format, Seiten + beide Feldnamen, `nr`-Grenze,
  Suche ohne Groß/Klein, ID direkt, `/tracks`-Rückfall bei 403, 401-Retry,
  deutsche Ausgaben, Standardpfad-Muster).
- Lauf: `pytest tests/test_spotify_service.py tests/test_werkzeuge.py
  tests/test_daten_aendern_werkzeuge.py -q` → **48 passed**.
- **LIVE am echten Konto:** Token-Refresh 200; `playlists_holen` **ok, 126 im
  Konto** (100 geladen: „Accept – 11.12.2026 (48 Songs)", „Buddys Setlist Rock
  im Park 2027 (381 Songs)" …); `playlist_lieder('Accept')` liefert die 48
  Songs (Enforcer + Accept — die Vorbereitung fürs Konzert am 12.12.).

## Bewusst NICHT dabei

- **Schreiben** (Songs hinzufügen/entfernen): Die Rechte wären da
  (`playlist-modify-*`), aber das ändert Sebastians Daten — erst nach
  ausdrücklichem OK und als eigener Schritt mit Tests.
- **Handy:** Auf Termux muss die `.cache`-Datei einen eigenen Weg nehmen
  (gleiches Muster wie `statsfm.json`); am PC läuft der Dienst sofort.
