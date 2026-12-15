# Changelog: Anlassgruppen Schritt 1 (12.11.2026)

**Sebastians Wunsch (11.11.):** „die sollen alle in eine Anlassgruppe und darin
nach Tagen sortiert, sodass ich zum ganzen Anlass (Urlaub) und zu jedem Tag
(Untergruppe im Anlass) Erinnerungen speichern kann." (Plan:
`.hermes/plans/2026-11-11-anlassgruppen-mit-tagen.md`)

## Schritt 1 — Datenmodell + Endpunkte

- Neu `backend/app/services/anlassgruppen.py`: speichert Handy-eigen als
  `anlassgruppen.jsonl` **neben den Geschichten** (gleicher Ordner wie
  `anlass_umbenennung.jsonl`, Rückweg inklusive). **Append-only:** jede Änderung
  ist eine neue Zeile, die neueste Fassung je `gruppe_id` gewinnt — nichts wird
  überschrieben.
- Felder je Gruppe: `gruppe_id` (G-…), `titel`, `kennungen` (gebündelte
  Anlässe), `tage` (Datum + Titel, sortiert, ohne Datum ans Ende), `notiz`,
  `zeit`. Validierung mit deutschen Klartext-Fehlern (`GruppenFehler`).
- **Endpunkte:** `GET /api/erzaehlen/anlassgruppen` (Liste mit Anzahl und
  Tagen) und `POST /api/erzaehlen/anlassgruppen` (anlegen ohne `gruppe_id`,
  ändern mit; 400 mit Begründung; nie 500).

## Belege

- Neu `backend/tests/test_anlassgruppen.py`: 9 Tests (anlegen/lesen, Änderung
  gewinnt + Append-only-Beweis über die Zeilenzahl, Tag-Sortierung, Dedupe,
  leerer Titel/ohne Kennung/kaputtes Datum/unbekannte Gruppe = Fehler,
  defekte Zeile stört nicht).
- Routen-Tests in `test_alltag_schlafbloecke_anschluss.py` (eigene Mini-App mit
  dem Erzählen-Router): 48 passed in der Gruppe.

**Nächste Schritte (Plan):** 2. Anlass-Liste zeigt Gruppen aufklappbar (UI) —
3. Tages-Ansicht mit Bildern + Erinnerungsfeld je Ebene — 4. Rückweg +
Verschieben-Button — 5. Handy-Abnahme.
