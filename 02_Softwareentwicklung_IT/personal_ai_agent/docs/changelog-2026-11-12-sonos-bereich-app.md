# Changelog: Sonos-Bereich in der App (SONOS-S2, 12.11.2026)

**Wunsch Sebastian:** Handy auf den Tisch legen, Music Drop einschalten (Kachel
oder hier), das Handy hört mit und senkt die Sonos-Musik, solange es laut ist.

## Was neu ist

- **Neuer Tab „🔊 Sonos"** (zwischen Alltag und Orbit) mit eigenem Blatt:
  - Großer Schalter **„🎙 Zuhören einschalten / ⏹ Zuhören beenden"** —
    schaltet `POST /api/sonos/drop` und startet/stoppt den Sensor.
  - **Live-Pegelbalken** (RMS aus dem Mikrofon, ~8×/s an `/api/sonos/pegel`),
    Anzeige von Wirkschwelle + Grundpegel + Ziel.
  - **Einstellungen:** Duck-Ziel, Schwelle, Nachlauf, Box-Adressen (werden
    gespeichert, `POST /api/sonos/boxen`), Statuszeile mit den Gruppen.
- **Mikrofon nur nach bewusstem Tipp** — oder wenn der Modus im Backend schon
  an ist (dann hat der Nutzer ihn selbst eingeschaltet, z. B. per Kachel).
  Nichts wird aufgezeichnet; das Sheet-Schließen lässt den Sensor weiterlaufen
  (Handy liegt auf dem Tisch) — erst „Zuhören beenden" stoppt ihn.
- `app.js`: Tab-Logik um `sonos` erweitert (Umschaltung, Öffnungsroutine
  `window.sonosOeffnen`, Schließen-Knopf, Backdrop); `index.html` + `style.css`
  um Tab, Blatt und Stil ergänzt.

## Belege

- `frontend/tests/test_sonos.js` (neu): **alle Prüfungen bestanden** —
  Pegel-RMS-Fälle, Knopf-/Status-/Gerätetexte, Struktur (Tab, Blatt, Script,
  app.js-Anbindung, Modul-Routen, Mikrofon erst im Startpfad).
- `test_tab_leiste.js` (um den Sonos-Tab erweitert) grün; `test_alltag.js`
  grün; `node --check` auf app.js/sonos.js/alltag.js sauber.
- „Mikrofon wird nur im Startpfad geöffnet" und „Schließen stoppt den Sensor
  nicht" sind als Prüfungen festgehalten.

## Offen (ehrlich)

- **Handy-Abnahme** (Sensor + Ducking am echten Gerät) mit Sebastian — die
  Box-Adressen kommen beim Einrichten ins Feld; Live-Schreibzugriffe an den
  Boxen nur mit seinem Wissen.
- Tab-Leiste hat jetzt **6 Tabs** — am 434-px-Handy prüfen, ob alle sichtbar
  sind (ggf. Beschriftungen kürzen).
- Sprachbefehl „öffne Sonos" folgt (der Sprachagent-Punkt).
