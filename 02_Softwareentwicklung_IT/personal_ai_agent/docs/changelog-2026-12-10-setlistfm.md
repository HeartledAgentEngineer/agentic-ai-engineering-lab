# Changelog 10.12.2026 — Setlist.fm-Werkzeug (Musik-Chat, #341)

**Auslöser:** Sebastians Wunsch (10.12.2026): mit dem Agenten über die aktuelle
Musik quatschen — „Setlist.fm anbinden" (Spotify-Historie/'läuft gerade' deckt
stats.fm bereits ab). Der Setlist.fm-API-Schlüssel liegt bereits lokal in
Concertifys `.env` (Sebastian: „nimm die von Concertify") — live belegt:
HTTP 200, 1.386 Accept-Setlists, u. a. Hamburg/Offenbach-Termine.

## Was neu ist

- **`backend/app/services/setlistfm_service.py` (neu):** rein lesender
  Setlist.fm-Abruf (`/search/setlists`), deutscher Chat-Text, ehrliche
  Fehlerwerte (nie ein Wurf). Schlüssel-Reihenfolge: `SETLISTFM_API_KEY` →
  `~/.config/heyagent/setlistfm.json` (`HEYAGENT_SETLISTFM_JSON` überschreibbar)
  → Concertify-`.env` (`CONCERTIFY_ENV` überschreibbar, Standard ist der
  Geschwisterordner). Werte erscheinen nie im Repo oder Log.
- **Chat-/Sprach-Werkzeug `setlist_kuenstler`** („Was hat X live gespielt?",
  „letzte Setlist von X", „Tour von X"): zeigt vergangene Setlists (Datum, Ort,
  Songzahl, erste Titel) und kommende Konzerte („KOMMEND: …"). Registriert in
  `werkzeuge.py` (REGISTER 29 → 30) und `faehigkeiten.py` (Stichwörter
  setlist/konzert/live/tour).

## Belege

- `pytest tests/test_setlistfm_service.py tests/test_werkzeuge.py
  tests/test_daten_aendern_werkzeuge.py -q` → **46 passed** (offline, erfundene
  Setlists; Registrierungs-Zähler auf 30 nachgezogen).
- Live-Probe (echter Abruf, Schlüssel nur lokal gelesen):
  `scratch/setlistfm_probe.py` → HTTP 200, „Setlists gesamt: 1386"
  (Accept, u. a. 11.12. Inselpark Arena Hamburg, 12.12. Stadthalle Offenbach).

Nicht in diesem Schritt: Spotify-Playlists (eigener Schritt, Creds liegen
ebenfalls in Concertify), Kalender (#358), App-Anzeige.
