# Changelog 16.11.2026 – Schlafeffizienz je Nacht und im Schnitt

## Was neu ist
Die Nachtzeile im Chat und in der Tagesansicht (`block_zeile`, sichtbar über `b.text`) nennt
jetzt die **Schlafeffizienz**. Das ist der Anteil der Zeit vom Einschlafen bis zum Aufwachen,
in der du wirklich geschlafen hast. Beispiel mit erfundenen Zahlen:

> Nacht zum 03.11.2026: geschlafen 23:10–06:40 · insgesamt 7 Std. 5 Min. Schlaf (REM …) ·
> 1 Wachphase, 25 Min. wach · Schlafeffizienz 94 %

Bei mehreren Nächten bekommt die Schnitt-Zeile von `schlaf_text` einen Satz dazu:
„Schlafeffizienz im Schnitt 92 % (2 Nächte mit Wachdaten).“

## Regel
- Neu ist `schlafeffizienz(block)` in `alltag_rechnen.py`. Sie liefert
  `round(100 × schlaf_min / dauer_min)`, begrenzt auf 0–100.
- Ergebnis `None` bei Nickerchen und ohne Wachdaten der Uhr (keine Phasen und keine
  Wachzeit). Dann zählt die ganze Zeit als Schlaf, 100 % wären eine Scheingenauigkeit.
- Der Schnitt ist der Mittelwert der Effizienzen aller Nächte, die eine haben, mit Einzahl
  und Mehrzahl. Ohne solche Nächte entfällt der Satz.
- Keine Bewertung, nur die Zahl.

## Wirkung
- Der Chat (`schlaf_abfragen` und die Tageseinträge in `alltag_abfragen`) und die
  Tagesansicht zeigen die Effizienz. Das Frontend verwendet den Text des Backends, deshalb
  ist dort keine Änderung und kein Cache-Bump nötig.
- Der Bericht (`alltag_export.py`) baut seine Zeilen selbst und bleibt unverändert.

## Tests
`backend/tests/test_alltag_schlafeffizienz.py` mit 7 Tests, alle mit erfundenen Daten.
