# Changelog 07.12.2026: Karte „Heute Nacht" (Morgen-Erkenntnis 2/3, Issue #254)

## Was neu ist
Oben im Alltag-Reiter erscheint die Karte **🌙 Heute Nacht**, sobald `GET /api/alltag/morgen`
Sätze zur letzten Nacht liefert: Kernsatz mit Vergleich zum eigenen Schnitt, dazu bis zu zwei
Verknüpfungen. Sebastian sieht die Erkenntnis so ohne zu fragen.

- `frontend/index.html`: `<section id="alltag-morgen-karte">` direkt unter dem Kopf, vor der Unterreiter-Leiste.
  Sie ist anfangs `hidden` und enthält die Satzliste `#alltag-morgen-saetze` und den Knopf `#alltag-morgen-weg`.
- `frontend/alltag.js`:
  - `alltagMorgenSaetze()`: höchstens 3 Sätze; leere und Nicht-Text-Einträge fallen weg; im Leerfall `[]`.
  - `alltagMorgenWeggeklickt()` / `alltagMorgenWegklicken()`: localStorage `gp_alltag_morgen_weg` = Datum, abgesichert mit try/catch.
  - `morgenLaden()` läuft nur beim Öffnen des Reiters (`oeffnen()`), **nicht** in `aktualisieren()`. Grund: `/morgen` fragt bei
    verbundenem stats.fm die Musik-API ab, und das soll nicht nach jedem Speichern passieren (Hinweis Hermes zur Planprüfung).
  - `morgenZeichnen()` baut die Liste mit `createElement`/`textContent`, ohne `innerHTML`.
- `frontend/style.css`: `.alltag-morgen` auf Basis der Erkenntnis-Karte. Der Knopf ist ein Flex-Element, nicht absolut positioniert (Wächter `test_datenstand.js`).
- Cache-Bump `alltag.js` + `style.css` auf `?v=20261207A`.

## Keine Karte, wenn
- die letzte Nacht fehlt (`vorhanden: false`),
- keine Sätze kommen,
- ein Fehler auftritt (`_alltagHole` gibt `null`),
- die Karte für dieses Datum weggeklickt wurde.

Am nächsten Tag kommt sie wieder.

## Tests
`frontend/tests/test_alltag_morgen.js` (in `ZUORDNUNG` auf `alltag.js`), nur erfundene Sätze.
Alle 90 Frontend-Node-Tests sind grün.

## Nicht im Umfang
- Fehlerfang im Backend `morgen()`.
- Der schreibende GET.
- Das APK-Pop-up (Schritt 3, nur auf Anfrage).
