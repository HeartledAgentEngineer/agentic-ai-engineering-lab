"""Kein Hermes erreichbar → der Agent antwortet selbst (22.11.2026).

Befund Sebastian (Handy, 22.11.2026): Eine normale Frage („Erzähle mir über meine
letzte Woche …") landete als „🧩 Hermes-Aufgabe erkannt — sie liegt bereit, aber
gerade arbeitet niemand daran" in der Warteliste. Ursache: Er war unbemerkt im
Programmier-Chat (``conv_code``, über OrbitDesk aktiviert). Dort geht jede Nachricht
an Hermes. Weder PC-Hermes noch Termux-Hermes waren erreichbar, also blieb nur die
Warteliste, und er bekam keine Antwort.

Sofortfix: Ist kein Hermes erreichbar und hat der Nutzer NICHT ausdrücklich
„An Hermes“ gewählt (``ziel`` pc/handy), antwortet der Agent selbst. Nichts kommt in
die Warteliste. Ein ausdrücklicher Umlenk-Wunsch wird weiter vorgemerkt.

Offline: Modell, Hermes und Auftragsbuch sind Attrappen. Nur erfundene Daten.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
from unittest import mock

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from app.models import ChatRequest  # noqa: E402
from app.services import chat_routing  # noqa: E402

WEICHE = ("_archiv_tool", "_datei_tool", "_verlauf_tool", "_gesicht_suche_tool",
          "_fotos_uebersicht_tool", "_beziehungen_tool")


def _chat_modul():
    return importlib.import_module("app.router.chat")


def _sse_lesen(antwort) -> list:
    async def sammeln():
        teile = []
        async for t in antwort.body_iterator:
            teile.append(t if isinstance(t, str) else t.decode("utf-8"))
        return "".join(teile)
    roh = asyncio.run(sammeln())
    return [json.loads(z[len("data: "):]) for z in roh.splitlines() if z.startswith("data: ")]


class _Buch:
    def __init__(self):
        self.angelegt = []

    def anlegen(self, auftrag, *a, **k):
        self.angelegt.append(auftrag)
        return {"id": "buch-1"}

    def setze_chat_verknuepfung(self, *a, **k):
        return None

    def statusmeldung_hinzufuegen(self, *a, **k):
        return None


def _stream(ziel=None):
    chat = _chat_modul()
    buch = _Buch()

    def modell(**kw):
        yield {"delta": "Deine Woche war ruhig."}

    patches = [
        mock.patch.dict(chat.chat_stream.__globals__, {
            "hermes_gateway": mock.Mock(sende_auftrag=lambda _a: None,
                                        letzter_fehler="ConnectError"),
            "hermes_local_ist_verfuegbar": lambda: False,
            "auftrag_service": buch,
        }),
        mock.patch.object(chat_routing, "statusmeldung_bereit", lambda *a, **k: None),
        mock.patch.object(chat.llm_service, "chat_stream", side_effect=modell),
        mock.patch.object(chat.memory_service, "retrieve_relevant_memories", return_value=[]),
        mock.patch.object(chat.memory_service, "get_memory_count", return_value=0),
        mock.patch.object(chat, "_finish_exchange", return_value=0),
        mock.patch.object(chat, "_hole_kontext_summary", return_value=("", None)),
        mock.patch.object(chat, "_gesichter_merke", return_value=""),
        mock.patch.object(chat, "_baue_kontext", return_value=""),
    ]
    for name in WEICHE:
        rueckgabe = ("", []) if name == "_datei_tool" else ""
        patches.append(mock.patch.object(chat, name, return_value=rueckgabe))
    for p in patches:
        p.start()
    try:
        req = ChatRequest(message="Erzähle mir über meine letzte Woche.",
                          conversation_id="conv_code", archiv=False, ziel=ziel)
        return _sse_lesen(asyncio.run(chat.chat_stream(req))), buch
    finally:
        for p in reversed(patches):
            p.stop()


def test_programmier_chat_ohne_hermes_agent_antwortet_selbst():
    ereignisse, buch = _stream()
    text = "".join(e.get("delta", "") or e.get("message", "") for e in ereignisse)
    assert "Deine Woche war ruhig." in text
    assert "niemand daran" not in text
    assert buch.angelegt == []


def test_ausdruecklich_an_hermes_bleibt_in_der_warteliste():
    ereignisse, buch = _stream(ziel="handy")
    text = "".join(e.get("message", "") for e in ereignisse)
    assert "niemand daran" in text
    assert buch.angelegt


def test_weiche_mit_agent_rueckfall_bucht_nichts():
    gebucht = []
    with mock.patch.object(chat_routing.hermes_gateway, "sende_auftrag", return_value=None), \
         mock.patch.object(chat_routing, "hermes_local_ist_verfuegbar", return_value=False), \
         mock.patch.object(chat_routing, "anlegen_im_buch",
                           side_effect=lambda *a, **k: gebucht.append(a) or {"id": "x"}):
        r = chat_routing.route_auftrag(
            "Erzähle mir über meine Woche", "conv_code", "code", "mittel",
            lambda *a, **k: None, lambda _c: "conv_code",
            chat_routing._starte_lokale_hermes_default, agent_rueckfall=True,
        )
    assert r["art"] == "agent_rueckfall"
    assert gebucht == []


def test_rueckfallweg_api_chat_programmier_chat_ohne_hermes_agent_antwortet():
    from app.router.chat import chat as chat_endpoint
    from app.services import llm_service
    from app.services.hermes_gateway import hermes_gateway as hg
    from app.services.memory_service import memory_service as mem

    with mock.patch.object(hg, "sende_auftrag", return_value=None), \
         mock.patch.object(chat_routing, "hermes_local_ist_verfuegbar", return_value=False), \
         mock.patch.object(chat_routing, "anlegen_im_buch",
                           side_effect=AssertionError("nichts in die Warteliste")), \
         mock.patch.object(mem, "retrieve_relevant_memories", return_value=[]), \
         mock.patch.object(mem, "extract_and_store_memories", return_value=[]), \
         mock.patch.object(llm_service.llm_service, "chat",
                           return_value=("Deine Woche war ruhig.", [])) as m_chat:
        req = ChatRequest(message="Baue einen /health-Endpoint in der FastAPI-App",
                          conversation_id="conv_code",
                          model="deepseek/deepseek-v4-flash", web_search="off")
        resp = asyncio.run(chat_endpoint(req))
    assert "ruhig" in resp.reply
    m_chat.assert_called_once()
