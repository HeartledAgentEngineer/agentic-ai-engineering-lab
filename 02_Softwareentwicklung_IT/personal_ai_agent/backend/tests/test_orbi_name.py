"""Der Sprachassistent heißt Orbi (24.11.2026, Slice S2a „Sprachmodus Orbi“).

Sebastian: „Agent heißt Orbi.“ Bisher stellte sich die Sprach-Engine als „Jarvis“ vor
(System-Prompt, Telefon-Begrüßung, Kennung an OpenRouter). Stimme bleibt „Klaus“.
"""
from __future__ import annotations

from pathlib import Path

from app.services import voice_session

BACKEND = Path(__file__).resolve().parents[1]


def test_system_prompt_stellt_orbi_vor():
    assert "Du bist Orbi" in voice_session.ORBI_VOICE_SYSTEM_PROMPT
    assert "jarvis" not in voice_session.ORBI_VOICE_SYSTEM_PROMPT.lower()
    assert not hasattr(voice_session, "JARVIS_VOICE_SYSTEM_PROMPT")


def test_kein_jarvis_mehr_in_sprach_engine_und_router():
    for rel in ("app/services/voice_session.py", "app/router/voice_stream.py"):
        text = (BACKEND / rel).read_text(encoding="utf-8").lower()
        assert "jarvis" not in text, rel


def test_telefon_begruessung_nennt_orbi():
    text = (BACKEND / "app/router/voice_stream.py").read_text(encoding="utf-8")
    assert "hier ist Orbi" in text
