# Changelog: Datum übertragen — Vorschläge aus den vorhandenen Daten (12.11.2026)

**Wunsch Sebastian:** Beim „📅 Datum übertragen" im Anlass soll das Datumsfeld
die **vorhandenen Aufnahmedaten als Dropdown** anbieten — und trotzdem frei
beschreibbar bleiben.

## Was neu ist

- **Hinweis-Entscheidung:** bewusst **kein `datalist`** (am Handy unzuverlässig —
  so hält es die bestehende Quiz-Konvention, geprüft in `test_erzaehlen.js`).
  Stattdessen ein **Auswahlfeld (`<select id="erzaehl-anlass-datum-wahl">`)**
  über dem Textfeld: Es bietet die im Anlass schon vorhandenen Aufnahmedaten
  (bzw. Jahre im Jahres-Modus) an; ein Tipp darauf füllt das Textfeld, das
  **frei änderbar** bleibt.
- Neue **reine Funktion** `erzaehlDatumKandidaten(bilder, modus)`:
  - `basis` → „JJJJ-MM-TT" (oder „JJJJ-MM"), `jahr` → „JJJJ",
  - Duplikate werden zusammengefasst, **jüngste zuerst**,
  - kaputte oder fehlende Werte werden nie vorgeschlagen.
- Die Liste wird **beim Öffnen** des Editors und **beim Umschalten**
  des Modus (ganzes Datum ↔ nur Jahr) neu gefüllt — höchstens 50 Einträge;
  ohne vorhandene Daten sagt das Feld „Keine vorhandenen Daten …".

## Belege

- `frontend/tests/test_erzaehlen_datum_liste.js` (neu): Kandidaten-Fälle
  (Duplikate, kaputte Werte, jüngste zuerst, Jahr-Modus) und Struktur
  (Datenliste im Blatt, Füllfunktion, freie Eingabe) — **alle grün**.
- Regression: die übrigen `test_erzaehlen_*.js` bleiben grün
  (`pytest tests/test_frontend_node.py`).

## Offen

- Handy-Abnahme (Vorschlagsliste tippen) mit Sebastian.
