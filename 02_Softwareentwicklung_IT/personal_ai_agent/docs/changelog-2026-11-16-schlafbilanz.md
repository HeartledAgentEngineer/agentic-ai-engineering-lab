# Changelog 16.11.2026 – Schlafbilanz im Chat

## Was neu ist
Neues Chat-Werkzeug `schlafbilanz_abfragen`. Es beantwortet Fragen wie „Wie viel Schlaf fehlt
mir?“ oder „Habe ich diese Woche genug geschlafen?“. Beispiel mit erfundenen Zahlen:

> Schlafbilanz 10.11.2026–16.11.2026 (6 von 7 Nächten erfasst): zusammen 7 Std. weniger als
> üblich (dein Median der 28 Tage davor: 7 Std., 28 Nächte). 6 Nächte unter dem Üblichen, die
> kürzeste zum 13.11. mit 5 Std. Keine medizinische Bewertung.

## Regeln
- Neues Modul `backend/app/services/alltag_schlafbilanz.py`, rein und ohne Modell.
- Zeitraum: die letzten `tage` Tage (Standard 7, höchstens 90), bis heute.
- Üblich ist der Median der Nächte in den 28 Tagen **vor** dem Zeitraum. So zieht eine kurze
  Woche ihren eigenen Maßstab nicht nach unten. Mindestens 7 Bezugsnächte sind nötig, sonst
  steht dort ein ehrlicher Hinweis.
- Die Bilanz ist die Summe der Abweichungen der erfassten Nächte vom Üblichen. Nicht erfasste
  Nächte zählen nicht und werden als „N von M Nächten erfasst“ genannt.
- Unter 10 Min. Bilanz heißt es „zusammen etwa so viel wie üblich“.
- Eine Nacht zählt zum Tag des Aufwachens. Geteilte Nächte werden verbunden, Nickerchen zählen
  nicht (`_naechte_je_tag`).
- Hinaus gehen nur Dauern und Daten, keine Freitexte.

## Werkzeug
- Steht am Ende des Registers. Die Statuszeile nennt „letzte N Tage“.
- Die beiden Tests, die die Werkzeuge zählen, stehen jetzt auf 19.

## Tests
`backend/tests/test_alltag_schlafbilanz.py` mit 11 Tests, alle mit erfundenen Daten. Bei `tage=1` heißt es „1 von 1 Nacht erfasst“ (Hinweis aus Hermes R1).
