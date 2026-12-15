# Changelog 16.11.2026 – Bericht: Einschlafzeit in „Tage im Überblick“

## Was neu ist
In der Tabelle „Auswertung: Tage im Überblick“ des Berichts (3/7 Tage, auch in der pCloud)
steht jetzt neben „Schlaf (Uhr)“ und „Aufgewacht“ auch, wann du eingeschlafen bist.
Die Reihenfolge der Spalten: Tag · Schlaf (Uhr) · **Eingeschlafen** · Aufgewacht ·
Stimmung Ø · Anspannung Ø · Einträge · Mahlzeiten. In der Schnitt-Zeile steht dort „–“.

## Behobener Fehler
„Aufgewacht“ zeigte bisher die Aufwachzeit der **letzten Sitzung in der Liste**. Bei einer
geteilten Nacht (z. B. 23:50–00:40 und 01:30–06:00) konnte dort 00:40 statt 06:00 stehen,
je nachdem, in welcher Reihenfolge die Uhr die Sitzungen liefert.

## Regel
- Neu ist `_nacht_grenzen(naechte)` in `alltag_export.py`.
- Eingeschlafen ist der früheste Beginn, aufgewacht das späteste Ende der Nacht-Sitzungen des
  Tages. Nickerchen zählen nicht.
- Beginne werden in Minuten ab 12 Uhr mittags verglichen, damit 23:50 vor 01:30 liegt, wie
  `alltag_auswertung._abend_minuten`.
- Enden werden in Minuten ab 18 Uhr verglichen. Ein Abendteil (22:00–23:30) endet vor dem
  Morgen. Ein langer Morgenteil (06:00–12:30) endet nach 05:00, mit der Mittagsgrenze stünde
  dort fälschlich 05:00.
- Ein Hinweistext hinter der Uhrzeit (Quellzeit) wird abgeschnitten, wie bisher bei „Aufgewacht“.
- Ohne lesbare Uhrzeit steht „–“.

## Tests
`backend/tests/test_alltag_export_einschlafen.py` mit 10 Tests, alle mit erfundenen Daten.
Einer davon sichert den behobenen Fehler bei „Aufgewacht“ ab.
