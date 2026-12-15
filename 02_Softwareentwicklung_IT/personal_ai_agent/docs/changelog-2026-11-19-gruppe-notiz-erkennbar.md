# Changelog 19.11.2026 — Oberanlass: Notiz der Ebene + erkennbare Anlassgruppe (S1)

**Aus Sebastians Zielbild (19.11.):** „nicht größer — nur als Anlassgruppe
erkennbar, und chronologisch einsortiert. Zudem neue Ebene Übersichtsansicht
(Urlaub z. B.): … Notizen zu jeder Ebene …"

Plan: `.hermes/plans/2026-11-19-uebersichts-ebenen.md` (S1–S4).

## S1 (dieser Schritt)

1. **🧩-Kennzeichen** am Kopf jeder Gruppe + **gestrichelte** Umrandung — die
   Gruppe ist als Anlassgruppe erkennbar, ohne größer zu wirken (Titel weiter
   einzeilig, Chronologie der Unteranlässe bleibt).
2. **Erinnerung zum Oberanlass** (die „Notiz der Ebene"): in der aufgeklappten
   Karte ein eigener Bereich „📝 Erinnerung zum Oberanlass" — Text antippen,
   schreiben, ✓ Speichern. Gespeichert wird append-only über dieselbe Route
   (`notiz` am Datensatz; das Feld gab es im Modell schon, jetzt ist die
   Oberfläche dafür da).

## Tests (belegt)

`frontend/tests/test_anlassgruppen.js` +5 Prüfungen (Kennzeichen, gestrichelte
Erkennbarkeit, Notizbereich, Speicherweg, Ladeeinladung);
`pytest tests/test_frontend_node.py -q` → **88 passed**.
Cache-Bumps `erzaehlen.js?v=20261119A`, `style.css?v=20261119B`.

## Nächste Schritte (Plan)

- **S2:** Übersichts-Ebene: Antippen der Gruppe → alle Bilder aller
  Unteranlässe im Raster (Zoom je Kategorie).
- **S3:** Anlassgeschichte der Gruppe (nur auf ausdrücklichen Tipp).
- **S4:** Handy-Abnahme durch Sebastian.
