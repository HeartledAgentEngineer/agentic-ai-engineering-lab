import asyncio
import copy
import json
import os
import tempfile

import pytest

from app.services import chat_verlauf
from app.services.voice_session import VoiceSession, VoiceSessionState
from app.router.voice_stream import SessionStartRequest
from app.services.sprachbefehl_service import analysiere_sprachbefehl


class _FakeLLM:
    def __init__(self, saetze):
        self.saetze = list(saetze)
        self.aufrufe = []

    def __call__(self, payload):
        self.aufrufe.append(payload)
        saetze = list(self.saetze)

        async def _gen():
            for s in saetze:
                yield {"choices": [{"delta": {"content": s}}]}

        return _gen()


def _fake_tts(satz):
    return b"ID3" + satz.encode("utf-8")


def _events(session):
    out = []
    while not session.pipeline.speaker_output_queue.empty():
        out.append(session.pipeline.speaker_output_queue.get_nowait())
    return out


def _chat_events(session):
    return [e for e in _events(session) if e.get("type") == "chat_message"]


def _verlauf_laden(pfad):
    with open(pfad, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture()
def temp_verlauf(monkeypatch):
    monkeypatch.setattr("app.services.voice_session.ist_auftrag", lambda _text: (False,))
    import socket
    import ipaddress
    original_bind, original_connect = socket.socket.bind, socket.socket.connect
    eigene_ports = set()
    def binden(sock, adresse):
        ergebnis = original_bind(sock, adresse)
        if isinstance(adresse, tuple) and len(adresse) >= 2:
            try:
                if ipaddress.ip_address(adresse[0]).is_loopback:
                    eigene_ports.add(sock.getsockname()[1])
            except ValueError:
                pass
        return ergebnis
    def verbinden(sock, adresse):
        if isinstance(adresse, tuple) and len(adresse) >= 2:
            try:
                if ipaddress.ip_address(adresse[0]).is_loopback and adresse[1] in eigene_ports:
                    return original_connect(sock, adresse)
            except ValueError:
                pass
        raise AssertionError("Nur eigene interne Testverbindung erlaubt")
    monkeypatch.setattr(socket.socket, "bind", binden)
    monkeypatch.setattr(socket.socket, "connect", verbinden)
    vorher = (chat_verlauf._verlauf_datei, chat_verlauf._persist_dir,
              copy.deepcopy(chat_verlauf.conversations), copy.deepcopy(chat_verlauf.summarys),
              chat_verlauf.next_conversation_id, chat_verlauf._memory_extractor)
    with tempfile.TemporaryDirectory() as d:
        pfad = os.path.join(d, "verlauf.json")
        chat_verlauf.init(pfad, d)
        chat_verlauf.setze_memory_extractor(None)
        chat_verlauf._speichere_verlauf()
        try:
            yield pfad
        finally:
            chat_verlauf._verlauf_datei, chat_verlauf._persist_dir = vorher[:2]
            chat_verlauf.conversations.clear()
            chat_verlauf.conversations.update(vorher[2])
            chat_verlauf.summarys.clear()
            chat_verlauf.summarys.update(vorher[3])
            chat_verlauf.next_conversation_id = vorher[4]
            chat_verlauf.setze_memory_extractor(vorher[5])


def test_fake_llm_runde_persistiert_und_events_sind_inhaltsgleich(temp_verlauf):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-llm", mode="voice_chat")
        session.pipeline._llm_stream_fn = _FakeLLM(["Hallo ", "Welt."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("Synthetische Frage eins.")
        events = _chat_events(session)
        assert [e["role"] for e in events] == ["user", "assistant"]
        assert events[0]["content"] == "Synthetische Frage eins."
        assert events[1]["content"] == "Hallo Welt."
        assert len({e["message_id"] for e in events}) == 2
        assert all(e.get("conversation_id") == "conv_main" for e in events)

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    msgs = daten["conversations"]["conv_main"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[0]["content"] == "Synthetische Frage eins."
    assert msgs[1]["content"] == "Hallo Welt."
    assert all(m.get("ui", {}).get("typ") == "sprache" for m in msgs)


def test_conv_code_trennung_und_altnachricht_erhalten(temp_verlauf):
    chat_verlauf.conversations.setdefault("conv_code", []).append(
        {"role": "user", "content": "Alte synthetische Nachricht.", "zeit": "2026-01-01T00:00:00+00:00"}
    )
    chat_verlauf._speichere_verlauf()

    async def pruefen():
        session = VoiceSession(session_id="synthetisch-code", mode="voice_chat", conversation_id="conv_code")
        session.pipeline._llm_stream_fn = _FakeLLM(["Antwort im Code-Chat."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("Synthetische Code-Frage.")
        events = _chat_events(session)
        assert all(e.get("conversation_id") == "conv_code" for e in events)

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    code = daten["conversations"]["conv_code"]
    assert code[0]["content"] == "Alte synthetische Nachricht."
    assert [m["content"] for m in code[1:]] == ["Synthetische Code-Frage.", "Antwort im Code-Chat."]
    assert "conv_main" not in daten["conversations"] or not daten["conversations"]["conv_main"]


def test_app_befehl_ohne_llm_wird_persistiert(temp_verlauf):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-befehl", mode="voice_chat")
        session.pipeline._llm_stream_fn = _FakeLLM(["Darf nicht genutzt werden."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("weiter")
        events = _chat_events(session)
        assert [e["role"] for e in events] == ["user", "assistant"]
        assert events[0]["content"] == "weiter"
        assert events[1]["content"] == analysiere_sprachbefehl("weiter")["antwort"]
        assert session.pipeline._llm_stream_fn.aufrufe == []

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    msgs = daten["conversations"]["conv_main"]
    assert [m["content"] for m in msgs] == ["weiter", analysiere_sprachbefehl("weiter")["antwort"]]


def test_zwei_identische_texte_in_verschiedenen_runden_gehen_nicht_verloren(temp_verlauf):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-doppelt", mode="voice_chat")
        session.pipeline._llm_stream_fn = _FakeLLM(["Antwort."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("Gleicher synthetischer Text.")
        await session.pipeline.process_text_turn("Gleicher synthetischer Text.")

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    msgs = daten["conversations"]["conv_main"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert msgs[0]["content"] == msgs[2]["content"] == "Gleicher synthetischer Text."


def test_leerer_und_hangup_text_erzeugen_keine_neue_runde(temp_verlauf):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-leer", mode="voice_chat")
        session.pipeline._llm_stream_fn = _FakeLLM(["Antwort."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("   ")
        session.state = VoiceSessionState.HANGUP
        await session.pipeline.process_text_turn("Synthetischer Text nach Auflegen.")
        assert _chat_events(session) == []

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    assert not daten["conversations"].get("conv_main")


def test_session_start_request_conversation_id_wird_wirksam():
    req = SessionStartRequest(mode="voice_chat", conversation_id="conv_code")
    assert req.conversation_id == "conv_code"
    session = VoiceSession(session_id="synthetisch-start", mode="voice_chat", conversation_id=req.conversation_id)
    assert session.conversation_id == "conv_code"
    session2 = VoiceSession(session_id="synthetisch-start2", mode="voice_chat", conversation_id="unbekannt")
    assert session2.conversation_id == "conv_main"


def test_car_mode_abwaertskompatibel_und_telefonmodus_ohne_navigation(temp_verlauf):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-auto", mode="car_call", car_mode=True)
        assert session.car_mode is True
        session.pipeline._llm_stream_fn = _FakeLLM(["Kurze Antwort."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("Synthetische Auto-Frage.")
        events = _chat_events(session)
        assert [e["role"] for e in events] == ["user", "assistant"]

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    assert [m["content"] for m in daten["conversations"]["conv_main"]] == [
        "Synthetische Auto-Frage.", "Kurze Antwort."
    ]


def test_chat_message_events_sind_eindeutig_und_inhaltsgleich(temp_verlauf):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-eindeutig", mode="voice_chat")
        session.pipeline._llm_stream_fn = _FakeLLM(["Erste Antwort."])
        session.pipeline._tts_fn = _fake_tts
        await session.pipeline.process_text_turn("Erste synthetische Frage.")
        session.pipeline._llm_stream_fn = _FakeLLM(["Zweite Antwort."])
        await session.pipeline.process_text_turn("Zweite synthetische Frage.")
        events = _chat_events(session)
        ids = [e["message_id"] for e in events]
        assert len(ids) == len(set(ids)) == 4
        assert [e["content"] for e in events] == [
            "Erste synthetische Frage.", "Erste Antwort.",
            "Zweite synthetische Frage.", "Zweite Antwort.",
        ]

    asyncio.run(pruefen())
    daten = _verlauf_laden(temp_verlauf)
    msgs = daten["conversations"]["conv_main"]
    assert [m["content"] for m in msgs] == [
        "Erste synthetische Frage.", "Erste Antwort.",
        "Zweite synthetische Frage.", "Zweite Antwort.",
    ]
