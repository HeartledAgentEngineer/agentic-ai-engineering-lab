# WhatsApp-Schlüssel eingeben ohne Ärger mit Zeilenumbrüchen (28.12.2026, Issue #734)

`python -B tools/handy/whatsapp_sicherung_lesen.py --schluessel-ablegen` nimmt den 64-stelligen Schlüssel jetzt so an,
wie WhatsApp ihn zeigt: in Vierergruppen und über mehrere Zeilen.

- Bisher endete die Abfrage beim ersten Zeilenumbruch, der Rest landete in der Shell.
- Neu sammelt `whatsapp_schluessel_eingabe.py`, bis 64 Zeichen da sind. Leerzeichen, Striche und Umbrüche zählen nicht.
- Leeres Enter nimmt den Schlüssel aus der Zwischenablage. Das braucht Termux:API.
- Zu sehen sind nur Sterne und die Anzahl. Überzählige Zeichen werden verworfen.
- Nach fünf Fehlversuchen oder Strg-D bricht die Abfrage ab, gespeichert wird dann nichts.
- Ohne Unix-Terminal bleibt die einzeilige Abfrage mit `getpass`.

**Bibliotheks-Check:** `termios`, `tty` und `select` aus der Standardbibliothek reichen, eine zusätzliche Abhängigkeit am
Handy entfällt.
