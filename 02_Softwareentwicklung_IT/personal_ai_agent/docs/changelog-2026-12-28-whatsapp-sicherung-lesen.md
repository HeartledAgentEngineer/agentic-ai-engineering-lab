# WhatsApp-Sicherung am Handy lesen, erst nur zählen (28.12.2026, Issue #519, Stufe 6)

`tools/handy/whatsapp_sicherung_lesen.py` entschlüsselt die Ende-zu-Ende-Sicherung `msgstore.db.crypt15` und zählt, was darin steht. Es importiert nichts, sendet nichts und startet nicht von selbst.

**Ausgabe:** Größe und Alter der Sicherung, Einträge gesamt und mit Text, Tag der neuesten Nachricht, Zahl der Nachrichten nach dem letzten Tag im Suchindex sowie Anzahl, Alter und Inhaltsart der Zusatzdateien (`msgstore-increment…`). Keine Namen, Nummern, Texte oder Pfade, auch nicht in Fehlermeldungen.

**Schutz**
- Klartext nur im Arbeitsspeicher, SQLite ohne Zwischendateien, Speicherabbilder bei einem Absturz abgeschaltet.
- Der Inhalt wird erst benutzt, wenn die Echtheitsmarke (GCM-Tag) stimmt. Falscher Schlüssel, unbekannter Aufbau oder beschädigte Datei beenden den Lauf ohne Zahlen.
- Obergrenzen für Datei und entpackten Inhalt (`--max-mib`, `--max-klartext-mib`).
- Schlüssel nur aus `~/.config/agent/wa_sicherung.key` mit Rechten 600, nie als Argument. `--schluessel-ablegen` fragt ihn unsichtbar ab und überschreibt nichts. Wer Zugriff auf diese Datei und die Sicherung hat, kann die Chats lesen.

**Bibliothek:** Die Kryptografie kommt aus `cryptography` (am Handy `pkg install python-cryptography`, am PC und in der CI über `requirements-dev.txt`). `wa-crypt-tools` ist nicht eingebaut, weil die veröffentlichte Fassung ungeprüften Inhalt zurückgibt und unter GPL steht. Aus dem Projekt stammt nur die Formatbeschreibung.

**Aufruf am Handy** (im Projektordner):

```
python -B tools/handy/whatsapp_sicherung_lesen.py --schluessel-ablegen
python -B tools/handy/whatsapp_sicherung_lesen.py
```

**Grenzen:** Zum Anfang der Datei gibt es zwei widersprüchliche Beschreibungen; der Leser versteht beide. Nachrichten in Zusatzdateien werden nicht mitgezählt, nur deren Inhaltsart. Eine mehrteilige Hauptsicherung (ZIP) wird erkannt und abgelehnt. Geprüft mit `backend/tests/test_whatsapp_sicherung_lesen.py` und selbst gebauten, erfundenen Sicherungen; an einer echten Sicherung noch nicht gelaufen.
