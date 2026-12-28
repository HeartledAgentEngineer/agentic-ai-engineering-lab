# Changelog 2026-12-29 — Sprachmodus: Stille-Grenze 1,5 s, Telefonmodus ohne PC-Jobs-Knopf & OrbitDesk-MCP-Prompt (#781)

## Anlass
Im Praxisbetrieb am Handy wurden gesprochene Sätze nach kurzen Atem- oder Denkpausen (> 440 ms) in Einzelstücke zerhackt und ohne Zusammenhang verarbeitet. Außerdem enthielt der Telefon-/Automodus noch den nicht mehr benötigten Knopf `PC-Jobs?`, und der Sprach-Systemprompt erwähnte die neuen OrbitDesk-MCP-Werkzeuge (`orbitdesk_orbi`, `orbitdesk_leitwarte`) noch nicht.

## Änderungen
- **`backend/app/services/voice_session.py`:**
  - `STANDARD_STILLE_MS = 1500` eingeführt; `VoiceSession` und `VoiceSessionManager.create_session` nutzen 1500 ms als Standard.
  - `FullDuplexVoicePipeline.silence_chunks_required` berechnet sich jetzt aus `session.silence_threshold_ms / 20` (Standard: 75 Chunks = 1500 ms statt hartkodierter 22 Chunks = 440 ms).
  - `ORBI_VOICE_SYSTEM_PROMPT` verweist explizit auf die OrbitDesk-MCP-Werkzeuge `orbitdesk_orbi` und `orbitdesk_leitwarte` (Bestätigung von Plänen bleibt bei OrbitDesk); `_filler_fuer_werkzeuge()` unterstützt `orbitdesk_*`.
- **`backend/app/router/voice_stream.py`:**
  - `SessionStartRequest.silence_threshold_ms` nutzt jetzt ebenfalls `STANDARD_STILLE_MS` (1500 ms, Bereich 100–3000 ms), sodass auch Sitzungen aus dem Frontend ohne expliziten Stille-Wert serverseitig 75 Chunks (1,5 s) statt 500 ms erhalten.
- **`frontend/app.js` & `frontend/index.html` (`app.js?v=20261229A`):**
  - `maxSilenceFrames` von `22` auf `75` (1500 ms) angehoben, passend zum Backend.
  - Knopf `#car-call-pc-jobs` (`🖥 PC-Jobs?`) samt Listener aus dem Telefon-/Automodus entfernt; eine gemeinsame Sprachfunktion mit zwei Ansichten (sichtbare App vs. große Tasten).
- **Tests:**
  - `backend/tests/test_voice_session.py`: prüft explizit, dass 22 Stille-Chunks (440 ms) nicht mehr vorzeitig abbrechen und erst `silence_chunks_required` (1500 ms) das Segment abschließt.
  - `frontend/tests/test_sprachsteuerung_frontend.js`: prüft Entfernung von `#car-call-pc-jobs`, `maxSilenceFrames = 75` und Cache-Stand `>= 20261229A`.
