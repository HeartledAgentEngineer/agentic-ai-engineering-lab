# Changelog: Chat-Sprachaufnahme Phantom-Blättern beheben & Sprachbefehl-Filter schärfen

**Datum:** 2026-11-08 · **Komponente:** `personal_ai_agent` (Backend & Frontend)

---

## Kontext & Motivation
Bei der regulären Sprachaufnahme im Chat (Klick auf Mikrofon-Symbol) kam es vereinzelt vor, dass die Aufnahme sofort nach dem Sprechen abbrach, das Mikrofon kurz gelb aufblinkte und der gesprochene Text weder im Chat noch im Eingabefeld erschien.
Ursache war ein "Phantom-Blättern" in der Sprachbefehlserkennung: Wörter wie "vor" (z. B. "vor drei Tagen") oder "weiter" wurden vom Backend als Navigationsbefehl (`blaettern`) interpretiert. Da das Erzählen-Sheet im Frontend geschlossen war, schlug das UI-Blättern zwar stillschweigend fehl, die JavaScript-Funktion `appSprachbefehlAusfuehren` meldete jedoch `true` zurück. Dadurch ging `sendAudioForTranscription` davon aus, ein Befehl sei erfolgreich verarbeitet worden, und verwarf das gesamte Diktat.

---

## Änderungen

### 1. Backend: Schärfung der Sprachbefehle (`backend/app/services/sprachbefehl_service.py`)
- **`blaettern` (Z. 106–136):**
  - Isolierte Präpositionen wie "vor" oder Satzteile wie "wir haben noch viel vor", "vor drei Tagen" lösen kein Blättern mehr aus.
  - Erfordert nun zwingend Navigationsverben (`blättern`, `gehen`, `springen`, `schalten`), Nomen mit Richtung (`vorheriges/nächstes Bild/Foto/Seite`), Mengenangaben mit Zählung (`3 Bilder zurück`) oder exakt isolierte Einzelbefehle (`weiter`, `zurück`, `rückwärts`).
- **`notiz_hinzufuegen` (Z. 157–173):**
  - Erfordert Handlungsverben (`hinzufügen`, `anfügen`, `ergänzen`, `erstellen`, `notieren`, `aufnehmen`) oder Prefix `^notiz:`.
  - Bei leerem Notizinhalt wird `None` zurückgegeben.
  - Das Verb `speichern` wurde entfernt, sodass "Notiz speichern" sauber an die Speichern-Regel (Z. 191–197) durchfällt.
- **`analysiere_sprachbefehl` (Z. 216–226):**
  - Ganzsatz-Vorrang für Notizen: Notizen mit Bindewörtern ("und") werden nicht mehr mitten im Satz zerschnitten.

### 2. Backend-Tests: Schärfung & Randfälle (`backend/tests/test_sprachbefehle.py`)
- 5 neue Tests ergänzt (Z. 82–115):
  - `test_alltagssaetze_kein_blaettern_befehl`
  - `test_notiz_erwaehnung_kein_befehl`
  - `test_fliesztext_mit_und_kein_befehl`
  - `test_notiz_mit_und_im_text`
  - `test_notiz_speichern_ist_speichern_befehl`

### 3. Frontend: Ausführungsprüfung & Diktat-Fallback (`frontend/app.js`)
- **`appSprachbefehlAusfuehren` (Z. 8641–8676):**
  - Trackt über `mindestensEineAusgefuehrt`, ob tatsächlich mindestens eine Aktion ausgeführt werden konnte.
  - Liefert `false` zurück, wenn alle Aktionen fehlschlugen oder das Ziel-Sheet geschlossen war.
  - Dadurch leitet `sendAudioForTranscription` (Z. 8592) den transkribierten Text regulär in das Chat-Eingabefeld weiter.
- **`appAktionAusfuehren` (Z. 8678–8791):**
  - Liefert booleschen Erfolgsstatus.
  - `blaettern` (Z. 8710–8721): Prüft Sichtbarkeit des `erzaehlen-sheet` (gibt `false` zurück, wenn geschlossen).
  - `notiz_hinzufuegen` (Z. 8748–8768): Schreibt nur bei offenem Sheet in die Erzählen-Notizen, sonst in das Chat-Eingabefeld.

### 4. Frontend-Tests & Cache-Busting (`frontend/tests/test_sprachsteuerung_frontend.js`, `frontend/index.html`)
- Testsuite erweitert um Prüfungen für geschlossenes Sheet und Rückgabewerte.
- Cache-Buster in `index.html:888` auf `app.js?v=20261107D` angehoben.

---

## Verifikation
- **Backend Unit-Tests:**
  - `pytest tests/test_sprachbefehle.py`: 15 passed in 5.08s (Exit-Code 0).
  - `pytest tests/test_sprache_endpunkt.py`: 12 passed in 23.29s (Exit-Code 0).
  - Gesamt: 27/27 Tests im Projekt-venv bestanden.
- **Frontend Unit-Tests:**
  - `node frontend/tests/test_sprachsteuerung_frontend.js`: Alle 5 Abschnitte bestanden (Exit-Code 0).
  - `node frontend/tests/test_sprachaufnahme.js frontend/app.js`: 31 von 31 Prüfungen bestanden (Exit-Code 0).
  - `node frontend/tests/test_erzaehlen.js`: Alle 14 Abschnitte bestanden (Exit-Code 0).
- **Gate-Prüfung:**
  - `tools/gate/tor.py`: 15 von 15 Gates bestanden in 12.92s (Exit-Code 0).
- **Prüfkreis:**
  - Planprüfung: `URTEIL: FREI` in Runde 5 (Kosten: 0.0120 USD).
  - Ergebnisprüfung: `URTEIL: FREI` in Runde 4 (Kosten: 0.0154 USD).
