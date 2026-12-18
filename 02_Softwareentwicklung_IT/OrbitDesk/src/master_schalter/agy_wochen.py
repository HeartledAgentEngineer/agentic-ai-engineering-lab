"""Wochenwerte für die Leitwarte aus Antigravity CLI ab 1.5.22."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone

from .signale import Fenster, _iso

GRUPPEN = {"Gemini Models": "Gemini Woche", "Claude and GPT models": "GPT/Claude Woche"}


def auswerten(daten: dict, jetzt: datetime) -> dict[str, Fenster]:
    ergebnis = {}
    gesehen = set()
    for gruppe in daten["command"]["data"]["groups"]:
        name = GRUPPEN.get(gruppe.get("name"))
        if not name:
            continue
        for eintrag in gruppe.get("buckets", []):
            if eintrag.get("window") != "weekly":
                continue
            if name in gesehen:
                ergebnis.pop(name, None)
                continue
            gesehen.add(name)
            rest = eintrag.get("remaining_fraction")
            if eintrag.get("disabled") or type(rest) not in (int, float) or not 0 <= rest <= 1:
                continue
            reset = _iso(eintrag.get("reset_time"))
            if reset and reset <= jetzt:
                continue
            ergebnis[name] = Fenster(name, round((1 - rest) * 100, 6), reset)
    return ergebnis


def messen() -> dict[str, Fenster]:
    exe = shutil.which("agy")
    if not exe:
        return {}
    try:
        lauf = subprocess.run(
            [exe, "usage", "--json"], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True,
        )
        return auswerten(json.loads(lauf.stdout), datetime.now(timezone.utc))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        return {}


_sperre = threading.Lock()
_werte: dict[str, Fenster] = {}
_naechster_abruf = 0.0
_laeuft = False


def _aktualisieren() -> None:
    global _werte, _laeuft, _naechster_abruf
    neu = {}
    try:
        neu = messen()
    finally:
        with _sperre:
            _werte = neu
            _naechster_abruf = time.monotonic() + 120
            _laeuft = False


def lesen() -> dict[str, Fenster]:
    """Maximal eine Hintergrundabfrage je zwei Minuten und Webserver."""
    global _laeuft
    with _sperre:
        if not _laeuft and time.monotonic() >= _naechster_abruf:
            _laeuft = True
            try:
                threading.Thread(target=_aktualisieren, daemon=True).start()
            except RuntimeError:
                _laeuft = False
        jetzt = datetime.now(timezone.utc)
        return {name: wert for name, wert in _werte.items()
                if wert.reset is None or wert.reset > jetzt}
