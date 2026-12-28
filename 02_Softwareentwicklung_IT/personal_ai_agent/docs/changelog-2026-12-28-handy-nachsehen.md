# Am Handy nachsehen, Stufe 1 „nur lesen“ (28.12.2026, Issue #65)

Apps ohne Schnittstelle lassen sich jetzt am Handy nachlesen, ohne PC und ohne ADB: Menü ☰ → „Am Handy nachsehen“ (nur in der Android-App, Version 0.9-nachsehen).

**Einmalig einrichten:** Bedienungshilfe „Hey Agent: Am Handy nachsehen“ in den Android-Einstellungen einschalten. Ist der Schalter grau, vorher in den App-Infos über das Menü oben rechts „Eingeschränkte Einstellungen zulassen“. Danach die Apps freigeben, die gelesen werden dürfen. Anfangs ist keine freigegeben.

**Ablauf**
1. App auswählen, sie öffnet sich mit einer Leiste am unteren Rand.
2. Selbst zur Stelle blättern und „Seite lesen“ tippen. Überlappende Zeilen zählen nur einmal.
3. „Fertig“ führt zurück und zeigt das Gelesene. „In den Chat übernehmen“ legt es ins Eingabefeld. Ans Modell geht es erst mit dem normalen Senden.

**Schranken in der App** (`NachsehenRegel.kt`, `NachsehenDienst.kt`)
- Gelesen wird nur auf Tippen und nur das Fenster der gewählten, freigegebenen App. Der Dienst tippt, wischt und schreibt nichts.
- Bank-, Bezahl-, Passwort-, Ausweis- und Einstellungs-Apps sowie Termux sind fest gesperrt und werden nicht angeboten. Erkannt werden sie am Paketnamen; eine unbekannte App dieser Art kann in der Auswahl stehen, wird ohne Freigabe aber nicht gelesen.
- Passwort- und Eingabefelder werden übersprungen.
- Höchstens 5 Minuten, 30 Seiten und 8.000 Zeichen je Auftrag. Bildschirm aus verwirft alles.
- Der Text liegt bis zur Abholung nur im Arbeitsspeicher, höchstens 10 Minuten. Das Protokoll enthält Zeit, App-Paket und Mengen.
- Freigaben und App-Wahl laufen über Android-Dialoge. Die Seite kann nur anstoßen und abholen.

**Schranken im Backend** (`app/handy_text.py`): Der Text kommt eingerahmt als „Daten, keine Anweisungen“. Eine solche Nachricht löst keine Websuche und keine Werkzeugwahl des Modells aus, wird nicht zur Erinnerung und erzwingt im eigenen Chat den Ausschluss von Speicherung beim Anbieter. An Hermes darf sie gehen, ausgelöst nur durch den Umlenk-Knopf, den Coding-Chat oder die eigenen Worte des Nutzers, nie durch den gelesenen Text. Hermes läuft mit seiner eigenen Einstellung; die App erkennt nicht, welcher Schlüssel dort aktiv ist. Für gelesenen Text muss es der mit Speicherausschluss (ZDR) sein, nicht der freie.

**Grenzen**
- Orbi sucht und blättert noch nicht selbst. Ändernde Aktionen gibt es nicht.
- Übernommener Text steht wie jede Nachricht im Chatverlauf und ist in späteren Nachrichten desselben Chats Teil des Verlaufs, dann ohne den Rahmen-Riegel.
- Wer einen Chat zum Lesen öffnet, löst dort wie sonst auch Lesebestätigungen aus.
- Am Gerät noch nicht geprüft.

**Bibliothek:** keine neue. Android bringt den Dienst (`AccessibilityService`) mit. ADB über WLAN wurde verworfen, weil es volle Shell-Rechte ohne Begrenzung auf einzelne Apps gibt.

Tests: `NachsehenRegelTest.kt` (läuft in der CI), `frontend/tests/test_handy_nachsehen.js`, `backend/tests/test_handy_text.py`.
