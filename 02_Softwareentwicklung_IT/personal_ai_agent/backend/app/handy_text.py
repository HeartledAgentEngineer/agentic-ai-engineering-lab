"""Vom Handybildschirm gelesener Text in einer Chatnachricht (Issue #65).

Die Seite rahmt ihn mit ``<handy_text>`` ein (``frontend/handy_nachsehen.js``). Er stammt von Dritten:
Er ist Inhalt, nie Auftrag. Was Wörter der Nachricht als Willen des Nutzers deutet, lässt ihn aus.
"""
from __future__ import annotations

import re

_ANFANG = "<handy_text>"
_BLOCK = re.compile(r"<handy_text>.*?(?:</handy_text>|\Z)", re.DOTALL)


def enthaelt(nachricht: str) -> bool:
    return _ANFANG in (nachricht or "")


def ohne_block(nachricht: str) -> str:
    """Nur, was der Nutzer selbst geschrieben hat."""
    return _BLOCK.sub("", nachricht or "").strip()
