# Changelog 10.11.2026: Anspannung am Abend und die Nacht danach

## Wozu
Bisher gab es nur eine Richtung: Schlaf, danach Stimmung am nächsten Tag. Jetzt gibt es auch die
umgekehrte. Die Auswertung beantwortet „Schlafe ich schlechter, wenn ich abends angespannt bin?“.

## Änderung
`abendanspannung_text(naechte, stunden)` in `backend/app/services/alltag_auswertung.py`:

- Abend wie bei den Tageszeiten: Beginn des Eintrags 17–21 Uhr (`ABEND_STUNDEN` aus `TAGESZEITEN`).
  Mehrere Abendeinträge eines Tages werden gemittelt.
- Die Nacht danach ist die Nacht zum Folgetag (`nacht_zum`), ohne Nickerchen.
- Geteilt wird am Median der Abend-Anspannung. Verglichen werden Dauer und Einschlafzeit der Nacht.
- Erst ab 4 Abenden mit einer Nacht danach (`MIN_TAGE_VERGLEICH`), sonst schweigt der Baustein.

Der Baustein erscheint im Chat (`protokoll_text` bei einem Zeitraum, Werkzeug `alltag_abfragen`)
und in der Wochenübersicht unter den Erkenntnissen. Nur Zahlen und Uhrzeiten, kein Freitext, kein
Modellaufruf.

Baut auf `feat/nickerchen-auswertung` (PR #50) auf und nutzt dessen `_uhrzeit_aus_abend_minuten`.

## Prüfung
`backend/tests/test_alltag_abendanspannung.py` (10 Tests, erfundene Daten), vor dem Bau rot.
Alltag-, Schlaf-, Wochen- und Werkzeugtests grün.
