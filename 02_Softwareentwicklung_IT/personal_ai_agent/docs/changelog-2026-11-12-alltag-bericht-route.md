# Changelog: Bericht-Route der App (12.11.2026)

**Teil des Freitags-PDF-Pakets (P1).** Die App kann jetzt den druckbaren
3-/7-Tagebericht direkt über die eigene Adresse ausliefern.

## Was neu ist

- `GET /api/alltag/bericht?bis=JJJJ-MM-TT&tage=3|7` — liefert den fertigen
  Bericht als HTML (`text/html`, fertig zum Anzeigen, Drucken, Speichern).
  `bis` fehlt → heute. `tage` nur 3 oder 7 (sonst 400).
- `_tag_daten(datum)` in `router/alltag.py`: die Tagesantwort (wie `GET /tag`)
  ist jetzt eine gemeinsame Funktion — Anzeige und Bericht nutzen dieselbe
  Quelle, kein Duplikat.
- Fehlerverhalten: ungültiges Datum / falsche Tage → 400 mit Klartext;
  unerwartete Lesefehler → 503 („nie 500“), Details nur ins Log.
- Berichtsinhalt kommt unverändert aus `alltag_export.bericht_html`
  (Tabellen je Tag, zwei Inline-SVG-Verläufe, Originalworte-Anhang, ehrliche
  Lücken „nicht erfasst“).

## Belege

- `backend/tests/test_alltag_bericht_route.py` (neu, erfundene Einträge):
  **5 passed** — 3-Tage-Bericht mit Inhalt (Mahlzeit, Aktivität, Datumszeile),
  7 Tage auch ohne Einträge, 400-Fälle, „ohne bis = heute“, API-Key-Schutz.
- Alltag-Suite gezielt: siehe Commit (Route teilt sich die Quelle mit `/tag`).

## Datenschutz

Route hängt in `main.py` am API-Key wie alle Alltagsrouten; Daten bleiben auf
dem Gerät (lokale JSONL), kein Fremdanbieter.
