"""#827: Ein abgelöster Chat schreibt nicht weiter. Erfundene Kennungen, keine echten Chats."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from orbitdesk import abgeloest, claude_hook

CHAT = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def master(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    datei = tmp_path / "probe.master"
    datei.write_text("codex 2026-12-28T21:50:30Z\n", encoding="utf-8")
    abgeloest.merken("claude", CHAT, datei, "wt-probe")
    return datei


def test_hinweis_kommt_einmal_je_wechsel(master):
    text = abgeloest.hinweis(CHAT)
    assert "führt jetzt Codex" in text and "Nichts verwerfen" in text
    assert abgeloest.hinweis(CHAT) == ""
    abgeloest.merken("claude", CHAT, master, "wt-probe")
    assert abgeloest.hinweis(CHAT)


@pytest.mark.parametrize("besitz", ["claude 2026-12-29T00:00:00Z", "reserviert x 2026-12-29T00:00:00Z", ""])
def test_kein_hinweis_solange_der_besitz_nicht_beim_anderen_liegt(master, besitz):
    master.write_text(besitz, encoding="utf-8")
    assert abgeloest.hinweis(CHAT) == ""
    master.write_text("agy 2026-12-29T00:00:00Z", encoding="utf-8")
    assert "Antigravity" in abgeloest.hinweis(CHAT)      # der stille Versuch davor hat nichts verbraucht


def test_andere_chats_und_unsinnige_kennungen_bleiben_unberuehrt(master, tmp_path):
    assert abgeloest.hinweis("99999999-2222-3333-4444-555555555555") == "" and abgeloest.hinweis("../probe") == ""
    abgeloest.merken("claude", "../../raus", master, "wt-probe")
    assert not (tmp_path / "raus").exists()


def test_claude_hook_sagt_es_beim_naechsten_werkzeug(master):
    aus = []
    ereignis = json.dumps({"hook_event_name": "PostToolUse", "session_id": CHAT}).encode()
    claude_hook.verarbeiten(ereignis, ausgabe=aus.append)
    claude_hook.verarbeiten(ereignis, ausgabe=aus.append)
    assert len(aus) == 1 and "keinen Commit" in json.loads(aus[0])["hookSpecificOutput"]["additionalContext"]


def test_geerbte_chatkennungen_fallen_weg(monkeypatch):
    for name in abgeloest.FREMDE_KENNUNGEN:
        monkeypatch.setenv(name, CHAT)
    abgeloest.umgebung_saeubern()
    assert not any(name in os.environ for name in abgeloest.FREMDE_KENNUNGEN)


@pytest.mark.parametrize("befehl, schreibt", [
    ("git.exe commit -F text.txt", True), ('"C:/Git/git.exe" -C ort push -u origin zweig', True), ("git status --porcelain", False),
    ("git log --grep=commit", False), ("git rev-parse HEAD", False)])
def test_welche_git_befehle_schreiben(befehl, schreibt):
    assert bool(abgeloest._SCHREIBT.search(befehl)) is schreibt


@pytest.mark.skipif(sys.platform != "win32", reason="Prozessliste nur unter Windows")
def test_laufender_commit_wird_erkannt(tmp_path):
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
    git("init", "-q")
    (tmp_path / "warten.sh").write_text("#!/bin/sh\nsleep 20\n", encoding="utf-8", newline="\n")
    p = subprocess.Popen(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.editor=sh warten.sh", "commit", "--allow-empty"], cwd=tmp_path,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert abgeloest.git_schreibt()
    finally:
        p.kill()
        p.wait()
