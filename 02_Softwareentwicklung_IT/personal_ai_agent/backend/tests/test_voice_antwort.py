"""Sprachgespräch: Nach dem Nachschlagen kommt immer eine Antwort (Issue #875). Alles erfunden, kein Netz."""
import asyncio
import json
import time

import pytest

from app.services import voice_session, web_suche, werkzeuge
from app.services.sprach_ansage import _ANFANG, _TEILE, ansage
from app.services.voice_session import FEHLER_ANTWORT, KEINE_ANTWORT, VoiceSession, VoiceSessionState


def _ruf(name="erinnerungen_suchen", **args):
    return {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c", "function": {
        "name": name, "arguments": json.dumps(args or {"frage": "Zelten am Mustersee"})}}]}}]}


def _text(satz):
    return {"choices": [{"delta": {"content": satz}}]}


def _gespraech(monkeypatch, runden, frage="Wann war ich zelten?", werkzeug=lambda n, a: werkzeuge.Ergebnis("Fund"), web=False,
               waehrend=None):
    """Spielt eine Frage durch. ``runden``: Antworten des Modells, die letzte wiederholt sich."""
    monkeypatch.setattr(werkzeuge, "ausfuehren", werkzeug)
    gesprochen, auftraege = [], []

    async def lauf():
        sess = VoiceSession(session_id="synthetisch-antwort")
        sess.websuche_an = web
        p = sess.pipeline
        p._chat_anhaengen = lambda role, content: None
        p._tts_fn = lambda satz: gesprochen.append(satz) or b"mp3"

        def modell(payload):
            auftraege.append(payload)
            stuecke = runden[min(len(auftraege), len(runden)) - 1]
            if isinstance(stuecke, Exception):
                raise stuecke
            return stuecke
        p._llm_stream_fn = modell
        zug = asyncio.create_task(p.process_text_turn(frage))
        if waehrend:
            await waehrend(p)
        await asyncio.wait_for(zug, 5)
        assert sess.state == VoiceSessionState.IDLE
        await p.close_http_client()
    asyncio.run(lauf())
    return gesprochen, auftraege


def test_nach_vielen_runden_kommt_eine_antwort_ohne_werkzeuge(monkeypatch):
    runden = [[_ruf()]] * voice_session.MAX_VOICE_TOOL_ROUNDS + [[_text("Im Mai warst du zelten.")]]
    gesprochen, auftraege = _gespraech(monkeypatch, runden)
    assert gesprochen == ["Ich suche in deinen Erinnerungen nach „Zelten am Mustersee“.", "Im Mai warst du zelten."]
    assert "tools" not in auftraege[-1] and "Jetzt antworten" in auftraege[-1]["messages"][-1]["content"]


def test_schnelle_weitere_schritte_halten_die_antwort_nicht_auf(monkeypatch):
    gesprochen, _ = _gespraech(monkeypatch, [[_ruf()], [_ruf("kalender_termine")], [_text("Im Mai.")]])
    assert gesprochen == ["Ich suche in deinen Erinnerungen nach „Zelten am Mustersee“.", "Im Mai."]


@pytest.mark.parametrize("runden,ende,rufe", [
    ([[_ruf()], [], [_text("Im Mai.")]], "Im Mai.", 3),                 # leer geblieben: einmal nachgefasst
    ([[_ruf()], []], KEINE_ANTWORT, 3),                                 # wieder leer: ehrlich gesagt statt Stille
    ([[]], KEINE_ANTWORT, 2),
    ([[_text("Moment. "), _ruf()], []], KEINE_ANTWORT, 3),              # ein Satz vor dem Werkzeug ist keine Antwort
    ([[_ruf()], RuntimeError("weg")], FEHLER_ANTWORT, 2)])
def test_nie_stille(monkeypatch, runden, ende, rufe):
    gesprochen, auftraege = _gespraech(monkeypatch, runden)
    assert " ".join(gesprochen).endswith(ende) and len(auftraege) == rufe


def test_haengendes_und_fehlerhaftes_werkzeug_verhindern_keine_antwort(monkeypatch):
    monkeypatch.setattr(voice_session, "WERKZEUG_WARTEN_S", 0.1)
    monkeypatch.setattr(voice_session, "WARTEHINWEIS_S", 0.02)
    gesprochen, auftraege = _gespraech(monkeypatch, [[_ruf()], [_text("Nichts gefunden.")]],
                                       werkzeug=lambda n, a: time.sleep(0.4) or werkzeuge.Ergebnis("spät"))
    assert "Dauert zu lange" in auftraege[1]["messages"][-1]["content"]
    assert "Das dauert noch einen Moment." in gesprochen and gesprochen[-1] == "Nichts gefunden."

    def kaputt(n, a):
        raise ValueError("geheim")
    gesprochen, auftraege = _gespraech(monkeypatch, [[_ruf()], [_text("Nichts gefunden.")]], werkzeug=kaputt)
    assert auftraege[1]["messages"][-1]["content"] == "Fehlgeschlagen, kein Ergebnis." and gesprochen[-1] == "Nichts gefunden."


@pytest.mark.parametrize("an", [True, False])
def test_websuche_folgt_dem_schalter(monkeypatch, an):
    gesucht = []
    monkeypatch.setattr(web_suche, "suchen", lambda *a, **k: gesucht.append((a, k)) or web_suche.Suchergebnis(True, "Sonnig."))
    frage = "Wie wird das Wetter?"
    runden = [[_ruf("web_suche", anfrage="Wetter Musterstadt 2027-01-02")], [_text("Sonnig.")]]
    gesprochen, auftraege = _gespraech(monkeypatch, runden, frage, web=an)
    namen = [w["function"]["name"] for w in auftraege[0]["tools"]]
    anweisung, ergebnis = auftraege[0]["messages"][0]["content"], auftraege[1]["messages"][-1]["content"]
    assert ("web_suche" in namen) is an and ("Du hast Zugriff aufs Internet" in anweisung) is an
    if an:
        assert gesucht == [(("Wetter Musterstadt 2027-01-02", frage), {"max_laenge": web_suche.MAX_ANFRAGE_MODELL})]
        assert ergebnis == "Sonnig." and gesprochen[0] == "Ich suche im Internet nach „Wetter Musterstadt 2. Januar 2027“."
    else:
        assert not gesucht and "aus" in ergebnis and "Knopf Web" in anweisung


def test_geraeusch_waehrend_der_ansage_verwirft_die_frage_nicht(monkeypatch):
    async def laut(p):
        while not p._gesprochen:                      # die Ansage ist beim Handy
            await asyncio.sleep(0.005)
        p.laut_unterbrochen()
        assert p._laufende_frage and p.session.state != VoiceSessionState.LISTENING
        p.flush_speech_segment()                      # es war nur ein Geräusch
    gesprochen, _ = _gespraech(monkeypatch, [[_ruf()], [_text("Im Mai.")]], waehrend=laut,
                               werkzeug=lambda n, a: time.sleep(0.2) or werkzeuge.Ergebnis("Fund"))
    assert gesprochen[-1] == "Im Mai."


def test_lautes_reden_bricht_die_antwort_weiter_sofort_ab():
    p = VoiceSession(session_id="synthetisch-abbruch").pipeline
    p._laufende_frage, p._antwort_begonnen = "Frage", True
    p.laut_unterbrochen()
    assert p._laufende_frage is None and p.speaker_output_queue.get_nowait()["type"] == "interrupted"


def _a(name, **args):
    return {"function": {"name": name, "arguments": json.dumps(args)}}


@pytest.mark.parametrize("aufrufe,satz", [
    ([_a("archiv_suchen", frage="Klavier", kontakt="Alpha")], "Ich suche in deinen Chats mit Alpha nach „Klavier“."),
    ([_a("archiv_suchen", frage="Musterapp", quelle="agenten")], "Ich suche in deinen Gesprächen mit den Agenten nach „Musterapp“."),
    ([_a("web_suche", anfrage="Wetter morgen"), _a("kalender_termine")],
     "Ich suche im Internet nach „Wetter morgen“ und schaue in deinen Kalender."),
    ([_a("kalender_termine"), _a("kalender_termine", von="2027-01-01")], "Ich schaue in deinen Kalender."),
    ([_a("gibt_es_nicht")], "Moment, ich prüfe das kurz."),
    ([{"function": {"name": "web_suche", "arguments": "{kaputt"}}], "Ich suche im Internet.")])
def test_ansage(aufrufe, satz):
    assert ansage(aufrufe) == satz


def test_ansage_wiederholt_sich_nicht_und_kennt_jedes_werkzeug():
    gesagt = set()
    ansage([_a("archiv_suchen", frage="Zelten")], gesagt)
    assert ansage([_a("archiv_suchen", frage="Campen")], gesagt) == ""
    assert ansage([_a("web_suche", anfrage="Mustersee")], gesagt) == "Ich suche noch im Internet nach „Mustersee“."
    assert len(ansage([_a("web_suche", anfrage="lang " * 40)])) < 110
    fremd = [n for n in werkzeuge.REGISTER if n not in _TEILE and not n.startswith(tuple(a for a, _ in _ANFANG))]
    assert fremd == []


def test_der_schalter_kommt_ueber_die_verbindung(monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_key", "")
    with TestClient(app).websocket_connect("/api/voice/stream/synthetisch-schalter") as ws:
        sess = voice_session.voice_session_manager.get_session("synthetisch-schalter")
        for modus, an in (("auto", True), ("off", False), ("manual", True), ("quatsch", True)):
            ws.send_json({"type": "config", "web_search": modus})
            while ws.receive_json()["type"] != "config_ack":
                pass
            assert sess.websuche_an is an
