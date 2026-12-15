# Änderungsprotokoll: Einheitsnavigation — Kopfzeilen-Knöpfe entfernt, Tab-Leiste kompakter

**Datum:** 08.11.2026
**Bereich:** `02_Softwareentwicklung_IT/personal_ai_agent`
**Autor:** Hermes
**Grundlage:** Handy-Test-Feedback Sebastian (08.11.2026): „Jetzt doppelt — einmal oben die Buttons und einmal die Tabs … wir brauchen nur eins von beiden" und „wir brauchen auch einen fünften Tab".

---

## 1. Ausgangslage & Problem

1. **Doppelte Navigation:** Seit Paket 3a (5-Modul-Tab-Leiste) gab es die Navigation zweimal — die Kopfzeilen-Knöpfe 📖 `#erzaehlen-btn`, 👥 `#gruppen-btn`, 📝 `#alltag-btn` UND die Tab-Leiste darunter.
2. **5. Tab nicht sichtbar:** Auf dem Handy (~434 CSS-px breit) passten nur 4 der 5 Tabs in die Leiste — der 5. Tab (🪐 Orbit, später Leitwarte) lag rechts außerhalb des Sichtbereichs.

## 2. Design-Entscheidungen

- **Die Tab-Leiste ist die einzige Navigation.** Die drei Modul-Kopfzeilen-Knöpfe entfallen. Die übrigen Kopfzeilen-Symbole (Zahnrad/Streaming, `</>`, ↻, 🤖) sind nicht doppelt und bleiben.
- **Module exportieren ihre Öffnungsroutine** als `window.erzaehlenOeffnen` / `window.gruppenOeffnen` / `window.alltagOeffnen` (mit `typeof window`-Wächter, wie die bestehenden Exporte). `app.js` ruft sie beim Tab-Wechsel direkt auf — der frühere Umweg über einen synthetischen Klick auf den Knopf entfällt.
- **Sprachbefehle** `quiz_oeffnen` / `erzaehlen_oeffnen` / `event_oeffnen` gehen über `window.appAktiviereTab(...)` statt Knopf-Klick.
- **Tab-Leiste kompakter** (gap 6→4 px, padding 12→8 px, Schrift 0.85→0.78 rem), damit alle fünf Tabs auch auf 434-CSS-px-Displays sichtbar sind. `overflow-x: auto` bleibt als Sicherheitsnetz.

## 3. Änderungen

### Frontend

1. **`frontend/index.html`** — Kopfzeilen-Knöpfe 📖👥📝 entfernt (Kommentar dokumentiert den Entfall); Cache-Buster auf `?v=20261108B` für `style.css`, `app.js`, `erzaehlen.js`, `alltag.js`, `gruppen_quiz.js`.
2. **`frontend/app.js`** — `appAktiviereTab` ruft die Modul-Öffner direkt (`window.erzaehlenOeffnen?.()` usw.); `appAktionAusfuehren` für quiz/erzaehlen/event über `window.appAktiviereTab?.()`; die Registrierung der Kopfzeilen-Knöpfe (ehemals Punkt 5) entfällt.
3. **`frontend/erzaehlen.js` / `gruppen_quiz.js` / `alltag.js`** — statt Knopf-Listener jetzt `window.*Oeffnen`-Export in `init()` bzw. der Verdrahtung.
4. **`frontend/style.css`** — `.modul-tab-bar` / `.modul-tab-btn` kompakter (alle fünf Tabs passen auf 434 CSS-px).

### Tests (`frontend/tests/`)

5. **`test_tab_leiste.js`** — Wächter: keine Kopfzeilen-Knöpfe mehr im HTML; `app.js` ohne `*-btn`-Zugriffe; Tab-System ruft `window.*Oeffnen` auf; Laufzeittest prüft die Öffner-Aufrufe statt Knopf-Klicks; Buster-Checks auf 20261108B.
6. **`test_sprachsteuerung_frontend.js`** — `quiz_oeffnen`/`erzaehlen_oeffnen` prüfen `appAktiviereTab('gruppen'|'erzaehlen')`.
7. **`test_gruppen_liste/auswahl/wischen/zeitgrenze/personenliste/namensfelder_ui.js`, `test_bild_editor_b4.js`** — Sandbox erhält `window`-Mock; Öffnen über `oeffne()` (= `window.gruppenOeffnen()`), insgesamt 31 Knopf-Klick-Aufrufe ersetzt.
8. **`test_alltag.js`, `test_erzaehlen.js`, `test_gruppen_quiz.js`** — Kopfzeilen-Checks umgedreht („kein Knopf mehr" + Export-Prüfung); Buster auf B.

## 4. Verifikation

- `node tests/<datei>.js` für alle 12 geänderten Testdateien: exit 0.
- `backend/.venv/Scripts/python.exe -m pytest tests/test_frontend_node.py -q` (alle 70 Node-Tests des Prüfbefehls): exit 0 (Beleg im PR/Commit).
- Handy-Sichtprüfung (alle fünf Tabs sichtbar, keine Doppelung): offen — nach Pull auf `main` durch Sebastian.

## 5. Rückweg

- `git revert` des Commits. Alternativ: die drei `<button id="*-btn">`-Zeilen aus `index.html` und die Listener-Zeilen (Diff des Commits) wiederherstellen — die Module exportieren die Öffner zusätzlich, der Rückbau ist rein additiv.
