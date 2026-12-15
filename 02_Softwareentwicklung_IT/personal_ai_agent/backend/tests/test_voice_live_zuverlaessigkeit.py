"""Tests fuer Live-Voice-Zuverlaessigkeit (09.12.2026): Turn-Ende, STT-Fehler, Greet, ACK-Drosselung."""
from __future__ import annotations

import asyncio
import struct

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import voice_stream
from app.services.voice_session import (
    GREET_TEXT_AUTO,
    GREET_TEXT_STANDARD,
    VoiceSession,
    VoiceSessionState,
    voice_session_manager,
)


def _events_leeren(pipeline) -> list[dict]:
    out = []
    while not pipeline.speaker_output_queue.empty():
        out.append(pipeline.speaker_output_queue.get_nowait())
    return out


def test_kurzes_segment_setzt_auf_idle_zurueck():
    sess = VoiceSession(session_id="zuverl_kurz", mode="voice_chat")
    sess.transition(VoiceSessionState.THINKING, "client_waiting")
    sess.pipeline._speech_chunks = [b"\x01\x00" * 320]  # < min_speech_chunks (8)

    res = sess.pipeline.flush_speech_segment()

    assert res is None
    assert sess.state == VoiceSessionState.IDLE
    evts = _events_leeren(sess.pipeline)
    assert any(e.get("type") == "state_change" and e.get("state") == "idle" and e.get("reason") == "segment_too_short" for e in evts)


def test_leere_stt_setzt_auf_idle_zurueck():
    async def _lauf():
        sess = VoiceSession(session_id="zuverl_leer", mode="voice_chat")
        sess.transition(VoiceSessionState.THINKING, "waiting_stt")
        sess.pipeline._transcribe_fn = lambda _wav: "   "
        await sess.pipeline._transcribe_and_enqueue(b"RIFFfake", sess.pipeline._turn_generation)
        assert sess.state == VoiceSessionState.IDLE
        evts = _events_leeren(sess.pipeline)
        assert any(e.get("type") == "state_change" and e.get("state") == "idle" and e.get("reason") == "empty_transcript" for e in evts)

    asyncio.run(_lauf())


def test_stt_fehler_sendet_voice_error_und_idle():
    async def _lauf():
        sess = VoiceSession(session_id="zuverl_stt_err", mode="voice_chat")
        sess.transition(VoiceSessionState.THINKING, "waiting_stt")

        def _boom(_wav):
            raise RuntimeError("netz weg")

        sess.pipeline._transcribe_fn = _boom
        await sess.pipeline._transcribe_and_enqueue(b"RIFFfake", sess.pipeline._turn_generation)
        assert sess.state == VoiceSessionState.IDLE
        evts = _events_leeren(sess.pipeline)
        assert any(e.get("type") == "voice_error" and e.get("stage") == "stt" for e in evts)
        assert any(e.get("type") == "state_change" and e.get("state") == "idle" for e in evts)

    asyncio.run(_lauf())


def test_normaler_turn_sendet_turn_done_und_idle():
    async def _lauf():
        sess = VoiceSession(session_id="zuverl_turn_done", mode="voice_chat")
        sess.pipeline._llm_stream_fn = lambda _payload: [
            {"choices": [{"delta": {"content": "Alles klar."}}]},
        ]
        sess.pipeline._tts_fn = lambda _satz: b"ID3mp3"

        await sess.pipeline.process_text_turn("Wie ist die Lage?")
        assert sess.state == VoiceSessionState.IDLE
        evts = _events_leeren(sess.pipeline)
        typen = [e.get("type") for e in evts]
        assert "tts_audio" in typen
        assert typen[-1] == "turn_done"
        assert evts[-1]["state"] == "idle"

    asyncio.run(_lauf())


def test_tts_fallback_wenn_mp3_fehlt():
    async def _lauf():
        sess = VoiceSession(session_id="zuverl_tts_fb", mode="voice_chat")
        sess.pipeline._tts_fn = lambda _satz: None
        await sess.pipeline.consume_tts_sentence("Test ohne MP3.", sess.pipeline._turn_generation)
        evts = _events_leeren(sess.pipeline)
        assert any(e.get("type") == "tts_fallback" and e.get("sentence") == "Test ohne MP3." for e in evts)

    asyncio.run(_lauf())


def test_greet_sendet_begruessung_und_turn_done():
    async def _lauf():
        sess = VoiceSession(session_id="zuverl_greet", mode="car_call", car_mode=True)
        sess.pipeline._tts_fn = lambda _satz: b"ID3greet"
        await sess.pipeline.greet()
        assert sess.state == VoiceSessionState.IDLE
        evts = _events_leeren(sess.pipeline)
        assert any(e.get("type") == "llm_sentence" and e.get("sentence") == GREET_TEXT_AUTO and e.get("greeting") is True for e in evts)
        assert any(e.get("type") == "tts_audio" for e in evts)
        assert evts[-1]["type"] == "turn_done"

        sess_std = VoiceSession(session_id="zuverl_greet_std", mode="voice_chat", car_mode=False)
        sess_std.pipeline._tts_fn = lambda _satz: b"ID3greet"
        await sess_std.pipeline.greet()
        evts_std = _events_leeren(sess_std.pipeline)
        assert any(e.get("type") == "llm_sentence" and e.get("sentence") == GREET_TEXT_STANDARD for e in evts_std)

    asyncio.run(_lauf())


def test_persistenter_http_client_wird_wiederverwendet_und_geschlossen():
    async def _lauf():
        sess = VoiceSession(session_id="zuverl_http", mode="voice_chat")
        c1 = sess.pipeline._http_client_holen()
        c2 = sess.pipeline._http_client_holen()
        assert c1 is c2
        assert not c1.is_closed
        await sess.pipeline.close_http_client()
        assert c1.is_closed
        assert sess.pipeline._http_client is None

    asyncio.run(_lauf())


def test_websocket_chunk_ack_gedrosselt_und_greet_end_to_end():
    app_voice = FastAPI()
    app_voice.include_router(voice_stream.router)
    client = TestClient(app_voice)

    sess = voice_session_manager.create_session(session_id="zuverl_ws_01", mode="voice_chat")
    sess.pipeline._tts_fn = lambda _satz: b"ID3ws"
    stiller_chunk = struct.pack("<320h", *([0] * 320))

    with client.websocket_connect("/api/voice/stream/zuverl_ws_01") as ws:
        ws.send_json({"type": "greet"})
        gesehen = []
        for _ in range(5):
            msg = ws.receive_json()
            gesehen.append(msg["type"])
            if msg["type"] == "turn_done":
                break
        assert "llm_sentence" in gesehen
        assert "tts_audio" in gesehen
        assert "turn_done" in gesehen

        # 12 stille Chunks -> nur gedrosselte chunk_acks (Paket 1 und 10, nicht 12)
        for _ in range(12):
            ws.send_bytes(stiller_chunk)
        ws.send_json({"type": "ping"})
        acks = []
        while True:
            msg = ws.receive_json()
            if msg["type"] == "chunk_ack":
                acks.append(msg["total_packets"])
            elif msg["type"] == "pong":
                break
        assert 1 in acks
        assert 10 in acks
        assert len(acks) < 6
