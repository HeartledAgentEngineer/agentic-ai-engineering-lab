# Changelog 10.11.2026: Schlafrhythmus

## Wozu
Der Agent nannte bisher je Nacht die Zeiten und über einen Zeitraum den Schnitt der Dauer. Wie
regelmäßig der Schlaf ist und ob das Wochenende abweicht, sagte er nicht. Jetzt beantwortet er
„Schlafe ich regelmäßig?“ und „Schlafe ich am Wochenende länger?“.

## Änderung
`schlafrhythmus_text(naechte, tage=None)` in `backend/app/services/alltag_auswertung.py`:

- Einschlaf- und Aufwachzeit im Schnitt, die mittlere Abweichung in Minuten sowie die früheste und
  die späteste Zeit. Uhrzeiten liegen auf einem Kreis. `_lage` schneidet ihn ohne festen Bezugspunkt
  in der größten Lücke zwischen den tatsächlichen Zeiten auf und mittelt erst dann. So kommt 00:30
  nach 23:00, und ein Aufwachen um 18:40 neben 08:00 kippt den Schnitt nicht in die Nacht.
  Hermes hat das in Runde 1 beanstandet, als noch ein fester Bezugspunkt um 18 Uhr galt.
- Wochenende sind die Nächte zum Samstag und zum Sonntag. Der Vergleich mit den Wochentagen
  erscheint ab 2 Wochenend- und 3 Wochentagsnächten.
- Nickerchen zählen nicht. Unter 4 Nächten schweigt der Baustein.

Er erscheint im Chat-Werkzeug `schlaf_abfragen` bei einem Zeitraum, vorn, denn lange Ergebnisse
werden hinten gekürzt. Außerdem steht er in der Wochenübersicht, dort nur mit den Nächten der sieben
Tage. Er nutzt nur Uhrzeiten und keinen Modellaufruf.

## Prüfung
`backend/tests/test_alltag_schlafrhythmus.py` (11 Tests, erfundene Daten, Erwartungswerte von Hand
nachgerechnet). Vor dem Bau waren 8 rot. Einer prüft, dass eine einzelne Nacht keinen Rhythmus
zeigt, und galt schon vorher. Für den Hermes-Einwand kamen zwei Tests dazu. Der Test zum späten
Aufwachen war vor der Reparatur rot: Statt 10:40 meldete der Code 04:40. Der Test zu Einschlafzeiten
von 21:00 bis 03:00 sichert den Schnitt 00:00 ab. Die Alltag-, Schlaf-, Wochen- und Werkzeugtests
sind grün (452 vor der Nachbesserung).
