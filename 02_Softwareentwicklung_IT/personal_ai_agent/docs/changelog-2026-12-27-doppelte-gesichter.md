# 2026-12-27: Doppelte Gesichter prüfen und einzelne Rahmen wechseln/tauschen (Issue #563)

## Ziel
Mehrfachzuordnungen derselben Person auf einem Gruppenfoto gruppenübergreifend (auf Basis der wirksamen Einzelkorrekturen) finden und einzelne Rahmen im Vollbild-Editor gezielt der anderen Person eines gewählten Paars zuweisen oder zwei eindeutig vertauschte Namen in einem Speichervorgang tauschen.

## Änderung
- **Backend (`backend/app/services/gruppen_quiz.py`, `backend/app/router/gruppen.py`):**
  - Neue Funktion `doppelte_gesichter(name)` nutzt dieselbe korrigierte Sicht `_sicht_quellen()` / `_bild_sicht()` wie der Bild-Editor, zählt wirksame Treffer je Bild, unterscheidet getrennte Rahmen (`getrennt: True`) von überlappenden Boxen und sortiert getrennte Rahmen zuerst.
  - Neue Route `POST /api/gruppen/doppelte-gesichter` (JSON-Körper `{"name": ...}`, Name bleibt aus der URL heraus, hängt am bestehenden `gruppen.router` hinter `require_api_key`).
- **Frontend (`frontend/gruppen_quiz.js`, `frontend/app.js`, `frontend/index.html`, Cache `v=20261227A`):**
  - In der Personenansicht (`gruppen_quiz.js`): neuer Knopf „Doppelte Gesichter prüfen“ zeigt die Prüfliste mit Anzahl, Hinweis auf getrennte Rahmen vs. Überlappung, Auswahl der zweiten Person für das Sitzungs-Wechselpaar (`wechselPaar` nur im Arbeitsspeicher, nicht in URL/Storage) und Sprung ins Vollbild.
  - Im Vollbild-Editor (`app.js`): neuer Schnellwechsel-Knopf (`Wechseln zu …` bzw. `A ↔ B` bei eindeutigem 1:1-Paar; kein blinder Tausch bei Mehrdeutigkeit). Übernimmt Änderungen erst über den bestehenden `Speichern`- und Rückgängig-Weg (`rahmenPersonSetzen`).

## Verifikation
- Synthetische Backend-Tests: `backend/tests/test_doppelte_gesichter.py` (inkl. Route `POST /api/gruppen/doppelte-gesichter`), `test_gruppen_quiz.py`, `test_datenschutz_waechter.py`.
- Synthetische Frontend-Tests: `frontend/tests/test_doppelte_gesichter.js`, `test_gruppen_quiz.js`, `test_bild_editor_b4.js`, `test_quiz_rahmen_person_je_rahmen.js`, `test_sprachsteuerung_frontend.js`, `test_datenstand.js`.
