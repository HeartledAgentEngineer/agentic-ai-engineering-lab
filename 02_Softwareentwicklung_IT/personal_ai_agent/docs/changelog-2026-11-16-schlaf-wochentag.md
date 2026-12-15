# Changelog 16.11.2026 – Schlafdauer je Wochentag

## Was neu ist
Im Chat lässt sich jetzt fragen: „An welchem Wochentag schlafe ich am wenigsten?“
Bei einem Zeitraum (`tage` ab 2) hängt `schlaf_abfragen` hinter den Schlafrhythmus einen
Satz wie diesen an (erfundene Zahlen):

> Schlafdauer je Wochentag (14 Nächte; Nacht zum Wochentag, Schnitt, in Klammern die Nächte):
> Montag 5 Std. (2) · Dienstag 7 Std. (2) · … · Samstag 9 Std. (2) · Sonntag 7 Std. (2).
> Am kürzesten in der Nacht zum Montag, am längsten in der Nacht zum Samstag.

## Regeln
- Neu in `alltag_auswertung.py`: `schlafdauer_wochentag_text(naechte)`.
- Eine Nacht zählt zum Tag des Aufwachens. Die Nacht von Sonntag auf Montag ist also die
  „Nacht zum Montag“. Grundlage ist `_naechte_je_tag`, wie beim Schlafrhythmus. Geteilte
  Nächte werden verbunden, Nickerchen zählen nicht.
- Ein Wochentag zählt nur mit mindestens 2 Nächten (`MIN_TAGE_WOCHENTAG`, wie bei
  `wochentag_text`). Es müssen mindestens 2 Wochentage so belegt sein, sonst entfällt der
  Satz. Eine einzelne Woche reicht also nie.
- Liegen kürzester und längster Schnitt weniger als 10 Minuten auseinander
  (`WOCHENTAG_SCHLAF_ETWA_MIN`), heißt es „Kaum Unterschied zwischen den Wochentagen.“
- Bei Gleichstand werden alle betroffenen Nächte genannt, zum Beispiel „in den Nächten zum
  Montag und Dienstag“.
- Bei einer einzelnen Nacht (`datum`, `tage=1`) bleibt die Antwort unverändert.
- Die Werkzeugbeschreibung nennt die Schlafdauer je Wochentag „ab zwei Wochen“ und die Frage
  „an welchem Wochentag schlafe ich am wenigsten“.

## Nicht in der Wochenübersicht
In sieben aufeinanderfolgenden Tagen kommt jeder Wochentag genau einmal vor. Der Baustein
könnte dort nie anschlagen, aus demselben Grund fehlt dort auch `wochentag_text`.

## Tests
`backend/tests/test_alltag_schlaf_wochentag.py` mit 11 Tests, alle mit erfundenen Daten. Einer
davon deckt die Grenze ab: Bei genau 10 Minuten Unterschied gilt das schon als Unterschied
(Hinweis aus Hermes R1).
