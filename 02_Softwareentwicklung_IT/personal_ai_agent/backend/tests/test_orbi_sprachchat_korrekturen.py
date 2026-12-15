import asyncio,json
from app.services import chat_verlauf
from app.services.voice_session import VoiceSession
from test_orbi_sprachchat import temp_verlauf, _FakeLLM, _events


def test_wiederholte_eingabe_nach_abbruch_bleibt_im_verlauf(temp_verlauf):
    async def pruefen():
        session=VoiceSession(session_id="synthetisch-abbruch-wiederholung")
        def abbrechendes_llm(_payload):
            async def stream():
                session.pipeline.interrupt_event.set()
                yield {"choices":[{"delta":{"content":"Nicht fertig gesprochen."}}]}
            return stream()
        session.pipeline._llm_stream_fn=abbrechendes_llm
        session.pipeline._tts_fn=lambda _text:b"ID3synthetisch"
        for _ in range(2):
            await session.pipeline.process_text_turn("Synthetische wiederholte Frage.")
    asyncio.run(pruefen())
    with open(temp_verlauf,encoding="utf-8") as f:daten=json.load(f)
    eingaben=[m for m in daten["conversations"]["conv_main"] if m["role"]=="user"]
    assert len(eingaben)==2, "Zwei angenommene Eingaben bleiben auch ohne abgeschlossene Antwort erhalten"


def test_telefonmodus_fuehrt_gespraech_weiter_statt_bildaktion(temp_verlauf):
    async def pruefen():
        session=VoiceSession(session_id="synthetisch-telefon-weiter", mode="car_call", car_mode=True)
        llm=_FakeLLM(["Ich erzaehle die Geschichte weiter."])
        session.pipeline._llm_stream_fn=llm
        session.pipeline._tts_fn=lambda _text:b"ID3synthetisch"
        await session.pipeline.process_text_turn("weiter")
        events=_events(session)
        assert not any(e.get("type")=="befehl_ergebnis" for e in events), "Im Telefonmodus keine UI-Bildaktion ausloesen"
        assert len(llm.aufrufe)==1, "Das laufende Gespraech wird an das Sprachmodell weitergegeben"
        antworten=[e["content"] for e in events if e.get("type")=="chat_message" and e.get("role")=="assistant"]
        assert antworten==["Ich erzaehle die Geschichte weiter."]
    asyncio.run(pruefen())
