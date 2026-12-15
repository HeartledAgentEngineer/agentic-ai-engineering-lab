# Changelog 10.11.2026: Nickerchen im Chat auswerten

## Wozu
Der Agent kannte Nickerchen bisher nur als Zeile im Tagesablauf. Alle Vergleiche zu Schlaf und
Stimmung ließen sie weg. Jetzt ist eine Frage wie „Schlafe ich nach einem Nickerchen schlechter?“
beantwortbar.

## Änderung
`nickerchen_text(naechte, stunden)` in `backend/app/services/alltag_auswertung.py`:

- Zahl der Nickerchen im Zeitraum und ihre Schlafdauer im Schnitt.
- Die Nacht danach (Dauer und Einschlafzeit), verglichen mit Nächten nach Tagen ohne Nickerchen.
- Die Stimmung an Tagen mit und ohne Nickerchen.
- Ein Nickerchen zählt zu dem Tag, an dem es endet. Ein Tag zählt nur mit, wenn die Uhr an ihm eine
  Nacht oder ein Nickerchen kennt. Ohne Uhrdaten ist unbekannt, ob ein Nickerchen war.
- Jeder Vergleich erscheint erst ab 3 Tagen je Gruppe, sonst steht dort ehrlich „zu wenige Tage“.
  Ohne Nickerchen schweigt der Baustein.

`protokoll_text` hängt ihn bei einem Zeitraum an. Damit liefert ihn das Chat-Werkzeug
`alltag_abfragen`, dessen Beschreibung Nickerchen jetzt nennt. Nur Zahlen und Uhrzeiten, kein
Freitext, kein Modellaufruf.

## Nicht enthalten
Die Wochenübersicht der Oberfläche bleibt unverändert. Ebenso unverändert ist die Regel, dass ein
Nickerchen den Beginn des nächsten Eintrags setzt (darüber entscheidet Sebastian noch).

## Prüfung
`backend/tests/test_alltag_nickerchen_auswertung.py` (9 Tests, erfundene Daten), vor dem Bau rot.
Dazu `test_alltag_auswertung.py` und `test_werkzeuge.py` grün.
