# Changelog: Bericht als PDF — der Agent macht es selbst aufs Handy (12.11.2026)

**Auftrag (Sebastian, wörtlich):** „pdf export soll der agent selbst machen
aufs handy" — für den Termin am Freitag, ohne PC.

## Was neu ist

- **Bericht-Knopf in der App (3 / 7 Tage)** → der Bericht (fertiges HTML vom
  eigenen Server) geht an die neue App-Brücke `HeyAgentAlltag.berichtDrucken`.
- Die App lädt ihn in eine **Offscreen-WebView** und öffnet **Androids
  Druckrahmen**: dort „In Dateien speichern" wählen → **PDF liegt in Downloads**;
  oder direkt einen Drucker wählen. Kein PC, kein Umweg.
- **Außerhalb der App** (PC-Browser) bleibt der bisherige Weg: neues Fenster
  bzw. Download der HTML-Datei — dafür gibt es jetzt einen klaren Rückfall.
- Druckname ohne die `.html`-Endung (Android hängt beim PDF-Speichern selbst
  `.pdf` an), damit die PDF-Datei sauber `alltagsbericht-7-tage-….pdf` heisst.
  Sicher: nur `A-Z a-z 0-9 . _ -`, max. 80 Zeichen, Standard
  „Alltagsprotokoll" (reine Logik `BerichtDruck.kt`, JUnit-getestet).

## Belege

- Kotlin: `BerichtDruck.kt` + `BerichtDruckTest.kt` (4 Tests);
  Einbau in `MainActivity` (`AlltagBruecke.berichtDrucken`, Offscreen-WebView,
  Aufräumen in `onDestroy`).
- Frontend: `frontend/tests/test_alltag_bericht_druck.js` (neu, grün),
  `test_alltag.js` (Kriterium auf die neue Kette gezogen, grün),
  `test_alltag_robust.js` grün; `pytest -k 'alltag or sonos'` 4 passed.
- App 0.7-bericht-pdf; Installation + Live-Test am Gerät per ADB.

## Offen

- Reale Abnahme: Bericht in der App öffnen → Druckrahmen → „In Dateien
  speichern" → PDF in Downloads (wird am Gerät geprüft).
