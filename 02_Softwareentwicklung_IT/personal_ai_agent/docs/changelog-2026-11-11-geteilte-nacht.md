# Changelog 11.11.2026: Eine Nacht je Tag, auch geteilt (Fehlerbehebung)

## Fehler
`_naechte_je_tag` (Grundlage fast aller Schlaf-Auswertungen in Chat und Wochenübersicht) baute ein Wörterbuch `{nacht_zum: block}`. Bei mehreren Nachtblöcken zum selben Tag blieb nur der **letzte** übrig:

1. **Geteilte Nacht:** Bei einer Wachlücke über 3 Stunden, z. B. 22:00–01:00 und 05:30–08:00, macht `schlafbloecke` daraus zwei Blöcke. Gezählt wurde nur der zweite Teil, also 2 Std. 30 Min. statt 5 Std. 30 Min.
2. **Abendschlaf am selben Tag:** Ein Schlaf, der nach 19 Uhr beginnt (z. B. 20:00–23:30), ist kein Nickerchen und endet am selben Tag. Er sortiert hinter die Nacht und **ersetzte sie ganz**.

Ursache: das Wörterbuch überschreibt; der Docstring von `_nacht_und_tag` verspricht seit dem 03.11. das Zusammenzählen.

## Reparatur
- Zur Nacht zum Tag D zählen (`_nacht_tag`):
  - Blöcke, die **vor D 12:00 beginnen** (auch ab dem Vorabend, wenn sie über Mitternacht gehen),
  - Blöcke, die **am Vortag ab 18 Uhr beginnen** und vor Mitternacht enden (Hermes-Einwand R2: 22:00–23:30 und 03:30–07:30 mit 4 Std. Lücke waren vorher zwei Nächte, eine davon falsch zum 09.11.).
- Ein Abendschlaf an D gehört nicht zur Nacht zum D. Ohne Morgenteil ist er gar keine Nacht, sonst hätte diese „Nacht“ ein Aufwachen am Vorabend.
- Tagschlaf mit Beginn zwischen 12 und 18 Uhr über 3 Std. (weder Nickerchen noch Nacht) bleibt draußen.
- Mehrere Teile werden in Beginn-Reihenfolge verbunden (`_nacht_verbinden`):
  - Schlaf und Phasen werden summiert.
  - Einschlafen kommt vom ersten Teil, Aufwachen vom letzten.
  - Die Lücke zählt als eine Wachphase und als Wachminuten, so wie Lücken innerhalb eines Blocks.
  - Phasen gelten nur als bekannt, wenn beide Teile sie haben.
- Die Listen `abschnitte`, `wachphasen` und `phasen` tragen beide Teile (Hermes-Hinweis R1: vorher hätten sie nur den zweiten Teil gezeigt).
- Einfache Nächte, Schichtschlaf (z. B. 08:00–15:00) und Nickerchen bleiben unverändert.

`schlafbloecke` selbst und damit der Tagesablauf (eine Zeile je Block) bleiben unverändert.

## Wirkung
Betroffen sind alle Bausteine über `_naechte_je_tag`: Schlaf×Stimmung, Einschlafzeit, Tiefschlaf und Aufwachen, Gefühle nach Schlaf, Nickerchen mit der Nacht danach, Abend-Anspannung und die Tageszeilen der Wochenübersicht.

## Prüfung
- `tests/test_alltag_geteilte_nacht.py`: 12 Tests mit erfundenen Daten.
  - 5 waren vor der ersten Reparatur rot.
  - Der Mitternachtsfall aus R2 war vor der zweiten Reparatur rot.
  - Die übrigen sichern einfache Nacht, Schichtschlaf, Nickerchen, Tagschlaf, Abendschlaf allein und die 18-Uhr-Grenze ab.
- Am Handy nicht ausprobiert.
