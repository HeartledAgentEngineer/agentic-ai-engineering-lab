# Changelog 2026-11-21 — stats.fm API v1 Integration (Musikverläufe, Live-Status & Event-Soundtrack)

## Anlass & Ziel (Wunsch Sebastian)

Sebastian nutzt **stats.fm Plus** mit vollständig importierter Spotify-Historie seit Anfang 2013 sowie öffentlichem Profil. Ziel war es, diese synchronisierte Musik-Historie (statt eines nur ~1,5 Jahre umfassenden ZIP-Schnellexports), den aktuellen Spotify-Status („Was läuft gerade?“) und den passenden Soundtrack zu Foto-Anlässen direkt im Chat und in der Erzähl-Ansicht nutzbar zu machen — ohne Passwörter oder Browser-Cookies.

## Datenschutz- & Drittanbieter-Einordnung

* **Neuer Datenweg:** Rein lesende HTTPS-`GET`-Abfragen vom Backend (`httpx.get`) auf die öffentliche Schnittstelle `https://api.stats.fm/api/v1/users/{benutzer}/...`. Das Frontend bleibt frei von Fremdadressen (`connect-src 'self'`).
* **Kein Benutzername im Repository:** Im Quellcode steht kein persönlicher stats.fm-Benutzername. Er wird lokal als Opt-in über `STATSFM_USER` (`.env`, git-ignoriert) oder `~/.config/heyagent/statsfm.json` (bzw. `POST /api/musik/einstellungen`) hinterlegt. Fehlt beides, findet kein Netzaufruf statt.
* **Was verlässt das Gerät:** Ausschließlich der öffentlich geschaltete stats.fm-Benutzername und technische Parameter (`range`, `limit`, `after`/`before` in Millisekunden). Keine Passwörter, Cookies, Tokens, Personennamen, Chatverläufe oder Foto-Ereignistitel gehen an stats.fm.
* **Schutz Richtung OpenRouter-LLM:** `musik_zu_anlass` schwärzt Anlasstitel vor Übergabe ans Sprachmodell über `alltag_auswertung.schwaerzer(namen_fuer_maskierung())` (bzw. blendet den Titel ohne Namensliste komplett aus).
* **Freigabe:** Durch Sebastian am 21.11.2026 ausdrücklich beauftragt und nach Aufklärung über das öffentliche Profil bestätigt; `CLAUDE.md` wurde entsprechend nachgezogen.

## Umsetzung

1. **Konfiguration & Dienst (`backend/app/config.py`, `backend/app/services/statsfm_service.py`):**
   - `Settings.statsfm_user` in `config.py` ergänzt (Standard `""`).
   - `statsfm_service.py` implementiert Konfigurationsverwaltung (`benutzer_laden` mit Priorität Env → Settings → `~/.config/heyagent/statsfm.json`, `benutzer_speichern` atomar), Pfad-Traversal-Schutz (`benutzer_gueltig`), geprüfte Track-URI-Extraktion (`spotify:track:<id>`), Datums-/Zeitraumparser (`heute`, `gestern`, `JJJJ-MM-TT`, `JJJJ-MM`, `JJJJ`), TTL-Zwischenspeicher, fehlerresistente Abfragen (`aktuell_laeuft`, `zuletzt_gehoert`, `statistik_uebersicht`, `top_abrufen` für `kuenstler`/`tracks`/`alben`/`genres`, `musik_im_zeitraum` inkl. Abbruch vor 2013 und ±3-Tage-Umfeldpuffer bei leeren Einzeltagen, `musik_fuer_anlass`) sowie Klartext-Formatierer.

2. **HTTP-Router (`backend/app/router/musik.py`, `backend/app/main.py`):**
   - Geschützt durch `auth.require_api_key` in `main.py`.
   - Endpunkte: `GET /api/musik/aktuell`, `GET /api/musik/statistiken`, `GET /api/musik/anlass/{kennung}`, `GET/POST /api/musik/einstellungen`.

3. **Chat-Werkzeuge & Fähigkeiten (`backend/app/services/werkzeuge.py`, `backend/app/services/faehigkeiten.py`):**
   - Drei neue lesende Werkzeuge registriert (`REGISTER`: 20 → 23): `musik_aktuell`, `musik_statistiken`, `musik_zu_anlass` samt `argument_detail()`.
   - `faehigkeiten.py`: `"musik_statistiken"` in `FAEHIGKEITEN["kann"]` und Musik-/Spotify-Begriffe in `_PERSOENLICHE_DATEN_SIGNALE`, damit Musik-Fragen direkt vom Agenten statt über Hermes beantwortet werden.

4. **Frontend (`frontend/index.html`, `frontend/erzaehlen.js`, `frontend/style.css`):**
   - Neue kompakte Musik-Box `#erzaehl-musik` unterhalb `#erzaehl-orte` in der Anlass-Übersicht (`#erzaehl-musik-aktualisieren`, `#erzaehl-musik-aktuell`, `#erzaehl-musik-anlass`).
   - Reine Funktionen (`erzaehlSpotifyUriSicher`, `erzaehlMusikAktuellText`, `erzaehlMusikAnlassText`) sowie DOM-Anbindung via `createElement`/`textContent` (ohne `innerHTML`, ohne Fremd-URLs).
   - Cache-Busting in `index.html` auf `?v=20261121A` angehoben.

## Verifikation

* `backend/.venv/Scripts/python.exe tools/gate/tor.py tests/test_statsfm_service.py tests/test_werkzeuge.py tests/test_daten_aendern_werkzeuge.py tests/test_faehigkeiten.py tests/test_datenschutz_waechter.py tests/test_sicherheit_herkunft.py tests/test_frontend_node.py` → **358 passed** (Exit 0).
* `node tests/test_erzaehlen_musik.js erzaehlen.js` (in `frontend/`) → **Alle 19 Prüfungen bestanden** (Exit 0).
* Live-Smoke-Check gegen lokales Profil (`~/.config/heyagent/statsfm.json`): `eingerichtet: True`, `aktuell: True`, `top1_artist: Linkin Park`, `top1_genre: rock`, `stats: 111790` (Exit 0).

## Offener Folgeschritt (geparkt auf Roadmap)

* **Aktive Spotify-Wiedergabesteuerung (Play/Pause/Skip):** stats.fm liefert rein lesende Verlaufs- und Live-Statusdaten; für aktive Steuerbefehle außerhalb der `spotify:track:`-Direktlinks ist eine separate private Spotify Web API (OAuth)-Anbindung vorgesehen.
