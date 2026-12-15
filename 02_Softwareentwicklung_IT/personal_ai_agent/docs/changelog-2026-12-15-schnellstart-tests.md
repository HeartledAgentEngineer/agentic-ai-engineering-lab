# Schnellstart und Hintergrundaktualisierung testen

Der Kaltstarttest wartet auf ein Signal der simulierten Vorbereitung. Erst nach der Rückkehr des Startskripts gibt der Test die Vorbereitung frei. Das prüft die Reihenfolge mit und ohne Sicherungsauftrag. Die Ausgabe geht unter Windows weiterhin in Dateien.

Der Sperrtest veröffentlicht die Prozessnummer des Halters atomar und wartet auf eine gültige Nummer. Er prüft die Übernahme einer verwaisten Sperre und das Überspringen einer laufenden Aktualisierung.

Im Ordner `backend` mit installierten Testabhängigkeiten und Git Bash unter Windows ausführen.

```sh
python -m pytest -q tests/test_schnellstart.py
```

Die Tests nutzen simulierte Dienste. Für eine Aussage über den Start auf Android ist ein separater Gerätetest erforderlich.
