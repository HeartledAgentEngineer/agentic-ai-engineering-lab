# Changelog 2026-11-26: Alltags-App & Wochenansicht tabellarischer und grafischer — Issue #186

## Hintergrund
Die Alltags-Oberfläche und die Wochenansicht sollten übersichtlicher, tabellarischer und grafischer werden — mit klaren Kennzahlen, sichtbaren Vergleichsbalken und besser gegliederten Tageseinträgen.

## Änderungen (`frontend/index.html`, `frontend/alltag.js`, `frontend/style.css`, Cache `v=20261126C`)
- **Wochenansicht (`wocheZeichnen` & `#alltag-woche`):**
  - 4 KPI-Karten (`#alltag-woche-kpi`) für Ø Stimmung, Ø Anspannung, Ø Schlaf und aktive Tage/Einträge.
  - Tabellarische Wochenmatrix mit Spaltenkopf (`.alltag-woche-tabelle-kopf`: Tag, Stimmung, Anspannung, Schlaf, Einträge) sowie eigenen Balken (`alltagStimmungProzent`, `alltagAnspannungProzent`, `alltagSchlafProzent`); Antippen springt über `ansichtZeigen('tag')` direkt in den Tag.
- **Schlaf-Woche (`schlafLaden` & `#alltag-schlaf-woche-balken`):**
  - Klickbare grafische Schlafdauer-Balken für die letzten Nächte mit direktem Sprung in die Tages-Schlafansicht (`schlafTagZeichnen()`).
- **Tagesablauf (`tagZeichnen`):**
  - Strukturierte Karten (`.alltag-zeile-karte`) mit Zeit-Badge (`.alltag-zeit-badge`), Stimmungs-/Anspannungs-Pills (`.alltag-wert-pill`), Essenszeile und Gefühle-Chips (`.alltag-gefuehl-chip`). Strikt ohne `innerHTML` und ohne Fremd-URLs.

## Tests
- Erweitert: `frontend/tests/test_alltag.js` (Prüfung von `alltagAnspannungProzent`, `alltagSchlafProzent`, KPI/Matrix/Schlaf-Balken-IDs & Tageskarten)
