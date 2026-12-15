# Schlafkette Ende-zu-Ende getestet, Nacht auch an Tagen ohne Stundeneinträge (#392)

**Anlass:** Die Kette Uhr → Health Connect → App → `POST /api/alltag/schlaf` → Alltagsprotokoll → Frage im Chat/bei Orbi war nur in Teilstücken getestet.

**Neuer Test** `backend/tests/test_schlafkette_ende_zu_ende.py` (4 Fälle, Daten erfunden): Er importiert eine Nacht im genauen Format von `SchlafUebertragung.json()` (mit `app` und den Phasen leicht/tief/REM/wach) über die echte Route und fragt sie danach über die echten Werkzeuge `schlaf_abfragen` und `alltag_abfragen` ab. Dazu kommen eine Gegenprobe ohne Import und ein Fall, in dem die App zweimal öffnet, ohne dass die Nacht doppelt gezählt wird.

**Befund und Reparatur:** `alltag_abfragen` für einen einzelnen Tag antwortete „Keine Einträge im Alltagsprotokoll“, sobald es an dem Tag noch keine Stundeneinträge gab, auch wenn die Nacht davor da war. Das trifft zum Beispiel morgens auf die Frage „Wie war mein Tag bisher?“ zu. Ursache: `alltag_auswertung.protokoll_text()` stieg vor dem Anhängen der Nacht aus. Jetzt nennt sie in diesem Fall die Nacht plus „Noch keine Stundeneinträge für diesen Tag.“ Zeiträume bleiben unverändert.

**Tests:** neu 4, die Alltags- und Werkzeugtests 414 grün, der volle Prüfbefehl über den Commit-Hook.
