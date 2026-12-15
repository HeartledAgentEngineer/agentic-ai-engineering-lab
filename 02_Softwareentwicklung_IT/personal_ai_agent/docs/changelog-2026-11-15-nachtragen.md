# Tage nachtragen in der normalen Ansicht (15.11.2026, S1)

Sebastian: „ich möchte bitte über die normale ansicht auch tage nachtragen
können, gestern und vorgestern zum beispiel."

## Was neu ist

Blättert man im Tagesablauf auf einen vergangenen Tag, erscheint unter der
Liste ein Hinweis mit Uhrzeit-Feld:

> „Nachtragen für diesen Tag ab **[12:00]** Uhr — Sprechen oder Tastatur trägt
> dann hier ein."

- **Sprechen und Tastatur tragen dann für den ANGEZEIGTEN Tag ein** (nicht für
  heute). Die Uhrzeit kommt aus dem Feld (Standard 12:00); nennt das Diktat
  eigene Zeiten („von 14 bis 15 Uhr"), gewinnen die — sie liegen dann auf dem
  angezeigten Tag.
- Auf „Heute" bleibt alles wie bisher (Feld und Hinweis sind versteckt).
- **Kein Anschluss an heutige Einträge:** Ein Nachtrag beginnt NICHT dort, wo
  der letzte heutige Eintrag endete.

## Technik

- `backend/app/router/alltag.py` (`POST /api/alltag/eintrag`): neue optionale
  Felder **`datum`** (JJJJ-MM-TT) und **`zeit`** (HH:MM). Ist `datum` gesetzt,
  wird „jetzt" auf diesen Tag gelegt (mit der Uhrzeit aus `zeit`, Standard
  12:00) und `anschluss_von` ausgeschaltet. Kaputtes `datum`/`zeit` → 400,
  nie 500.
- `frontend/alltag.js`: `alltagSenden` schickt `datum`/`zeit` mit, sobald der
  angezeigte Tag nicht heute ist (gilt für Sprache UND Tastatur); die
  Nachtrag-Zeile wird in `tagZeichnen` ein-/ausgeblendet.
- `frontend/index.html`: `#alltag-nachtrag` mit `#alltag-nachtrag-zeit`
  (`type="time"`, Standard 12:00). Cache-Bump `alltag.js?v=20261113E`.

## Tests (alle grün)

- `backend/tests/test_alltag_schlafbloecke_anschluss.py` (+5): Eintrag landet am
  Zieldatum, Standard 12:00 ohne Zeitangabe, kaputtes Datum → 400, kaputte Zeit
  → 400, kein Anschluss an heutige Einträge.
- `frontend/tests/test_alltag_nachtrag.js` (neu, 7 Prüfungen): Hinweis + Feld in
  der Seite, `datum`/`zeit` gehen mit, nur auf vergangenen Tagen, Ein-/Ausblenden.
- `backend/tests/test_frontend_node.py`: neue Testdatei eingetragen.

## Plan

Gehört zu `.hermes/plans/2026-11-15-nachtragen-und-ansichten.md` (S1 von S1–S5;
als Nächstes: S2 Mahlzeiten tagesweise und anpassbar).
