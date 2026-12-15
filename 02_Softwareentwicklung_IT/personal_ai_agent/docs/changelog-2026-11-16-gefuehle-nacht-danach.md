# Changelog 16.11.2026: Gefühle am Tag und die Nacht danach

## Was neu ist
Neuer Baustein `gefuehle_nacht_danach_text` in `alltag_auswertung.py`. Er erscheint im Chat (`alltag_abfragen` über einen Zeitraum) und in der Wochenübersicht.

Bisher ging es nur in eine Richtung: `gefuehle_nach_schlaf_text` zeigt, welche Gefühle nach kürzeren und längeren Nächten vorkamen. Der neue Baustein schaut **andersherum**: Wie lang ist die Nacht nach einem Tag mit einem bestimmten Grundgefühl, verglichen mit den übrigen Tagen?

Beispiel (erfundene Zahlen):
> Gefühle am Tag und die Nacht danach (12 Tage mit Gefühlen): Nach Tagen mit Angst schliefst du im Schnitt 5 Std. (4 Tage), an den übrigen 8 Std. (8 Tage); nach Tagen mit Freude 8 Std. (4 Tage), an den übrigen 6 Std. 30 Min. (8 Tage); … Nur ein Zusammenhang, kein Beweis.

## Regeln
- Ein Gefühl am Tag D gehört zur **Nacht zum D+1**, also zur Nacht nach diesem Tag.
- Gezählt werden nur Tage mit mindestens einem Grundgefühl und einer Nacht danach. Tage ohne Gefühle verzerren die Gruppe „übrige“ nicht.
- Je Gefühl braucht jede der beiden Gruppen (mit und ohne das Gefühl) mindestens 3 Tage. Insgesamt sind mindestens 4 Tage nötig.
- Gezeigt werden höchstens 3 Gefühle, mit dem größten Unterschied zuerst. Bei Gleichstand gilt die Reihenfolge der Grundgefühle.
- Die Gefühle kommen aus `tag_kennzahlen` (nur Grundgefühle). Freitext und Originalworte werden nicht berührt.
- In der Oberfläche bekommt der Baustein über #58 das Symbol 💭, weil „Gefühl“ im Titel steht.
- Die Werkzeugbeschreibung nennt jetzt „schlafe ich nach ängstlichen Tagen schlechter“.

## Prüfung
- `tests/test_alltag_gefuehle_nacht_danach.py` enthält 9 Tests mit erfundenen Daten. Sie decken ab:
  - Vergleich und Reihenfolge
  - höchstens 3 Gefühle
  - Mindestzahl
  - fehlende Nacht danach
  - Tage ohne Gefühle
  - zu wenige Tage
  - Gefühl an jedem Tag
  - Chat
  - Woche, mit Gleichstand
- Vor der Umsetzung fehlte die Funktion. Der erste Testlauf dazu wurde unterbrochen und nicht wiederholt. Die erwarteten Texte stehen fest im Test.
- Am Handy nicht ausprobiert.

## Abhängigkeit
Baut auf #63 auf, das schon in main ist.
