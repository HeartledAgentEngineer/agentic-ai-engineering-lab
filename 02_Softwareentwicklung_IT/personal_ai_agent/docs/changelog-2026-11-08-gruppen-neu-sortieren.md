# Changelog 08.11.2026: Offene Gesichtsgruppen wirklich neu sortieren

## Vorher
`POST /api/gruppen/neu-vorsortieren` leerte nur Zwischenspeicher und zählte Vorschläge. Die Reihenfolge blieb gleich, und der Knopf war nur in der Gruppenübersicht erreichbar.

Dazu kam der eigentliche Fehler: `gruppen_quiz.js` rief `jsonFetch` auf, eine Funktion, die im Frontend nirgends definiert ist. Der Fehler landete im `catch` und erschien als „Server nicht erreichbar". Es ging also nie eine Anfrage hinaus, auch nicht bei „Andocken". Beide nutzen jetzt `jsonHolen`.

## Jetzt
- Neuer Dienst `backend/app/services/gruppen_sortieren.py`: Mittelwert je benannter Person aus ihren Gruppen-Mittelpunkten, nach Gruppengröße gewichtet. Jede offene Gruppe bekommt Ähnlichkeit, Abstand zur zweitbesten Person und eine Klasse.
- Klassen: `klar` ab 0,60 mit mindestens 0,08 Abstand, `möglich` ab 0,45, sonst kein Treffer.
- Reihenfolge klar → möglich → Rest, darin größte Gruppe zuerst. Gilt für das Quiz und die Liste „Offen". Abgelegt in `gruppen_sortierung.json`, jederzeit neu erzeugbar.
- Aufgelöste Gruppen zählen nicht zum Mittelwert. Eine Person, von der die Gruppe schon als „verschieden" markiert wurde, wird ihr nicht vorgeschlagen.
- Gruppen ohne Gesicht ab 50 Pixel bleiben aus dem Quiz und werden gezählt. Innerhalb einer Gruppe erscheinen kleine Beispiele nur noch, wenn sie keine großen hat.
- Neuer Knopf „⚡ Neu sortieren" direkt im Quiz. Die Meldung nennt die echten Zahlen.
- Die Knopfzeile des Quiz steht jetzt über den Gesichtern. Die Meldung bleibt beim Scrollen am unteren Rand sichtbar.
- Der Quiz-Vorschlag nimmt den sichereren Treffer aus Lebensabschnitt und Neu-Sortierung.

## Grenzen
- Nichts wird gelöscht oder automatisch benannt. Ein Vorschlag bleibt ein Vorschlag.
- Gruppen werden hier nicht zerlegt. Das Neuclustern bleibt ein PC-Lauf, die Mittelpunkte stammen aus dessen `kennungen.json`.
- Der Knopf läuft nur von Hand, ein Anschluss an den Tageslauf fehlt.
- Die Schwellen stammen aus dem Bestand und sind nur mit erfundenen Vektoren getestet.

## Prüfung
`backend/tests/test_gruppen_sortieren.py` mit erfundenen Gruppen und Vektoren. `test_tab_leiste.js` prüft die Cache-Nummern nicht mehr auf einen festen Buchstaben.
