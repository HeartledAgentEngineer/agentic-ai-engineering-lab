# Changelog 17.11.2026 — Oberanlass: Rückmeldung, Schutz vor Doppelten, Auflösen

**Auslöser (Sebastian am Handy):** „Es passiert leider nichts, wenn ich auf
Zusammenlegen klicke … so kann ich jetzt gar nichts mehr von der Liste sehen."
Der Oberanlass **war** angelegt (5 Unteranlässe, live geprüft) — aber die
Rückmeldung stand unsichtbar unter der Liste, die Auswahl-Leiste blieb offen,
und ein zweiter Klick hätte eine doppelte Gruppe erzeugt.

## Was geändert ist

1. **Rückmeldung dort, wo Sebastian hinschaut:** Die Meldung erscheint jetzt
   **direkt über der Oberanlass-Sektion** (`erzaehl-gruppen-meldung`) **und in
   der Auswahl-Leiste** (`erzaehl-gruppen-auswahl-meldung`) — vorher stand sie
   nur im Hinweis unter der (verdeckten) Liste. Erfolg sagt klar: „Oberanlass
   ‚X' angelegt — er steht jetzt oben in der Liste."
2. **Schutz vor Doppelten:** „Zusammenlegen" prüft **vor** dem Senden, ob genau
   diese Anlässe schon in einem Oberanlass sind → ehrliche Meldung statt einer
   zweiten Gruppe. (Belegt: ein direkter POST mit denselben 5 Kennungen legte
   vorher wirklich eine zweite Gruppe an — der Schutz verhindert genau das.)
3. **„✕ Oberanlass auflösen"** je Karte: nimmt nur die Zusammenfassung weg
   (`aufgeloest: true`, append-only — die vorige Fassung bleibt in der Datei);
   die Anlässe selbst bleiben vollständig erhalten. Neue Backend-Route
   `POST /api/erzaehlen/anlassgruppen/{gruppe_id}/aufloesen`.

## Tests (belegt)

- `backend/tests/test_anlassgruppen.py` +1 (Auflösen verschwindet aus der
  Liste; unbekannte Kennung → ehrlicher Fehler) — **12 passed**.
- `frontend/tests/test_anlassgruppen.js` +5 (Meldungsstellen, Schutz vor dem
  Senden, Auflösen-Knopf, Erfolgstext).
- Lauf: `pytest tests/test_anlassgruppen.py tests/test_frontend_node.py -q` →
  **100 passed**. Cache-Bumps `erzaehlen.js?v=20261116H`, `style.css?v=20261116G`.

## Hinweis (ehrlich)

Ein Prüf-POST beim Debuggen hat in Sebastians echten Daten eine **zweite,
identische Gruppe** angelegt (G-c2abd0dfc14e). Sie lässt sich nach dem 🔄 mit
„✕ Oberanlass auflösen" sauber entfernen — die 5 Anlässe bleiben unberührt.
