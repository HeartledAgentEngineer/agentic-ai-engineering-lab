# Changelog: Alltagsprotokoll Schlaf-Grafik (Hypnogramm & Phasen-Kacheln)

**Datum:** 2026-11-07 · **Komponente:** `personal_ai_agent` (Backend & Frontend)

---

## Kontext & Motivation
Bisher wurden Schlafblöcke im Alltagsprotokoll als reine Textzeile dargestellt (z. B. Einschlaf- und Aufwachzeit, Gesamtschlafdauer, Minutenwerte je Phase). Für eine intuitive und schnelle Erfassung des nächtlichen Verlaufs — analog zu modernen Wearables und Gesundheits-Apps (Apple Health, Garmin, Whoop, Fitbit) — soll der Schlaf grafisch aufbereitet werden: mit einem horizontalen Hypnogramm (Zeitstrahl) und kompakten Kacheln für die einzelnen Schlafstadien.

---

## Änderungen

### 1. Backend: Chronologische Phasenliste, Segmentnormalisierung und `phasen_summe` (`alltag_rechnen.py`)
- In `schlafbloecke(naechte)`:
  - **Lückenlose Phasen-Segmentliste (`phasen`):** Sammelt alle Segmente chronologisch von Beginn bis Ende des Blocks (`sum(p["minuten"]) == dauer_min`).
    - Reguläre Lücken zwischen Sitzungen (`luecke_min >= WACH_MIN_MIN`): `stufe: "wach"`, `art: "luecke"`, `minuten: luecke_min`, `quelle_wechselt: bool`.
    - Kleinstlücken zwischen Sitzungen (`0 < luecke_min < WACH_MIN_MIN`): `stufe: "luecke"`, `art: "kleinstluecke"`, `minuten: luecke_min` (Bestandsfelder `wach_min == 0` bleiben unberührt).
    - Normalisierung der Stufen bei granularen Phasen: `aus_dem_bett` wird zu `stufe: "wach"`, `unbekannt` und `schlafend` zu `stufe: "schlafend"`.
    - Sitzungen ohne Phasenaufzeichnung (`phasen_bekannt == False`): Werden als ein zusammenhängendes Segment `stufe: "schlafend"`, `art: "abschnitt"`, `minuten: dauer` erfasst.
  - **Eindeutiger Block-Schlüssel (`key`):** `f"{nacht_zum}_{block_beginn.strftime('%H%M')}_{block_ende.strftime('%H%M')}"`.
  - **Phasen-Summe (`phasen_summe`):** Exakte Summe der differenzierten Schlafstadien (`tief_min + rem_min + leicht_min`), bildet die 100%-Referenz für die Kachel-Prozentwerte.
  - Abwärtskompatibilität: Alle bestehenden Felder (`schlaf_min`, `rem_min`, `tief_min`, `leicht_min`, `wach_min`, `wach_min_lueckenhaft`, `ohne_phase_min`, `wachphasen`, `abschnitte`, `text`) bleiben 100 % unverändert.

### 2. Frontend: Interaktives Hypnogramm & Phasen-Kacheln (`alltag.js`, `style.css`, `index.html`)
- **Zustandsverwaltung in `alltag.js`:**
  - `zustand.offeneGrafikNacht = null` speichert den aktuell aufgeklappten Schlafblock-Key.
- **Komponente `alltagSchlafGrafik(block)`:**
  - Reine DOM-Erzeugung ohne externe Bibliotheken (`document.createElement`, kein `innerHTML`).
  - `.alltag-schlaf-grafik`: Container mit Kopfzeile (Schlafdauer & Zeitspanne).
  - `.alltag-schlaf-timeline`: Horizontaler Phasenbalken (`display: flex`) mit proportionaler Breite (`width = (p.minuten / dauer_min * 100)%`).
  - Farbklassen je Stufe: `.alltag-phase-tief` (`#1c7ed6`), `.alltag-phase-rem` (`#845ef7`), `.alltag-phase-leicht` (`#339af0`), `.alltag-phase-wach` (`#fa5252`), `.alltag-phase-schlafend` (`#868e96`), `.alltag-phase-luecke` (`#adb5bd`).
  - `.alltag-schlaf-achse`: Start- und Endzeitbeschriftung unter dem Balken.
  - `.alltag-schlaf-kacheln`:
    - Bei bekannten Phasen (`phasen_bekannt == True`): 4 Kacheln (Tiefschlaf, REM-Schlaf, Leichtschlaf mit % von `phasen_summe`; Wachzeit mit Anzahl und Hinweisen auf unvollständige Quellenwechsel).
    - Bei fehlenden Phasen (`phasen_bekannt == False`): 2 Kacheln (Gesamtschlaf, Wachzeit mit Hinweis „keine Phasenaufzeichnung").
- **Akkordeon/Toggle in `tagZeichnen`:**
  - An jeder Schlafzeile (`li.alltag-zeile-uhr`) befindet sich ein Aktionsknopf (`📊 Grafik` / `▲ Verbergen`), der die Grafik direkt unter der Zeile einhängt.
- **Cache-Busting in `index.html`:**
  - Bumps auf `style.css?v=20261107B` und `alltag.js?v=20261107C`.

---

## Verifikation
- **Backend-Tests:** `test_alltag_schlafbloecke_anschluss.py`: 18 von 18 Tests bestanden (inkl. `test_schlaf_grafik_phasen_key_und_summen`, `test_schlaf_grafik_mehrere_sitzungen_mit_luecken`, `test_schlaf_grafik_fallback_ohne_phasen` und Kleinstlücken).
- **Frontend-Tests:** `test_alltag.js`: Alle Prüfungen bestanden (inkl. Abschnitt 11 mit 31 Prüfungen für DOM-Erzeugung, Segmente, Kacheln, Breiten, Stile, Cache-Bumps und kein `innerHTML`).
- **Gate-Prüflauf (`tor.py`):** `tools/gate/tor.py tests/test_alltag_schlafbloecke_anschluss.py tests/test_frontend_node.py` mit 87 bestandenen Tests und Exit-Code 0 abgeschlossen.
