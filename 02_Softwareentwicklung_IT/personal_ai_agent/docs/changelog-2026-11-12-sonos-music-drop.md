# Changelog: Sonos Music Drop im Handy-Backend (12.11.2026)

**Wunsch (Sebastian, 12.11.):** Handy auf den Tisch legen, Music Drop über die
Schnelleinstellungskachel einschalten; das Handy hört mit und senkt die
Sonos-Musik, solange es laut ist — danach wieder hoch.

Dieser Schritt ist das **Fundament im Backend** (läuft auf dem Handy selbst,
unabhängig vom PC). Bedienung in der App und die Kachel folgen als eigene
Schritte.

## Was neu ist

- `backend/app/services/sonos_drop.py` — Sonos-Steuerung **ohne neue Pakete**
  (SOAP über httpx, Port 1400): Zonen lesen, Lautstärke lesen/setzen.
  Ducking-Engine mit denselben Hauswerten wie die PC-App (Attack 3 Blöcke,
  Nachlauf, Snapshot/Restore).
- **Einschwingen (3 s):** Nach dem Anschalten wird nur die Umgebung gelernt
  (Musik als Grundpegel), nicht geduckt. Danach hebt kein Ereignis mehr den
  Boden an — sonst „rennt" der Grundpegel jeder Sprache weg (Befund aus den
  Tests).
- **Sensor-Timeout (6 s):** Bleibt der Mikrofon-Pegel aus (Bildschirm/Sensor
  weg), wird die Musik ehrlich zurückgeholt; ein Wächter-Thread räumt auch
  ohne Seitenaufrufe auf.
- Nur Gruppen in `PLAYING` werden geduckt; ist eine Box schon leiser als das
  Ziel, passiert nichts.
- Routen (`backend/app/router/sonos.py`, am API-Key wie alle anderen):
  - `GET  /api/sonos/stand`   — Modus, Gruppen, Lautstärken, Pegel-Frische
  - `POST /api/sonos/drop`    — `{an, duck_ziel?, schwelle?, nachlauf_s?}`
  - `POST /api/sonos/pegel`   — `{wert}` (0..1), ~10–20×/s vom Sensor
  - `POST /api/sonos/boxen`   — Box-Adressen merken (Einstellungen)
- Einstellungen (Boxen, Ziel, Schwelle, Nachlauf) liegen als `sonos_drop.json`
  auf dem Gerät (`SONOS_DROP_PFAD` überschreibt, wie bei den anderen Diensten).

## Belege

- `backend/tests/test_sonos_drop.py` + `test_sonos_router.py`:
  **26 passed** (synthetisch: Fake-Boxen, Fake-Uhr; SOAP-Parsing mit
  synthetischem XML). Decken: Duck genau einmal, Nachlauf, Sensor-Timeout,
  Grundpegel, Pause-/Leise-Skip, mehrere Gruppen, Einschwingen, Fehlerpfade,
  Persistenz, API-Key-Anbindung in `main.py`.

## Offen (ehrlich)

- **Live-Test an den echten Boxen** nur mit Sebastians Wissen (Hausregel);
  die Box-Adressen werden beim Einrichten eingetragen.
- Bedienung in der App (Zuhören-Knopf, Pegelmeter) und die
  **Schnelleinstellungskachel** sind die nächsten Schritte (Plan 12./13.).
- Pegel-Trennung Musik↔Sprache ist beim Live-Test mit den sichtbaren
  Live-Werten feinjustierbar (Schwelle/Ziel/Nachlauf sind Regler).

## Datenschutz

Mikrofon nur nach bewusstem Einschalten; es wird **nichts aufgezeichnet** —
nur Pegelwerte im Speicher. Alles bleibt im Heimnetz zwischen Handy und Boxen.
