# Gesprächs-Zusammenhang & 20-Fragen-Messung (#698, Schritt 1 & 2)

## Was neu ist
- **Additive Zusammenhangs-Tabelle (`backend/app/services/archiv_zusammenhang.py`):**
  - `zusammenhaenge_aufbauen()` legt `gespraech_zusammenhang` (`conversation_id`, `thema`, `kurzfassung`, `von`, `bis`, `stand`) samt FTS5-Index `gespraech_zusammenhang_fts` an, ohne die Originaltabellen (`gespraeche`, `nachrichten`, `chunks`) zu verändern.
  - Strenge Trennung von Nutzer- und KI-Aussagen (`Nutzer: … | KI: …`), deterministisch ohne LLM und ohne Netz.
  - `trefferquote_messen()` misst die Trefferquote **vorher** (`mit_zusammenhang=False`) gegen **nachher** (`mit_zusammenhang=True`) und gibt nur aggregierte Kennzahlen aus (keine Fragetexte im Protokoll).
- **Einbindung in die Archivsuche (`backend/app/services/archiv_suche.py`):**
  - `volltext_suche()` durchsucht bei vorhandenem `gespraech_zusammenhang` zusätzlich Thema & Kurzfassung (`gespraech_zusammenhang_fts`) und wertet Treffer im Gesprächszusammenhang.
  - `hybrid()` hängt an jede Fundstelle `zusammenhang: {thema, kurzfassung, zeitraum}` an. Ohne die Tabelle bleibt das bisherige Verhalten unverändert.
- **Tests (ausschließlich synthetisch):** `backend/tests/test_archiv_zusammenhang.py` (20 erfundene KI-Gespräche & Fragen in `tmp_path`, Messung vorher **11/20 [55 %]** vs. nachher **20/20 [100 %, +9 Treffer]**, Original-Unveränderlichkeit, Nutzer/KI-Trennung).

## Kostenvorschau für Schritt 3

Der Aufruf ohne Schalter trennt die Kosten der Fragenliste von den lokal erzeugten Kurzfassungen und einer Modellrechnung für spätere Erkenntnisse. Er fragt den Preiskatalog ab und sendet keine Gesprächsausschnitte. Pro Gespräch zählt jeder angefangene Block von 12.000 Zeichen. Die Prognose verwendet den vorhandenen Sicherheitsfaktor und zeigt die Eingabe- und Ausgabepreise an. Die Summe enthält keine Einbettungskosten und ist keine verbindliche Obergrenze. Der Aufruf erzeugt keine Erkenntnisse und ändert kein Budget.
