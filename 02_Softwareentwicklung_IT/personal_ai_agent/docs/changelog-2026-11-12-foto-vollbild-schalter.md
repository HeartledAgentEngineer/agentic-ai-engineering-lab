# Changelog: Foto-Vollbild — Schalter, Griff, wegklickbare Vergrößerung (12.11.2026)

Aus Sebastians Auswahl (12.11., mit Zusatz): drei Schalter, die Gesichts-
Vergrößerung wegklickbar, Datum ohne Kollision. Das **Wischen zum nächsten
Bild** (Anlass/Person-Kontext) folgt als eigenes Paket.

## Was neu ist (alles nur Anzeige — keine Daten werden angefasst)

1. **„🟩 Kästen"-Schalter** in der Werkzeugleiste: blendet alle Gesichts-Rahmen
   aus/ein (Klasse `kaesten-aus` am Overlay + CSS-Regel). Die Rahmen-Daten
   bleiben unberührt — es ist ein reiner Sichtbarkeits-Schalter.
2. **„📝 Beschreibung"-Schalter**: klappt den Beschreibungs-Kasten komplett
   weg und wieder her (erscheint nur, wenn es einen Kasten gibt).
3. **Griff „↕"** an der Werkzeugleiste: mit dem Finger nach oben/unten
   schieben; die Position wird gemerkt (`vollbild_leiste_unten`) und gilt beim
   nächsten Öffnen wieder. Gesten blockieren den Browser nicht (`touch-action`).
4. **Gesichts-Vergrößerung oben links wegklickbar**: Antippen versteckt sie —
   beim nächsten Antippen eines Gesichts-Kästchens erscheint sie wieder
   (genau Sebastians Beschreibung).
5. **Datum-Badge korrigiert**: lag nach dem Einbau oben links — dort sitzt die
   Gesichts-Vergrößerung. Jetzt oben rechts, links neben dem ✕.

## Belege

- `frontend/tests/test_vollbild_schalter.js` (neu): alle Prüfungen bestanden
  (Schalter, CSS-Regel, Griff + Merker, Wegklicken + Wiederanzeigen, Datum
  ohne Kollision, „Daten bleiben unberührt").
- Regression: `test_vollbild_zoom.js`, `test_vollbild_marke.js`,
  `test_bild_editor_b4.js` (142 Prüfungen), `test_bild_editor_b5_privat.js`,
  `test_bild_vollbild_datum.js` — alle grün; `node --check` sauber.
- Cache-Bump `app.js?v=20261112A`.

## Offen

- **Wischen zum nächsten Bild** (Anlass ODER Person, merkt den Kontext, endet
  als Schleife) — nächstes Paket.
- Handy-Abnahme durch Sebastian.

## Abend-Nachtrag (12.11., Sebastians Handy-Test)

Sebastian testete am Abend am Handy (Screenshot): Zwei Dinge waren verwirrend,
eins fehlte:

- **„Beschreibung" stand doppelt** in der Werkzeugleiste (mein Sichtbarkeits-
  Schalter + der vorhandene Editor-Knopf — „das ist irgendwie das Gleiche, aber
  auch nicht das Gleiche"). **Jetzt EIN Konzept:** Der Schalter ist weg; der
  **Kasten klappt sich selbst** ein und aus (▾/▸ im Kasten-Kopf neben
  „Vorlesen"). In der Leiste bleibt nur der eine vorhandene Knopf.
- **Die Vergrößerung verdeckte den Beschreibungstext** (sie sitzt oben links
  über dem Kasten). Sie hat jetzt ein **kleines ✕ oben rechts**; der nächste
  Klick auf ein Gesichts-Kästchen zeigt sie wieder. (Das frühere
  „Ganze-Box-Antippen" ist entfernt — kein versehentliches Zuklappen mehr.)
- Cache-Bump `app.js?v=20261112B`; `test_vollbild_schalter.js` prüft die neuen
  Wege (✕ vorhanden, Kasten-Klapper, kein Doppel-Knopf) — alle grün.
