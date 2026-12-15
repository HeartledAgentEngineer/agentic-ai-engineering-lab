# Änderungsprotokoll: Aufnahmedatum anzeigen, korrigieren & im Stapel übertragen (Paket 5)

**Datum:** 08.11.2026
**Bereich:** `02_Softwareentwicklung_IT/personal_ai_agent`
**Autor:** Hermes (weitergeführt nach Antigravity-Credit-Stopp)
**Grundlage:** `docs/anlaesse-fotos-personen-roadmap.md`, Abschnitt 8 (Modul 7, Punkte 7.1–7.3)

---

## 1. Ausgangslage & Problem

1. **Kein Datum sichtbar:** Im Erzählen-Modus war nirgends zu sehen, wann ein Bild aufgenommen wurde — auch nicht, ob die Kamera ein falsches Jahr gespeichert hatte (z. B. alles auf 2002 statt 2012).
2. **Keine Korrekturmöglichkeit:** Falsch datierte Bilder konnten in der App nicht berichtigt werden.
3. **Kein Stapelweg:** Wenn ein ganzer Urlaub falsch datiert war, hätte jedes Bild einzeln korrigiert werden müssen.

## 2. Design-Entscheidungen

- **Bestand bleibt unangetastet:** `life_archive.db` (Tabelle `photos`) wird nur lesend gelesen. Korrekturen landen **anhängend** in `bild_datum_korrektur.jsonl` neben `ereignisse.jsonl` — je `fileid` gewinnt die neueste Zeile, jede Zeile trägt `vorher` (Rückweg nachvollziehbar). Eine leere `datum`-Zeile hebt die Korrektur auf.
- **Priorität:** App-Korrektur > Bestand (`life_archive.db`) > kein Datum.
- **Uhrzeit ändert die Korrektur nie:** Bei vollem Datum (Tag) kommt die Uhrzeit aus dem Bestand — Korrekturen verschieben nur das Datum.
- **Akzeptierte Eingaben:** `JJJJ`, `JJJJ-MM`, `JJJJ-MM-TT` (validiert, deutsche Fehlertexte; Prüfung auch client-seitig vor dem Senden).
- **Jahresverschiebung:** Referenzjahr = häufigstes Bestandsjahr der Bilder eines Anlasses; `delta = zieljahr − referenzjahr`; Tag/Monat/Uhrzeit und damit die Abstände bleiben erhalten; 29.02. auf Nicht-Schaltjahr → 28.02.

## 3. Änderungen

### Backend

1. **`backend/app/services/bild_datum.py`** (neu):
   - `datum_fuer(fileid)` — liest die Korrektur-Datei und den Bestand (mit Datei-Zwischenspeicher, mtime+Größe), Priorität App > Bestand; liefert `{fileid, datum, uhrzeit, quelle, lesbar}` (lesbar z. B. `15. Juli 2011, 14:30 Uhr`).
   - `datum_setzen(fileid, datum)` — hängt genau eine Zeile an (leer = aufheben), `vorher` = bisher wirksames Datum.
   - `anlass_datum_uebertragen(kennung, modus, datum=/zieljahr=)` — Modus `basis` (alle Bilder erhalten das Datum) / `jahr` (Jahresverschiebung, `ohne_datum` zählt Bilder ohne Datum). Deutsche Fehlertexte als `BildDatumFehler`.
   - Keine wirft bei fehlenden Dateien; kein Schreibzugriff auf `life_archive.db`.

2. **`backend/app/services/erzaehl_service.py`**: `bilder_info(kennung)` liefert je Bild zusätzlich `datum` (über `bild_datum`) und den Zähler `mit_datum`; Bilder ohne Beschreibung, Ort UND Datum fehlen weiterhin.

3. **`backend/app/router/erzaehlen.py`**:
   - `GET /api/erzaehlen/bilder/{fileid}/datum` — immer HTTP 200, `datum` null wenn unbekannt.
   - `POST /api/erzaehlen/bilder/{fileid}/datum` — Datum korrigieren; HTTP 400 mit deutschem Text bei ungültiger Eingabe.
   - `POST /api/erzaehlen/ereignisse/{kennung}/datum-uebertragen` — Stapel (`basis`|`jahr`); HTTP 404 bei unbekanntem Anlass.

### Frontend

4. **`frontend/erzaehlen.js`** (neu geladen mit `?v=20261108A`):
   - Drei reine Funktionen: `erzaehlDatumAnzeigeText` (Anzeigezeile mit Herkunft `Original`/`korrigiert`), `erzaehlStapelAnfrage` (Eingabe-Prüfung + Sende-Körper, deutsche Fehlertexte), `erzaehlStapelErgebnisText` (Klartext-Ergebnis).
   - Einzelbild: Datum-Zeile in der Bild-Info (`📅 … · Original|korrigiert`; ohne Datum `📅 Kein Aufnahmedatum bekannt`), Editor mit Speichern / „↺ Original" (Korrektur aufheben) / Abbrechen, Netzwerk- und Validierungsfehler am Feld.
   - Anlass: Knopf „📅 Datum übertragen" mit Modus-Auswahl (`basis`/`jahr`); Ergebniszeile nennt Delta und übersprungene Bilder; danach lädt die Bilder-Info neu.
   - Raster-Kacheln zeigen als dritten Fallback (nach Beschreibung und Ort) das Aufnahmedatum.

5. **`frontend/index.html`**: Elemente für Anzeige/Editor (`erzaehl-bild-datum`, `erzaehl-datum-editor`, …) und Anlass-Stapel (`erzaehl-anlass-datum-btn`, `erzaehl-anlass-datum-editor`, …); `erzaehlen.js?v=20261108A`.

## 4. Tests

- **`backend/tests/test_bild_datum.py`** (neu, 26 Fälle): Priorität App > Bestand, Reset per leerem Datum, Formate und deutsche Fehlertexte, Anzeigeform, Stapel `basis` (alle Bilder, auch ohne Bestandsdatum) und `jahr` (Jahresverschiebung, 29.02. → 28.02., `ohne_datum` getrennt gezählt), Korrektur-Datei anhängend mit `vorher`, `bilder_info` mit `datum`/`mit_datum`, Router-Endpunkte (200/400/404/422).
- **`frontend/tests/test_bild_datum_ui.js`** (neu, 51 Prüfungen): reine Funktionen wörtlich aus `erzaehlen.js` geschnitten (Anzeige, Stapel-Eingabe mit Bereichsprüfung, Ergebnis-Klartext), Bedienelemente in `index.html`, Endpunkt-Aufrufe in `erzaehlen.js`. Zuordnung in `backend/tests/test_frontend_node.py` ergänzt.
- **Läufe (08.11.2026):** `test_bild_datum.py` + `test_erzaehlen_bilder_info*.py` **35 passed, Exit 0**; alle Frontend-Node-Tests **71 passed, Exit 0**.

## 5. Nicht enthalten (bewusst)

- Rückweg zur PC-Sortierung (die Korrekturen in die PC-Dateiablage übernehmen) — Folgepunkt; dafür fehlt der PC-Klon im Handy-Betrieb.
- Geräteabnahme am Handy und Push der Daten — Sebastian entscheidet (USB-Debugging, kein stiller Push).
- Änderungen an EXIF-Dateien, Fotos, Gesichtern oder pCloud — nichts davon wird angefasst.
