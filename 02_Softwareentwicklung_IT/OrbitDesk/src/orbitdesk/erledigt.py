"""Gemergte Aufgaben je Projekt, und was davon seit der letzten Übernahme ins Schaufenster neu ist (#756). Nur lesen.

Der Stand im Schaufenster kommt aus dessen Commits: Eine Übernahme heißt dort `feat(<projekt>): publish …`, `sync …` oder
`… to the showcase`. Textkorrekturen und Abhängigkeiten zählen nicht. Fehlt so ein Commit, bleibt der Stand unbekannt.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import leitwarte_bindung as bindung, leitwarte_daten as ld, leitwarte_technik as lt

GELESEN, SCHAUFENSTER_S = 300, 1800.0
SCHAUFENSTER = "agentic-ai-software-engineering"      # liegt beim selben Besitzer wie das Lab
_UEBERNAHME = re.compile(r"^feat\(([a-z0-9_-]+)\)!?:.*\b(?:publish|sync|to the showcase)\b", re.I)
_sperre = threading.Lock()
_stand: dict[str, Any] = {"zeit": None, "daten": None}


def uebernahmen(commits: Any) -> dict[str, str]:
    """Projekt → Zeit der letzten Übernahme. Die Liste kommt neueste zuerst."""
    stand: dict[str, str] = {}
    for c in commits if isinstance(commits, list) else []:
        commit = c.get("commit") or {}
        treffer = _UEBERNAHME.match(str(commit.get("message") or "").split("\n")[0])
        zeit = str((commit.get("committer") or {}).get("date") or "")
        if treffer and zeit:
            stand.setdefault(bindung.projekt(treffer[1]), zeit)
    return stand


def _schaufenster(repo: Path, runner: ld.Runner, uhr: Callable[[], float]) -> dict[str, str] | None:
    """Auch bei Ausfall höchstens alle 30 Minuten abrufen. Alte Zahlen nicht als aktuell anzeigen."""
    with _sperre:
        if _stand["zeit"] is not None and uhr() - _stand["zeit"] < SCHAUFENSTER_S:
            return _stand["daten"]
        _stand.update(zeit=uhr(), daten=None)
    try:
        neu = uebernahmen(json.loads(runner(["gh", "api", f"repos/{{owner}}/{SCHAUFENSTER}/commits?per_page=100"], repo)))
    except Exception:  # noqa: BLE001 - die Liste der Aufgaben bleibt auch ohne das Schaufenster nützlich
        return None
    with _sperre:
        _stand.update(zeit=uhr(), daten=neu)
    return neu


def lesen(repo: Path, runner: ld.Runner = ld._ausfuehren, uhr: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    alle = ld.gelandet_lesen(repo, runner, uhr, limit=GELESEN)
    offen, gesperrt = ld._filtern(alle)
    technik = [lt.auszug(p, lt.GELANDET) for p in lt.eigene(alle, ld._sensibel)]
    schaufenster = _schaufenster(repo, runner, uhr)
    gruppen: dict[str, list[dict[str, Any]]] = {}
    for p in sorted(offen + technik, key=lambda p: p["gemergt"], reverse=True):
        name = bindung.projekt(p["projekt"])
        gruppen.setdefault(name, []).append(dict(p, projekt=name))
    aelteste = min((p["gemergt"] for p in alle), default="") if len(alle) >= GELESEN else ""
    projekte = []
    for name, liste in gruppen.items():
        seit = (schaufenster or {}).get(name, "")
        projekte.append({"projekt": name, "aufgaben": liste, "schaufenster": seit,
                         "neu": sum(p["gemergt"] > seit for p in liste) if seit else None,
                         "mindestens": bool(seit and aelteste > seit)})      # die Liste reicht nicht bis zur letzten Übernahme
    return {"projekte": projekte, "schaufenster_lesbar": schaufenster is not None, "ab": aelteste,
            "gesperrt": gesperrt - len(technik)}
