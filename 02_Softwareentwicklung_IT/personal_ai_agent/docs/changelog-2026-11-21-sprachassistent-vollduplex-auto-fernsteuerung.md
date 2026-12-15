# Changelog 21.11.2026 — Sprachassistent Vollduplex, Jarvis/Everlast-AI, Auto-Anruf & Fern-PC-Steuerung

## Überblick

Der Sprachassistent in `personal_ai_agent` wurde am Vorbild von Orbi und Jarvis (Everlast AI) auf echtes Vollduplex umgestellt, um einen Auto-/Freisprechmodus (`#car-call-overlay`, Bluetooth HFP / MediaSession) erweitert und über `pc_bridge_service` mit der Abfrage und Ferndelegation von PC-Jobs/Harnesses verknüpft.

## Änderungen im Detail

### 1. Vollduplex Voice Engine (`backend/app/services/voice_session.py`)

- **Paralleles LLM+TTS-Streaming:** `_stream_openrouter_sentences()` entkoppelt LLM-Token-Streaming über einen nebenläufigen `_tts_stream_consumer()`-Task (`_TTS_ENDE`-Sentinel) — fertig gepufferte Sätze werden sofort gesprochen, während das Modell weiterdenkt.
- **Pre-Roll-Ringpuffer & Barge-In während `THINKING`:** `_pre_roll_chunks` (`deque(maxlen=barge_in_chunks_required)`) sichert echte Pre-Roll-Audioframes; `ingest_pcm_chunk()` erkennt 200-ms-Unterbrechungen sowohl in `SPEAKING` als auch in `THINKING`; `trigger_barge_in()` und `cancel_active_tasks()` beenden laufende LLM-, Tool- und TTS-Tasks sauber.
- **Zahlenfester `SentenceAggregator`:** Dezimalzahlen (`3.5`), Versionen (`0.7`), Uhrzeiten (`10:30`) und Datums-Ordinalzahlen (`15.`) bleiben beim Chunking unzerschnitten.
- **Jarvis/Everlast-AI & ZDR-Härtung:** `JARVIS_VOICE_SYSTEM_PROMPT` + `CAR_MODE_ZUSATZ`, `conversation_history` (bis 32 Nachrichten), Multi-Round Tool-Loop (`MAX_VOICE_TOOL_ROUNDS = 3`) über alle `werkzeuge.schemata()` + `dispatch_background_job` inkl. sofortigem gesprochenem Voice-Filler (`_filler_fuer_werkzeuge()`), sowie zwingendes `openrouter_client.haerte_payload()` (`data_collection="deny"`, `zdr=True`).

### 2. PC-Jobs-/Harness-Bridge & Werkzeuge (`pc_bridge_service.py`, `werkzeuge.py`, `faehigkeiten.py`)

- **Neu `backend/app/services/pc_bridge_service.py`:**
  - SSRF-Schutz `_ist_lokale_pc_url()` (erlaubt ausschließlich `http`/`https` ohne Credentials zu `localhost`, Loopback, privaten LAN-IPs oder Tailscale `100.64.0.0/10` / `*.ts.net`).
  - `_thema_ist_sensibel()` maskiert private Themeninhalte aus `~/.master-schalter` (`ORBITDESK_DATA_DIR`) bzw. Remote-Daten.
  - `pc_jobs_status()` kombiniert optionales Remote-OrbitDesk (`ORBITDESK_PC_URL`), lokales `~/.master-schalter` (`paare.json`, `themenmodi.json`, `ziele/*.json`), `laufende_arbeiten.alles()` und `auftrag_service.alle()`.
  - `pc_job_delegieren()` routet nach Priorität an OrbitDesk-PC → PC-Hermes (`hermes_gateway`) → Auftragsbuch (`kategorie="pc_remote"`).
- **`werkzeuge.py` & `faehigkeiten.py`:** Werkzeuge `pc_jobs_status` und `pc_job_delegieren` registriert (`REGISTER` 25 → 27) inkl. `argument_detail()`.

### 3. Auth-Härtung & Voice-Router (`backend/app/router/auth.py`, `voice_stream.py`)

- **`auth.loopback_sitzung_setzen()` & `require_api_key()`:** Setzt nach Key-Authentifizierung auf Loopback regulär das `SITZUNG_COOKIE` (`httponly=True`, `samesite="strict"`), damit Browser-WebSockets auf `127.0.0.1` ohne URL-Schlüssel authentifiziert sind; unauthentifizierte WebSocket-Handshakes werden mit `WebSocketException(code=WS_1008_POLICY_VIOLATION)` sauber vor `accept()` abgewiesen.
- **`voice_stream.py`:** `POST /api/voice/session/start` (inkl. `car_mode`, `ws_path`, Loopback-Cookie), `GET /api/voice/pc-jobs`, `POST /api/voice/pc-delegieren`, key-geschütztes `POST /api/voice/telephony/twiml` (mit Notrufsperre `110`/`112`/`911` und `wss://`-Prüfung), `config`-/`pc_jobs`-Nachrichten im WebSocket sowie sauberes Beenden bei `websocket.disconnect`.

### 4. Frontend (`frontend/app.js`, `frontend/index.html`, `frontend/style.css`)

- CSP-konformes Audio (`_base64ZuBlobUrl()` mit `Blob` + `URL.createObjectURL` statt `data:audio/mp3`), Auth-Handshake vor WS-Connect via `POST /api/voice/session/start`, `THINKING`-Barge-In + Pre-Roll, Mute, Auto-Reconnect (3×), `navigator.wakeLock`, `navigator.mediaSession`, `HeyAgentAlltag.beschaeftigt()`, Auto-Anruf-Overlay `#car-call-overlay` (`?anruf=auto`), Cache-Bump `v=20261121C`.

## Verifikation

- Frontend-Tests: `frontend/tests/test_sprachsteuerung_frontend.js`
- Backend-Tests: `test_voice_session.py`, `test_pc_bridge_service.py`, `test_sprachbefehle.py`, `test_werkzeuge.py`, `test_daten_aendern_werkzeuge.py`, `test_faehigkeiten.py`, `test_anmelden_sitzung.py`, `test_auth_kein_url_schluessel.py`, `test_frontend_node.py`, `test_datenschutz_waechter.py`, `test_sicherheit_herkunft.py`
