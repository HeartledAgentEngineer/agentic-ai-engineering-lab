# Changelog 11.11.2026: Nickerchen auch in der Wochenübersicht

## Was sich ändert
Die Nickerchen-Auswertung (#50: Nickerchen im Zeitraum, Nacht danach, Stimmung des Tages im Vergleich zu Tagen ohne Nickerchen) stand bisher nur im Chat. Jetzt erscheint sie auch unter den Erkenntnissen der Wochenübersicht, sobald in den sieben Tagen ein Nickerchen liegt. Sobald #58 (Erkenntnis-Karten) zusammengeführt ist, zeigt die Oberfläche sie mit dem Symbol 💤; bis dahin steht sie als Textzeile in der Liste.

## Warum ein Fenster nötig ist
Seit dem Wochenvergleich (#57) bekommt `woche()` die Nächte von 14 Tagen. Die übrigen Bausteine koppeln jede Nacht an die Einträge der Woche und sind deshalb nicht betroffen. `nickerchen_text` zählt dagegen alle übergebenen Nickerchen. Darum hat die Funktion jetzt einen optionalen Parameter `fenster` (Liste der Tage):
- Es zählen nur Nickerchen, die an einem Tag im Fenster enden.
- Verglichen werden nur Tage im Fenster.
- Die Nacht danach darf außerhalb liegen, so wie beim letzten Wochentag.

Ohne `fenster` arbeitet die Funktion wie bisher, der Chat bleibt unverändert.

## Abhängigkeit
Baut auf #57 (Wochenvergleich) und damit auf #55 auf. Werden die beiden zuerst zusammengeführt, bleibt in diesem PR nur der eigene Commit.

## Prüfung
- `tests/test_alltag_woche_nickerchen.py`: 7 Tests mit erfundenen Daten. Sechs waren vor dem Bau rot; der siebte (ohne Nickerchen in der Woche keine Zeile) war schon vorher grün und sichert ab, dass das so bleibt.
- Am Handy nicht ausprobiert.
