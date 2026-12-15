# Architektur-Spezifikation: Bidirektionaler Voice Mode & Telefon-Agent (Stufe D)

**Status:** Architektur-Fundament & Voll-Duplex Engine (Fassung 2)  
**Datum:** 31.10.2026 / Erweitert & umgesetzt am 07.11.2026  
**Ziel:** Echtzeit-Sprachassistent mit vollduplexfähigem Streaming, mathematischer 0-%-CPU-RMS-VAD, synchronisiertem 200-ms-Barge-In (< 10 ms Abbruch-Reaktion), 4-Queue-Pipeline und strikter Kostenobergrenze (≤ 5 Cent/h).

---

## 1. Leitbild & Motivation

Sebastian formulierte das Ziel für Stufe D:
> *„Wir bauen quasi unser eigenes Gemini nach, was auch überall in Apps, auf dem Sperrbildschirm, überall kann. Wenn ich ‚OK Agent‘ sage, nimmt er mein Mikrofon auf … und macht dann das, was er gerade soll.“*
> *„... bald wieder live spracherkennt soll auch schon funktionieren dass der bidirektionale voice Mode sprachassistent telefonanerkennung funktioniert das war erstmal vorbereitet werden“*

Bisherige Sprachstrecke (Stufe D3):
- Halbduplex: Mikrofon-Aufnahme per AudioWorklet → Stopp durch Klick/Ruhe → POST `/api/sprache/transkript` → Text ins Feld → Chat-Antwort → Optional Vorlesen (`/api/speak`).
- Latenz: 2–4 Sekunden bis zum ersten Ton.
- Nicht unterbrechbar: Spricht das System einmal, muss gewartet werden, bis der Satz zu Ende gesprochen ist.

Neuer bidirektionaler Voice Mode (Stufe D4 / D5 — Stand 07.11.2026):
- **Echtzeit-Vollduplex:** Kontinuierliches Audio-Streaming (PCM 16 kHz Mono = 320 Samples = 640 Bytes pro 20-ms-Frame via WebSocket).
- **0 % lokale KI-Rechenlast (~0 % Last auf Lenovo Yoga 530 und Android):** Weder im Browser noch im Backend laufen lokale neuronale VADs oder lokale Whisper-Modelle. Stattdessen reine mathematische RMS-Pegel-VAD (`struct.unpack` + `math.sqrt` in Python bzw. `Math.sqrt` in JS).
- **Kostenbudget (≤ 5 Cent/h, Ziel ~4 Cent/h):**
  - **Hören (STT, ~2 Cent/h):** Lokales VAD-Gating streamt nur bei echter Sprache. Segmente gehen als WAV an `microsoft/mai-transcribe-2`.
  - **Denken (Fast-Brain LLM, ~1 Cent/h):** `deepseek/deepseek-v4.1-flash` via OpenRouter SSE-Stream (`stream: True`) mit kurzem 1–2-Satz-Telefon-Prompt.
  - **Sprechen (Streaming-TTS, ~1–2 Cent/h):** Klaus-Stimme (`microsoft/mai-voice-2-flash`, `de-DE-Klaus:MAI-Voice-2`) mit lokalem SHA-256-Satz-Dateicache (max. 200 Dateien).
- **Synchronisiertes Barge-In (< 10 ms Reaktionszeit):** Spricht der Nutzer ins Wort, wird die Ausgabe augenblicklich gestoppt, Queues synchron geleert und verwaiste Worker-Ergebnisse über einen Generationszähler verworfen.
- **Fast-Brain / Slow-Brain Handoff:** Komplexe Programmier- oder Systemaufgaben werden nicht im Telefonat generiert, sondern per `dispatch_background_job` ins Auftragsbuch gelegt; das Telefonat bestätigt dies sofort in einem Satz.

---

## 2. 4-Queue-Pipeline (`FullDuplexVoicePipeline`)

Die Audio- und Textverarbeitung ist über vier voneinander entkoppelte `asyncio.Queue`-Instanzen organisiert:

```
[Mikrofon Client] (20-ms-Frames, 16 kHz PCM)
        │
        ▼ (VAD-Gating + 22 Frames Nachlauf)
┌────────────────────────────────────────────────────────┐
│ 1. mic_pcm_queue (asyncio.Queue[bytes])                │
│    20-ms-PCM-Rohdaten (640 Bytes Chunks)               │
└────────────────────────────────────────────────────────┘
        │
        ▼ flush_speech_segment() -> to_thread(mai-transcribe-2)
┌────────────────────────────────────────────────────────┐
│ 2. text_input_queue (asyncio.Queue[str])               │
│    Fertig transkribierter Nutzertext                    │
└────────────────────────────────────────────────────────┘
        │
        ▼ Befehl / Auftrag / OpenRouter SSE (deepseek-v4.1-flash)
┌────────────────────────────────────────────────────────┐
│ 3. tts_sentence_queue (asyncio.Queue[str])             │
│    Einzelne Teilsätze aus SentenceAggregator           │
└────────────────────────────────────────────────────────┘
        │
        ▼ to_thread(synthetisiere_satz_cached) [Klaus-TTS]
┌────────────────────────────────────────────────────────┐
│ 4. speaker_output_queue (asyncio.Queue[Dict[str, Any]])│
│    tts_audio-Pakete (Base64-MP3) & Diagnose-Events     │
└────────────────────────────────────────────────────────┘
        │
        ▼ WebSocket Outbound Task -> Client Audio Player
```

---

## 3. Zustandsautomat der Voice- und Telefon-Session

Jede Session durchläuft definierte Zustände:

| Zustand | Bedeutung | Aktionen / Ereignisse |
|---|---|---|
| `IDLE` | Sitzung initialisiert, Ruhezustand | Wartet auf Wake-Word, Anruf oder Klick |
| `RINGING` | Telefonat klingelt | Eingehender Anruf: Anruferprüfung, Freizeichen |
| `CONNECTED` | Verbindung aufgebaut | Begrüßung / Audio-Stream initialisiert |
| `LISTENING` | Nutzer spricht | Audio-Buffer sammelt Chunks, VAD aktiv |
| `THINKING` | Pause erkannt, LLM generiert | Token-Streaming startet, STT abgeschlossen |
| `SPEAKING` | Agent liest vor / spricht | Audio-Chunks fließen zum Client |
| `INTERRUPTED` | Barge-In: Nutzer fiel ins Wort | Audio stoppt SOFORT (< 10 ms), Queues geleert |
| `HANGUP` | Beendet | Session-Bereinigung, Statistik-Persistenz |

---

## 4. Barge-In & VAD-Entscheidung (Bewusste Aktualisierung 07.11.2026)

### 4.1. Bewusste Änderung des Erkennungsfensters gegenüber dem Entwurf vom 31.10.2026

Im ursprünglichen Vorentwurf vom 31.10.2026 war für eine hypothetische neuronale VAD (`speech_prob > 0.6`) ein Fenster von 3 Frames (60 ms) skizziert worden.

Mit der Nutzerentscheidung vom 07.11.2026 (0 % lokale KI-Rechenlast auf Lenovo Yoga 530 und Android -> reine Energie-VAD statt Silero/ONNX sowie strikte Kostenobergrenze) wurde das Erkennungsfenster **bewusst auf 200 ms (10 aufeinanderfolgende 20-ms-Frames mit RMS ≥ 0.025)** festgelegt:
1. **Fehltriggerungsschutz:** Bei einer reinen RMS-Energie-VAD würden 60 ms bereits durch kurzes Räuspern, lautes Atmen oder einen Tastaturklick während der Sprachausgabe fälschlich den Agenten abbrechen.
2. **Reaktionszeit nach Erkennung:** Sobald die 200 ms Sprache sicher anliegen, erfolgt der eigentliche Abbruch (Client Audio-Stopp, Queue-Leerung, Task-Cancellation) in **< 10 ms**.
3. **Vorbelegung des Sprachpuffers:** Die 10 Erkennungs-Chunks (200 ms) werden nicht verworfen, sondern sofort als Beginn des neuen Sprachsegments vorbelegt, sodass keine Silbe der Nutzerunterbrechung verloren geht.

### 4.2. Generationszähler-Schutz (`_turn_generation`)

Sowohl `llm_service.transcribe` als auch `llm_service.speak` sind synchrone Methoden und laufen über `await asyncio.to_thread(...)`. Da laufende Worker-Threads in Python durch `task.cancel()` nicht hart terminiert werden können, schützt ein monoton steigender Generationszähler `_turn_generation: int` vor veralteten Antworten:
1. Bei Barge-In wird `_turn_generation += 1` inkrementiert und `interrupt_event.set()` gesetzt.
2. Kehrt ein verwaister Thread später zurück, prüft der Worker `if gen != self._turn_generation or self.interrupt_event.is_set(): return` und verwirft das veraltete Audiopaket restlos.

---

## 5. Client- und UI-Integration (`LiveVoiceClient`)

- **Toggle-Knopf `#live-voice-btn` (`📞 Live`):** In der Werkzeugleiste `.input-tools` integriert.
- **Diagnose-Leiste `#live-voice-diagnose`:**
  - Zustandsanzeige `#live-voice-state`: `IDLE` (grün), `LISTENING` (hellgrün), `THINKING` (orange), `SPEAKING` (blau), `INTERRUPTED` (rot).
  - Live-Pegelbalken `#live-voice-pegel-bar` und Text `#live-voice-pegel-text` (`🎙️ 0–100 %`).
- **Audio-Queue:** Einlaufende Base64-MP3-Pakete werden nahtlos hintereinander abgespielt und bei Barge-In in < 10 ms gestoppt (`audio.pause(); audio.src = ""; audioQueue.length = 0`).

---

## 6. Endpunkte & WebSocket-Spezifikation

- `POST /api/voice/session/start`: Initialisiert eine Session (`voice_chat` oder `telephony`).
- `GET /api/voice/session/{session_id}`: Liefert Zustand und Metriken.
- `POST /api/voice/session/{session_id}/interrupt`: Löst Barge-In aus.
- `POST /api/voice/session/{session_id}/chunk`: Nimmt Audiodaten entgegen.
- `POST /api/voice/telephony/webhook`: Verarbeitet Anruf-Ereignisse.
- `WebSocket /api/voice/stream/{session_id}`:
  - Client -> Server: 20-ms-PCM-Chunks (binär), `{"type": "speech_end"}`, `{"type": "interrupt"}`, `{"type": "befehl"}`, `{"type": "ping"}`.
  - Server -> Client: `chunk_ack`, `state_change`, `transcript`, `llm_sentence`, `tts_audio`, `interrupted`, `befehl_ergebnis`, `background_job`, `pong`.
