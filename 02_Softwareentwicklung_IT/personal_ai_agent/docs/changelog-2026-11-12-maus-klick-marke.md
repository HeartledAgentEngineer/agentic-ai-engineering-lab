# Rote ✕-Marken im Bild-Editor mit der Maus klickbar — 12.11.2026

## Was

In `frontend/app.js` (`rahmenElement`) reichen die Marken (rotes ✕ und das
„unbekannt"-Namensschild) ihren `pointerdown` jetzt **nicht mehr an den Rahmen**
durch (`stopPropagation`).

## Warum

Der Rahmen ist ziehbar (`rahmenZiehbar` + `setPointerCapture`). Weil die Marken
Kinder des Rahmens sind, startete ein Klick auf die Marke das Zieh-Verhalten des
Rahmens — und durch das Pointer-Capture landete der Maus-`click` beim Rahmen
statt bei der Marke: Die roten ✕ ließen sich mit der Maus nicht anklicken
(Befund Sebastian 11.11.2026, PC-Browser; am Touch-Gerät ging es über den
Touch-Pfad, deshalb fiel es dort nicht auf).

## Belege 12.11.2026

- `node --check frontend/app.js` OK; `test_bild_editor_b4.js` alle 142 Prüfungen
  bestanden; `pytest tests/test_frontend_node.py` **72 passed**.
- Echter Maus-Test durch Sebastian im PC-Browser (nach Handy-Pull) — offen bis
  zur Rückmeldung.
