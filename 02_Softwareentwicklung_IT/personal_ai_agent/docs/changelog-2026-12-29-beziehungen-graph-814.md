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
    - **SQLite-Graph:** 8/8 Treffer (**4/4 bei 2-Hop-Fragen**), **100 % Fundstellen-Abdeckung**.
    - **Flache Wortsuche:** 5/8 Treffer (**1/4 bei 2-Hop-Fragen** — nur Teilworttreffer „fest“ in „Sommerfest“, fehlende Brücken bei den übrigen 3 Verknüpfungsfragen).
    - **Fazit:** Die vorhandenen SQLite-Tabellen in `life_archive.db` liefern messbar bessere Verknüpfungsantworten (`dauer_je_frage_ms < 250 ms`) — eine eigene Graphdatenbank ist nicht erforderlich.

## Nachtrag 2026-12-31 — Anbindung an Chat-Werkzeuge & API (Issue #814, Teil 3b)
- **`backend/app/services/beziehungen_graph.py`:** Rein lesende Helfer `graph_status_lesen()` und `graph_suchen_lesen()` (SQLite `mode=ro`, legen keine fehlende Datenbankdatei an).
- **`backend/app/services/werkzeuge.py` & `sprach_ansage.py`:** Neues rein lesendes Chat-/Sprachwerkzeug `beziehungen_graph_suchen` (47 Werkzeuge) für 1- bis 3-Hop-Abfragen mit Pflicht-Fundstellen und ehrlicher Meldung bei leerem oder fehlendem Graph.
- **`backend/app/router/archiv_wissen.py`:** Neue rein lesende Endpunkte `GET /api/archiv/wissen/graph/status` und `GET /api/archiv/wissen/graph/suchen`.
- **`backend/tests/test_beziehungen_graph.py`:** Synthetische End-to-End-Tests für die rein lesenden Helfer, das Werkzeug `beziehungen_graph_suchen` und die beiden Router-Endpunkte.

## Nachtrag 2026-12-31 — Idempotenter Import aus `beziehungen.jsonl` (Issue #814, Teil 3c)
- **`backend/app/services/beziehungen_graph.py`:** Neue Funktion `beziehungen_jsonl_importieren()` zum lokalen, idempotenten Befüllen von `graph_knoten`/`graph_kanten` aus `beziehungen.jsonl` in einer Transaktion (ohne Netz/LLM, mit `nur_bestaetigte`-Option, Fundstelle `beziehungen.jsonl:<zeile>`, fehlertolerant bei defekten Zeilen).
- **`backend/tests/test_beziehungen_graph.py`:** Synthetischer End-to-End-Test für Erstimport, Idempotenz, Fehlerzeilen, `nur_bestaetigte=True` und 2-Hop-Suche über `graph_suchen_lesen()`.
