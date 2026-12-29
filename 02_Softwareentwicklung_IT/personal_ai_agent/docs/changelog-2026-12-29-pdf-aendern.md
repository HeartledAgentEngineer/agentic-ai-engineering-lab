# PDF-Seiten auf Zuruf ändern (#851, Teil 1)

Ist im Bereich readFREE ein PDF aus der Cloud offen, lassen sich seine Seiten ändern, getippt, diktiert oder im Gespräch:

- „Dreh Seite 2 nach rechts“
- „Lösche Seite 3 bis 5“
- „Behalte nur Seite 1 und 2“
- „Verschiebe Seite 4 an den Anfang“
- „Lösche Seite 1 und dreh Seite 2 nach rechts“

## Ablauf

1. **Vorschau:** Schritte in Worten, Anfang jeder wegfallenden Seite, neue Reihenfolge, Hinweise zu Unterschrift, Lesezeichen und Feldern.
2. **Speichern:** nur über den Knopf „Neue Fassung speichern“. Ein gesprochenes „Ja“ speichert nicht.
3. **Ablage:** neue Datei „… (geändert TT.MM.JJJJ).pdf“ im selben Ordner. Das Original wird nie überschrieben, umbenannt oder gelöscht.

Hat sich das PDF oder der Auftrag seit der Vorschau geändert, wird nicht gespeichert. Ist nur ein Teil des Satzes verstanden, ändert sich nichts.

## Warum feste Regeln

Kein Sprachmodell liest mit, der Inhalt bleibt auf dem Gerät. Jedes Wort des Satzes muss verstanden sein: „Lösche auf Seite 3 den
Namen“ wird abgelehnt und löscht nicht die ganze Seite 3. Seitenzahlen meinen immer das Original.

## Bibliothek

`pypdf` 7.4: reines Python und damit auch in Termux nutzbar, BSD-Lizenz, letzte Version vom 19.12.2026, keine offene
Sicherheitsmeldung. `pypdfium2` ist zwar vorhanden, braucht aber ein vorgebautes Paket und fehlt in Termux.
Einmal am Handy nötig: `pip install pypdf`. Ohne das Paket nennt der Agent diesen Befehl.

## Grenzen

- Nur PDFs aus der Cloud, bis 8 MB und 100 Seiten. Geschützte PDFs gehen nicht. Scans lassen sich ändern, aber nicht vorlesen.
- Noch nicht gebaut: PDFs zusammenfügen, Notizen, Formularfelder.

**Offen:** Probe mit einer Test-PDF in der echten Cloud und am Handy.
