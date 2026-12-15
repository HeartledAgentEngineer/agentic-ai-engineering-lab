# Changelog 2026-11-26: Morgen-Erkenntnis (1/3) Backend `GET /api/alltag/morgen` — Issue #168

## Hintergrund
Gemäß `.hermes/plans/morgen-erkenntnis.md` (Schritt 1 von 3) soll ein schneller Endpunkt zur letzten Nacht 1–3 kurze, sachliche Sätze liefern — ohne Sprachmodell, ohne Klarnamen und ohne Songtitel.

## Änderungen
- **`backend/app/services/alltag_auswertung.py`:**
  - Reine Funktion `morgen_erkenntnis(naechte, stunden, datum, *, abend_musik=None)`:
    - Gibt `vorhanden=False, saetze=[], text=""` zurück, falls für `datum` noch keine Schlafnacht vorliegt.
    - Satz 1: Vergleich der letzten Nacht gegen den eigenen Schnitt (`nacht_vergleich`, sonst Einschlaf–Aufwachzeit).
    - Bis zu 2 Verknüpfungen, nach größter Abweichung sortiert: kurze Nächte in Folge, erhöhte/niedrige Abend-Anspannung, abweichende Einschlafzeit, optionale Abendmusik (ohne Songtitel) sowie Nickerchen am Vortag.
- **`backend/app/router/alltag.py`:**
  - Neuer Endpunkt `GET /api/alltag/morgen?datum=JJJJ-MM-TT` hinter `require_api_key` inkl. fehlertoleranter Opt-in-Hilfe `_abend_musik_fuer_morgen()`.

## Tests
- Neu: `backend/tests/test_alltag_morgen.py`
