# Changelog 16.11.2026 – Prüfkreis-Test: Zeitgrenze unter Last

## Was war
`tests/test_pruefkreis.py::test_zeitgrenze_beendet_auch_den_hilfsprozess` schlug in der
ganzen Testreihe (`-n auto`) gelegentlich mit `FileNotFoundError` auf die PID-Datei fehl.
Einzeln liefen alle Tests der Datei grün (99 von 99).

## Ursache
Der Test gab dem Prüfling nur 2 Sekunden. In dieser Zeit muss Python starten, einen
Kindprozess anlegen und dessen PID in eine Datei schreiben. Unter Volllast (alle Kerne
mit Tests belegt, dazu eine parallele Hermes-Prüfung) reichte das nicht. Die Zeitgrenze
griff, bevor die Datei existierte. Der Fehler lag also im Testaufbau, nicht im Prüfkreis.

## Änderung
- Zeitgrenze im Test von 2 auf 8 Sekunden.
- Der Prüfling schläft weiterhin 30 Sekunden. Die Zeitgrenze greift also sicher, und
  geprüft wird dasselbe: Nach Ablauf darf kein Hilfsprozess weiterlaufen.
- Kein Produktivcode geändert.

## Nicht geändert
- `test_echte_zeitgrenze_beendet_den_prozess` (`zeitgrenze=1`) braucht keine Datei und
  prüft nur den Rückgabewert. Er ist nicht betroffen.
- `test_starte_haelt_die_zeitgrenze_trotz_hilfsprozess_ein` (`zeitgrenze=1`, Ende unter
  5 Sekunden) ist bisher nicht ausgefallen. Er bleibt, weil er gerade die kurze Reaktion
  prüfen soll.
