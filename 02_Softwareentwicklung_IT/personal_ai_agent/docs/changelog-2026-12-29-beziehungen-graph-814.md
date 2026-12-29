# Changelog 2026-12-29 — Beziehungen-Graph in SQLite & Messung (Issue #814, Teil 3)

## Anlass
Teil 3 von **#814** fordert: prüfen, ob Verbindungen zwischen Personen, Orten, Ereignissen und Themen bessere Antworten bringen, gemessen an einer Fragenliste — zuerst als Tabellen in der vorhandenen SQLite-Datenbank (Knoten, Kanten, Fundstelle) statt einer eigenen Graphdatenbank.

## Änderungen
- **`backend/app/db/life_archive.py`:**
  - Zwei neue Tabellen in `SCHEMA_SQL` (`CREATE TABLE IF NOT EXISTS`, abwärtskompatibel):
    - `graph_knoten(id, typ, name, norm_name, erstellt_am)` für `person`, `ort`, `ereignis`, `thema`.
    - `graph_kanten(id, von_id, zu_id, relation, fundstelle, zeit, ueberholt, erstellt_am)` mit Pflicht-Fundstelle und verlustfreiem `ueberholt`-Flag.
- **Neu `backend/app/services/beziehungen_graph.py`:**
  - `BeziehungenGraph`: idempotentes Anlegen (`knoten_sichern`, `kante_hinzufuegen`), `kante_ueberholen()`, 1-/2-Hop-BFS (`nachbarn`, `frage_beantworten`) ohne externe Bibliothek (reines `sqlite3`).
  - `messen_gegen_wortsuche()`: reproduzierbare Messung zwischen flacher Wortsuche und SQLite-Graph auf derselben Fragenliste (Trefferquote, 2-Hop-Vergleich, Fundstellen-Abdeckung, Laufzeit).
- **Neu `backend/tests/test_beziehungen_graph.py`:**
  - Rein synthetische Testdaten (erfundene Personen, Orte, Ereignisse, Themen in `tmp_path`).
  - Messergebnis über 8 synthetische Fragen (3× 1-Hop, 4× 2-Hop, 1× Negativfrage):
    - **SQLite-Graph:** 8/8 Treffer (**4/4 bei 2-Hop-Fragen**), **100 % Fundstellen-Abdeckung**, Antwortzeit im einstelligen Millisekundenbereich.
    - **Flache Wortsuche:** findet 1-Hop-Fakten, scheitert aber bei 2-Hop-Verknüpfungen über gemeinsame Ereignisse/Orte.
    - **Fazit:** Die vorhandenen SQLite-Tabellen in `life_archive.db` liefern messbar bessere Verknüpfungsantworten bei minimaler Latenz — eine eigene Graphdatenbank ist nicht erforderlich.
