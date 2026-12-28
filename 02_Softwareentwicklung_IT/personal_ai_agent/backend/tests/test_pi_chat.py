import asyncio
from unittest.mock import AsyncMock

import pytest
from app.models import ChatRequest
from app.router import chat
from app.services import pi_chat


@pytest.mark.parametrize("msg,cid", [("/pilot Test","conv_code"),("/pi Test","conv_main"),("Test","conv_code")])
def test_andere_wege(msg, cid):
    assert asyncio.run(pi_chat.antwort(ChatRequest(message=msg, conversation_id=cid))) is None


@pytest.mark.parametrize("extra", [{"no_retention":True},{"ziel":"pc"},{}])
def test_kein_ersatz(monkeypatch, extra):
    monkeypatch.setattr(pi_chat.settings, "pi_fix_model", "")
    req = ChatRequest(message="/pi Beispiel", conversation_id="conv_code", **extra)
    assert "nicht" in asyncio.run(pi_chat.antwort(req))


@pytest.mark.parametrize("stream", [False, True])
def test_faden(monkeypatch, stream):
    monkeypatch.setattr(pi_chat.settings, "pi_fix_model", "test")
    monkeypatch.setattr(pi_chat.settings, "openrouter_api_key", "fake")
    proc = AsyncMock()
    proc.returncode = 0
    proc.communicate.return_value = (b"A"*2000, None)
    start = AsyncMock(return_value=proc)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    log = []
    monkeypatch.setattr(chat, "_get_or_create_conversation", lambda cid: cid)
    monkeypatch.setattr(chat, "verlauf_nachricht_anhaengen", lambda *args: log.append(args))
    async def run():
        req = ChatRequest(message="/pi Beispiel", conversation_id="conv_code")
        if stream:
            res = await chat.chat_stream(req)
            return "".join([x async for x in res.body_iterator])
        return (await chat.chat(req)).reply
    result = asyncio.run(run())
    assert "Vorschlag" in result and len(result) < 2400
    assert [r[:2] for r in log] == [("conv_code","user"),("conv_code","assistant")]
    proc.communicate.assert_awaited_once_with(b"Beispiel")
    assert start.call_args.args == ("bash", str(pi_chat.SKRIPT))

@pytest.mark.parametrize("rc,out", [(1,b"private-error"),(0,b"")])
def test_keine_rohfehler(monkeypatch, rc, out):
    monkeypatch.setattr(pi_chat.settings, "pi_fix_model", "test")
    monkeypatch.setattr(pi_chat.settings, "openrouter_api_key", "fake")
    proc = AsyncMock()
    proc.returncode = rc
    proc.communicate.return_value = (out, None)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=proc))
    result = asyncio.run(pi_chat.antwort(ChatRequest(message="/pi Test", conversation_id="conv_code")))
    assert "keinen Vorschlag" in result and "private-error" not in result


def test_zeitgrenze(monkeypatch):
    monkeypatch.setattr(pi_chat.settings, "pi_fix_model", "test")
    monkeypatch.setattr(pi_chat.settings, "openrouter_api_key", "fake")
    proc = AsyncMock()
    proc.pid = 123
    proc.communicate.side_effect = asyncio.TimeoutError
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=proc))
    import signal
    monkeypatch.setattr(signal, "SIGKILL", 9, raising=False)
    killed = []
    monkeypatch.setattr(pi_chat.os, "killpg", lambda pid, sig: killed.append(pid), raising=False)
    result = asyncio.run(pi_chat.antwort(ChatRequest(message="/pi Test", conversation_id="conv_code")))
    assert "120 Sekunden" in result and killed == [123]
    proc.wait.assert_awaited_once()
