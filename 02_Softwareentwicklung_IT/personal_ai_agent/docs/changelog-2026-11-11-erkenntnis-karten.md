# Changelog 11.11.2026: Wochen-Erkenntnisse als Karten nach Thema

## Was sich ändert
Die Erkenntnisse unter der Wochenübersicht im Alltagsprotokoll waren eine Punktliste mit langen Sätzen. Jetzt erscheint jede Erkenntnis als eigene Karte:

- **Symbol nach Thema:** 📈 Vergleich mit der Vorwoche, 💤 Nickerchen, 🕒 Tageszeiten, 💭 Gefühle, 😴 Schlaf/Nacht/Aufwachen (auch die Abend-Anspannung mit der Nacht danach), 🧩 alles andere.
- **Titel fett:** Der Vorspann bis zum ersten „: “ (höchstens 90 Zeichen, damit auch der lange Gefühle-Vorspann mit gut 75 Zeichen passt) wird zur Überschrift, der Befund steht darunter. Sätze ohne solchen Vorspann bleiben ein einzelner Satz.
- **Reihenfolge:** Der Wochenvergleich steht zuerst, sobald das Backend ihn liefert (#57). Die übrigen Erkenntnisse behalten die Reihenfolge des Backends.

Das Backend ist unverändert. Die Aufteilung geschieht nur in der Oberfläche (`alltagErkenntnisTeile`, `alltagErkenntnisFolge` in `frontend/alltag.js`). Gezeichnet wird mit `createElement`/`textContent`, ohne `innerHTML`.

## Stil
Karte mit dezentem Verlauf, Frostglas, feinem Rand und Schatten. Beim Darüberfahren hebt sich die Karte leicht an und der Rand wechselt auf die Akzentfarbe. Die Karten blenden sanft ein; bei „Bewegung reduzieren“ entfällt die Animation. Cache-Nummern: `style.css?v=20261111A`, `alltag.js?v=20261111A`.

## Prüfung
- `frontend/tests/test_alltag.js`: neuer Abschnitt 1b (18 Prüfungen) plus 5 Prüfungen für Stil und Cache, zuerst rot, jetzt grün.
- Im Browserbereich mit erfundenen Erkenntnissen über die echte Zeichnung geprüft (`fetch` ersetzt): auf Desktop und 375 px Breite, ohne seitlichen Überlauf.
- Am Handy nicht ausprobiert.
