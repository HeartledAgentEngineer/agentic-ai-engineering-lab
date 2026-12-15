"""Tests für die Kosmos-Seite der Web-Leitwarte (Issue #402, Epic #383)."""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from master_schalter import leitwarte_ui, mobile_server


def _anfrage(url: str, token: str | None = None) -> tuple[int, dict[str, str], bytes]:
    kopf = {"Authorization": f"Bearer {token}"} if token else {}
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with oeffner.open(urllib.request.Request(url, headers=kopf), timeout=5) as antwort:
            return antwort.status, dict(antwort.headers.items()), antwort.read()
    except urllib.error.HTTPError as fehler:
        return fehler.code, dict(fehler.headers.items()), fehler.read()


@pytest.fixture()
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("master_schalter.signale.daten_ordner", lambda: tmp_path)
    token = "t" * 40
    board = {"themen": [{"thema": "orbitdesk", "master": "claude"}], "worktrees": [], "prs": [], "issues": [],
             "wechsel": [], "sensibel_anzahl": 0, "fehler": []}
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {},
                                         board_fn=lambda: board, zustellen_async=False)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", token
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def test_seite_und_skript_mit_csp_ohne_inline_skript(server):
    url, _ = server
    status, kopf, roh = _anfrage(url + "/leitwarte")
    html = roh.decode("utf-8")
    assert status == 200 and "script-src 'self'" in kopf["Content-Security-Policy"]
    assert '<script src="/leitwarte.js"></script>' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)          # kein Inline-Skript
    status, kopf, roh = _anfrage(url + "/leitwarte.js")
    assert status == 200 and kopf["Content-Type"].startswith("application/javascript")
    assert roh.decode("utf-8") == leitwarte_ui.render_js()


def test_board_nur_mit_token(server):
    url, token = server
    assert _anfrage(url + "/api/board")[0] == 401
    status, _, roh = _anfrage(url + "/api/board", token=token)
    assert status == 200 and b"orbitdesk" in roh


def test_skript_setzt_nur_text_und_laedt_nichts_fremdes():
    js = leitwarte_ui.render_js()
    assert "innerHTML" not in js and "outerHTML" not in js and "eval(" not in js
    assert re.findall(r"https?://", js) == []                        # kein CDN, keine fremden Adressen
    assert 'fetch("/api/board"' in js and "sessionStorage" in js


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_skript_ist_gueltiges_javascript(tmp_path: Path):
    datei = tmp_path / "leitwarte.js"
    datei.write_text(leitwarte_ui.render_js(), encoding="utf-8")
    lauf = subprocess.run(["node", "--check", str(datei)], capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr


def test_manifest_und_prompt_endpunkt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import json

    monkeypatch.setattr("master_schalter.signale.daten_ordner", lambda: tmp_path)
    token = "t" * 40
    gesendet: list[tuple[str, str]] = []

    def fake_prompt(thema: str, text: str) -> dict[str, object]:
        if thema == "personal-ai-agent":
            raise PermissionError("sensibel")
        gesendet.append((thema, text))
        return {"erfolg": True, "weg": "test", "detail": "ok"}

    srv = mobile_server.server_erstellen(
        "127.0.0.1", 0, token=token, status_fn=lambda: {}, board_fn=lambda: {},
        prompt_fn=fake_prompt, zustellen_async=False,
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        basis = f"http://127.0.0.1:{srv.server_address[1]}"
        status, kopf, roh = _anfrage(basis + "/manifest.webmanifest")
        assert status == 200 and "manifest+json" in kopf["Content-Type"]
        assert json.loads(roh.decode("utf-8"))["display"] == "standalone"

        oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(
            basis + "/api/prompt",
            data=json.dumps({"thema": "orbitdesk", "text": "Weiter machen"}).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Origin": basis},
            method="POST",
        )
        with oeffner.open(req, timeout=5) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8"))["erfolg"] is True
        assert gesendet == [("orbitdesk", "Weiter machen")]

        req_sens = urllib.request.Request(
            basis + "/api/prompt",
            data=json.dumps({"thema": "personal-ai-agent", "text": "Test"}).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Origin": basis},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            oeffner.open(req_sens, timeout=5)
        assert exc.value.code == 403

        # Einmal-Ticket erzeugen & genau einmal einloesen (danach 401)
        req_t = urllib.request.Request(
            basis + "/api/einmal-ticket",
            data=b"{}",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Origin": basis},
            method="POST",
        )
        with oeffner.open(req_t, timeout=5) as resp:
            ticket = json.loads(resp.read().decode("utf-8"))["ticket"]
        req_ein = urllib.request.Request(
            basis + "/api/ticket-einloesen",
            data=json.dumps({"ticket": ticket}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": basis},
            method="POST",
        )
        with oeffner.open(req_ein, timeout=5) as resp:
            assert json.loads(resp.read().decode("utf-8"))["token"] == token
        with pytest.raises(urllib.error.HTTPError) as exc2:
            oeffner.open(req_ein, timeout=5)
        assert exc2.value.code == 401
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)
