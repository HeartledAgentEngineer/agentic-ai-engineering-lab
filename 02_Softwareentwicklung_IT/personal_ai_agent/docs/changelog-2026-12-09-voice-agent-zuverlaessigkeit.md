# 2026-12-09: Telefon-/Sprachagent zuverlässig (Mobile-Audio, Echo-Schutz, Turn-Ende & Feedback)

## Problem
Auf Mobilgeräten und im Auto fiel der Live-Sprachagent (Orbi) in fünf konkreten Fällen aus oder hing:
1. `_playNextInQueue()` erzeugte pro Satz `new Audio(blobUrl).play()` im WebSocket-Callback (außerhalb der Nutzer-Geste) und schluckte `.catch()` stumm → mobile Autoplay-Sperre machte Orbi lautlos.
2. Bei zu kurzem Segment, leerer STT oder STT-Fehler sendete das Backend kein `state_change: "idle"`; nach einem regulären Turn sendete es kein `turn_done` → Frontend hing in `thinking` bzw. Server blieb in `speaking`.
3. Lokales Barge-In im Frontend während `speaking` löste schon ab `rms >= 0.025` aus → Lautsprecher-Echo brach Orbis eigene Ausgabe ab.
4. Mikrofon-/HTTP-/WebSocket-Fehler riefen still `stopCall()` auf; im normalen `[🎙 Orbi]`-Modus fehlten Status-/Transkript-Anzeige sowie direkte `✋`/`📵`-Knöpfe.
5. `voice_stream.py` sendete 50 `chunk_ack`-JSONs/s, und `voice_session.py` öffnete pro Zug einen neuen `httpx.AsyncClient` (TLS-Handshake); beim Verbinden fehlte eine sofortige akustische Bestätigung.

## Änderung
- `backend/app/services/voice_session.py`:
  - `_zurueck_zu_idle()` sendet bei zu kurzem Segment, leerer STT und STT-Fehler `state_change: "idle"` (plus `voice_error` bei Ausnahme) sowie nach regulärem Turn-Ende `turn_done`.
  - `greet()` liefert eine lokal gecachte Begrüßung (`GREET_TEXT_STANDARD` / `GREET_TEXT_AUTO`, 0 Cent ab Cache-Treffer).
  - `consume_tts_sentence()` sendet bei fehlendem MP3 `tts_fallback` statt still zu schweigen.
  - Persistenter `httpx.AsyncClient` (`_http_client_holen()`, `close_http_client()`).
- `backend/app/router/voice_stream.py`:
  - `chunk_ack` gedrosselt (1. Paket, Zustandswechsel oder alle 10 Pakete).
  - WebSocket-Nachricht `{"type": "greet"}` und sauberes `await sess.pipeline.close_http_client()` im `finally`.
- `frontend/app.js` & `frontend/index.html` (Cache `app.js?v=20261209A`):
  - `AudioContext` wird in `startCall()` sofort im Klick entsperrt; `_playNextInQueue()` spielt MP3 primär über `decodeAudioData` + `AudioBufferSourceNode` ab (Autoplay-sicher, `< 1 ms` Stopp bei Barge-In), mit `<audio>`-Fallback und ehrlicher Fehlermeldung statt stillem Verschlucken.
  - Echo-Schutz beim lokalen Barge-In während `speaking` (`bargeInSpeakThreshold = 0.08`, 180 ms Einschwing-Schutz).
  - `#live-voice-diagnose` erweitert um `#live-voice-hinweis`, `#live-voice-bargein` (`✋`) und `#live-voice-hangup` (`📵`); `greet` beim ersten `onopen`; saubere Verarbeitung von `turn_done`, `tts_fallback` und `voice_error`.

## Verifikation
- Backend: `test_voice_live_zuverlaessigkeit.py` (8 neue Tests) + `test_voice_session.py`, `test_voice_wiederaufnahme.py`, `test_bargein_sprachfilter.py`, `test_orbi_name.py`, `test_orbi_duckt_sonos.py`, `test_datenschutz_waechter.py`.
- Frontend: `node frontend/tests/test_sprachsteuerung_frontend.js` (erweitert um Abschnitt 8) und `node frontend/tests/test_datenstand.js`.
