"""Aktivitätsbeleg eines Codex-Chats aus seinem Rollout (Issue #231, Teil von #106).

Codex schreibt keinen Hook-Status wie Claude oder Antigravity. Sein registrierter Rollout
(`rollout-*-<thread>.jsonl`) enthält aber echte Lebenszyklus-Ereignisse im `event_msg`-Block:

* `task_started` – beobachteter Arbeitsbeginn,
* `task_complete` – Turn beendet,
* `turn_aborted` – Turn abgebrochen.

Ausgewertet werden **nur** diese technischen Ereignisse (keine Chattexte, Pfade oder Sitzungsschlüssel
in der Ausgabe). Gelesen wird ausschließlich das Ende der Datei (`_LIMIT` Bytes); ein alter oder
laufend geschriebener Ausschnitt ergibt `unbekannt`. Ein `task_started` zählt nur als `arbeitet`,
solange die Datei innerhalb von `_FRISCH` geändert wurde – ein fehlendes Stop-Ereignis ist kein
Ruhenachweis.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ack

ARBEITET, RUHT, UNBEKANNT = "arbeitet", "ruht", "unbekannt"

_SIGNAL = {"task_started": ARBEITET, "task_complete": RUHT, "turn_aborted": RUHT}
_LIMIT = 2 * 1024 * 1024
_FRISCH = timedelta(minutes=5)
_SKEW = timedelta(seconds=5)   # Dateizeit darf minimal „vor“ der Abfrage liegen (Uhrtoleranz)


@dataclass(frozen=True)
class Beobachtung:
    """Zustand samt Belegzeit; `unbekannt` trägt keine sichere Zeit."""

    zustand: str
    zeit: datetime | None = None


def _zeit(wert: object) -> datetime | None:
    if not isinstance(wert, str):
        return None
    try:
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    except ValueError:
        return None
    return zeit.astimezone(timezone.utc) if zeit.tzinfo is not None else None


def letzte_beobachtung(datei: Path, jetzt: datetime, *, limit: int = _LIMIT) -> Beobachtung:
    """Letztes Lebenszyklus-Ereignis aus dem Dateiende; alt, unvollständig oder kaputt ergibt `unbekannt`."""
    try:
        with datei.open("rb") as strom:
            groesse = strom.seek(0, 2)
            anfang = max(0, groesse - limit)
            strom.seek(anfang)
            rest = strom.read(groesse - anfang)
        letzte_aenderung = datetime.fromtimestamp(datei.stat().st_mtime, timezone.utc)
    except OSError:
        return Beobachtung(UNBEKANNT)
    if anfang:
        # Die erste Zeile kann vor der Leseposition angefangen haben.
        _, _, rest = rest.partition(b"\n")
    if not rest.endswith(b"\n"):
        return Beobachtung(UNBEKANNT)
    for zeile in reversed(rest.splitlines()):
        if b'"event_msg"' not in zeile:
            continue
        try:
            eintrag = json.loads(zeile)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(eintrag, dict) or eintrag.get("type") != "event_msg":
            continue
        payload = eintrag.get("payload")
        if not isinstance(payload, dict):
            continue
        signal = payload.get("type")
        if not isinstance(signal, str) or signal not in _SIGNAL:
            continue
        zeit = _zeit(eintrag.get("timestamp"))
        if zeit is None or zeit > jetzt:
            return Beobachtung(UNBEKANNT)
        if signal == "task_started" and not -_SKEW <= jetzt - letzte_aenderung <= _FRISCH:
            return Beobachtung(UNBEKANNT, zeit)
        return Beobachtung(_SIGNAL[signal], zeit)
    return Beobachtung(UNBEKANNT)


def stand(kennung: str, jetzt: datetime) -> Beobachtung:
    """Zustand des gebundenen Codex-Chats; ohne eindeutigen Rollout `unbekannt`."""
    if not isinstance(kennung, str) or not kennung:
        return Beobachtung(UNBEKANNT)
    try:
        dateien = ack.rollout_dateien(kennung)
    except OSError:
        return Beobachtung(UNBEKANNT)
    if len(dateien) != 1:
        return Beobachtung(UNBEKANNT)
    return letzte_beobachtung(dateien[0], jetzt)
