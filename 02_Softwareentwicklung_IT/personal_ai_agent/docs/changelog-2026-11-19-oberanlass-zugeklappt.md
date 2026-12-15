# Changelog 19.11.2026 — Oberanlass bleibt zugeklappt, die Anlassliste bleibt bedienbar

**Auslöser (Sebastian):** Fünf Anlässe aus Oktober 2003 als Unteranlässe in den
Oberanlass „Urlaub“ gelegt. Danach standen sie nicht mehr normal in der
Anlassliste, wurden „immer größer“ dargestellt, und die Ansicht war nicht mehr
bedienbar.

## Ursache (gemessen, nicht vermutet)

`.erzaehl-gruppe-kinder` hatte `display: flex`. Eine eigene `display`-Regel
schlägt die Browser-Regel `[hidden] { display: none }`. `kinder.hidden = true`
hatte deshalb keine Wirkung, und **jeder Oberanlass stand dauerhaft
aufgeklappt** da, mit allen Unteranlässen, der Tage-Box und den Knöpfen. Der
Pfeil wechselte beim Antippen, die Box blieb aber stehen.

Die Oberanlass-Sektion liegt in derselben Flex-Spalte wie die Anlassliste. Die
Liste (`flex: 1; overflow-y: auto`) darf bis auf 0 schrumpfen, die Sektion nicht.
Jeder weitere Unteranlass machte die Sektion also größer und die Liste kleiner.

Messung mit erfundenen Daten (Oberanlass „Urlaub“ mit 5 Unteranlässen,
30 Listenzeilen, echtes `style.css`, Spalte 600 px hoch):

| | Kinder-Box (zugeklappt) | Oberanlass-Sektion | Anlassliste |
|---|---|---|---|
| vorher | `display: flex`, **495 px** trotz `hidden` | 550 px | **14 px** |
| nachher, zugeklappt | `display: none`, 0 px | 40 px | 500 px |
| nachher, aufgeklappt | sichtbar | 247 px (höchstens 40 vh, scrollt selbst) | 293 px |

Am 06.10.2026 gab es denselben Fehler schon einmal (`.erzaehl-spalte[hidden]`,
siehe `style.css`). Im Changelog vom 17.11. steht schon der Satz „so kann ich
jetzt gar nichts mehr von der Liste sehen“. Das war dieselbe Ursache, wurde aber
damals als Problem mit der Rückmeldung behandelt.

## Was geändert ist

1. `style.css`: `.erzaehl-gruppe-kinder[hidden] { display: none; }`.
   Zugeklappt heißt jetzt wirklich zugeklappt.
2. `style.css`: `.erzaehl-gruppen` bekommt `flex: 0 0 auto; max-height: 40vh;
   overflow-y: auto`. Auch aufgeklappt kann die Sektion die Anlassliste nicht
   mehr verdrängen. Sie scrollt dann selbst.
3. Nach dem Codex-Einwand (Prüfrunde 3) hatten zwei weitere Boxen denselben
   Fehler: die Auswahlleiste `.erzaehl-gruppen-auswahl` (stand schon beim
   Öffnen als leerer gestrichelter Rahmen da und blieb nach „Abbrechen“ stehen)
   und die Auswahl `.erzaehl-anlass-hinzu-wahl` („Zu einem anderen Anlass“,
   blieb als leerer Rahmen stehen). Beide haben jetzt ihre `[hidden]`-Regel.
4. Cache-Bump `style.css?v=20261201A` in `index.html` (zuletzt nach dem
   Zusammenführen mit `main` am 01.12.). Beim Zusammenführen
   mit `main` bleiben die Breitenregeln aus #121 in `.erzaehl-gruppen`
   erhalten. Der Test-Abschnitt dieses Fixes ist Nummer 14, weil 10 bis 13
   inzwischen auf `main` belegt sind.

**Nachtrag 22.11.2026 (Zusammenführen mit `main`):** Der Umbau „Oberanlässe auf
gleicher Ebene in die Liste“ (48afdaeb) hat die aufklappbare Kinder-Box
ersetzt. Oberanlässe stehen jetzt als eigene Zeile in der Liste, und die
Sektion oben enthält nur noch Meldung und Anlegen-Knopf. Der ursprüngliche
Auslöser existiert dort also nicht mehr. Die Regel `.erzaehl-gruppe-kinder[hidden]`
bleibt neben ihrer (jetzt ungenutzten) Grundregel stehen und ist harmlos. Weiter
nötig sind die `[hidden]`-Regeln für die Auswahlleiste und die
„Zu einem anderen Anlass“-Auswahl: Beide werden auf `main` weiterhin per
`hidden` geschaltet und hätten ohne die Regel einen leeren Rahmen gezeigt.
Die Test-Prüfung auf die Kinder-Box ist entfallen.

Die Unteranlässe im Oberanlass sind weiterhin chronologisch nach Anlassdatum
geordnet (seit 17.11.). Sie stehen außerdem weiter als eigene Zeilen in der
Anlassliste, wie bisher vorgesehen. Daten und Backend sind unverändert.

## Tests

- `frontend/tests/test_anlassgruppen.js` hat einen neuen Abschnitt 14. Er sucht
  im Oberanlass-Block die Elemente, die per `hidden` ausgeblendet werden. Ihre
  Klasse holt er aus dem JavaScript (`x.className = '…'`) oder, wenn das Element
  per ID geholt wird (`gruppenEl`/`el`/`getElementById`), aus `index.html`.
  Für jede dieser Klassen mit eigener `display`-Regel verlangt er das passende
  `[hidden]`-Gegenstück. Dazu prüft er die Höhenbegrenzung der Sektion.
  Grenze: Elemente, die auf anderem Weg geholt werden (z. B. `querySelector`),
  sieht er nicht.
  Erste Fassung: vor der Reparatur **4 FEHL**, danach grün. Nach dem
  Codex-Einwand erweitert: **2 FEHL** (die beiden Boxen aus `index.html`),
  danach alle grün (Exit 0).
