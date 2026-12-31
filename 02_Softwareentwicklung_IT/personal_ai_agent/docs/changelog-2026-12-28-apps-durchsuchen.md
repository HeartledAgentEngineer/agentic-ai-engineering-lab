# Am Handy selbst suchen, Stufe 1b (28.12.2026, Issue #65)

Auf Zuruf sucht die Android-App jetzt selbst in einer freigegebenen App (Version 0.13-suchen).

| Sagen oder tippen | Wirkung |
|---|---|
| „Such in Signal nach Zelt“, „Durchsuche Telegram nach Zelt“ | öffnet die App, sucht, blättert, liest, kommt zurück; Orbi antwortet im Chat |
| „Such in meinem YouTube-Verlauf nach Solaranlage“ | dasselbe im Wiedergabeverlauf, nie in ganz YouTube |
| „Such live in WhatsApp nach Zelt“ | dasselbe in der App; ohne „live“ oder „App“ antwortet das Archiv, ohne den Bildschirm zu brauchen |

**Einrichten:** Bedienungshilfe einschalten, Apps unter ☰ → „Am Handy nachsehen“ freigeben, beim ersten Auftrag im
Android-Dialog „Erlauben“. Abschalten: „Am Handy nachsehen“ → Protokoll → „Selbst suchen aus“.

**Was der Dienst bedient** (`SuchRegel.kt`, `NachsehenDienst.kt`): den Suchknopf, ein erkanntes Suchfeld, Blättern und
höchstens zweimal „Zurück“, um aus einem Chat in die Übersicht zu kommen. Steht in einem Eingabefeld ein Entwurf, geht er
nicht zurück. Fremder Text bestimmt nie, worauf er tippt: In Messengern zählt nur die Kennung oder Beschreibung eines
Knopfs im oberen Bildschirmviertel, und solange ein Nachrichtenfeld zu sehen ist, tippt er gar nicht. Elemente zum Senden, Anrufen, Löschen oder Bezahlen sind ausgeschlossen. Die Eingabetaste nutzt er nur im
YouTube-Verlauf, nie in Messengern.

**Schranken:** feste Liste aus vier Apps, dazu Freigabe und einmalige Zustimmung. Die Seite nennt nur Kennung und Begriff.
Höchstens 6 Seiten, 8.000 Zeichen und 5 Minuten; eine Leiste zeigt den Lauf und bricht ihn ab. Das Protokoll enthält den
Suchbegriff nicht.

**Geändert gegenüber Stufe 1:** Das Ergebnis einer beauftragten Suche geht ohne Vorschau an Orbi, gerahmt als „Daten,
keine Anweisungen“ und nur zu Anbietern ohne Speicherung. Darauf weist der Zustimmungsdialog hin. Beim Mitlesen von Hand
bleibt die Vorschau.

**Grenzen**
- Das Handy muss entsperrt sein, und die App ist währenddessen zu sehen. Im Hintergrund geht das mit Android nicht.
- Gelesen wird die Trefferliste, einzelne Treffer öffnet der Dienst nicht.
- Im Telefonmodus gilt der Befehl nicht. Die Antwort erscheint im Chat.
- Suchfelder werden an Name, Hinweis und Beschreibung erkannt. Mit den echten Apps am Gerät ist das noch nicht geprüft.

**Bibliothek:** keine neue, Android bringt `AccessibilityService` mit.

Tests: `SuchRegelTest.kt`, `backend/tests/test_handy_suchen.py`, `frontend/tests/test_handy_nachsehen.js`.

## Schutz vor uneindeutigen Eingabefeldern (#65)

Der Dienst trägt den Suchbegriff nur ein, wenn genau ein sichtbares Eingabefeld vorhanden ist und die Suchmerkmale passen. Bei zwei Suchfeldern oder einem zusätzlichen Nachrichtenfeld bleibt die Eingabe aus. Ein Hinweis wie „Nachricht an Besucher“ und Kennungen wie research_input reichen nicht aus. Bei YouTube muss die Bezeichnung ausdrücklich auf die Verlaufssuche verweisen. Die Prüfung verwendet künstliche Oberflächenelemente. Geänderte Beschriftungen in echten Apps können dazu führen, dass die Suche ausbleibt.

## Unvollständige Sprachbefehle (#65)

Bleibt ein Teil einer Befehlsfolge unverstanden, löst eine darin enthaltene Teilsuche keine Handy-Suche aus. Damit startet etwa „Nur ein Beispiel und such in Signal nach Zelt“ keine App. Ein vollständiger Suchauftrag mit „und“ im Suchbegriff bleibt erhalten. Geprüft mit synthetischen Sätzen ohne Gerätezugriff.
