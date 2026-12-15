# 08.11.2026 – Bild-Editor: Drehung gehört zum Bild, Rahmen bleiben auf den Gesichtern

## Befund

In den Anlässen öffneten sich Bilder gedreht, die Rahmen lagen daneben und ließen sich kaum
noch bearbeiten. Gemessen in der echten Oberfläche (375 px, ohne Backend, nur erfundene
Testbilder, Rahmen an bekannter Stelle):

| Fall | Versatz vorher | Versatz nachher |
|---|---|---|
| Ungedreht | 0 / 0 | 0 / 0 |
| 480×360 um 90° gedreht | −47 / +47 | 0 / 0 |
| Anderes Bild nach dem Drehen, Knopf nicht berührt | 90° gedreht, −47 / +47 | ungedreht, 0 / 0 |
| 360×480 nach dem Drehen | 60 / −60, Bild ragt 60 px über den Schirm | 0 / 0, im Schirm |

## Ursachen (zwei, sie wirkten zusammen)

1. `_quizEditor` lebt über das Schließen hinaus, und `dreh` wurde beim Öffnen nie
   zurückgesetzt. Ein Tipp auf ⟳ drehte jedes danach geöffnete Bild mit, bis die App neu lud.
2. `rotate()` ändert das Layout nicht. Die Bildbox bekam die gedrehten Maße, das Bild blieb
   aber oben links mit seinen alten Maßen liegen. Dadurch saß es um (Breite − Höhe) / 2 neben
   den Rahmen, die Grenzen `max-width`/`max-height` passten bei 90° auch nicht mehr.

## Änderung (`frontend/app.js`)

- `editorDrehFuerBild`: Die Drehung bleibt nur beim selben Bild erhalten (Kennung, ohne
  Kennung die Bildquelle, weil Objekt-URLs wechseln).
- `editorBildStil` / `editorBildStilAnwenden`: Das gedrehte Bild liegt mittig in der Bildbox,
  bei 90°/270° tauschen die Grenzen.
- Beim Wiederöffnen desselben gedrehten Bildes werden die Rahmen erst nach dem Drehen neu gelegt.
- `griffUmrechnen`: Die Zeilen für 90° und 270° waren vertauscht. Ein Zug am linken oder oberen
  Griff bewegte dadurch die gegenüberliegende Kante (Fund der Hermes-Prüfung, auch auf `main`).
- Cache-Nummer `app.js?v=20261109A`.

## Belege

- `frontend/tests/test_editor_drehung.js`: vor der Änderung rot (Funktionen fehlten), danach grün.
- Griffe: Der Test vergleicht jeden der acht Griffe in allen drei Drehstellungen mit derselben
  Geste im Anzeigeraum. Mit der alten Tabelle 16 Fehler bei 90° und 270°, danach keiner. Das Ziehen
  selbst wurde nicht im Browser nachgespielt.
- Nachmessung im Browser: alle vier Drehstellungen, Querformat, Hochformat, großes Bild,
  erneutes Öffnen: Versatz 0 / 0, Bild im Schirm.

## Grenzen

- Der Nachbau setzt einen Tipp auf ⟳ voraus. Liegt ein Foto schon in der kleinen Ansicht
  schief, ist das eine andere Ursache (z. B. Foto ohne EXIF-Drehung); dafür bleibt der
  Drehknopf, die Drehung wird aber weiterhin nicht dauerhaft gespeichert.
- Nicht am Handy geprüft: Das Gerät war nicht per ADB erreichbar.
