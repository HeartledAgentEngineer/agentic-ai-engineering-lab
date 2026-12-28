# Bestandsaufnahme für die WhatsApp-Automatik (#604)

`tools/handy/whatsapp_bestand.py` zeigt am Handy, womit die WhatsApp-Automatik (#519) rechnen kann: Größe und Alter des genutzten Suchindex, Zahl der WhatsApp-Abschnitte, Datum der neuesten WhatsApp-Nachricht im Index, Vergleich mit einem Index im Download-Ordner, Zahl, Größe und Alter der Sicherungen, Nachpflege-Job, letzte Läufe und freier Speicher.

**Datenschutz:** Die Ausgabe enthält nur feste Texte, Zahlen, Alter und Datum. Die Sicherung wird nicht geöffnet, der WhatsApp-Schlüssel nicht angefasst, nichts gesendet. Tests prüfen, dass Namen, Texte und Pfade nicht erscheinen und dass das Werkzeug keine Datei verändert.

**Ablauf:** `termux/hintergrund-aktualisieren.sh` startet das Werkzeug beim App-Start nach dem Update, höchstens 60 Sekunden lang. Das Ergebnis liegt in `hermes_diag/whatsapp_bestand.txt` im Download-Ordner. `tools/handy/diag_holen.py` holt es zum PC und zeigt es an. Nach dem ersten Update braucht es einen weiteren App-Start, weil der laufende Start noch das alte Skript benutzt.

Das Lesen der Sicherungsdaten übernimmt das vorhandene `whatsapp_sicherung_pruefen.py`. Eine zusätzliche Bibliothek ist nicht nötig.

Geprüft mit `backend/tests/test_whatsapp_bestand.py` und erfundenen Daten. Am Handy noch nicht gelaufen.
