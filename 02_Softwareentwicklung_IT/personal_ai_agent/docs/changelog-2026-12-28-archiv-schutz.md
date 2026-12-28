# Älteres Archiv ersetzt keinen neueren Stand am Handy (#618)

**Vorher:** `start-termux.sh` ersetzte den Index am Handy ungeprüft durch jede Datei `archiv_index.db` im Download-Ordner. Scheiterte das Verschieben, stand das Handy ohne Index da. Die Archivsuche bevorzugte außerdem die Datei im Download-Ordner.

**Jetzt:** `backend/scripts/archiv_uebernehmen.py`
- kopiert die Datei neben den Index und prüft sie (`PRAGMA quick_check`, Aufbau),
- vergleicht den Inhalt, nicht das Dateidatum: Fehlt eine Nachricht des Handys oder ein Vektor, bleibt der Handy-Stand und die Datei liegen. Dieselbe Datei wird danach nicht bei jedem Start neu geprüft (Merker `archiv_index.db.uebernahme`),
- legt den bisherigen Index als `archiv_index_alt.db` ab. Ein älterer Rückweg mit eigenem Inhalt bleibt zusätzlich erhalten,
- wartet auf den Nachtlauf und hält ihn während Vergleich und Tausch an. Beide nehmen dafür die Sperrdatei `archiv_index.db.sperre` (`index_sperre()` in `archiv_nachpflege.py`),
- meldet nur Zahlen.

Während der Übernahme braucht das Handy Platz für eine zusätzliche Kopie plus 200 MB, sonst bleibt alles, wie es ist.

`archiv_suche.py`: Der gepflegte Index im Termux-Ordner kommt vor der Datei im Download-Ordner. Diese zählt nur, solange es noch keinen gepflegten gibt.

Geprüft mit `backend/tests/test_archiv_uebernehmen.py` und erfundenen Daten, am Handy noch nicht gelaufen.
