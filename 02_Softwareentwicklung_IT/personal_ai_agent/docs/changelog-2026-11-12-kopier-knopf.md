# Changelog: Kopier-Knopf unter jeder Nachricht (12.11.2026)

**Wunsch Sebastian:** Im Chat soll man Text ohne Umweg kopieren können —
sichtbarer Knopf unter jeder Nachricht (das Long-Press-Menü bleibt zusätzlich).

## Was neu ist

- Unter jeder Nachricht (Nutzer **und** Agent) steht jetzt eine Knopf-Zeile:
  „↩ Antworten" (wie bisher, nur bei Inhalt) und **„📋 Kopieren"** — sichtbar.
- Der Knopf kopiert den Blasentext: bei Nutzer-Nachrichten exakt wie getippt,
  bei Agent-Antworten den Rohtext (bei gestreamten Antworten den sichtbaren
  Text) — über die vorhandene Funktion `kontextTextAusBlase`.
- Nach dem Tippen zeigt der Knopf kurz **„✓ Kopiert"** (bzw. „⚠️ fehlgeschlagen").
- **Konsolidiert:** Menü, Knopf und Teil-Kopie nutzen jetzt den **einen**
  gemeinsamen Kopierweg `kopiereText` (Clipboard-API, sonst versteckte
  Textfläche + `execCommand` — die App läuft teils über http im LAN).
  Vorher lag dieselbe Logik doppelt im Code; einmalige Stelle jetzt.

## Belege

- `frontend/tests/test_chat_kopier.js` (neu): Clipboard-Pfad und
  `execCommand`-Rückfall mit Attrappen geprüft (Text kommt an, Textfläche wird
  angelegt/entfernt), Verdrahtung in `addMessage` und im Menü, **eine**
  `document.execCommand`-Stelle — alle grün; via pytest **1 passed**.
- Regression: die Chat-/Erzähl-Tests der Frontend-Suite **9 passed**.
- `node --check app.js` sauber.

## Offen

- Handy-Abnahme (Knopf am Daumen, Kopieren in eine andere App) — Sebastian.
