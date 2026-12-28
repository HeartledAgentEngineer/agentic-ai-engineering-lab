"""#690: Ein ruhender Antigravity-Chat bekommt den nächsten Auftrag. Einer, der noch etwas laufen hat, nicht."""
from __future__ import annotations

import json
import os
import time

import pytest

from orbitdesk import chat_inspektor, folge_dienst, folgestart

FERTIG = {"type": "PLANNER_RESPONSE", "content": "fertig"}
WERKZEUG = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command"}]}


def _protokoll(tmp_path, *zeilen):
    ordner = tmp_path / ".system_generated" / "logs"
    ordner.mkdir(parents=True)
    (ordner / "transcript.jsonl").write_text("\n".join(z if isinstance(z, str) else json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("zeilen, ruht", [
    ([WERKZEUG, {"type": "GENERIC"}, FERTIG], True), ([FERTIG, {"type": "CHECKPOINT"}], True), ([FERTIG, WERKZEUG], False),
    ([FERTIG, {"type": "PLANNER_RESPONSE", "thinking": "überlege"}], False),
    ([FERTIG, {"type": "PLANNER_RESPONSE", "content": [{"text": "x"}]}], False),
    ([FERTIG, {"type": "GENERIC"}], False), ([FERTIG, {"type": "USER_INPUT"}], False), ([FERTIG, "{kaputt"], False), ([], False)])
def test_nur_eine_fertige_antwort_gilt_als_ruhe(tmp_path, zeilen, ruht):
    assert _stand(_protokoll(tmp_path, *zeilen))["ruht"] is ruht


def _stand(ordner, thema="alpha"):
    datei = ordner / ".system_generated" / "logs" / "transcript.jsonl"
    alt = time.time() - 3600
    os.utime(datei, (alt, alt))
    return chat_inspektor.agent_ausfuehrungs_status("agy", "s", thema=thema, basis_ordner=ordner, db_pfad=ordner / "keine.db")


def test_protokoll_einer_sensiblen_sitzung_bleibt_zu(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_inspektor, "_antigravity_ruht", lambda *_: pytest.fail("Protokoll gelesen"))
    monkeypatch.setattr(chat_inspektor, "_ist_sensibler_kontext", lambda *_: True)
    assert _stand(_protokoll(tmp_path, FERTIG), thema="geheim").get("ruht") is None


@pytest.mark.parametrize("stand, geht", [
    ({"aktiv": False, "status": "inaktiv", "ruht": True}, True), ({"aktiv": False, "status": "inaktiv", "ruht": False}, False),
    ({"aktiv": False, "status": "inaktiv"}, False), ({"aktiv": True, "status": "rechnet", "ruht": True}, False), ({"aktiv": False, "status": "bereit"}, True)])
def test_automatik_erreicht_den_ruhenden_chat(monkeypatch, stand, geht):
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *_a, **_k: stand)
    if geht:
        folge_dienst._bereit(("agy", "s"), "alpha")
    else:
        with pytest.raises(folgestart.Warten, match="Zielchat noch nicht bereit"):
            folge_dienst._bereit(("agy", "s"), "alpha")
