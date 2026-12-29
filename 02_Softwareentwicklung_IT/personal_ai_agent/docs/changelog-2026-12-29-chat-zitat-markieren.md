# Chat: Antworten als Zitat, Text gezielt markieren (29.12.2026, Issue #790)

## Antworten auf eine Nachricht

- **Ursache 1:** Frisch gestreamte Antworten hatten keinen Knopf „↩ Antworten“, weil ihre Blase leer angelegt wird. Der
  Knopf ist jetzt immer da und liest den Text erst beim Antippen.
- **Ursache 2:** Das Zitat war in der gesendeten Nachricht nicht zu sehen, nach dem Neuladen stand dort ein technischer
  Klammertext. Jetzt steht es live und im Verlauf als eigener Kasten über der Nachricht.
- **Ursache 3:** Das Zitat wurde erst am Ende der laufenden Antwort verworfen. Wer währenddessen schon das nächste Zitat
  wählte, verlor es. Jetzt gehört es fest zu einer Nachricht, auch wenn diese erst noch wartet.
- Vom Zitat gehen bis zu 2.000 statt 400 Zeichen an das Modell. Zurufe an einen laufenden Hermes-Auftrag enthalten es auch.

## Text markieren

- **Ursache:** Zum Weiterscrollen zieht man den Griff an den oberen Rand. Über der Kopfzeile setzt der Browser das Ende der
  Auswahl an den Anfang des Chats, und alles dazwischen wurde mitkopiert.
- **Lösung:** `frontend/textauswahl.js` lässt während einer Auswahl nur markieren, was seit ihrem Beginn zu sehen war. Beim
  Scrollen kommt jede Nachricht dazu, sobald sie ins Bild rückt. Knöpfe und Kopfzeile sind nicht markierbar.
- **Messung in Chromium** mit 30 erfundenen Nachrichten und Ziehen in die Kopfzeile: vorher 21 markierte Nachrichten,
  jetzt die 4 sichtbaren. Nur die Kopfzeile auszunehmen half nicht.

**Bibliotheks-Check:** kein Paket nötig, der Browser liefert Auswahl und Scroll-Ereignisse.

**Nachweis:** `frontend/tests/test_chat_zitat_auswahl.js`. Mit den Auswahlgriffen am Handy ist es noch nicht erprobt.
