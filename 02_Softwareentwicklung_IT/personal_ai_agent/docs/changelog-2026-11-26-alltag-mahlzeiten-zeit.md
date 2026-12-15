# Changelog 2026-11-26: Mahlzeiten-Uhrzeit in der Mitte & unabhängig anpassbar (`essen_zeit`) — Issue #185

## Hintergrund
Mahlzeiten, die aus einem mehrstündigen Tageseintrag stammen, bekamen bisher immer den Blockbeginn (`von`) statt der Blockmitte. Zudem überschrieb eine Zeitänderung in der Mahlzeiten-Ansicht `von` und `bis` des gesamten Tagesblocks auf 30 Minuten.

## Änderungen
- **Speicher (`backend/app/services/alltag_speicher.py`):**
  - `essen_zeit` in `FELDER_STUNDE` aufgenommen (`""`/`None` entfernt das Feld). `PATCH` mit `essen_zeit` lässt `von`, `bis` und `explizite_zeit` des Tageseintrags unberührt.
- **Gemeinsame Berechnung (`backend/app/services/alltag_mahlzeiten.py` & `backend/app/router/alltag.py`):**
  - `essen_zeit_pruefen()` und `mahlzeit_zeitpunkt()` zentral in `alltag_mahlzeiten.py` ergänzt und in `/api/alltag/mahlzeiten` sowie `auswertung()` verwendet:
    1. gesetztes `essen_zeit` (`HH:MM`),
    2. bei mehrstündigen Blöcken (`> 60 Min.`) automatisch die Mitte `von + (bis - von) / 2`,
    3. sonst `von`.
  - `PATCH /api/alltag/eintrag/{kennung}` validiert `essen_zeit` (`HH:MM`, sonst HTTP 400).
- **Frontend (`frontend/alltag.js`, `frontend/index.html`, Cache `v=20261126B`):**
  - `mahlzeitBearbeiten()` sendet beim Ändern der Uhrzeit nur noch `felder.essen_zeit = zeit.value`, ohne `von`/`bis` des Tageseintrags zu verändern.

## Tests
- Neu: `backend/tests/test_alltag_mahlzeiten_zeit.py`
- Erweitert: `frontend/tests/test_alltag_mahlzeiten.js`
