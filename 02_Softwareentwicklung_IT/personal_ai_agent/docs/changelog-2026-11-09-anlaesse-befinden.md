# Changelog 09.11.2026: Schlaf und Befinden rund um Anlässe

## Wozu
Schlaf und Stimmung stehen im Alltagsprotokoll, die Anlässe in der Fotosammlung. Bisher ließ sich beides im Chat nicht zusammen abfragen.

## Was neu ist
Das Chat-Werkzeug `anlaesse_befinden` liest nur und nimmt ein Datum oder die letzten N Tage (Standard 30, höchstens 365). Je Anlass nennt es die Nacht davor, Stimmung und Anspannung am Tag und die Nacht danach. Im Zeitraum vergleicht es Tage mit und ohne Anlass, wenn je Gruppe mindestens drei Tage vorliegen. Eine Nacht zählt wie überall zum Tag des Aufwachens.

## Datenschutz
Titel laufen durch dieselbe Namensschwärzung wie das Alltagsprotokoll, damit kein bekannter Name neben Gesundheitswerten steht. Ist die Namensliste nicht lesbar, erscheinen gar keine Titel. Kennungen, Pfade, Bilder und eigene Originalworte gehen nicht ans Modell. Ein Name, den die Namensliste nicht kennt, wird nicht erkannt.

## Grenzen
Anlässe, von denen nur Jahr oder Monat bekannt ist, lassen sich keiner Nacht zuordnen. Schlafdaten gibt es erst seit der Uhr, ältere Anlässe zeigen deshalb „nicht erfasst". Der Vergleich beschreibt einen Zusammenhang und ist kein Beweis.

## Prüfung
`backend/tests/test_werkzeug_anlaesse_befinden.py`: 16 Tests mit erfundenen Daten, vor dem Bau rot. Gesamtlauf auf dem Stand von `main`: 6551 grün, 4 übersprungen, 1 rot. Der rote Test ist `test_werkzeug_archiv_suchen_geht_ueber_den_standardweg`, der in frischen Arbeitsbäumen ohne Archivindex fehlschlägt; die Korrektur liegt in PR #40. Hermes-Prüfung: FREI. Am Handy noch nicht ausprobiert.
