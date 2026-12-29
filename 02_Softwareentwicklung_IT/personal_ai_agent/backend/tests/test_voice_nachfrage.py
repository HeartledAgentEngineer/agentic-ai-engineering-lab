"""Während der Arbeit gesprochen (Issue #795). Erfundene Fragen, synthetischer Ton, kein Netz."""
import asyncio
import struct
import threading

import pytest

from app.services.voice_session import VoiceSession, VoiceSessionState, gleiche_frage

LAUT = struct.pack("<320h", *([12000] * 320))
STILL = b"\x00" * 640
FRAGE = "Wann ist mein nächstes Konzert?"


@pytest.mark.parametrize("andere, gleich", [
    ("wann ist mein nächstes konzert", True), ("Hey Orbi, wann ist mein nächstes Konzert bitte?", True),
    ("Wann ist mein letztes Konzert?", False), ("Stopp", False), ("", False), ("Bitte", False)])
def test_gleiche_frage(andere, gleich):
    assert gleiche_frage(FRAGE, andere) is gleich


def _gespraech(zwischenruf, laute_bloecke=20):
    """Frage läuft, dann spricht jemand dazwischen. Gibt (Modellaufrufe, Ereignisse, gesprochene Sätze) zurück."""
    async def lauf():
        sess = VoiceSession(session_id="synthetisch-nachfrage")
        p = sess.pipeline
        p.barge_in_sprachfilter = False
        p._chat_anhaengen = lambda role, content: None
        weiter, aufrufe, gesprochen = asyncio.Event(), [], []

        async def modell(payload):
            frage = payload["messages"][-1]["content"]
            aufrufe.append(frage)
            if len(aufrufe) == 1:
                await weiter.wait()
            yield {"choices": [{"delta": {"content": f"Antwort {len(aufrufe)} ist fertig."}}]}

        def ton(satz):
            gesprochen.append(satz)
            return b"mp3"

        def verstehen(_wav):
            if isinstance(zwischenruf, Exception):
                raise zwischenruf
            return zwischenruf
        p._llm_stream_fn, p._tts_fn, p._transcribe_fn = modell, ton, verstehen
        frage = asyncio.create_task(p.process_text_turn(FRAGE))
        for _ in range(200):
            if aufrufe:
                break
            await asyncio.sleep(0.01)
        assert sess.state == VoiceSessionState.THINKING
        for _ in range(laute_bloecke):
            p.ingest_pcm_chunk(LAUT)
        if laute_bloecke < 10:
            p.flush_speech_segment()                         # das Handy meldet Satzende, noch vor der Antwort
        weiter.set()
        await asyncio.sleep(0.05)
        davor = list(gesprochen)
        assert sess.state == VoiceSessionState.THINKING or laute_bloecke < 10
        if laute_bloecke >= 10:
            for _ in range(5):
                p.ingest_pcm_chunk(STILL)
            p.flush_speech_segment()
        await asyncio.wait_for(frage, 5)
        if p._active_nachfrage_task:
            await asyncio.wait_for(p._active_nachfrage_task, 5)
        ereignisse = []
        while not p.speaker_output_queue.empty():
            ereignisse.append(p.speaker_output_queue.get_nowait())
        assert p._laufende_frage is None and not p._nachfrage and p._active_llm_task is None
        await p.close_http_client()
        return aufrufe, ereignisse, davor, gesprochen
    return asyncio.run(lauf())


@pytest.mark.parametrize("zwischenruf", [FRAGE, "Orbi, wann ist mein nächstes Konzert?", "", None, RuntimeError("aus")])
def test_wiederholte_frage_startet_keinen_zweiten_lauf(zwischenruf):
    aufrufe, ereignisse, davor, gesprochen = _gespraech(zwischenruf)
    arten = [e["type"] for e in ereignisse]
    assert len(aufrufe) == 1 and "interrupted" not in arten and "transcript" not in arten and "voice_error" not in arten
    assert davor == []                                       # die Antwort wartet, bis der Satz zu Ende ist
    assert gesprochen == ["Antwort 1 ist fertig."] and arten.count("turn_done") == 1


def test_neue_frage_loest_die_alte_ab():
    aufrufe, ereignisse, _, gesprochen = _gespraech("Wie wird das Wetter?")
    assert len(aufrufe) == 2 and "Wetter" in aufrufe[1] and gesprochen == ["Antwort 2 ist fertig."]
    assert [e["text"] for e in ereignisse if e["type"] == "transcript"] == ["Wie wird das Wetter?"]


def test_kurzes_geraeusch_setzt_die_anzeige_nicht_zurueck():
    aufrufe, ereignisse, _, gesprochen = _gespraech("darf nicht gefragt werden", laute_bloecke=3)
    assert len(aufrufe) == 1 and gesprochen == ["Antwort 1 ist fertig."]
    assert not [e for e in ereignisse if e.get("reason") == "segment_too_short"]


def _wartende_frage(verstehen):
    """Sitzung mit einer Frage in Arbeit; die Antworten werden nur mitgeschrieben."""
    sess = VoiceSession(session_id="synthetisch-offen")
    p, beantwortet = sess.pipeline, []

    async def antworten(text):
        beantwortet.append(text)
        await asyncio.sleep(0.3)
    p.process_text_turn, p._transcribe_fn, p.barge_in_sprachfilter = antworten, verstehen, False
    p._laufende_frage = FRAGE
    sess.transition(VoiceSessionState.THINKING, "test")
    return p, beantwortet


def _sprich(p):
    for _ in range(20):
        p.ingest_pcm_chunk(LAUT)
    assert p.flush_speech_segment()
    return p._active_nachfrage_task


def test_doppelt_gemeldetes_satzende_gibt_die_antwort_nicht_frei():
    async def lauf():
        offen = threading.Event()
        p, _ = _wartende_frage(lambda _wav: offen.wait(3) and FRAGE)
        aufgabe = _sprich(p)
        p.flush_speech_segment()                       # Handy und Server melden dasselbe Satzende
        assert not p._antwort_frei.is_set()
        offen.set()
        await aufgabe
        assert p._antwort_frei.is_set()
    asyncio.run(lauf())


@pytest.mark.parametrize("aeltere_zuerst", [True, False])
def test_von_zwei_zwischenrufen_gewinnt_der_neuere(aeltere_zuerst):
    async def lauf():
        tore, nummer = [threading.Event(), threading.Event()], iter((0, 1))

        def verstehen(_wav):
            n = next(nummer)
            tore[n].wait(3)
            return ["Wie wird das Wetter?", "Spiel Musik"][n]
        p, beantwortet = _wartende_frage(verstehen)
        aufgaben = [_sprich(p)]
        await asyncio.sleep(0.05)
        aufgaben.append(_sprich(p))
        await asyncio.sleep(0.05)
        for n in ((0, 1) if aeltere_zuerst else (1, 0)):
            tore[n].set()
            await asyncio.sleep(0.1)
        await asyncio.gather(*aufgaben)
        return beantwortet
    beantwortet = asyncio.run(lauf())
    assert beantwortet[-1] == "Spiel Musik" and len(beantwortet) == (2 if aeltere_zuerst else 1)


def test_angefangener_satz_ueberlebt_den_wechsel_zur_neuen_frage():
    async def lauf():
        texte = iter(["Wie wird das Wetter?", "Spiel Musik"])
        p, beantwortet = _wartende_frage(lambda _wav: next(texte))
        erste = _sprich(p)
        for _ in range(15):
            p.ingest_pcm_chunk(LAUT)                   # der zweite Satz laeuft schon
        await asyncio.sleep(0.1)
        assert beantwortet == ["Wie wird das Wetter?"]
        p.session.transition(VoiceSessionState.THINKING, "test")
        for _ in range(5):
            p.ingest_pcm_chunk(LAUT)
        assert len(p._speech_chunks) >= 20              # nichts vom Anfang verloren
        p.flush_speech_segment()
        await asyncio.gather(erste, p._active_nachfrage_task)
        return beantwortet
    assert asyncio.run(lauf()) == ["Wie wird das Wetter?", "Spiel Musik"]


def test_spricht_wird_erst_gemeldet_wenn_ton_da_ist():
    async def lauf():
        p = VoiceSession(session_id="synthetisch-ton").pipeline
        davor = []

        def ton(_satz):
            davor.append(p.speaker_output_queue.qsize())
            return b"mp3"
        p._tts_fn = ton
        await p.consume_tts_sentence("Hallo.", p._turn_generation)
        return davor, [p.speaker_output_queue.get_nowait()["type"] for _ in range(2)]
    assert asyncio.run(lauf()) == ([0], ["state_change", "tts_audio"])


def test_zweite_aufnahme_waehrend_die_erste_noch_verstanden_wird():
    async def lauf():
        sess = VoiceSession(session_id="synthetisch-doppelt")
        p = sess.pipeline
        beantwortet = []

        async def antworten(text):
            beantwortet.append(text)
            await asyncio.sleep(0.2)
        p.process_text_turn = antworten
        p._transcribe_fn = lambda _wav: FRAGE
        for _ in range(2):
            for _ in range(12):
                p.ingest_pcm_chunk(LAUT)
            assert p.flush_speech_segment()
        await asyncio.gather(p._active_transcribe_task, p._active_nachfrage_task)
        return beantwortet
    assert len(asyncio.run(lauf())) == 1
