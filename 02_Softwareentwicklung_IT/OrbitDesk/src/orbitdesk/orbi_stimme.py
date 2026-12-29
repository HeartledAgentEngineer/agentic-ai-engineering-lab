"""Orbis Text mit einer der drei Orbi-Stimmen für den Browser (#772): zurück kommt nur Ton.

Derselbe Sprachdienst wie beim Live-Anruf, mit derselben Datenschutzprüfung davor. Der Zugangsschlüssel bleibt am PC.
Texte aus Projektchats und Orbi-Antworten mit Chat-Inhalt schickt die Oberfläche nie hierher, die liest das Gerät selbst.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Callable

from .orbi_diktat import _dauer

HOECHSTENS = 600      # Zeichen je Abschnitt, die Oberfläche teilt längere Texte
RATE = 24000          # ein Kanal, 16 Bit
_ZUGLEICH = threading.BoundedSemaphore(3)


class StimmeFehler(ValueError):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


def _aus_chat(text: str) -> bool:
    """Steckt der Text in einer Orbi-Antwort mit Chat-Inhalt? Zweite Sperre hinter der Oberfläche. Nicht prüfbar heißt ja."""
    from . import orbi_sitzung

    def kern(t: object) -> str:
        return re.sub(r"[\W_]+", "", str(t or "").lower())
    gesucht = kern(text)
    try:
        return len(gesucht) >= 12 and any(gesucht in kern(e.get("antwort")) for e in list(orbi_sitzung.sitzung().verlauf) if e.get("nur_geraet"))
    except Exception:  # noqa: BLE001
        return True


def ton(text: object, stimme: object, erzeugen: Callable[..., object] | None = None) -> bytes:
    """Rohton des Textes. Jeder Fehlschlag kommt als ganzer Satz, den die Oberfläche zeigt."""
    from . import sprach_agent
    if not isinstance(text, str) or not text.strip():
        raise StimmeFehler(400, "Es fehlt der Text zum Vorlesen.")
    if len(text) > HOECHSTENS:
        raise StimmeFehler(413, f"Höchstens {HOECHSTENS} Zeichen am Stück.")
    profil = sprach_agent.STIMMEN_PROFILE.get(stimme) if isinstance(stimme, str) else None
    if profil is None:
        raise StimmeFehler(400, "Diese Stimme gibt es nicht.")
    if sprach_agent.stt_blockiert_grund(text=text) or _aus_chat(text):
        raise StimmeFehler(403, "Dieser Text ist geschützt und geht an keinen Sprachdienst.")
    if not _ZUGLEICH.acquire(timeout=20):
        raise StimmeFehler(503, "Der Sprachdienst ist gerade ausgelastet.")
    ab = time.monotonic()
    try:
        pfad = (erzeugen or sprach_agent.klaus_engine.pcm_erzeugen)(text, profil)
        roh = pfad.read_bytes() if pfad else b""      # type: ignore[attr-defined]
    except OSError:
        roh = b""
    finally:
        _ZUGLEICH.release()
        _dauer("stimme", ab)
    if not roh:
        raise StimmeFehler(502, "Der Sprachdienst antwortet gerade nicht.")
    return roh
