# PDF auf Zuruf ergänzen (#851, Teil 2)

Ist im Bereich readFREE ein PDF aus der Cloud offen, geht neben Seitenänderungen jetzt auch:

| Satz | Wirkung |
|---|---|
| „Schreib auf Seite 2 die Notiz: Unterschrift fehlt“ | Notizsymbol oben links auf der Seite |
| „Trag im Feld Ort Musterstadt ein“, „Setze das Feld Ort auf Musterstadt“ | füllt ein Textfeld aus |
| „Kreuze das Feld Newsletter an“ | setzt ein Häkchen |
| „Häng das PDF Anlage an“, „Häng das PDF Deckblatt vorne an“ | fügt ein anderes PDF aus der Cloud an |

- **Ein Satz ist ein Auftrag.** Zwei Aufträge in einem Satz werden nicht halb ausgeführt.
- **Ablauf wie bei den Seiten:** Vorschau, dann Knopf, dann neue Datei neben dem Original. Die Prüfsumme gilt für den Satz und alle beteiligten PDFs.
- **Nie geraten:** Passen mehrere PDFs oder Felder, nennt der Agent sie und fragt nach. Ein unbekanntes Feld zeigt die vorhandenen Namen.
- **Inhalte bleiben auf dem Gerät:** feste Regeln in `services/pdf_ergaenzen.py`, kein Sprachmodell. Getippte Feldwerte und Notizen für das
  offene PDF gehen nie in den Chat, auch wenn der Satz nicht verstanden wird.
- **Bibliothek:** `pypdf`, schon vorhanden aus Teil 1.

## Grenzen

- Die Notiz ist ein Symbol zum Antippen im PDF-Programm, kein aufgedruckter Text. Einfache Anzeigen blenden sie womöglich aus.
- Auswahllisten und Gruppen mit mehreren Möglichkeiten gehen noch nicht. Zusammen höchstens 100 Seiten.

**Offen:** Probe mit einer Test-PDF in der echten Cloud und am Handy.
