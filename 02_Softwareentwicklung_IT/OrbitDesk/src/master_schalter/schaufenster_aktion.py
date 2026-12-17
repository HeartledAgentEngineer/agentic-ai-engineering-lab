"""Schaufenster-Export aus der Leitwarte steuern (#193).

Der Export selbst bleibt im Werkzeug `werkzeuge/schaufenster/schaufenster_export.py` - die Leitwarte
startet ihn nur, zeigt die Ausgabe und schreibt nichts selbst. Ohne eingestelltes Ziel (Pfad des
Schaufenster-Repos, `~/.master-schalter/schaufenster.json`) laeuft nur der Trockenlauf.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

FRIST_SEKUNDEN = 120
EINSTELLUNG = Path.home() / ".master-schalter" / "schaufenster.json"


class SchaufensterFehler(Exception):
    """Aktion nicht erlaubt oder Werkzeug nicht gefunden."""


def ziel_lesen(pfad: Path | None = None) -> str:
    datei = Path(pfad) if pfad is not None else EINSTELLUNG
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(roh, dict):
        return ""
    return str(roh.get("ziel") or "").strip()


def ziel_setzen(ziel: str, pfad: Path | None = None) -> str:
    ziel = str(ziel or "").strip()
    if not ziel:
        raise SchaufensterFehler("Ziel fehlt.")
    ordner = Path(ziel)
    if not ordner.is_dir():
        raise SchaufensterFehler("Ziel ist kein Ordner.")
    datei = Path(pfad) if pfad is not None else EINSTELLUNG
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({"ziel": str(ordner)}, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(ordner)


def werkzeug(quelle: Path) -> Path:
    return Path(quelle) / "werkzeuge" / "schaufenster" / "schaufenster_export.py"


def trockenlauf(quelle: Path, *,
                ziel: str | None = None, lauf: Any = None) -> dict:
    """Startet den Export als Trockenlauf und gibt dessen Ausgabe zurueck (schreibt nichts)."""
    skript = werkzeug(quelle)
    if not skript.is_file():
        raise SchaufensterFehler("Export-Werkzeug nicht gefunden.")
    ordner = (ziel if ziel is not None else ziel_lesen()).strip()
    befehl = [sys.executable, str(skript), "--trocken"]
    if ordner:
        befehl += ["--ziel", ordner]
    else:
        befehl += ["--nur-scan"]
    befehl += ["--quelle", str(quelle)]
    starter = lauf or _starten
    ausgabe = starter(befehl, Path(quelle))
    return {"ok": True, "ziel": ordner, "ausgabe": ausgabe}


def _starten(befehl: list[str], cwd: Path) -> str:
    ergebnis = subprocess.run(
        befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=FRIST_SEKUNDEN, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    text = (ergebnis.stdout or "").strip()
    fehler = (ergebnis.stderr or "").strip()
    if ergebnis.returncode != 0:
        raise SchaufensterFehler(fehler or text or "Export brach ab.")
    return text or fehler
