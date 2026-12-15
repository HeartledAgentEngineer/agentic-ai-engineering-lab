# Changelog: Eintrag kann nicht mehr still verschwinden (12.11.2026, morgens)

**Anlass (Sebastian):** Morgens nach dem App-Neustart eine Sprachaufnahme
gemacht — der Eintrag kam nicht an („Nicht gespeichert"), und der gesprochene
Text war danach **weg**. Ursache: Startet das Backend in Termux gerade neu,
schlug der einzige Sendeversuch fehl; die Oberfläche meldete zwar „Nicht
gespeichert — bitte noch einmal", ließ den Text aber nirgends stehen.

## Fix (frontend/alltag.js)

- **Zwei Sendeversuche:** Scheitert der erste Griff (typisch beim Backend-Start),
  wartet die App 2,5 s und versucht es automatisch noch einmal.
- **Nie wieder verlieren:** Kommt auch dann nichts zurück, setzt die App den
  Text ins Textfeld (Feld wird sichtbar) und sagt: „Nicht angekommen — dein
  Text steht im Textfeld, noch einmal senden." Ein Tipp genügt.
- **Leere Aufnahme wird gesagt:** Statt stillem Abbruch: „Aufnahme war leer —
  bitte noch einmal sprechen."

## Belege

- `frontend/tests/test_alltag_robust.js` (neu, alle grün) + `test_alltag.js`
  (bestanden). Cache-Bump alltag.js `20261112B`.

## Offen

- Die genaue Ursache auf dem Gerät (was genau das Backend/Log meldete) bleibt
  zu bestätigen — der Fix macht den Eintrag unabhängig davon robust.
