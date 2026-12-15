# Alltagsansicht war leer — Ursache gefunden und behoben (13.11.2026)

Sebastian: „sehe meine Altagseinträge ab den 3.11 nicht mehr … kann auch nicht
mehr zurück gehen, als wären die Daten wo anders."

## Der Befund (am Gerät belegt)

**Die Daten waren nie weg.** Alle Routen lieferten sie: `/api/alltag/tag` für
den 3., 5., 10., 12.11. mit Einträgen, `/api/alltag/woche` mit 1–7 Einträgen je
Tag. Auch `alltag-tag-liste` und die Wochenliste waren im DOM vorhanden.

**Der Fehler lag im Frontend:** Die App hielt im WebView eine **alte
`index.html`** (aus dem Service-Worker-Cache `personal-ai-agent-v18`), lud aber
das **neue `alltag.js`**. Das neue Skript verdrahtet Knöpfe, die in der alten
Seite fehlen — die erste ungeschützte Zeile

```js
el('bericht-vorschau-zu').addEventListener('click', …);
```

warf `TypeError: Cannot read properties of null (reading 'addEventListener')`
und **riss die komplette Initialisierung ab** — deshalb blieb die Alltagsansicht
leer (auch das Blättern, weil `aktualisieren`/`tagWechseln` nie verdrahtet
wurden).

Belegt per WebView-Debugging (CDP über `adb forward`): `Runtime.exceptionThrown`
mit genau dieser Meldung in `alltag.js?v=20261113B`, und nach einem
`Page.reload(ignoreCache)` waren alle Elemente wieder da.

## Der Fix

**Null-sichere Verdrahtung in `frontend/alltag.js`:** Neue kleine Funktion

```js
function dran(id, ereignis, funktion) {
    const knoten = el(id);
    if (knoten) knoten.addEventListener(ereignis, funktion);
}
```

Alle **20** ungeschützten `el('…').addEventListener(…)`-Zeilen wurden auf `dran(…)`
umgestellt. Fehlt künftig ein Element (egal aus welchem Cache-Stand), bleiben
alle übrigen Funktionen der Ansicht erhalten — ein einzelner fehlender Knopf
kann nie mehr die ganze Ansicht ausfallen lassen.

Cache-Bump `alltag.js?v=20261113C`.

## Tests

- `frontend/tests/test_alltag_mahlzeiten.js`: neuer Abschnitt 6 — `dran()`
  existiert, prüft auf `null`, und **keine** ungeschützte
  `el(…).addEventListener`-Zeile mehr im Skript; die zwei bestehenden
  Verdrahtungs-Prüfungen auf `dran(…)` umgestellt.
- `backend/tests/test_frontend_node.py`: **83 passed** (alle Node-Tests).

## Merksatz fürs Deployen

Bei Cache-Mischständen (alte Seite, neues Skript) darf Frontend-Code **nie** an
einem fehlenden Element sterben. Neue Knöpfe immer über `dran(…)` verdrahten.

## Nachtrag am Gerät (15.11.2026)

Der Crash hatte **mehr** als die Anzeige getroffen: Auch der **Schlaf-Abgleich**
und **neue Einträge** liefen seit dem Update am 12.11. nicht mehr (letzter
Abgleich 12.11. 18:00, danach 13./14./15.11. leer).

Nach dem Fix und einem **Kaltstart am Gerät** (App komplett beenden und neu
öffnen) lief der Abgleich sofort wieder: `letzter_abgleich` 15.11. 10:37,
vier Nächte nachgeholt (12.→13., 13.→14., 14.→15. und die Nacht zum 15.11.).
„Heute" zeigt die Nacht 23:37–07:53 (8 Std. 5 Min.), die Woche alle 7 Tage,
Blättern bis 3.11. funktioniert.

**Merksatz:** Der Alltag-Abgleich und die Erfassung hängen am Aufbau der
Alltagsansicht — fällt die aus, wird auch nicht mehr gespeichert. Bei
„seit Tag X nichts mehr da" deshalb immer beides prüfen: `/api/alltag/tag`
(Anzeige) und `/api/alltag/schlaf/stand` (Abgleich-Zeitpunkt).
