"""Konzerte und Setlists aus Concertify, nur lesend (Issue #774, erster Schritt von #68).

Die Datei baut ``tools/handy/concertify_aufs_handy.py`` am PC. Sie liegt im Datenordner, nie im Repo.
"""
from __future__ import annotations

import json
import os
from datetime import date
from typing import Any, Dict, List, Optional

FEHLT = "Noch keine Konzerte am Handy. Am PC einmal concertify_aufs_handy.py mit --senden ausführen."


def _pfad() -> str:
    return os.environ.get("CONCERTIFY_JSON") or os.path.join(os.path.expanduser("~"), "foto_sortierung", "concertify.json")


def konzerte(heute: Optional[date] = None) -> Dict[str, Any]:
    """Kommende Termine zuerst, vergangene rückwärts. Jeder Act trägt seine Setlist, falls bekannt."""
    leer = {"ok": False, "stand": "", "kommende": [], "vergangene": []}
    try:
        with open(_pfad(), encoding="utf-8") as datei:
            daten = json.load(datei)
        setlists = {act.casefold(): s for act, s in daten["setlists"].items()}
        alle: List[Dict[str, Any]] = [
            {**{f: str(k.get(f) or "") for f in ("datum", "ort", "stadt", "festival", "buehne", "von", "bis")},
             "acts": [{"name": n, "setlist": setlists.get(n.casefold())} for n in [k["act"], *k["vorprogramm"]]]}
            for k in daten["konzerte"]
        ]
        stand = str(daten.get("stand") or "")
    except FileNotFoundError:
        return {**leer, "hinweis": FEHLT}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {**leer, "hinweis": "Die Konzertdatei ist nicht lesbar. Bitte am PC neu senden."}
    grenze = (heute or date.today()).isoformat()
    return {"ok": True, "stand": stand, "hinweis": "",
            "kommende": [k for k in alle if k["datum"] >= grenze],
            "vergangene": [k for k in reversed(alle) if k["datum"] < grenze]}
