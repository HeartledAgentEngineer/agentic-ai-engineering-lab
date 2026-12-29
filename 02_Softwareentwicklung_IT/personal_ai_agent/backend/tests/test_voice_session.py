"""
Tests fuer VoiceSessionManager und Voice/Telephony Router (Stufe D).
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import voice_stream
from app.services.voice_session import (
    VoiceSession,
    VoiceSessionManager,
    VoiceSessionState,
    voice_session_manager,
)
from app.routen import alle_routen, ist_api_route


def test_session_lifecycle_and_transitions():
    mgr = VoiceSessionManager()
    sess = mgr.create_session(mode="voice_chat")

    assert sess.state == VoiceSessionState.IDLE
    assert sess.mode == "voice_chat"
    assert sess.barge_in_count == 0

    # Uebergang zu LISTENING
    assert sess.transition(VoiceSessionState.LISTENING, "speech_detected")
    assert sess.state == VoiceSessionState.LISTENING

    # Uebergang zu THINKING
    assert sess.transition(VoiceSessionState.THINKING, "silence_detected")
    assert sess.state == VoiceSessionState.THINKING

    # Uebergang zu SPEAKING
    assert sess.transition(VoiceSessionState.SPEAKING, "tts_started")
    assert sess.state == VoiceSessionState.SPEAKING

    # Barge-In waehrend SPEAKING
    sess.interrupt()
    assert sess.barge_in_count == 1
    assert sess.state == VoiceSessionState.LISTENING

    # Beenden
    assert sess.transition(VoiceSessionState.HANGUP, "user_done")
    assert sess.state == VoiceSessionState.HANGUP

    # Nach HANGUP darf kein neuer Uebergang mehr moeglich sein
    assert not sess.transition(VoiceSessionState.SPEAKING, "invalid_attempt")


def test_telephony_events():
    sess = VoiceSession(session_id="test_tel_01", mode="telephony", caller_id="+491701234567")
    assert sess.state == VoiceSessionState.RINGING

    # Anruf angenommen
    res = sess.handle_telephony_event("call.start", {})
    assert res["state"] == VoiceSessionState.CONNECTED.value

    # Anrufer spricht
    sess.transition(VoiceSessionState.SPEAKING)
    res_speech = sess.handle_telephony_event("call.speech", {})
    assert sess.barge_in_count == 1
    assert res_speech["state"] == VoiceSessionState.LISTENING.value

    # DTMF Eingabe
    sess.handle_telephony_event("call.dtmf", {"digit": "1"})

    # Auflegen
    res_end = sess.handle_telephony_event("call.end", {})
    assert res_end["state"] == VoiceSessionState.HANGUP.value


def test_audio_chunk_handling():
    sess = VoiceSession(session_id="test_audio_01", mode="voice_chat")
    assert sess.packets_received == 0

    chunk = b"\x00" * 320
    res = sess.handle_audio_chunk(chunk)

    assert res["total_packets"] == 1
    assert res["bytes_received"] == 320
    assert sess.state == VoiceSessionState.LISTENING


def test_manager_cleanup():
    mgr = VoiceSessionManager()
    s1 = mgr.create_session()
    s2 = mgr.create_session()

    s1.transition(VoiceSessionState.HANGUP)

    # Cleanup sollte s1 entfernen
    cleaned = mgr.cleanup_expired(max_idle_seconds=0)
    assert cleaned >= 1
    assert mgr.get_session(s1.session_id) is None


def test_api_endpoints_integration():
    app_voice = FastAPI()
    app_voice.include_router(voice_stream.router)
    client = TestClient(app_voice)

    # 1. Session starten
    res_start = client.post("/api/voice/session/start", json={
        "mode": "voice_chat",
        "caller_id": "+49151000000",
        "vad_sensitivity": 0.6,
        "silence_threshold_ms": 400,
    })
    assert res_start.status_code == 201
    daten = res_start.json()
    sid = daten["session_id"]
    assert daten["state"] == "idle"

    # 1b. Route-Standard ohne explizites silence_threshold_ms -> 1500 ms / 75 Chunks (#781)
    res_std = client.post("/api/voice/session/start", json={"mode": "voice_chat"})
    assert res_std.status_code == 201
    std_daten = res_std.json()
    assert std_daten["silence_threshold_ms"] == 1500
    std_sess = voice_session_manager.get_session(std_daten["session_id"])
    assert std_sess is not None and std_sess.pipeline.silence_chunks_required == 75
    client.delete(f"/api/voice/session/{std_daten['session_id']}")

    # 2. Notrufnummer-Schutz testen
    res_notruf = client.post("/api/voice/session/start", json={
        "mode": "telephony",
        "caller_id": "112",
    })
    assert res_notruf.status_code == 400
    assert "Notrufnummern" in res_notruf.json()["detail"]

    # 3. Session abrufen
    res_get = client.get(f"/api/voice/session/{sid}")
    assert res_get.status_code == 200
    assert res_get.json()["session_id"] == sid

    # 4. Audio Chunk senden
    res_chunk = client.post(f"/api/voice/session/{sid}/chunk", json={
        "bytes_count": 640,
    })
    assert res_chunk.status_code == 200
    assert res_chunk.json()["state"] == "listening"

    # 5. Barge-In Interrupt senden
    res_intr = client.post(f"/api/voice/session/{sid}/interrupt")
    assert res_intr.status_code == 200
    assert res_intr.json()["status"] == "interrupted"
    assert res_intr.json()["barge_in_count"] == 1

    # 6. Telephony Webhook senden
    res_hook = client.post("/api/voice/telephony/webhook", json={
        "session_id": sid,
        "event": "call.end",
        "payload": {},
    })
    assert res_hook.status_code == 200
    assert res_hook.json()["state"] == "hangup"

    # 7. Alle Sessions auflisten
    res_list = client.get("/api/voice/sessions")
    assert res_list.status_code == 200
    assert "sessions" in res_list.json()

    # 8. Sprachbefehl-Analyse per REST testen
    res_cmd = client.post("/api/voice/befehl", json={"text": "Öffne das Quiz"})
    assert res_cmd.status_code == 200
    assert res_cmd.json()["ist_befehl"] is True
    assert res_cmd.json()["aktion"] == "quiz_oeffnen"

    # 9. WebSocket-Stream testen (Audio, Ping, Befehl, Interrupt)
    with client.websocket_connect(f"/api/voice/stream/{sid}_ws") as ws:
        # A. Ping
        ws.send_text('{"type": "ping"}')
        pong = ws.receive_json()
        assert pong["type"] == "pong"

        # B. Befehl über WebSocket
        ws.send_text('{"type": "befehl", "text": "gehe mal fünf Seiten weiter"}')
        resp_befehl = ws.receive_json()
        assert resp_befehl["type"] == "befehl_ergebnis"
        assert resp_befehl["data"]["aktion"] == "blaettern"
        assert resp_befehl["data"]["parameter"]["anzahl"] == 5

        # C. Binaerer Audiochunk
        ws.send_bytes(b"\x00" * 640)
        resp_ack = ws.receive_json()
        assert resp_ack["type"] == "chunk_ack"
        assert resp_ack["bytes_received"] == 640

        # D. Interrupt (Barge-In)
        ws.send_text('{"type": "interrupt"}')
        resp_intr = ws.receive_json()
        assert resp_intr["type"] == "interrupted"


import asyncio
import base64
import uuid
import struct
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

from app.services.voice_session import (
    SentenceAggregator,
    berechne_rms_pegel,
    pcm_zu_wav_16k,
    dispatch_background_job,
    synthetisiere_satz_cached,
    FullDuplexVoicePipeline,
)


def test_berechne_rms_pegel_und_wav():
    # 1. Stille
    stille = b"\x00" * 640
    assert berechne_rms_pegel(stille) == 0.0

    # 2. Vollaussteuerung 16-Bit
    voll_samples = struct.pack("<320h", *([32767] * 320))
    pegel = berechne_rms_pegel(voll_samples)
    assert pegel > 0.99
    assert pegel <= 1.0

    # 3. Grenzfaelle: < 2 Bytes oder ungerade Byte-Zahl
    assert berechne_rms_pegel(b"") == 0.0
    assert berechne_rms_pegel(b"\x00") == 0.0
    assert berechne_rms_pegel(b"\x00\x00\x00") == 0.0

    # 4. WAV Verpackung
    wav = pcm_zu_wav_16k(stille, sample_rate=16000)
    assert wav.startswith(b"RIFF")
    assert b"WAVE" in wav[:16]
    assert len(wav) == 44 + 640


def test_sentence_aggregator_streaming():
    agg = SentenceAggregator()

    # Streaming Token-Eingabe
    assert agg.push_token("Hallo ") == []
    assert agg.push_token("Welt! ") == ["Hallo Welt!"]

    # Abkuerzungen am Satzende (z. B., dr., etc.) duerfen nicht trennen
    tokens = agg.push_token("Das ist z. B. sehr wichtig. ")
    assert tokens == ["Das ist z. B. sehr wichtig."]

    # Kurzer Satz unter 4 Zeichen trennt nicht vorzeitig
    assert agg.push_token("Ja. ") == []
    assert agg.push_token("Das klappt. ") == ["Ja. Das klappt."]

    # Markdown und Codebloecke bereinigen
    agg.reset()
    tokens2 = agg.push_token("Hier ist ```def foo(): pass``` ein **wichtiger** *Punkt*. ")
    assert tokens2 == ["Hier ist ein wichtiger Punkt."]

    # Flush liefert Rest ohne Satzzeichen
    agg.reset()
    assert agg.push_token("Ein unvollstaendiger Satz") == []
    rest = agg.flush()
    assert rest == "Ein unvollstaendiger Satz"
    assert agg.flush() is None


def test_full_duplex_pipeline_barge_in_and_generation_guard():
    async def _test():
        sess = VoiceSession(session_id="test_pipeline_01", mode="voice_chat")
        pipeline = sess.pipeline

        # 1. State auf SPEAKING setzen und Queues fuellen
        sess.transition(VoiceSessionState.SPEAKING)
        await pipeline.tts_sentence_queue.put("Satz 1")
        await pipeline.speaker_output_queue.put({"type": "tts_audio", "audio_b64": "abc"})

        assert pipeline.tts_sentence_queue.qsize() == 1
        assert pipeline.speaker_output_queue.qsize() == 1
        alte_gen = pipeline._turn_generation

        # 2. 9 laute Chunks (je 20 ms) reichen noch nicht fuer 200 ms Barge-In
        lauter_chunk = struct.pack("<320h", *([16000] * 320))
        for _ in range(9):
            res = pipeline.ingest_pcm_chunk(lauter_chunk)
            assert res["barge_in"] is False
            assert sess.state == VoiceSessionState.SPEAKING

        # 3. 10. lauter Chunk -> 200 ms Barge-In ausgeloest!
        t0 = time.monotonic()
        res10 = pipeline.ingest_pcm_chunk(lauter_chunk)
        dauer = time.monotonic() - t0

        assert res10["barge_in"] is True
        assert dauer < 0.05
        assert pipeline._turn_generation == alte_gen + 1
        assert pipeline.interrupt_event.is_set()
        assert pipeline.tts_sentence_queue.empty()

        # Speaker output queue enthaelt jetzt genau das interrupted event
        event = await pipeline.speaker_output_queue.get()
        assert event["type"] == "interrupted"
        assert event["barge_in_count"] == 1
        assert sess.state == VoiceSessionState.LISTENING

        # 4. Generation-Guard: Veralteter Worker-Call mit alter Generation wird verworfen
        await pipeline.consume_tts_sentence("Veralteter Satz", alte_gen)
        # Darf nichts in speaker_output_queue gelegt haben
        assert pipeline.speaker_output_queue.empty()

    asyncio.run(_test())


def test_full_duplex_pipeline_vad_to_tts_and_cache():
    async def _test():
        sess = VoiceSession(session_id="test_pipeline_02", mode="voice_chat")
        pipeline = sess.pipeline

        # Mock Transcribe und Mock Speak
        pipeline._transcribe_fn = lambda wav: "Erzaehl mir was ueber Bayern."
        pipeline._tts_fn = lambda satz: b"FAKE_MP3_BYTES"

        # 1. 10 Sprach-Chunks senden (Lautstaerke > Schwelle)
        lauter_chunk = struct.pack("<320h", *([12000] * 320))
        for _ in range(10):
            pipeline.ingest_pcm_chunk(lauter_chunk)

        assert sess.state == VoiceSessionState.LISTENING

        # 2. Kurze Denkpause (22 Chunks = 440 ms) darf das Segment NICHT mehr abbrechen (#781)
        stille_chunk = b"\x00" * 640
        for _ in range(22):
            pipeline.ingest_pcm_chunk(stille_chunk)
        await asyncio.sleep(0.02)
        assert pipeline.text_input_queue.empty(), "440 ms Denkpause darf nicht vorzeitig abbrechen"

        # Erst nach voller Stille-Grenze (Standard 75 Chunks = 1500 ms) -> loest flush_speech_segment aus
        for _ in range(pipeline.silence_chunks_required - 22):
            pipeline.ingest_pcm_chunk(stille_chunk)

        # Transkript-Task kurz Zeit geben
        await asyncio.sleep(0.05)

        # In text_input_queue muss der transkribierte Text liegen
        assert not pipeline.text_input_queue.empty()
        transkript = await pipeline.text_input_queue.get()
        assert transkript == "Erzaehl mir was ueber Bayern."

        # 3. Teste lokalen Cache von synthetisiere_satz_cached
        with patch("app.services.voice_session.llm_service.speak") as mock_speak:
            mock_speak.return_value = b"CACHED_MP3_CONTENT"
            satz = f"Test fuer lokalen Cache {uuid.uuid4().hex}."

            # Erster Aufruf: spricht ueber LLM Service
            res1 = synthetisiere_satz_cached(satz)
            assert res1 == b"CACHED_MP3_CONTENT"
            assert mock_speak.call_count == 1

            # Zweiter Aufruf: muss aus Datei-Cache kommen (0 API-Aufrufe)
            res2 = synthetisiere_satz_cached(satz)
            assert res2 == b"CACHED_MP3_CONTENT"
            assert mock_speak.call_count == 1

    asyncio.run(_test())


def test_dispatch_background_job():
    res = dispatch_background_job("Erstelle einen neuen Unit-Test fuer den Sprachkanal")
    assert res["ok"] is True
    assert "job_id" in res
    assert res["job_id"] is not None
    assert "status" in res
    assert "Hintergrund gestartet" in res["confirmation"]


# ---------------------------------------------------------------- Vollduplex / Jarvis / Auto-Anruf (21.11.2026)

def test_sentence_aggregator_schuetzt_zahlen_und_uhrzeiten():
    agg = SentenceAggregator()
    assert agg.push_token("Wir treffen uns um 10:30 ") == []
    assert agg.push_token("Uhr zu Version 0.7 und 3.5 ") == []
    assert agg.push_token("Metern am 15. Mai. ") == ["Wir treffen uns um 10:30 Uhr zu Version 0.7 und 3.5 Metern am 15. Mai."]


def test_paralleles_streaming_tts_startet_waehrend_llm_streamt():
    async def _test():
        loop = asyncio.get_running_loop()
        sess = VoiceSession(session_id="test_parallel_01", mode="car_call")
        assert sess.car_mode is True
        pipeline = sess.pipeline
        weiter_gate = asyncio.Event()
        satz1_fertig = asyncio.Event()
        tts_aufrufe = []

        def fake_tts(satz):
            tts_aufrufe.append(satz)
            if len(tts_aufrufe) == 1:
                loop.call_soon_threadsafe(satz1_fertig.set)
            return b"MP3_" + satz.encode("utf-8")

        async def fake_llm_stream(payload):
            yield {"choices": [{"delta": {"content": "Erster kurzer Satz. "}}]}
            await asyncio.wait_for(satz1_fertig.wait(), timeout=2.0)
            weiter_gate.set()
            yield {"choices": [{"delta": {"content": "Zweiter kurzer Satz."}}]}

        pipeline._tts_fn = fake_tts
        pipeline._llm_stream_fn = fake_llm_stream

        await pipeline.process_text_turn("Wie sieht es aus?")
        assert weiter_gate.is_set(), "TTS fuer Satz 1 musste laufen, bevor LLM Satz 2 beendet hat"
        assert tts_aufrufe == ["Erster kurzer Satz.", "Zweiter kurzer Satz."]

    asyncio.run(_test())


def test_barge_in_waehrend_thinking_mit_pre_roll():
    sess = VoiceSession(session_id="test_barge_thinking", mode="voice_chat")
    pipeline = sess.pipeline
    sess.transition(VoiceSessionState.THINKING, "user_utterance")

    # Stimmähnliches Signal (Grundton 150 Hz mit Obertönen). Bis 24.11.2026 standen hier Gleichspannungs-
    # Stufen (15000 + i); seitdem unterbricht nur Stimme (test_bargein_sprachfilter.py).
    import math
    werte = [0.0] * 3200
    for k, g in ((1, 1.0), (2, 0.8), (3, 0.6), (5, 0.4), (7, 0.3), (9, 0.2)):
        for i in range(3200):
            werte[i] += g * math.sin(2.0 * math.pi * 150.0 * k * i / 16000.0 + 0.7 * k)
    spitze = max(abs(x) for x in werte)
    werte = [int(0.4 * 32767 * x / spitze) for x in werte]
    laute_chunks = [struct.pack("<320h", *werte[i * 320:(i + 1) * 320]) for i in range(10)]
    for idx, ch in enumerate(laute_chunks[:9]):
        res = pipeline.ingest_pcm_chunk(ch)
        assert res["barge_in"] is False

    res10 = pipeline.ingest_pcm_chunk(laute_chunks[9])
    assert res10["barge_in"] is True
    assert sess.state == VoiceSessionState.LISTENING
    assert sess.barge_in_count == 1
    assert pipeline._speech_chunks == laute_chunks


def test_zdr_payload_verlauf_und_tool_loop_mit_voice_filler(tmp_path, monkeypatch):
    from app.services import auftrag_service as auftrag_mod
    monkeypatch.setenv("ORBITDESK_DATA_DIR", str(tmp_path / "fehlt"))
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.setattr(auftrag_mod.auftrag_service, "_pfad", tmp_path / "auftraege.json")

    async def _test():
        sess = VoiceSession(session_id="test_zdr_tools", mode="car_call")
        pipeline = sess.pipeline
        payloads = []
        tts_texte = []

        pipeline._tts_fn = lambda s: (tts_texte.append(s) or b"FAKE_MP3")

        def fake_stream(payload):
            payloads.append(payload)
            if len(payloads) == 1:
                return [
                    {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "pc_jobs_status", "arguments": "{}"}}]}}]},
                ]
            if len(payloads) == 2:
                return [
                    {"choices": [{"delta": {"content": "Aktuell laufen keine PC Jobs."}}]},
                ]
            return [
                {"choices": [{"delta": {"content": "Alles klar, mache ich."}}]},
            ]

        pipeline._llm_stream_fn = fake_stream

        await pipeline.process_text_turn("Was läuft auf meinem PC?")
        # ZDR zwingend erzwungen
        assert payloads[0]["provider"]["data_collection"] == "deny"
        assert payloads[0]["provider"]["zdr"] is True
        # Zweiter Call derselben Runde hat role=tool Ergebnis
        assert any(m.get("role") == "tool" for m in payloads[1]["messages"])
        # Voice-Filler wurde gesprochen
        assert any("PC" in t for t in tts_texte)

        # Events auslesen
        typen = []
        while not pipeline.speaker_output_queue.empty():
            typen.append((await pipeline.speaker_output_queue.get())["type"])
        assert "tool_status" in typen and "tts_audio" in typen

        # Zweiter Zug sieht conversation_history des ersten Zugs
        await pipeline.process_text_turn("Danke")
        assert any(m.get("content") == "Was läuft auf meinem PC?" for m in payloads[2]["messages"])

    asyncio.run(_test())


def test_loopback_cookie_auth_fuer_websocket_und_kein_url_schluessel(monkeypatch):
    from app.config import settings
    from app.main import app
    from app.router import auth

    monkeypatch.setattr(settings, "api_key", "voice-geheim-99")
    auth._SITZUNGEN.clear()
    try:
        # 1. Alle /api/voice/* APIRoutes haengen hinter require_api_key
        for route in alle_routen(app):
            if ist_api_route(route) and route.path.startswith("/api/voice/"):
                assert any(dep.call is auth.require_api_key for dep in route.dependant.dependencies), route.path

        def _loopback_client(adresse="127.0.0.1"):
            async def _mit_gegenstelle(scope, receive, send):
                if scope["type"] in ("http", "websocket"):
                    scope = dict(scope, client=(adresse, 50000))
                await app(scope, receive, send)
            return TestClient(_mit_gegenstelle)

        # 2. Loopback-Client erhaelt ueber POST /api/voice/session/start das HttpOnly-Sitzungscookie
        client = _loopback_client()
        r_start = client.post(
            "/api/voice/session/start",
            json={"mode": "car_call", "car_mode": True},
            headers={"X-API-Key": "voice-geheim-99"},
        )
        assert r_start.status_code == 201
        daten = r_start.json()
        assert daten["car_mode"] is True
        assert daten["ws_path"] == f"/api/voice/stream/{daten['session_id']}"
        assert auth.SITZUNG_COOKIE in client.cookies

        # 3. Mit dem Cookie verbindet sich das WebSocket ohne API-Key in der URL
        with client.websocket_connect(daten["ws_path"]) as ws:
            ws.send_text('{"type": "ping"}')
            assert ws.receive_json() == {"type": "pong"}

        # 4. Ohne Cookie/Header wird WS abgelehnt, auch mit ?key= oder ?token= in URL
        unauth = _loopback_client()
        with pytest.raises(Exception):
            with unauth.websocket_connect(f"{daten['ws_path']}?key=voice-geheim-99") as _ws:
                pass
    finally:
        auth._SITZUNGEN.clear()


def test_telephony_twiml_und_notruf_schutz(monkeypatch):
    from app.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "api_key", "twiml-geheim")
    c = TestClient(app)

    assert c.post("/api/voice/telephony/twiml", json={"caller_id": "112"}, headers={"X-API-Key": "twiml-geheim"}).status_code == 400
    assert c.post("/api/voice/telephony/twiml", json={"ws_url": "http://evil.com"}, headers={"X-API-Key": "twiml-geheim"}).status_code == 400

    r = c.post(
        "/api/voice/telephony/twiml",
        json={"caller_id": "+491700000", "ws_url": "wss://mein-gateway.ts.net/api/voice/stream/s1", "begrueßung": "Hallo & Willkommen"},
        headers={"X-API-Key": "twiml-geheim"},
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "<Say language=\"de-DE\">Hallo &amp; Willkommen</Say>" in r.text
    assert "<Connect><Stream url=\"wss://mein-gateway.ts.net/api/voice/stream/s1\"/></Connect>" in r.text



# ── Echo-Schutz im Freisprechbetrieb (12.12.2026, Befund Sebastian im Auto) ──
# Im Lautsprecher-/Auto-Betrieb hoert das Mikrofon Orbis eigene Stimme. Daraus
# entstanden zwei Fehler: Selbst-Unterbrechung und Selbst-Antwort (STT
# transkribiert Orbis Stimme als Nutzer-Frage). Diese Tests nageln den Schutz fest.

def test_echo_schutz_kein_segment_waehrend_speaking():
    """Waehrend Orbi spricht, darf kein Sprechsegment entstehen - auch nicht
    durch laute Chunks (Echo) plus Stille. Sonst transkribiert die STT Orbis
    eigene Stimme und Orbi antwortet sich selbst."""
    sess = VoiceSession(session_id="test_echo_01", mode="voice_chat")
    pipeline = sess.pipeline
    sess.transition(VoiceSessionState.SPEAKING)
    lauter = struct.pack("<320h", *([6000] * 320))
    stille = b"\x00" * 640
    for _ in range(9):  # unter dem Barge-Ziel (10) - kein Sprachbarge in diesem Test
        pipeline.ingest_pcm_chunk(lauter)
    for _ in range(30):  # Stille: frueher haette das ein Segment abgeschlossen
        pipeline.ingest_pcm_chunk(stille)
    assert pipeline._speech_active is False
    assert pipeline._speech_chunks == []
    assert pipeline.text_input_queue.empty()


def test_echo_schutz_segment_im_idle_weiterhin_normal():
    """Gegenprobe: Ausserhalb von SPEAKING/THINKING sammelt das VAD wie bisher."""
    sess = VoiceSession(session_id="test_echo_02", mode="voice_chat")
    pipeline = sess.pipeline
    lauter = struct.pack("<320h", *([12000] * 320))
    for _ in range(5):
        pipeline.ingest_pcm_chunk(lauter)
    assert pipeline._speech_active is True
    assert len(pipeline._speech_chunks) == 5


def test_echo_nachlauf_blockt_segmentstart():
    """Nach dem Wiedergabe-Ende (Client meldet 'wiedergabe_ende') startet fuer
    die Nachlaufzeit kein neues Segment; danach wieder normal."""
    sess = VoiceSession(session_id="test_echo_03", mode="voice_chat")
    pipeline = sess.pipeline
    lauter = struct.pack("<320h", *([12000] * 320))
    pipeline.echo_nachlauf_merken()
    for _ in range(5):
        pipeline.ingest_pcm_chunk(lauter)
    assert pipeline._speech_active is False
    assert pipeline._speech_chunks == []
    pipeline.echo_nachlauf_dauer_s = 0.0
    pipeline.echo_nachlauf_merken()  # laeuft sofort ab
    pipeline.ingest_pcm_chunk(lauter)
    assert pipeline._speech_active is True


def test_car_mode_barge_erst_nach_15_chunks():
    """Auto-/Lautsprecher-Betrieb verlangt mehr zum Unterbrechen: 300 ms statt
    200 ms (15 statt 10 Bloecke), damit Orbi sich nicht selbst abbricht."""
    sess = VoiceSession(session_id="test_echo_04", mode="voice_chat")
    sess.car_mode = True
    pipeline = sess.pipeline
    sess.transition(VoiceSessionState.SPEAKING)
    lauter = struct.pack("<320h", *([16000] * 320))
    for _ in range(10):
        res = pipeline.ingest_pcm_chunk(lauter)
        assert res["barge_in"] is False
    for _ in range(4):
        res = pipeline.ingest_pcm_chunk(lauter)
        assert res["barge_in"] is False
    res = pipeline.ingest_pcm_chunk(lauter)  # 15. Block -> Barge
    assert res["barge_in"] is True


# ── Orbi hoert sich nicht selbst (Issue #689) ────────────────────────────────

def _sprechende_pipeline(satz="Morgen wird es sonnig und ziemlich warm im Norden"):
    """Alle Saetze sind verschickt, der Server ist schon IDLE, das Handy spielt noch ab."""
    sess = VoiceSession(session_id="test_echo_689", mode="voice_chat")
    p = sess.pipeline
    p._tts_fn = lambda _satz: b"mp3"
    asyncio.run(p.consume_tts_sentence(satz, p._turn_generation))
    p._zurueck_zu_idle("turn_done", event_type="turn_done")
    return sess, p


def test_nach_turn_done_wird_die_laufende_wiedergabe_nicht_mitgeschrieben():
    sess, p = _sprechende_pipeline()
    lauter = struct.pack("<320h", *([12000] * 320))
    for _ in range(40):
        p.ingest_pcm_chunk(lauter)
    assert p._speech_active is False and p._speech_chunks == []
    p.echo_nachlauf_dauer_s = 0.0
    p.echo_nachlauf_merken()                       # Handy meldet: fertig gespielt
    p.ingest_pcm_chunk(lauter)
    assert p._speech_active is True


def test_sperre_endet_auch_ohne_meldung_und_bei_unterbrechung():
    lauter = struct.pack("<320h", *([12000] * 320))
    _, p = _sprechende_pipeline()
    p.wiedergabe_bis = time.monotonic() - 1        # Meldung blieb aus, Zeitgrenze erreicht
    p.ingest_pcm_chunk(lauter)
    assert p._speech_active is True
    _, p = _sprechende_pipeline()
    assert 2 < p.wiedergabe_bis - time.monotonic() < 15
    p.trigger_barge_in()
    p.ingest_pcm_chunk(lauter)
    assert p._speech_active is True


@pytest.mark.parametrize("gehoert, eigenes_echo", [
    ("wird es sonnig und ziemlich warm", True),
    ("Morgen wird es sonnig und ziemlich warm, im Norden.", True),
    ("sonnig und warm", False),                                  # zu kurz fuer ein sicheres Urteil
    ("Wird es übermorgen auch noch so warm bleiben?", False),
    ("Stopp", False),
])
def test_mitgehoerter_eigener_satz_loest_keine_antwort_aus(gehoert, eigenes_echo):
    _, p = _sprechende_pipeline()
    beantwortet = []

    async def antworten(text):
        beantwortet.append(text)

    p.process_text_turn = antworten
    p._transcribe_fn = lambda _wav: gehoert
    asyncio.run(p._transcribe_and_enqueue(b"wav", p._turn_generation))
    assert beantwortet == ([] if eigenes_echo else [gehoert])


def test_alte_saetze_gelten_nicht_mehr_als_echo():
    _, p = _sprechende_pipeline()
    p._gesprochen = [(zeit - 120, satz) for zeit, satz in p._gesprochen]
    assert p._ist_eigenes_echo("wird es sonnig und ziemlich warm") is False
