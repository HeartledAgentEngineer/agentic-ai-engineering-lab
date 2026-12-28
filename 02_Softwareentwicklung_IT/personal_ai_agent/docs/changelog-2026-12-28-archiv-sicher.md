# Archiv sicher fortschreiben (#612)

Voraussetzung für die WhatsApp-Automatik (#519): Ein Abbruch oder Ausfall beschädigt den Suchindex nicht mehr.

**`backend/scripts/archiv_nachpflege.py`**
- Der Text wird in einer Transaktion mit dem normalen SQLite-Journal auf dem Speicher geschrieben. Vorher lag das Journal nur im Arbeitsspeicher (`journal_mode = MEMORY`). Der Test beendet den Prozess mitten im Schreiben: Der alte Code hinterließ einen beschädigten Index, der neue den alten Stand.
- Vektoren kommen nach dem Text, jedes Bündel wird einzeln gespeichert. Fällt der Dienst aus, bleibt der Text erhalten. Offene Nummern stehen in `meta` unter `nachpflege_offene_vektoren`, der nächste Lauf mit `--mit-vektoren` holt sie nach.
- Texte, die bewusst ohne Vektoren gespeichert wurden, schickt kein späterer Lauf nach.
- Ein zweiter Lauf wartet bis zu 60 Sekunden auf die Schreibsperre und vergleicht dann neu.
- Der Volltextindex wird nicht mehr nach jedem Lauf komplett umgeschrieben (`optimize`). Das spart Schreibarbeit am Handy, die Suche findet dasselbe.

**Archivsuche und Selbsttest** (`backend/app/services/archiv_suche.py`, `backend/app/router/selbsttest.py`)
- Nach einem Abbruch liegt neben dem Index eine Datei `-journal`. Nur lesende Verbindungen kann SQLite dann nicht öffnen. `abbruch_zurueckrollen()` lässt SQLite vorher den alten Stand herstellen, auch vor jedem Nachpflegelauf.

**`backend/scripts/archiv_index_ergaenzen.py`**
- Vorhandene Einträge werden nicht mehr überschrieben (`INSERT` statt `INSERT OR REPLACE` bei Nachrichten und Chunks).
- Hat die Nachpflege den Index schon fortgeschrieben, bricht das Werkzeug mit Exit 2 ab und verweist auf `archiv_nachpflege.py`. Beide vergeben Nummern verschieden, im Wechsel gingen sonst Einträge still verloren.

Geprüft mit `backend/tests/test_archiv_sicher_schreiben.py` und erfundenen Daten. Mit dem echten Archiv noch nicht gelaufen.
