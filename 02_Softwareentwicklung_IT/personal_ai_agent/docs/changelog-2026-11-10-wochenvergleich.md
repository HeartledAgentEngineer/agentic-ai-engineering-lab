# Changelog 10.11.2026: Diese Woche gegenüber der Woche davor

## Wozu
„Geht es mir besser als letzte Woche?“ ließ sich bisher nur über zwei getrennte Abfragen und
eigenes Rechnen beantworten. Jetzt steht der Vergleich von selbst in der Wochenübersicht und vorn
in jeder Zeitraum-Abfrage des Chats.

## Änderung
`wochenvergleich_text(stunden, naechte, bis)` in `backend/app/services/alltag_auswertung.py`:

- Die sieben Tage bis `bis` gegen die sieben davor.
- Stimmung und Anspannung als Schnitt der Tagesschnitte.
- Schlafdauer und Einschlafzeit der Nächte. Eine Nacht zählt zum Tag des Aufwachens, Nickerchen
  zählen nicht. Für die Einschlafzeit dient `_lage` aus dem Schlafrhythmus.
- Jeder Teil erscheint erst ab 3 Tagen oder Nächten je Woche. Ohne einen Teil schweigt der Baustein.

Der Endpunkt `/api/alltag/woche` lädt jetzt 14 Tage. `woche()` filtert die Einträge für Tageszeilen,
Schnitte und die übrigen Erkenntnisse wie bisher auf die sieben Tage. Die ganze Menge bekommt nur
der Vergleich. Das Chat-Werkzeug `alltag_abfragen` lädt für den Vergleich immer die letzten 14 Tage
und stellt ihn vorn hin, weil lange Ergebnisse hinten gekürzt werden. Der Baustein nutzt nur Zahlen
und Uhrzeiten und keinen Modellaufruf.

## Prüfung
`backend/tests/test_alltag_wochenvergleich.py` (9 Tests, erfundene Daten), vor dem Bau rot. Der
Chat-Test setzt `explizite_zeit`. Ohne Nächte würde das rückwirkende Anschließen den Beginn jedes
Testeintrags auf das Ende des Vortags legen. Alltag-, Schlaf-, Wochen- und Werkzeugtests grün (463).
