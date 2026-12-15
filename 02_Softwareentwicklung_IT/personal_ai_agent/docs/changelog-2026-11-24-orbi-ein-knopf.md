# Changelog 24.11.2026 — Ein Knopf „Orbi“ mit Auto-Schalter, Jarvis heißt Orbi (S2a)

Slice S2a aus `.hermes/plans/alignment-sprachmodus-orbi.md`. Am 24.11. hat Claude S2 nach Best Practice
geteilt: Der Programmier-Chat (S2b) wird erst nach der OrbitDesk-Brücke (S4) entfernt. Sonst wäre das
Delegieren ans Programmieren ohne Ersatz weg.

## Anlass
- Sebastian: „Agent heißt Orbi.“ Die Sprach-Engine stellte sich aber als „Jarvis“ vor: im System-Prompt,
  in der Telefon-Begrüßung, in der Medien-Anzeige am Sperrbildschirm und im Auto-Overlay.
- Live und Auto sind dieselbe Technik (Befund 22.11.). Zwei getrennte Knöpfe sind deshalb verwirrend
  (Annahme 10: „ein Knopf Orbi, Auto ist ein Schalter darin“).

## Änderung

### Oberfläche (`frontend/index.html`, `style.css`, `app.js`)
- In der Leiste steht ein zusammengesetzter Knopf **[🎙 Orbi | 🚗]** (`.orbi-knopf`).
  - „Orbi“ (`#live-voice-btn`) startet und beendet das Gespräch.
  - „🚗“ (`#car-call-btn`) ist jetzt ein **Schalter** für den Auto-Modus (kurze Antworten, großes Overlay)
    und startet kein eigenes Gespräch mehr (`toggleAutoModus()` statt `startCarCall()`).
  - Die Einstellung wird gespeichert (`localStorage` `orbi_auto`). Orbi startet mit ihr.
  - Im laufenden Gespräch schaltet der Schalter live um, jetzt **auch zurück** auf normal
    (`{type:'config', car_mode:false}`). Das Backend kann das schon (`voice_stream.py`, `config`).
- `startCall()` überschreibt die gespeicherte Einstellung nur bei ausdrücklichem Wunsch
  (`opts.carMode` als boolean).
- Texte: „Orbi denkt nach …“, „Orbi spricht …“, „Orbi: …“ sowie die Medien-Titel „Orbi“ und
  „Orbi Auto-Modus“. Dazu Titel und aria-label des Auto-Overlays.
- Cache: `style.css?v=20261124A`, `app.js?v=20261124A`.

### Backend
- `backend/app/services/voice_session.py`:
  - `JARVIS_VOICE_SYSTEM_PROMPT` heißt jetzt `ORBI_VOICE_SYSTEM_PROMPT` („Du bist Orbi, …“).
  - Die OpenRouter-Kennung `X-Title` lautet „Vollduplex Orbi“.
- `backend/app/router/voice_stream.py`: Die Telefon-Begrüßung sagt „Hallo Sebastian, hier ist Orbi.“

### Bewusst unverändert
- **API-Vertrag:** `mode` `voice_chat`/`car_call` und `car_mode` bleiben wie bisher.
- **Element-IDs:** `live-voice-*` und `car-call-*` bleiben ebenfalls, damit Tests und Einstiege weiter passen.
- **Deep Link:** `?anruf=auto` bleibt als Einstieg für Kurzbefehle und die Bluetooth-Automatik.
- **Stimme:** weiterhin „Klaus“ (MAI-Voice-2).

### Nachbesserung nach der Hermes-Prüfung
- Hermes (FREI) merkte an: Nach `?anruf=auto` zeigte der 🚗-Schalter bis zum ersten Tippen „aus“,
  obwohl das Auto-Overlay schon sichtbar war.
- Neu ist `LiveVoiceClient.deepLinkAutoAnwenden(suche)`. Die Methode
  - schaltet Auto für diesen Einstieg ein;
  - aktualisiert sofort den Schalter;
  - blendet erst danach das Overlay ein, weil `_autoUiAktualisieren` es ohne Gespräch versteckt.
- Die gespeicherte Einstellung `orbi_auto` bleibt unberührt, der Deep Link ist ein einmaliger Einstieg.
- Die Methode wird über `DOMContentLoaded` aufgerufen.
- Cache: `app.js?v=20261124B`.

## Prüflauf
- Volltest (`pytest tests/ -n 4`, einschließlich aller JS-Tests über `test_frontend_node.py`):
  **6914 grün, 4 übersprungen, 0 rot**.
- Die Darstellung im Browser ist nicht geprüft. Claude in Chrome war nicht verbunden, den App-Browser
  nutzen wir dafür nicht. Aufbau und Verhalten prüfen die Tests.

## Tests
- `frontend/tests/test_sprachsteuerung_frontend.js`, neuer Abschnitt 7:
  - kein „Jarvis“ in app.js, index.html, style.css;
  - Gruppe [Orbi | 🚗];
  - startCall setzt den Schalter nicht zurück;
  - der Schalter startet kein Gespräch, speichert, wird von einem neuen Client übernommen und meldet `car_mode` live, auch `false`.
  - Die Cache-Prüfung in Abschnitt 6 vergleicht `app.js` jetzt mit „≥“ statt mit einer festen Version.
  - Deep Link: Schalter zeigt sofort „an“, Overlay sichtbar, Einstellung unverändert, ohne `?anruf=auto`
    passiert nichts.
- Neu `backend/tests/test_orbi_name.py` (3):
  - der System-Prompt stellt Orbi vor;
  - kein „Jarvis“ mehr in Sprach-Engine und Router;
  - die Telefon-Begrüßung nennt Orbi.
