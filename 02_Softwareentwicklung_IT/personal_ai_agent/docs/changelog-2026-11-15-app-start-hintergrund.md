# Changelog 15.11.2026 — App-Start: sofort aufnehmen, Abgleich im Hintergrund

**Auslöser (Sebastian, 15.11. abends):** „Die automatische Synchronisation mit
der Uhr findet nicht statt beim Start. Das Backend dauert mega lange — 20, 30
Sekunden, bis wir irgendwas machen können. Ich will eigentlich sofort was
machen, sofort Daten aufnehmen, und das Update kann man ja später noch kurz
laden."

## Was geändert ist

1. **Schnellere Erkennung des Backends** (`BackendStartLogik`): `/health` je
   Aufruf mit 800 ms statt 2 s Zeitlimit; Warte-Takt 500 ms statt 2 s. Das
   Startgefühl hing auch an diesem groben Raster — jetzt wird derselbe
   Server-Start Sekunden früher als „bereit" erkannt.
2. **Der Mi-Fitness-Abgleich unterbricht nicht mehr** (`MainActivity`,
   `MiFitnessAutomatik`):
   - Der Wechsel zu Mi Fitness kommt nicht mehr direkt nach dem Laden, sondern
     über ein **5-s-Raster (max. 60 s)** — er verschiebt sich, bis Sebastian
     nicht mehr tippt/aufnimmt.
   - **Während einer Aufnahme nie:** Die Seite meldet über die Brücke
     `HeyAgentAlltag.beschaeftigt(true/false)` (in `alltag.js` zentral in
     `aufnahmeStarten`/`aufnahmeFreigeben`), die App merkt sich das und
     überspringt den Wechsel. Erst aufnehmen, der Abgleich kommt später.
   - **8 s Bedienruhe:** Nach jeder Berührung der Seite (Touch-Listener) wird
     nicht gewechselt (`BEDIENRUHE_MS`).
   - Vor dem Wechsel zeigt die App den Toast „Uhr wird abgeglichen — Mi Fitness
     wird kurz geöffnet." (keine Überraschung mehr).
3. **Reine Regeln, JUnit-getestet** (`MiFitnessAutomatikTest` +4 Fälle:
   Aufnahme nie, Bedienruhe, danach wieder, ohne Berührung nur Mindestabstand;
   `BackendStartLogikTest` auf die neuen Vorgabewerte gezogen — der bestehende
   Test belegt den 1 s früheren Erkennungszeitpunkt).
4. **Neu:** `frontend/tests/test_alltag_beschaeftigt.js` (Brücke null-sicher,
   true/false-Meldung), Eintrag in `test_frontend_node.py`.
   Cache-Bump `alltag.js?v=20261113K`.

**Nicht geändert:** Der stille git-pull + die Übernahmen im Hintergrund
(`stillerAnstoss`) und der 🔄-Knopf bleiben wie sie sind — der Abgleich lief
nie blockierend, das Warten kam vom Server-Start und vom groben Prüf-Takt.

## Offen (ehrlich)

- **Echte Startzeit am Gerät messen** (das Log „Backend-Start: bereit=… dauer=…
  ms") braucht das angesteckte Handy.
- **Hinweis „es gibt ein Update"** (Sebastians „wenn es sagt: ey, es gibt ein
  Update") ist noch nicht gebaut — heute läuft der stille Stand-Abgleich ohne
  eigene Meldung.
- **Dauerhaft nahezu sofort** wird der Start erst, wenn **Termux von der
  Akku-Optimierung ausgenommen** ist (Sitzung überlebt — dann entfällt der
  Server-Neustart). Steht in `android/README.md`.

## Belege

- `./gradlew :app:testDebugUnitTest` — **BUILD SUCCESSFUL** (alle Kotlin-Tests,
  15.11.2026), darunter die 3 betroffenen Klassen.
- `pytest tests/test_frontend_node.py -q` — **87 passed** (inkl. des neuen
  `test_alltag_beschaeftigt.js`).
