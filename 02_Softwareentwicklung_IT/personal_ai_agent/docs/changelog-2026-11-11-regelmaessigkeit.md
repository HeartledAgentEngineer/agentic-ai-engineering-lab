# Changelog 11.11.2026: Regelmäßig eingeschlafen und Stimmung

## Was neu ist
Die neue Funktion `regelmaessigkeit_text(naechte, stunden)` beantwortet die Frage „Tut mir ein regelmäßiger Schlaf gut?“:

- Die **übliche Einschlafzeit** ist der Kreis-Schnitt (`_lage` aus #55) der verglichenen Nächte. Dadurch ergeben 23:30 und 01:30 im Schnitt eine Zeit um Mitternacht und nicht ungefähr 12:30.
- Eine Nacht gilt als **nahe** der üblichen Zeit bei höchstens 60 Minuten Abweichung. Früher und später zählen gleich, gemessen wird auf dem Uhrzeiten-Kreis.
- Verglichen wird die Stimmung, und wenn erfasst auch die Anspannung, am Tag nach den nahen und nach den abweichenden Nächten.
- Die Funktion schweigt (`None`) unter 4 Tagen mit Nacht und Stimmung oder wenn eine der beiden Gruppen weniger als 3 Tage hat. Das bloße „wie regelmäßig“ beantwortet schon der Schlafrhythmus (#55).

Beispiel mit erfundenen Daten: „Regelmäßig eingeschlafen und Stimmung (9 Tage): Nach Nächten nahe der üblichen Einschlafzeit (00:10 ± 60 Min.) lag die Stimmung im Schnitt bei 4,0 (6 Tage), nach Nächten mit mehr Abweichung bei 2,0 (3 Tage). Nur ein Zusammenhang, kein Beweis.“

## Wo es erscheint
- **Wochenübersicht** (`woche()`): Gepaart wird nur mit Einträgen der sieben Tage. Damit zählen auch nur deren Nächte, obwohl seit #57 vierzehn Tage Nächte geladen werden.
- **Chat** (`protokoll_text` bei einem Zeitraum, Werkzeug `alltag_abfragen`): Die Beschreibung nennt die Frage „tut mir ein regelmäßiger Schlaf gut“.
- In der Oberfläche steht sie bis dahin als Textzeile in der Liste. Sobald #58 (Erkenntnis-Karten) zusammengeführt ist, wird sie zur 😴-Karte, weil ihr Vorspann „eingeschlafen“ enthält.

## Abhängigkeit
Baut auf #59, damit auf #57 und #55 auf (`_lage`, `TAG_MIN`).

## Grenze
Liegen die Nächte in zwei etwa gleich großen Gruppen weit auseinander (z. B. 5× 23:00 und 4× 03:00), fällt der Schnitt dazwischen. Beide Gruppen weichen dann über 60 Minuten ab, und die Funktion schweigt. Sie sagt also nichts Falsches, nur in diesem Fall nichts.

## Prüfung
- `tests/test_alltag_regelmaessigkeit.py`: 10 Tests mit erfundenen Daten, zuerst rot. Abgedeckt sind die Mitternacht, frühere Nächte als Abweichung, beide Schwellen, Tage ohne Stimmung, Woche und Chat.
- Grenzfall genau 60 Minuten (Hermes R1): Der Test wird rot, sobald die Grenze auf `<` steht. Das habe ich ausprobiert und wieder zurückgestellt.
- Am Handy nicht ausprobiert.
