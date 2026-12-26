# Changelog 26.12.2026: Kanban im Tab „OrbitDesk Leitwarte“ (#272)

## Was neu ist

- Der Untertab „Dashboard“ heißt jetzt „Kanban“ und zeigt offene Issues aller Projekte aus OrbitDesk, nur lesend.
- **Projekte:** Auswahlliste mit der Zahl offener Issues je Projekt.
- **Spalten:** „In Arbeit“, „In Prüfung“ und „Offen“ mit Zähler, einklappbar. „Offen“ ist zu Beginn zugeklappt. Mit gewähltem Projekt sind alle Spalten offen.
- **„Was ist passiert“:** die zuletzt gemergten Arbeiten mit Zeit und Issue-Nummer (OrbitDesk liefert höchstens 12). Das ist die Anzeige für „erledigt“, eine eigene Spalte dafür gibt es nicht.
- Verläufe der Agentenprogramme werden nicht gezeigt.

## Wie es arbeitet

- `backend/app/services/orbit_kanban.py` ruft das Werkzeug `orbitdesk_board` über `POST /api/mcp` ab, mit denselben Zugangsdaten und derselben Netzsperre wie `pc_bridge_service.py` (`ORBITDESK_PC_URL`, `ORBITDESK_PC_TOKEN`).
- Route: `GET /api/voice/pc-kanban`. Der Browser spricht nur mit dem eigenen Backend. Es gehen nur Anzeigefelder weiter, sensible Themen fehlen in Karten und Verlauf. Bei mehreren Projekt-Labels genügt ein sensibles.
- Der Arbeitsstand kommt aus Branch und Pull Request. Projektnamen mit Unterstrich und Bindestrich gelten als dasselbe Projekt. Ein Pull Request, der schon in `main` liegt, zählt auch bei altem Datenstand nicht mehr als „In Prüfung“, sein liegen gebliebener Arbeitsbaum nicht als „In Arbeit“.
- Zustände: Verbindung einrichten, Adresse gesperrt, offline, Fehler, veraltet, leer. Der letzte Stand bleibt mit seiner Zeit stehen.

## Geprüft

- `backend/tests/test_orbit_kanban.py`: 15 Tests.
- `orbit-kanban.js` steht in der Positivliste `sicherheit.FRONTEND_DATEIEN`, sonst liefert der Server die Datei nicht aus.
- Browser mit erfundenen Daten bei 360, 390 und 430 px: kein seitliches Scrollen, Bedienflächen mindestens 44 px, Filter und Klappzustand bleiben nach dem Aktualisieren.
- Lesemodell gegen den echten OrbitDesk-Stand gerechnet: 41 Issues in 7 Projekten.

## Grenzen

- OrbitDesk blendet den Arbeitsstand des Personal AI Agent als sensibel aus. Dessen Issues stehen deshalb immer unter „Offen“.
- Am Handy selbst noch nicht geprüft. Dafür müssen `ORBITDESK_PC_URL` und `ORBITDESK_PC_TOKEN` dort gesetzt sein.
- „Chat mit Orbi“ nutzt weiter den Hauptchat, die Umstellung ist #271.
