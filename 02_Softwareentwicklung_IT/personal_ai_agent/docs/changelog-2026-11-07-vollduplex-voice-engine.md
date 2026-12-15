# Änderungsprotokoll: Voll-Duplex Voice Engine für die Personal AI Agent App

- **Datum:** 2026-11-07
- **Thema:** `personal-ai-agent` (`app-vollduplex-voice-engine`)
- **Architekturplan:** `.hermes/plans/2026-11-07_app-vollduplex-voice-engine.md` (Fassung 2)

---

## 1. Übersicht & Motivation

Implementierung einer echten Voll-Duplex Voice Engine für Live-Telefonate und interaktive Sprachsteuerung. Die Engine arbeitet mit minimalem Budget (≤ 5 Cent pro Stunde Call, Ziel ~4 Cent/h) und erzeugt keinerlei lokale KI-Rechenlast (0 % KI-Last auf PC und Android), indem sie reine mathematische RMS-Pegelberechnung für VAD und Barge-In verwendet.

---

## 2. Geänderte und neu erstellte Komponenten

### 2.1 Backend (`backend/app/services/voice_session.py`)
- **`berechne_rms_pegel(pcm_bytes: bytes) -> float`:**
  - Mathematische RMS-Pegelberechnung über reine Python-Standardbibliothek (`struct.unpack` + `math.sqrt`), normiert auf `0.0 .. 1.0`.
- **`pcm_zu_wav_16k(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes`:**
  - Verpackt 16-Bit Mono PCM-Rohdaten mit `wave` + `io.BytesIO` in einen validen RIFF-WAV-Container.
- **`SentenceAggregator`:**
  - Teilsatz-Trennung für Streaming-Token an Satzgrenzen (`.`, `!`, `?`, `:`, `;`, `\n`) mit Whitespace-Nachlauf.
  - Abkürzungserkennung (`z.`, `bzw.`, `ca.`, `nr.`, `dr.` und Einzelbuchstaben mit Punkt), damit keine Teilsätze vorzeitig getrennt werden.
  - Bereinigung von Markdown-Zeichen (`*`, `#`, `` ` ``) und Codeblöcken.
- **`dispatch_background_job(task_description: str, kategorie: str = "voice_call") -> Dict[str, Any]`:**
  - Handoff für komplexe Coding- und Systemaufgaben: Legt den Auftrag direkt in `auftrag_service` an und liefert eine kurze gesprochene Bestätigung.
- **`synthetisiere_satz_cached(text: str, voice: Optional[str] = None, model: Optional[str] = None) -> Optional[bytes]`:**
  - Lokaler SHA-256-Dateicache unter `<personal_ai_agent>/data/voice_tts_cache/<hash>.mp3` (max. 200 Dateien). Wiederholte Sätze kosten 0 Cent und haben 0 ms API-Latenz.
- **`FullDuplexVoicePipeline`:**
  - 4 entkoppelte `asyncio.Queue`-Instanzen (`mic_pcm_queue`, `text_input_queue`, `tts_sentence_queue`, `speaker_output_queue`).
  - 200-ms-Barge-In-Erkennung (10 Chunks à 20 ms mit RMS ≥ 0.025) während `SPEAKING` mit < 10 ms Reaktionszeit (Queue-Leerung und Task-Cancellation).
  - VAD-Gating mit 22 Chunks Nachlauf-Fenster (~450 ms Stille) oder `speech_end`-Signal.
  - Generationszähler `_turn_generation` schützt vor veralteten Audio-Ergebnissen nach Unterbrechungen.
  - Nicht-blockierender Aufruf von STT (`mai-transcribe-2`) und TTS (`mai-voice-2-flash`) über `await asyncio.to_thread(...)`.
  - OpenRouter SSE-Streaming (`deepseek/deepseek-v4.1-flash`) mit kurzem Telefonat-Prompt und Tool-Call-Unterstützung für `dispatch_background_job`.

### 2.2 WebSocket & Router (`backend/app/router/voice_stream.py`)
- Erweiterung von `@router.websocket("/stream/{session_id}")`:
  - Asynchroner Outbound-Sender-Task streamt Events aus `speaker_output_queue` an den Client.
  - Thread-sicheres Senden über `asyncio.Lock()`.
  - Vollständige Abwärtskompatibilität für Einzel-Chunks (`chunk_ack`), `ping`/`pong`, `befehl`, `interrupt`.
  - Unterstützung für `{"type": "speech_end"}` und `{"type": "utterance_text"}`.

### 2.3 Frontend UI & Live-Client (`frontend/index.html` & `frontend/app.js`)
- **`frontend/index.html`:**
  - Neuer Anruf-Button `#live-voice-btn` (`📞 Live`) in der Eingabe-Werkzeugleiste.
  - Diagnose-Leiste `#live-voice-diagnose` mit Zustandsbadge `#live-voice-state`, Live-Pegelbalken `#live-voice-pegel-bar` und Prozentanzeige `#live-voice-pegel-text`.
- **`frontend/app.js`:**
  - `berechneRmsPegelFloat32(samples)` und Downsampling `pcmFloat32ZuInt16_16k(samples, rate)`.
  - `LiveVoiceClient`: 20-ms-Framing (320 Samples bei 16 kHz), lokales 200-ms-Barge-In (< 10 ms Audio-Pause und Queue-Leerung), VAD-Gate mit 22-Frame-Nachlauf + `speech_end`, nahtlose Audio-Queue für Base64-MP3 und UI-Diagnose-Updates.

### 2.4 Tests (`backend/tests/test_voice_session.py` & `frontend/tests/test_sprachsteuerung_frontend.js`)
- Unit- und Integrationstests für RMS-Berechnung, WAV-Header, Satz-Streaming, Barge-In (< 10 ms), Generationszähler, VAD-Gating, Cache und Background-Job-Dispatching.
- Alle 20 Backend-Tests und alle Frontend-Tests laufen grün durch.

---

## 3. Verifikationsbefehle & Beleg

1. **Backend Tests:**
   ```powershell
   $env:PYTHONPATH = "02_Softwareentwicklung_IT/personal_ai_agent/backend"
   & "02_Softwareentwicklung_IT/personal_ai_agent/backend/.venv/Scripts/python.exe" -m pytest "02_Softwareentwicklung_IT/personal_ai_agent/backend/tests/test_voice_session.py" "02_Softwareentwicklung_IT/personal_ai_agent/backend/tests/test_sprachbefehle.py" -q
   ```
   Ergebnis: 20 passed in 7.50s (Exit-Code 0).

2. **Frontend Tests:**
   ```cmd
   node 02_Softwareentwicklung_IT/personal_ai_agent/frontend/tests/test_sprachsteuerung_frontend.js
   ```
   Ergebnis: Alle Prüfungen grün (Exit-Code 0).
