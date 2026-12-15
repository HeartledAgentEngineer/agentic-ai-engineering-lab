# Prüfkreis: kein Hängen durch zurückgelassene Hilfsprozesse (09.11.2026)

## Befund

Eine Prüfrunde hing am 09.11. über 27 Minuten, obwohl die Zeitgrenze 20 Minuten betrug. Der Codex-Versuch endete sofort
(Limit), ließ aber einen Hilfsprozess zurück. Dieser hatte die Ausgabe-Pipes geerbt, `subprocess.run` wartete auf
deren Ende und kam auch nach der Zeitgrenze nicht zurück. Der Hermes-Ersatz startete deshalb nie.

## Änderung

`starte` in `tools/pruefkreis/pruefkreis.py` schreibt die Ausgabe in temporäre Dateien statt in Pipes und wartet nur noch
auf den Prüfer selbst. Bei Zeitüberschreitung beendet `_baum_beenden` den Prüfer samt Unterprozessen, unter Windows mit
`taskkill /T`, unter Linux über eine eigene Prozessgruppe (`start_new_session`, `os.killpg`). Rückgabewerte und Fehlerfälle bleiben gleich.

## Prüfung

`backend/tests/test_pruefkreis.py`: 2 neue Tests stellen beide Fälle mit einem echten Hilfsprozess nach. Vor der Änderung
rot, danach grün. Ein dritter prüft, dass der Hilfsprozess nach der Zeitgrenze beendet ist (unter Windows grün; ein
Vorher-Rot war hier nur unter Linux zu erwarten und ist nicht lokal belegt). Gesamte Datei 99 passed, Exit 0.
