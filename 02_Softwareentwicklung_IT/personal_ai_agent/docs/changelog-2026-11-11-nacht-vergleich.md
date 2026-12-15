# Changelog 11.11.2026: Letzte Nacht gegenüber dem eigenen Schnitt

## Was sich ändert
Öffnest du das Alltagsprotokoll, steht unter der Nacht im Tagesablauf jetzt ohne Nachfrage, wie sie im Vergleich zu deinem üblichen Schlaf war, zum Beispiel:

> 42 Min. weniger als dein Schnitt der letzten 14 Nächte (8 Std.)

- Unterschiede unter 10 Minuten erscheinen als „etwa wie dein Schnitt …“.
- Nickerchen bekommen keine Vergleichszeile. Ist eine Nacht geteilt (Wachlücke über 3 Std., zwei Blöcke), steht die Zeile nur einmal, unter dem letzten Block (Hermes-Hinweis).
- Bekannte Grenze, nicht neu: Bei einer geteilten Nacht zählt der bestehende Helfer `_naechte_je_tag` nur den letzten Block als Nacht. Das betrifft auch die Wochenübersicht seit dem 03.11. und gehört in eine eigene Änderung.
- Weniger als 4 Nächte davor: keine Zeile.

## Technik
- `alltag_auswertung.nacht_vergleich(naechte, datum)` vergleicht die Nacht zum Tag (ohne Nickerchen, `_naechte_je_tag`) mit dem Schnitt der bis zu 14 Nächte davor; die Nacht selbst zählt nicht mit. Ergebnis: `schlaf_min`, `schnitt_min`, `naechte`, `unterschied_min`, oder `None`. Nur Minuten, kein Text.
- `GET /api/alltag/tag` liefert das zusätzlich als `nacht_vergleich`. Dafür lädt der Endpunkt die Nächte von 15 Tagen; der eine Tag Puffer ist für Nächte, die am Vortag beginnen.
- Frontend: `alltagNachtVergleichText` in `frontend/alltag.js` macht daraus den Satz, gezeichnet mit `textContent` als kleines Abzeichen unter der Nacht (`.alltag-nacht-vergleich`). Cache: `style.css` und `alltag.js` `?v=20261111B`.

## Prüfung
- `backend/tests/test_alltag_nacht_vergleich.py`: 9 Tests mit erfundenen Daten, zuerst rot. Geprüft werden das Fenster der 14 Tage, spätere Nächte, Nickerchen, beide Schwellen, kaputte Daten und der Endpunkt.
- `frontend/tests/test_alltag.js`: Abschnitt 1c (7 Prüfungen) und 3 Prüfungen für Stil und Cache, zuerst rot.
- Im Browserbereich mit erfundener Nacht und erfundenem Nickerchen geprüft: genau eine Zeile, nur bei der Nacht, auf Desktop und 375 px ohne seitlichen Überlauf.
- Am Handy nicht ausprobiert.
