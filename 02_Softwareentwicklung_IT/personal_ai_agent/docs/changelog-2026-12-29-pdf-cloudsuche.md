# PDFs in der ganzen Cloud per Sprache finden (#849)

Paul findet PDFs jetzt in allen Ordnern der pCloud und öffnet sie im Bereich readFREE. Getippt, diktiert oder im Gespräch:

- „Such mal das PDF Mietvertrag in meiner Cloud“
- „Öffne das PDF über die Heizung“
- „Such das PDF Mietvertrag in der Cloud und lies es mir vor“

Gesucht wird in Dateinamen und Ordnernamen. Kleine Hörfehler und zusammengeschriebene Wörter stören nicht. Passt genau ein PDF,
öffnet es sich sofort. Sonst erscheint eine Auswahl mit Ordner und Datum. Mitten in einem Gespräch startet das Vorlesen nicht
von selbst, weil Orbi die Stimme mithören würde.

## Verzeichnis der PDFs

`services/cloud_pdfs.py` merkt sich Name, Ordner, Datum und Kennung der PDFs in `cloud_pdfs.json` im Datenordner auf dem Gerät.
Es entsteht bei der ersten Suche. Erste Treffer erscheinen schon währenddessen. Danach wird es im Hintergrund erneuert, wenn es
älter als ein Tag ist, und ohne Treffer schon nach einer Stunde.

| Leseweg | Messung am 29.12.2026 am PC |
|---|---|
| Ganze Ordnerstruktur in einer Abfrage | bricht ab: zwei Hauptordner enthalten über 430.000 Unterordner |
| Jeder Ordner einzeln | pCloud antwortet nur etwa 1,4-mal je Sekunde |
| Je Ast eine Abfrage, zu große Äste eine Ebene tiefer geteilt (gewählt) | 172 Sekunden, 258 Abfragen, 43.412 Ordner, 13.188 PDFs |

Übersprungen werden `Crypto Folder`, versteckte Ordner und technische Ordner wie `node_modules`. Je Abfrage höchstens 8 MB, je
Einlesen höchstens 1.500 Äste und zehn Minuten. Reicht das nicht, sagt die Oberfläche, dass sehr tiefe Ordner fehlen. Ist die
Cloud nicht erreichbar, kommt eine Fehlermeldung statt „nicht gefunden“.

**Datenschutz:** nur lesend. Dateinamen gehen an kein Sprachmodell und in kein Protokoll. Der gesprochene Satz steht wie jeder
Befehl im Chatverlauf auf dem Gerät.

**Grenzen:** kein Suchen im Text der PDFs, keine Dateien vom PC (#850), kein Bearbeiten (#851). Zum Öffnen gelten 8 MB und 100 Seiten.

**Offen:** Probe am Handy.

Eigenbau, weil pCloud für Python kein gepflegtes offizielles Paket anbietet, das Äste begrenzt und teilt.

**Nachtrag (#867):** Endete das Einlesen genau während einer Antwort, ging ein Fehler verloren und es hieß „nicht gefunden“. Behoben.
