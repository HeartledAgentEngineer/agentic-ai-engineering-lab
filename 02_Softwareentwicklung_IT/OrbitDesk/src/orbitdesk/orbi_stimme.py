"""Orbis Text mit einer der drei Orbi-Stimmen für den Browser (#772): zurück kommt nur Ton.

Derselbe Sprachdienst wie beim Live-Anruf, mit derselben Datenschutzprüfung davor. Der Zugangsschlüssel bleibt am PC.
Klaus darf alles lesen, auch Texte aus Projektchats. Die beiden Google-Stimmen bekommen nie einen Text von Hermes (#865).
"""
from __future__ import annotations

import collections
import re
import threading
import time
from typing import Callable

from .orbi_diktat import _dauer

HOECHSTENS = 600      # Zeichen je Abschnitt, die Oberfläche teilt längere Texte
RATE = 24000          # ein Kanal, 16 Bit
_ZUGLEICH = threading.BoundedSemaphore(3)
_NUR_KLAUS: collections.deque[str] = collections.deque(maxlen=300)      # Wortlaut der letzten Antworten mit möglichem Hermes-Text, nur im Speicher


def _kern(text: object) -> str:
    return re.sub(r"[\W_]+", "", str(text or "").lower())


def nur_klaus_merken(text: object) -> None:
    """Der Verlauf hält von Auskünften nur die Namen der Werkzeuge fest, deshalb merkt sich die Sperre den Wortlaut selbst."""
    if _kern(text):
        _NUR_KLAUS.append(_kern(text))


class StimmeFehler(ValueError):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


def _von_hermes(text: str) -> bool:
    """Steckt der Text in einer Orbi-Antwort, die von Hermes stammen kann? Zweite Sperre hinter der Oberfläche. Nicht prüfbar heißt ja."""
    from . import orbi_sitzung
    gesucht = _kern(text)
    try:
        return len(gesucht) >= 12 and (any(gesucht in t for t in list(_NUR_KLAUS))
                                       or any(gesucht in _kern(e.get("antwort")) for e in list(orbi_sitzung.sitzung().verlauf) if e.get("nur_klaus")))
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
    if sprach_agent.stt_blockiert_grund(text=text):
        raise StimmeFehler(403, "Dieser Text ist geschützt und geht an keinen Sprachdienst.")
    if profil[0] != sprach_agent.KLAUS_MODELL and _von_hermes(text):
        raise StimmeFehler(403, "Texte von Hermes liest nur Klaus.")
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
