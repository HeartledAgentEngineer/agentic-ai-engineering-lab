# Vor dem Commit nur ein Kurztest (28.12.2026, Issue #666)

Bisher ließ das Prüftor bei zentralen Dateien (`config`, `main`, `models`, `sicherheit`) alle rund 7.600 Tests lokal laufen. Auf dem ausgelasteten PC dauerte das bis zu zwei Stunden, und Tests mit Zeitgrenze wurden rot, obwohl sie einzeln bestehen.

**Jetzt** (`tools/gate/tor.py`)
- Immer dabei: `tests/test_grundtest.py`. Er lädt die ganze App, prüft `/health` und baut alle Datenmodelle auf.
- Dazu geänderte Testdateien und die gleichnamigen Tests geänderter Module.
- Skripte, Werkzeuge und Termux-Skripte finden ihre Tests darüber, dass der Test sie nennt. Vorher lief dafür alles.
- Eine unbekannte Datei fügt den Grundtest hinzu. Vorher ging sie neben einer bekannten still verloren.
- Reine Dokumentation: nur `tests/test_tor.py`.
- Ohne Änderung im Projekt, mit `--alle` oder `TOR_ALLE=1` läuft weiter alles.

**Die volle Suite** läuft bei jedem Pull Request auf GitHub (`.github/workflows/`, Pflicht-Check „Personal AI Agent ok“). Ohne sie ist kein Merge möglich.

**Grenzen:** Ein Fehler außerhalb der ausgewählten Tests fällt erst auf GitHub auf. Eine feste Zeitgrenze gibt es nicht; wie lange der Kurztest dauert, hängt von der Auswahl und der Last am PC ab. Die Tests mit knappen Zeitgrenzen selbst sind unverändert.
