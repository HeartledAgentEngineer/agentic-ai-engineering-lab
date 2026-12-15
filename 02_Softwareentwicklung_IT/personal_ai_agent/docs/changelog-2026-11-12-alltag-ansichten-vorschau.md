# Changelog: Mahlzeiten-Ansicht + Bericht-Vorschau im Alltag (12.11.2026)

**Sebastians Bitten:** „brauch im Alltag eine Gesamtansicht — eine für
Mahlzeiten, auch um Mahlzeiten manuell nachzutragen" und „ich möchte den
PDF-Preview in der App sehen".

## Mahlzeiten-Ansicht (`GET /api/alltag/mahlzeiten`, `POST /api/alltag/mahlzeit`)

- Abschnitt **„Mahlzeiten"** im Alltag-Blatt: Liste der letzten 14 Tage
  (Tag · Zeit · Was) aus den `essen`-Feldern — das ist die Gesamtansicht.
- **Manuell nachtragen:** Zeit (`type=time`) + Was → Knopf „＋ Eintragen" →
  neuer Eintrag (`aktivitaet` „Mahlzeit", 30 Minuten, `explizite_zeit`, damit
  der Anschluss-Lauf ihn nicht verschiebt). Ehrliche Fehler (Zukunft, leeres
  Was, kaputte Zeit → 400).
- Liste ohne `innerHTML` (Projektregel; der bestehende Auswahl-Test greift).

## Bericht-Vorschau in der App

- Der Bericht (3/7 Tage) erscheint jetzt **im App-Fenster** (iframe-Vorschau,
  Overlay über allem) — Lesen direkt in der App, wie gewünscht.
- Darunter **„🖨 Als PDF speichern"**: auf dem Handy der Android-Druck
  („In Dateien speichern"), im Browser ein Fenster/Download. Schließen-Knöpfe
  oben rechts und unten.

## Zwei Test-Fixes (vom vollen Lauf gefunden)

- `app.js`: `user-select:none` am Leisten-Griff entfernt (der
  Auswahl-Test verbietet Inline-Blocker; `touch-action:none` bleibt).
- `style.css`: Der neue Vorschau-Block steht VOR der ersten
  `.datenstand`-Regel (der Datenstand-Test verbietet `position: fixed` im
  CSS-Rest danach).

## Belege

- Backend: `test_router_mahlzeiten_liste_und_nachtragen` (Liste, Nachtragen,
  400-Fälle) — 21 passed in der Anschluss-Datei.
- Frontend: `test_alltag_mahlzeiten.js` (neu), `test_alltag_bericht_druck.js`
  (auf die Vorschau umgestellt), `test_alltag.js` angepasst — alle grün;
  dazu `test_datenstand.js`, `test_tastatur_und_textauswahl.js` (36 Prüfungen),
  `test_vollbild_schalter.js`. Cache-Bumps alltag.js `20261112F`,
  style.css `20261109D`.
