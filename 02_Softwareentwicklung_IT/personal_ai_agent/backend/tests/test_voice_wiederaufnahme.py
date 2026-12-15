"""Abnahme fuer Live-Voice-Wiederaufnahme, Issue #219; nur synthetisches Audio."""
import asyncio
import threading

import pytest

from app.services.voice_session import VoiceSession, VoiceSessionState, pcm_zu_wav_16k


def _wav():
    return pcm_zu_wav_16k(b"\x00" * 640)


@pytest.mark.parametrize("abbruch", ["trigger_barge_in", "cancel_active_tasks"])
def test_aktuelle_aufnahme_nach_abbruch_erreicht_antwortpipeline(abbruch):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-wiederaufnahme")
        session.state = VoiceSessionState.SPEAKING
        pipeline = session.pipeline
        aufrufe, antworten = [], []

        def transkribieren(wav):
            assert wav.startswith(b"RIFF")
            aufrufe.append(True)
            return "Neue synthetische Eingabe."

        async def antworten_mock(text):
            antworten.append(text)

        pipeline._transcribe_fn = transkribieren
        pipeline.process_text_turn = antworten_mock
        generation = pipeline._turn_generation
        getattr(pipeline, abbruch)()
        assert pipeline._turn_generation > generation
        await pipeline._transcribe_and_enqueue(_wav(), pipeline._turn_generation)
        assert aufrufe == [True], "Neue Aufnahme wurde vor STT verworfen"
        assert antworten == ["Neue synthetische Eingabe."]
        assert pipeline.text_input_queue.get_nowait() == "Neue synthetische Eingabe."

    asyncio.run(pruefen())


def test_spaete_alte_transkription_bleibt_nach_neuer_eingabe_gesperrt():
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-alte-generation")
        pipeline = session.pipeline
        begonnen, freigabe = threading.Event(), threading.Event()
        antworten = []

        def alte_transkription(_wav):
            begonnen.set()
            assert freigabe.wait(3), "Synthetischer Test wurde nicht freigegeben"
            return "Alte synthetische Eingabe."

        async def antworten_mock(text):
            antworten.append(text)

        pipeline._transcribe_fn = alte_transkription
        pipeline.process_text_turn = antworten_mock
        alt = asyncio.create_task(pipeline._transcribe_and_enqueue(_wav(), pipeline._turn_generation))
        try:
            assert await asyncio.to_thread(begonnen.wait, 2)
            pipeline.trigger_barge_in()
            pipeline._transcribe_fn = lambda _wav: "Neue synthetische Eingabe."
            await pipeline._transcribe_and_enqueue(_wav(), pipeline._turn_generation)
        finally:
            freigabe.set()
            await asyncio.wait_for(alt, 3)
        assert antworten == ["Neue synthetische Eingabe."]
        assert pipeline.text_input_queue.qsize() == 1

    asyncio.run(pruefen())


@pytest.mark.parametrize("ende", ["vor_stt", "waehrend_stt"])
def test_aufgelegte_sitzung_startet_keine_neue_antwort(ende):
    async def pruefen():
        session = VoiceSession(session_id="synthetisch-aufgelegt")
        pipeline = session.pipeline
        aufrufe, antworten = [], []

        def transkribieren(_wav):
            aufrufe.append(True)
            session.state = VoiceSessionState.HANGUP
            return "Synthetische Eingabe nach Ende."

        async def antworten_mock(text):
            antworten.append(text)

        pipeline._transcribe_fn = transkribieren
        pipeline.process_text_turn = antworten_mock
        if ende == "vor_stt":
            session.state = VoiceSessionState.HANGUP
        await pipeline._transcribe_and_enqueue(_wav(), pipeline._turn_generation)
        assert aufrufe == ([] if ende == "vor_stt" else [True])
        assert antworten == [], "Beendete Sitzung darf keine Antwort starten"
        assert pipeline.text_input_queue.empty()

    asyncio.run(pruefen())


def test_transportbereinigung_entfernt_alte_puffer_und_behaelt_historie():
    session = VoiceSession(session_id="synthetisch-transportpuffer")
    pipeline = session.pipeline
    historie = [{"role": "user", "content": "Synthetischer Kontext."}]
    pipeline.conversation_history[:] = historie
    pipeline.mic_pcm_queue.put_nowait(b"\x00" * 640)
    pipeline.text_input_queue.put_nowait("Alter synthetischer Text.")
    pipeline.tts_sentence_queue.put_nowait("Alter synthetischer Satz.")
    pipeline.speaker_output_queue.put_nowait({"type": "tts_audio", "audio_b64": "AAAA"})
    pipeline._speech_chunks[:] = [b"\x00" * 640]
    pipeline._pre_roll_chunks.append(b"\x00" * 640)
    pipeline._speech_active = True
    pipeline._silence_counter = 5
    pipeline._barge_in_counter = 2
    pipeline.cancel_active_tasks()
    assert all(q.empty() for q in (pipeline.mic_pcm_queue, pipeline.text_input_queue,
                                  pipeline.tts_sentence_queue, pipeline.speaker_output_queue))
    assert pipeline._speech_chunks == []
    assert not pipeline._pre_roll_chunks
    assert pipeline._speech_active is False
    assert pipeline._silence_counter == pipeline._barge_in_counter == 0
    assert pipeline.conversation_history == historie