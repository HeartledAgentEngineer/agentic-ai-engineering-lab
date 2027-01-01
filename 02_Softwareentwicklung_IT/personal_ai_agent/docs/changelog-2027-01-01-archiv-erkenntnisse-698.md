# Changelog 2027-01-01 — Archiv-Erkenntnisse ableiten, bestätigen und gezielt abrufen (#698 Schritt 3 & 4)

## Anlass
Issue **#698** (Schritte 3 & 4) fordert, aus früheren KI-Gesprächen wiederkehrende Themen, Entscheidungen, Werte und Entwicklungen mit Datum und Verweis auf die Originalstelle abzuleiten, dem Eigentümer zum Bestätigen/Verwerfen vorzulegen und im Agenten nur gezielt passende, bestätigte Erkenntnisse heranzuziehen.

## Änderungen
- **Neu `backend/app/services/archiv_erkenntnisse.py`:**
  - Rein additive Tabelle `archiv_erkenntnisse` + FTS5-Index `archiv_erkenntnisse_fts` im lokalen Archiv-Index; Originale (`gespraeche`, `nachrichten`, `chunks`) bleiben unverändert.
  - `erkenntnisse_vorschlagen()`: liest strikt nur `role = 'user'` (KI-Aussagen werden nie als Nutzer-Erkenntnisse gespeichert), legt Kandidaten immer als `vorschlag` mit Datum und `{conversation_id, nachricht_ordinal}` an und protokolliert nur Zählwerte (`kosten_usd: 0.0`).
  - `erkenntnis_entscheiden()`: markiert Vorschläge als `bestaetigt` oder `verworfen` (kein hartes Löschen).
  - `erkenntnisse_auflisten()` & `passende_erkenntnisse_suchen()`: öffnen SQLite streng lesend (`mode=ro`, legen keine fehlende DB an) und liefern gezielt wenige zur Frage passende, bestätigte Erkenntnisse.
- **`backend/app/services/werkzeuge.py` & `sprach_ansage.py`:** Neues rein lesendes Werkzeug `archiv_erkenntnisse_suchen` (48 Werkzeuge).
- **`backend/app/router/archiv_wissen.py`:** Neue Endpunkte `GET /api/archiv/wissen/erkenntnisse`, `POST /api/archiv/wissen/erkenntnisse/vorschlagen` (lokale Ableitung, nur Zählwerte) und `POST /api/archiv/wissen/erkenntnisse/entscheiden` (hinter `require_api_key`).
- **Original-Zeiger:** `nachricht_ordinal` speichert exakt `nachrichten.id`, passend zu `GET /api/archiv/wissen/original`.
- **Neu `backend/tests/test_archiv_erkenntnisse.py`** (+ Zähler-Updates in `test_werkzeuge.py`, `test_daten_aendern_werkzeuge.py`, `test_archiv_verdrahtung.py`): Rein synthetische Tests für KI/Nutzer-Trennung, Original-Unveränderlichkeit, Vorschlags-/Bestätigungsfluss, gezielte FTS-Suche, Werkzeug und Router.
