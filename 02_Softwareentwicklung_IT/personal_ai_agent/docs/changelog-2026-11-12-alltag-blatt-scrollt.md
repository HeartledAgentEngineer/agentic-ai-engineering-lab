# Changelog: Alltag-Blatt scrollt wieder — Woche, Bericht, Mahlzeiten erreichbar (12.11.2026)

**Befund (am Gerät, per ADB beim Live-Test des PDF-Exports):** Im Alltag-Blatt
lagen die Wochenübersicht, der **Bericht-Bereich (3/7 Tage)** und
„Mahlzeiten nachtragen" unterhalb der Sichtkante — der uiautomator-Dump meldete
sie mit Höhe 0, ein Antippen ihrer Koordinaten lief ins Leere.

**Grenze dieses Belegs (ehrlich):** Ob das Blatt für den Finger erreichbar war
oder nicht, ließ sich über ADB **nicht** klären: ADB-Wischgesten bewegen diese
WebView nicht (auch der Chat ließ sich per `input swipe`/`motionevent` nicht
scrollen). Der Fix ist damit eine **CSS-korrekte Härtung** (ein Flex-Kind mit
`overflow-y: auto` braucht `min-height: 0`, sonst greift das Overflow nie) —
die reale Abnahme macht Sebastian am Gerät.

**Ursache:** `.alltag-body` hat `overflow-y: auto`, ist aber Flex-Kind von
`.alltag-panel` — ohne `min-height: 0` darf ein Flex-Kind nicht unter seine
Inhaltshöhe schrumpfen, also greift das Overflow nie und das Blatt kann nicht
scrollen.

**Fix:** `.alltag-body` bekommt `min-height: 0; flex: 1 1 auto;`.

## Belege

- `frontend/tests/test_alltag_body_scroll.js` (neu, grün) prüft genau diese
  Eigenschaften; Cache-Bump `style.css?v=20261109C`.
- Gerätenachweis folgt mit dem Live-Test des PDF-Exports (Knopf erreichbar →
  Druckrahmen → PDF).

## Offen

- Andere Blätter mit `overflow-y: auto` auf denselben Flex-Fall prüfen
  (nur `.alltag-body` war der belegte Fall).
