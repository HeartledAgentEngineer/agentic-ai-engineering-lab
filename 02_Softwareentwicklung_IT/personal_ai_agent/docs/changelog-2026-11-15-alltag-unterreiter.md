# Alltag mit Unterreitern: Normal (Tag + Woche), Mahlzeiten, Schlaf (15.11.2026)

Sebastian: „Mahlzeiten als Unterreiter bei Alltag, bitte zusätzlich Schlaf, und
die normale Ansicht als Unterkategorie, dann jeweils Tages- und Wochenansicht."

## Was sich geändert hat

Der Alltag hat jetzt **drei Unterreiter** direkt unter der Kopfzeile:

1. **Normal** — alles wie bisher: Sprechen/Tastatur, Tagesablauf mit Blättern
   (◀ ▶), Woche, Bericht (3/7 Tage, PDF, pCloud). Tag **und** Woche bleiben
   zusammen in der normalen Ansicht.
2. **🍽 Mahlzeiten** — der bisherige eigene Essen-Reiter zieht hierher um:
   Liste der 14 Tage, ＋ Eintragen, Auswertung (je Tag, Doppelte zusammengeführt,
   Wiederholungen) und der Kalorien-Knopf. Alle Element-IDs bleiben unverändert.
3. **😴 Schlaf** (neu) — die Nächte der letzten Tage, neueste zuerst, in
   denselben Sätzen wie im Bericht (Quelle `GET /api/alltag/schlaf`, nur
   lesend), dazu die Schnitt-Zeile (Ø Schlaf, Tiefschlaf, kürzeste/längste
   Nacht). Damit sind **Tag, Woche und Schlaf** im Alltag beieinander — die
   Vorbearbeitung für den Wochenbericht.

Der **Essen-Hauptreiter ist entfernt** (er war doppelt, wenn der Inhalt im
Alltag lebt). Die Tab-Leiste hat jetzt sechs Reiter.

## Technik

- `frontend/index.html`: Unterreiter-Leiste `#alltag-ur-normal/-mahlzeiten/-schlaf`,
  drei Panels `#alltag-panel-normal/-mahlzeiten/-schlaf`; `#essen-sheet` und
  `#tab-btn-essen` entfernt.
- `frontend/alltag.js`: `unterreiterZeigen(name)` (Panels per `hidden`, aktiv-
  Markierung, lädt Mahlzeiten/Schlaf erst beim Öffnen), `schlafLaden()` (zeigt
  die fertigen Zeilen aus `text` — keine eigene Zahlenrechnung, keine
  geratenen Feldnamen), drei null-sichere `dran(…)`-Verdrahtungen;
  `window.essenOeffnen` öffnet den Alltag und springt auf „Mahlzeiten".
- `frontend/app.js`: `essen` aus den Tab-/Schließen-/Backdrop-Listen entfernt.
- `frontend/style.css`: `.alltag-unterreiter`, `.alltag-ur-btn`, `.alltag-ur-aktiv`
  (Akzentfarbe wie aktive Tabs). Cache-Bumps `alltag.js?v=20261113D`,
  `style.css?v=20261113B`, `app.js?v=20261113A`.
- `backend/tests/test_frontend_node.py`: neue Node-Testdatei eingetragen.

## Tests

- `frontend/tests/test_alltag_unterreiter.js` (neu, 18 Prüfungen): drei
  Unterreiter + drei Panels, Tag/Woche im Normal-Panel, alter Essen-Reiter restlos
  weg (Seite **und** app.js), Umschalten, Schlaf-Route, ehrlicher leerer Zustand,
  null-sichere Verdrahtung, `essenOeffnen`.
- `frontend/tests/test_alltag_mahlzeiten.js` und `test_tab_leiste.js` an die neue
  Struktur angepasst.
- `backend/tests/test_frontend_node.py`: **84 passed** (alle Node-Tests).
