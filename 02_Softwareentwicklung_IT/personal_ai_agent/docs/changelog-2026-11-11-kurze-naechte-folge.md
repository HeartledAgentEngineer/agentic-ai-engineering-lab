# Changelog 11.11.2026: Kurze Nächte in Folge und Stimmung

## Was neu ist
Neuer Baustein `kurze_naechte_folge_text` in `alltag_auswertung.py`. Er steht im Chat (`alltag_abfragen` über einen Zeitraum) und in der Wochenübersicht. Bisher verglichen alle Schlaf-Bausteine nur **eine** Nacht mit dem Tag danach. Dieser Baustein betrachtet die **Häufung**: Geht es nach zwei kurzen Nächten hintereinander spürbar schlechter?

Beispiel (erfundene Zahlen):
> Kurze Nächte in Folge und Stimmung (11 Tage): Nach zwei kurzen Nächten hintereinander (je kürzer als dein üblicher Schlaf von 8 Std.) lag die Stimmung im Schnitt bei 2,0 (3 Tage), nach einer Nacht im üblichen Bereich oder länger bei 4,0 (8 Tage). Anspannung im Schnitt 70 gegenüber 30. Nur ein Zusammenhang, kein Beweis.

## Regeln
- **Üblicher Schlaf** ist der Median der Nächte im Zeitraum, also ein eigener Maßstab und kein fester Sollwert. Eine Nacht genau im Median gilt nicht als kurz.
- **Folge-Tag D:** Die Nacht zum D und die Nacht zum D-1 sind beide kurz.
- **Normal-Tag D:** Die Nacht zum D erreicht mindestens den Median.
- Ein Tag nach einer einzelnen kurzen Nacht zählt in keiner Gruppe. So bleibt der Vergleich klar.
- Fehlt die Nacht zum Vortag, ist der Tag keine Folge. Es wird nichts geraten.
- Text nur ab 4 Nächten und je Gruppe mindestens 3 Tagen mit Stimmung; sonst entfällt der Baustein.
- Die Anspannung wird nur genannt, wenn beide Gruppen Werte haben.
- In der Wochenübersicht ist der Median über alle geladenen Nächte gebildet (`/woche` lädt 14 Tage); verglichen werden nur die sieben Tage der Woche.
- Die Werkzeugbeschreibung nennt die Frage „geht es mir nach mehreren kurzen Nächten schlechter“.
- In der Oberfläche bekommt der Baustein über #58 automatisch das 😴-Symbol („Nächte“ im Titel).

## Prüfung
- `tests/test_alltag_kurze_naechte_folge.py`: 10 Tests mit erfundenen Daten, alle vor der Umsetzung rot.
- Abgedeckt: Vergleich, einzelne kurze Nacht, Anspannung, fehlende Vornacht, zu wenige Tage, keine kurzen Nächte, Median, Grenze „genau Median“, Chat und Woche.
- Am Handy nicht ausprobiert.

## Abhängigkeit
Baut auf #60 auf (Reihenfolge #55 → #57 → #59 → #60 → dieser PR). Mit #62 (geteilte Nacht) zählen geteilte Nächte auch hier ganz.
