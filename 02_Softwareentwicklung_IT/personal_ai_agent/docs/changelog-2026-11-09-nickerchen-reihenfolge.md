# Changelog 09.11.2026: Nickerchen in der richtigen Reihenfolge

## Fehler
Im Tagesablauf des Alltagsprotokolls standen alle Schlafzeilen vor allen Einträgen. Ein Nickerchen am Nachmittag erschien dadurch über dem Vormittag.

## Änderung
`alltagTagesfolge` in `frontend/alltag.js` sortiert Nickerchen nach Einschlafzeit zwischen die Einträge. Nächte bleiben oben. Ein Eintrag, der vor dem Nickerchen beginnt, steht darüber, auch wenn er es überspannt. Die Wachphasen-Zeilen bleiben bei ihrem Schlafblock.

## Sichtbarer Beginn
`GET /api/alltag/offen` liefert zusätzlich `eintrag_ab`, den Zeitpunkt, ab dem ein neuer Eintrag gerade zählen würde. Die Kopfzeile zeigt ihn, zum Beispiel „8 Stunden offen · neuer Eintrag ab 13:51". So ist vor dem Eintragen zu sehen, ob ein Nickerchen schon berücksichtigt ist. Das gilt für den Normalfall. Nennt der Satz selbst eine Uhrzeit oder Dauer, gilt diese.

## Nicht enthalten
Dass ein Nickerchen den Beginn des nächsten Eintrags setzt (`anschluss_vor`, `letzter_stand`), ist unverändert. Darüber entscheidet Sebastian noch.

## Prüfung
`frontend/tests/test_alltag.js`, Abschnitte 1 und 1a, und `backend/tests/test_alltag_router_s5.py` (`eintrag_ab` nach Eintrag und nach Uhr-Sitzung), mit erfundenen Daten, vor dem Bau rot. Die Prüfpunkte zur Cache-Nummer in `test_alltag.js` und `test_tab_leiste.js` hängen nicht mehr an einem festen Datum, jede neue Nummer machte sie sonst rot. Im Browser mit erfundenen Daten geprüft: Nacht, Vormittag, Nickerchen, Nachmittag. Am Handy noch nicht ausprobiert.
