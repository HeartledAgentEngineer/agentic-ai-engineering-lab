"""Auslastung von PC und GitHub (#598). Eine Anzeige mit Empfehlung: Sie startet, bremst und sperrt nichts.

Der PC wird höchstens alle drei Sekunden gemessen, und nur solange jemand die Leitwarte offen hat. GitHub wird im Takt von
`folge_dienst` alle drei Minuten gelesen, eine Seite mit den neuesten hundert Läufen. Die Tagessumme wächst daraus zusammen.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import leitwarte_daten as ld, rechner, signale

MESSEN_S, FENSTER, GITHUB_S, ALT_S = 3.0, 20, 180.0, 900.0
CPU_VOLL, SPEICHER_KNAPP_GB, SPEICHER_ENG_GB, STAU = 85, 1.0, 2.0, 10
_sperre = threading.Lock()
_pc: dict[str, Any] = {"zeit": None, "zaehler": None, "werte": deque(maxlen=FENSTER), "speicher": None}
_github_naechster = 0.0


def _datei() -> Path:
    return signale.daten_ordner() / "ci_laeufe.json"


def _lesen() -> dict[str, Any]:
    try:
        roh = json.loads(_datei().read_text(encoding="utf-8"))
        return roh if isinstance(roh, dict) else {}
    except (OSError, ValueError):
        return {}


def _sekunden(lauf: dict[str, Any]) -> int:
    try:
        von, bis = (datetime.fromisoformat(str(lauf[k]).replace("Z", "+00:00")) for k in ("run_started_at", "updated_at"))
    except (KeyError, ValueError):
        return 0
    return max(0, int((bis - von).total_seconds()))


def takt(repo: Path, uhr: Callable[[], float] = time.time, run=ld._ausfuehren) -> None:
    """Liest die neuesten Läufe des Tages. Ein Fehler lässt den letzten Stand stehen."""
    global _github_naechster
    jetzt = uhr()
    if jetzt < _github_naechster:
        return
    _github_naechster = jetzt + GITHUB_S
    mitternacht = datetime.fromtimestamp(jetzt).replace(hour=0, minute=0, second=0, microsecond=0)
    grenze = mitternacht.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    antwort = json.loads(run(["gh", "api", f"repos/{{owner}}/{{repo}}/actions/runs?created=>={grenze}&per_page=100"], repo))
    laeufe, tag = antwort.get("workflow_runs") or [], mitternacht.date().isoformat()
    alt = _lesen()
    fertig = dict(alt.get("fertig") or {}) if alt.get("tag") == tag else {}
    for lauf in laeufe:
        if lauf.get("status") == "completed":
            fertig[str(lauf["id"])] = _sekunden(lauf)
    laufend = sum(lauf.get("status") == "in_progress" for lauf in laeufe)
    wartend = sum(lauf.get("status") in ("queued", "waiting", "pending", "requested") for lauf in laeufe)
    signale._atomar_schreiben(_datei(), json.dumps(dict(
        tag=tag, zeit=jetzt, gesamt=int(antwort.get("total_count") or 0), laufend=laufend, wartend=wartend, fertig=fertig)))


def _pc_messen(uhr: Callable[[], float]) -> dict[str, Any]:
    with _sperre:
        jetzt = uhr()
        if _pc["zeit"] is None or jetzt - _pc["zeit"] >= MESSEN_S or jetzt < _pc["zeit"]:
            neu = rechner.prozessor_zaehler()
            alt = _pc["zaehler"]
            if _pc["zeit"] is not None and jetzt - _pc["zeit"] > 60:
                alt = None
                _pc["werte"].clear()      # nach einer Pause beschreibt der alte Mittelwert nichts mehr
            if neu and alt and (alles := neu[1] - alt[1]) > 0:
                _pc["werte"].append(100.0 * (1 - (neu[0] - alt[0]) / alles))
            _pc.update(zeit=jetzt, zaehler=neu, speicher=rechner.speicher_gb())
        werte, speicher = list(_pc["werte"]), _pc["speicher"]
    return dict(cpu=round(max(0.0, min(100.0, sum(werte) / len(werte)))) if werte else None,
                frei_gb=round(speicher[0], 1) if speicher else None, gesamt_gb=round(speicher[1], 1) if speicher else None)


def empfehlung(pc: dict[str, Any], github: dict[str, Any] | None) -> tuple[str, str]:
    """Farbe und ein Satz. Ohne Messwerte wird nichts behauptet."""
    cpu, frei = pc.get("cpu"), pc.get("frei_gb")
    if cpu is None or frei is None:
        return "grau", "Wird gemessen."
    if frei < SPEICHER_KNAPP_GB:
        return "rot", "Gerade passt kein weiteres Projekt: Der Arbeitsspeicher ist fast voll."
    if cpu >= CPU_VOLL:
        return "rot", "Besser noch warten: Der Prozessor ist ausgelastet."
    if frei < SPEICHER_ENG_GB:
        return "gelb", "Ein weiteres Projekt passt nur knapp: Der Arbeitsspeicher wird eng."
    if github and github["wartend"] >= STAU:
        return "gelb", "Der PC hat Platz, aber bei GitHub stauen sich die Prüfungen."
    return "gruen", "Ein weiteres Projekt passt."


def status(uhr: Callable[[], float] = time.time) -> dict[str, Any]:
    pc, roh, jetzt = _pc_messen(uhr), _lesen(), uhr()
    github = None
    if roh.get("tag") == datetime.fromtimestamp(jetzt).date().isoformat():
        fertig = roh.get("fertig") or {}
        github = dict(laufend=roh["laufend"], wartend=roh["wartend"], heute=roh["gesamt"], erfasst=len(fertig),
                      minuten=round(sum(fertig.values()) / 60), alt=jetzt - roh["zeit"] > ALT_S,
                      zeit=datetime.fromtimestamp(roh["zeit"]).strftime("%H:%M"))
    farbe, satz = empfehlung(pc, github if github and not github["alt"] else None)
    return dict(pc=pc, github=github, farbe=farbe, satz=satz)
