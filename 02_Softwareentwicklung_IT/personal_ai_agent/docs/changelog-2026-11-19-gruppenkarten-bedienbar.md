# Changelog 19.11.2026 — Oberanlass-Karten bleiben bedienbar (Issue #121)

**Auslöser:** Issue #121 „Anlass-Ansicht unbedienbar nach Zuordnen mehrerer
Anlässe zu einem Oberanlass" — nachträglich zugeordnete Anlässe (z. B.
„Lena, Jacob & Sebastian September 2003") ließen die Karten unförmig wachsen,
die Ansicht war nicht mehr bedienbar.

## Was geändert ist

- **Unteranlass-Titel einzeilig mit Ellipsis** (`.erzaehl-gruppe-kind > span`:
  `min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap`)
  — lange Mini-Titel sprengen die Kartenzeile nicht mehr.
- **Karte und Sektion begrenzen sich auf die Spaltenbreite**
  (`.erzaehl-gruppe { max-width: 100%; box-sizing: border-box; }`,
  `.erzaehl-gruppen { max-width: 100%; overflow-x: hidden; }`).
Cache-Bump `style.css?v=20261119A`.

**Nicht geändert:** das Datenmodell (Gruppen bleiben append-only, nichts an den
Zuordnungen angefasst).

## Tests (belegt)

`frontend/tests/test_anlassgruppen.js` +4 Prüfungen genau für diese Regeln;
Lauf: `pytest tests/test_frontend_node.py -q` → **88 passed**.

## Offen

Die genaue Live-Ansicht am Gerät (Screenshot oder Kabel) — das Issue bat um
einen Beleg; die Bitte steht als Issue-Kommentar.
