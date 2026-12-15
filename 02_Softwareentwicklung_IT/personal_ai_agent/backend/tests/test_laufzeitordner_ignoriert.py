"""Laufzeitordner landen nie im Repo (Issue #349, Teil E1 von #333).

Der Sprachagent legt gecachte Ansagen unter ``personal_ai_agent/data/voice_tts_cache``
ab (``voice_session.py``), Diagnosen am Handy landen in ``hermes_diag``. Beides sind
Laufzeitdaten: Sie blähen ``git status`` auf und dürfen nie versehentlich committet werden.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

PROJEKT = Path(__file__).resolve().parents[2]
GIT = shutil.which("git")

IGNORIERT = [
    "data/voice_tts_cache/ansage.mp3",
    "data/voice_tts_cache/unterordner/ansage.mp3",
    "backend/hermes_diag/bericht.json",
    "hermes_diag/ueberlauf.jsonl",
]
NICHT_IGNORIERT = [
    "backend/app/services/voice_session.py",
    "frontend/app.js",
]


def _ignoriert(pfad: str) -> bool:
    lauf = subprocess.run([GIT, "check-ignore", "-q", "--no-index", pfad], cwd=PROJEKT,
                          capture_output=True, text=True)
    return lauf.returncode == 0


@pytest.mark.skipif(GIT is None, reason="git fehlt")
@pytest.mark.parametrize("pfad", IGNORIERT)
def test_laufzeitordner_wird_ignoriert(pfad):
    assert _ignoriert(pfad), f"{pfad} würde im Repo landen"


@pytest.mark.skipif(GIT is None, reason="git fehlt")
@pytest.mark.parametrize("pfad", NICHT_IGNORIERT)
def test_quellcode_bleibt_sichtbar(pfad):
    assert not _ignoriert(pfad), f"{pfad} darf nicht ignoriert werden"
