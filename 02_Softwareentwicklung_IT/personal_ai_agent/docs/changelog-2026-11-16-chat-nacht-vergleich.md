# Changelog 16.11.2026: „Wie war die letzte Nacht?“ mit Vergleich zum eigenen Schnitt

## Was neu ist
Seit #61 zeigt die Tagesansicht unter der letzten Nacht ein Abzeichen wie „40 Min. weniger als dein Schnitt der letzten 14 Nächte (8 Std.)“. Im Chat fehlte dieser Vergleich: `schlaf_abfragen` nannte für eine Nacht nur die Zahlen dieser Nacht.

Jetzt hängt das Werkzeug bei **einer Nacht** (`datum`) einen Satz an, zum Beispiel mit erfundenen Zahlen:

> Im Vergleich: 2 Std. weniger als dein Schnitt der letzten 5 Nächte (8 Std.).

## Regeln
- Es gilt dieselbe Rechnung wie in der Tagesansicht: `nacht_vergleich`, also die bis zu 14 Nächte vor dieser Nacht, mindestens 4, ohne Nickerchen.
- Neuer Text `nacht_vergleich_text`. Unter 10 Min. Unterschied heißt es „etwa wie dein Schnitt …“. Die Grenze ist dieselbe wie bei `alltagNachtVergleichText` im Frontend.
- Das Werkzeug lädt dafür die Nächte ab 15 Tagen vor dem Datum. In der Antwort steht weiterhin nur die gefragte Nacht.
- Ohne die Nacht oder mit weniger als 4 Nächten davor entfällt der Satz.
- Über einen Zeitraum ab 2 Tagen (`tage` ≥ 2) bleibt die Antwort unverändert, mit Rhythmus und ohne Vergleichssatz.
- `tage=1` ist genau eine Nacht (heute) und bekommt deshalb wie `datum` den Vergleichssatz. Einen Rhythmus gab es dort schon vorher nicht (Hermes-Einwand R1: Doku war nicht codegenau).
- Die Werkzeugbeschreibung nennt jetzt „habe ich kürzer geschlafen als sonst“.

## Prüfung
- `tests/test_werkzeug_schlaf_vergleich.py`: 11 Tests mit erfundenen Daten.
  - 6 waren vor der Umsetzung rot.
  - 4 sichern die Fälle ohne Vergleich ab.
  - 1 deckt `tage=1` ab (Hermes R1).
- Die bestehenden Schlaf- und Werkzeugtests sind unverändert grün.
- Am Handy nicht ausprobiert.
