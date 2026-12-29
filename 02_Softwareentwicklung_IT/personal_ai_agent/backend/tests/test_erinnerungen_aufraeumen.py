"""Erinnerungen aufräumen mit Papierkorb (Issue #652). Alle Texte sind erfunden, nie der echte Speicher."""
import json
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.chroma_client import SimpleMemoryStore, chroma_client
from app.router import memory as router
from app.services import memory_service as mod
from app.services.llm_service import llm_service

HEUTE = date(2026, 12, 28)
dienst = mod.memory_service


@pytest.fixture(autouse=True)
def speicher(tmp_path, monkeypatch):
    monkeypatch.setattr(chroma_client, "persist_dir", str(tmp_path))
    monkeypatch.setattr(chroma_client, "store_path", str(tmp_path / "memory_store.json"))
    monkeypatch.setattr(mod, "openrouter_vektor", lambda text: None)
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", lambda texte: [])
    chroma_client._memories, chroma_client._loaded = [], True
    yield
    chroma_client._memories, chroma_client._loaded = [], False


def _neu(text, **felder):
    return chroma_client.add_memory(text, embedding=[1.0, 0.0], **felder)


def _client():
    app = FastAPI()
    app.include_router(router.router)
    return TestClient(app)


def test_papierkorb_nimmt_aus_allem_heraus_und_gibt_unveraendert_zurueck(tmp_path):
    a, b = _neu("Mag Tee lieber als Kaffee"), _neu("Heute gab es Suppe")
    vorher = json.loads((tmp_path / "memory_store.json").read_text(encoding="utf-8"))
    assert chroma_client.papierkorb_setzen([b, "gibt-es-nicht"], True) == 1
    assert chroma_client.count() == 1 and set(chroma_client.vektor_score([1.0, 0.0])) == {a}
    assert [m["id"] for m in chroma_client.get_all_memories()] == [a]
    assert not dienst.erklaere_begriff("Suppe").get("treffer")
    neu_geladen = SimpleMemoryStore()
    neu_geladen.store_path = chroma_client.store_path
    assert [m["id"] for m in neu_geladen.papierkorb()] == [b]            # uebersteht den Neustart
    assert chroma_client.papierkorb_setzen([b], False) == 1
    nachher = json.loads((tmp_path / "memory_store.json").read_text(encoding="utf-8"))
    text = json.dumps(nachher)
    assert text.count('"behalten": true') == 1                         # Schutz vor dem Nachtlauf (Issue #814)
    assert json.loads(text.replace(', "behalten": true', "")) == vorher


def test_vorschlag_nennt_gruende_schuetzt_wichtiges_und_aendert_nichts(monkeypatch):
    _neu("Mag Tee lieber als Kaffee")
    doppelt = _neu("Mag Tee lieber als Kaffee")
    alt = _neu("Zahnarzt am 01.11.2026", category="termin", ereignis_datum="2026-11-01")
    _neu("Friseur am 20.12.2026", category="termin", ereignis_datum="2026-12-20")
    _neu("Geburtstag von Nele am 3. Mai", category="termin", ereignis_datum="2026-05-03", wiederkehrend=True)
    suppe = _neu("Heute gab es Suppe")
    _neu("Heute gab es Brot", importance=4)
    gesehen = []

    def urteil(texte):
        gesehen.extend(texte)
        return [texte.index("Heute gab es Suppe")]
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", urteil)
    v = dienst.aufraeum_vorschlag(heute=HEUTE)
    assert {e["id"]: e["grund"] for e in v["vorschlaege"]} == {
        doppelt: "doppelt", alt: "termin_vorbei", suppe: "belanglos"}
    assert "Heute gab es Brot" not in gesehen
    assert (v["gesamt"], v["unbeurteilt"], chroma_client.count()) == (7, 0, 7)


def test_ohne_modell_bleiben_eintraege_unbeurteilt(monkeypatch):
    for i in range(45):
        _neu(f"Eintrag {'x' * i} Nummer {i}")
    antworten = iter([[0], None])
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", lambda t: next(antworten))
    v = dienst.aufraeum_vorschlag(heute=HEUTE)
    assert v["unbeurteilt"] == v["gesamt"] - mod.BEURTEILEN_JE_ANFRAGE > 0


def test_aussortiertes_lernt_der_agent_nicht_von_selbst_wieder(monkeypatch):
    chroma_client.papierkorb_setzen([_neu("Heute gab es Suppe")], True)
    monkeypatch.setattr(llm_service, "extract_memories", lambda *a: ["Heute gab es Suppe", "Wohnt in Musterstadt"])
    assert len(dienst.extract_and_store_memories("x", "y")) == 1
    assert [m["content"] for m in chroma_client.get_all_memories()] == ["Wohnt in Musterstadt"]


def test_wege_ueber_http():
    a = _neu("Heute gab es Suppe")
    c = _client()
    assert c.post("/api/memory/aufraeumen").json()["gesamt"] == 1
    assert c.post("/api/memory/papierkorb", json={"ids": [a]}).json() == {"verschoben": 1}
    assert c.get("/api/memory/papierkorb").json() == {"eintraege": [{"id": a, "content": "Heute gab es Suppe"}]}
    assert c.post("/api/memory/papierkorb/zurueck", json={"ids": [a]}).json() == {"zurueckgeholt": 1}


@pytest.mark.parametrize("roh, erwartet", [("[2, 9, 0, true]", [1]), ("```json\n[1]\n```", [0]), ("weiß nicht", None)])
def test_modellantwort_wird_streng_gelesen(monkeypatch, roh, erwartet):
    monkeypatch.undo()
    aufruf = {}

    def create(**k):
        aufruf.update(k)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=roh))])
    falsch = SimpleNamespace(
        is_configured=True, model="m", _extra_body=lambda **k: k,
        client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    assert type(llm_service).belanglose_erinnerungen(falsch, ["a", "b"]) == erwartet
    assert aufruf["extra_body"] == {"no_retention": True}
