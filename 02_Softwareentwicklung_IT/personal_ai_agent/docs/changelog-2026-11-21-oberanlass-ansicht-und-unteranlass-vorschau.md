# Changelog 22.11.2026 — Überanlass-Ansicht & Unteranlass-Vorschau (Paket 3B)

## Überblick

Die Darstellung und Bedienung der Überanlässe (Anlassgruppen) und Unteranlässe im Bereich **Erzählen** wurde nach Sebastians Wunsch vom 21.11.2026 umgebaut: Kompakte Frontlisten-Zeile, eigene Überanlass-Detailansicht mit Notizen, Überanlass-Anlassbeschreibung und chronologischen Unteranlass-Vorschauen (max. 8 Bilder je Unteranlass) samt direktem Sprung in die Einzelbild-Ansicht über **alle** Bilder des Unteranlasses.

## Änderungen im Detail

### 1. Backend (`anlassgruppen.py`, `erzaehl_service.py`, `router/erzaehlen.py`)

- **`backend/app/services/anlassgruppen.py`:**
  - `GESCHICHTE_MAX_LAENGE = 12000`, `_sauber_mehrzeilig()` (erhält bewusste Absätze in Notizen & Geschichten), `gruppe_holen(gruppe_id)` (Alias-aufgelöst) und `gruppe_geschichte_speichern(gruppe_id, geschichte, perspektive)` (append-only).
  - `gruppe_speichern()` bewahrt bestehende `notiz` und `geschichte` bei Updates, sofern der Parameter `None` ist (explizites `""` leert weiterhin `notiz`); `gruppen_laden()`-Deduplizierung, `gruppe_aufloesen()` und `gruppen_liste()` führen die Felder konsistent mit.
- **`backend/app/services/erzaehl_service.py`:**
  - `oberanlass_vorschau(gruppe_id, max_bilder=8)`: sammelt Unteranlässe chronologisch und liefert bis zu `max_bilder` (geklemmt `1..24`, Standard `8`) Vorschaubilder je Unteranlass plus Gesamtzahl.
  - `oberanlass_geschichte_generieren(gruppe_id, perspektive)`: aggregiert Titel, Zeitraum/Tage, Orte, Personen (bis 200 Dateien), deutsche Bildbeschreibungen (bis 24) und ausschließlich eigene Notizen (Überanlass-Notiz, Tag-Notizen, `eigene_notizen`), erzeugt die Überanlass-Geschichte via `_erzaehle_text()` und speichert sie append-only.
- **`backend/app/router/erzaehlen.py`:**
  - `AnlassgruppenEingabe.notiz` optional (`None`-Preservation), sowie `GET /api/erzaehlen/anlassgruppen/{gruppe_id}/vorschau` und `POST /api/erzaehlen/anlassgruppen/{gruppe_id}/geschichte` hinter `auth.require_api_key`.

### 2. Frontend (`index.html`, `erzaehlen.js`, `style.css`)

- **Kompakte Frontliste (`erzaehlen.js` `gruppenKarteBauen`):** Überanlässe erscheinen wie ein normaler Anlass (`.erzaehl-row.erzaehl-gruppe-row`) ohne ausgeklappte Unteranlässe in der Liste.
- **Eigene Überanlass-Ansicht (`#erzaehl-oberanlass`, `oberanlassOeffnen`, `oberanlassZeichnen`):** Notizen (inline & über `#erzaehl-text`), Überanlass-Anlassbeschreibung (`oberanlassGeschichteErstellen` + Vorlesen), Tage, Verschieben/Hinzufügen/Auflösen sowie Unteranlass-Karten (anklickbare Überschrift für Unteranlass-Übersicht/Anlassgeschichte + max. 8 Vorschaubilder `VORSCHAU_MAX_BILDER = 8`).
- **Direkter Bildansicht-Sprung (`ereignisBildDirektOeffnen`):** Klick auf eines der bis zu 8 Vorschaubilder lädt alle Bilder des Unteranlasses und öffnet sofort die Einzelbild-Ansicht am gewählten Bild — Blättern (`◀`/`▶`, Wischen, Pfeiltasten) geht direkt durch alle Bilder des Unteranlasses inkl. Rückweg (`← Alle Bilder` / `← Oberanlass` / Android-Zurück über `erzaehlZurueckEntscheiden`).
- Cache-Bump in `index.html`: `style.css?v=20261121D`, `erzaehlen.js?v=20261121D`.

## Verifikation

- Frontend: `test_anlassgruppen.js`, `test_erzaehlen.js`, `test_datenstand.js`, `test_sprachsteuerung_frontend.js`
- Backend: `test_anlassgruppen.py`, `test_erzaehlen.py`, `test_erzaehlen_ki_geschichte.py`, `test_erzaehlen_geschichte_trennung.py`, `test_frontend_node.py`, `test_datenschutz_waechter.py`
