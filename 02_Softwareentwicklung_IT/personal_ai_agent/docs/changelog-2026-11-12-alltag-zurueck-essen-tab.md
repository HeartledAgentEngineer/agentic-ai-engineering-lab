# Changelog: Alltag zurück — Essen als eigener Reiter (12.11.2026, Nacht)

**Sebastians Meldung:** „in meiner Alltagsansicht kommt jetzt immer sofort nur
noch das mit den Mahlzeiten … Bitte reset den Teil der App … und ich möchte
einen neuen Reiter … manuell Essen nachtragen, Essensplan."

## Was sich ändert

- **Die Alltagsansicht ist wieder wie vorher:** Der Mahlzeiten-Block ist aus
  dem Alltags-Blatt entfernt (Liste, „＋ Eintragen", Nachtrag-Knopf und
  Status). Der Alltag zeigt wieder nur: Eintragen, Tagesablauf, Woche, Bericht.
- **Neuer Reiter „🍽 Essen"** (eigener Tab zwischen Alltag und Sonos,
  auf schmalen Schirmen nur das Symbol): enthält die Mahlzeiten der letzten
  14 Tage, das manuelle Nachtragen (Zeit + Was) und — als „Essen nachtragen
  (Essensplan)" — die Durchsuche alter Einträge samt Übernehmen.
- Die Mahlzeiten werden jetzt **erst beim Öffnen des Essen-Reiters** geladen
  (`window.essenOeffnen`), nicht mehr beim Alltag.
- Die Bericht-Vorschau bleibt unverändert im Alltag.

## Belege

- `test_tab_leiste.js` (essen-Tab ergänzt), `test_alltag_mahlzeiten.js`
  (Essen-Reiter), `test_alltag.js`, `test_bild_anlass_sprung.js` — alle
  Prüfungen bestanden.
- Cache-Bumps `alltag.js?v=20261112G`, `app.js?v=20261112E`,
  `style.css?v=20261109G`.
