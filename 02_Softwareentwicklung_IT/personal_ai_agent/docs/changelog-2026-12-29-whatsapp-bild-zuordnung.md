# WhatsApp-Bilder ihrer Nachricht zuordnen (#635, Schritt 1)

`tools/handy/whatsapp_bilder_zuordnen.py` verbindet am Handy jedes in die pCloud hochgeladene WhatsApp-Bild mit seiner Nachricht.

| Befehl (im Projektordner `personal_ai_agent`) | Was passiert |
|---|---|
| `python -B tools/handy/whatsapp_bilder_zuordnen.py` | Probelauf, zeigt nur Zahlen |
| `… --schreiben` | speichert `~/foto_sortierung/whatsapp_bilder_zuordnung.json` |

- **Inhalt je Bild:** genaue Zeit, gesendet oder empfangen, Zeilennummern von Nachricht, Chat und Absender aus der
  WhatsApp-Datenbank. Keine Namen, Rufnummern, Texte oder Dateinamen.
- **Nicht geraten:** Zugeordnet wird über den Dateipfad. Nennt die Sicherung eine Prüfsumme, muss sie zum hochgeladenen Bild
  passen, sonst bleibt das Bild ohne Zuordnung. `belegt` sagt, ob die Prüfsumme geprüft wurde.
- **Weitergeleitete Bilder** behalten alle ihre Nachrichten.
- Kein Netz. Die Sicherung wird wie bisher nur im Arbeitsspeicher entschlüsselt.

Eigenbau, weil nur vorhandene eigene Dateien verbunden werden; keine neue Abhängigkeit.

**Offen:** Lauf mit der echten Sicherung am Handy. Danach Schritt 2, die Anzeige an der Fundstelle.
