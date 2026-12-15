# Changelog: Mahlzeiten rückwirkend nachtragen (12.11.2026)

**Wunsch Sebastian (11.11.):** „Mahlzeiten aus dem Diktat — ist es möglich,
das gerade noch rückwirkend zu machen, über alle Tage und alle Einträge?"

## Was neu ist

- `backend/app/services/alltag_mahlzeiten.py`:
  - `vorschau(...)` prüft bestehende Einträge **ohne** `essen` über denselben
    Struktur-Weg wie beim Diktat (`alltag_struktur`, Text nur maskiert raus)
    und liefert Kandidaten — **es wird nichts geschrieben**.
  - `anwenden(kandidaten)` übernimmt NUR das `essen`-Feld als **neue Fassung**
    (`alltag_speicher.korrigieren`, append-only) — nichts wird überschrieben,
    nichts gelöscht.
  - Kostenbremse: Standard 50 Einträge je Lauf, die Antwort nennt den Rest
    (`mehr_offen`).
- Route `POST /api/alltag/essen-nachlauf` `{schreiben?, grenze?}`:
  - ohne `schreiben` → **Vorschau** (Modell-Aufrufe, nur lesend),
  - mit `{"schreiben": true}` → Kandidaten übernehmen (nur auf ausdrücklichen
    Wunsch — der scharfe Lauf über echte Einträge passiert erst auf Sebastians
    Wort).
- Nie ein 500: Speicher-/Modellfehler kommen als ehrliche Meldung zurück.

## Belege

- `backend/tests/test_alltag_mahlzeiten.py`: **7 passed** (synthetisch, Fake-
  Strukturierer — kein Netz): prüft nur Einträge ohne Mahlzeit, Vorschau
  schreibt nichts, Fehler/„keine Mahlzeit" getrennt gezählt, Übernehmen legt
  neue Fassung an (append-only) und ist danach kein Kandidat mehr, Grenze +
  Rest, Route-Vorschau → Übernehmen, 400 bei kaputter Grenze.

## Offen (ehrlich)

- Der **scharfe** Lauf über Sebastians echte Einträge ist noch nicht gelaufen —
  er entscheidet, wann (Vorschau zeigt vorher, was übernommen würde).
- Bedien-Knopf in der App (Alltagsblatt) folgt mit dem Bericht-Knopf-Schritt.
