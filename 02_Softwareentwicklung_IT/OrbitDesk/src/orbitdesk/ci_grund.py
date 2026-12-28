"""Warum eine Prüfung auf GitHub rot ist (#677).

Gelesen wird nur bei Rot, je Pull Request und Commit einmal, im Takt von `folge_dienst`. Aus dem Protokoll des ersten gescheiterten
Laufs bleiben der Testname und wenige Fehlerzeilen. Wird der Pull Request danach grün, steht der Grund noch eine halbe Stunde da.
Sensible Projekte und fremde Pull Requests bleiben außen vor. Es wird nichts gestartet und nichts repariert.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, leitwarte_bindung as bindung, leitwarte_daten as ld, signale

VERSUCHE, PAUSE_S, NACHKLANG_S = 3, 120.0, 1800.0
ZEILEN, ZEICHEN = 6, 220
_ZEITSTEMPEL = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")
_STEUERZEICHEN = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]")
_JOB = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/actions/runs/\d+/job/(\d+)")


def _datei() -> Path:
    return signale.daten_ordner() / "ci_grund.json"


def _lesen() -> dict[str, dict[str, Any]]:
    try:
        roh = json.loads(_datei().read_text(encoding="utf-8"))
        return roh if isinstance(roh, dict) else {}
    except (OSError, ValueError):
        return {}


def auswerten(protokoll: str) -> dict[str, Any]:
    """Testname und die wichtigsten Fehlerzeilen. Ohne Test zählen die Fehlermeldungen von GitHub selbst."""
    zeilen = [_STEUERZEICHEN.sub("", _ZEITSTEMPEL.sub("", z.lstrip("\ufeff"))).rstrip() for z in protokoll.splitlines()]
    gescheitert = [m for z in zeilen if (m := re.match(r"(?:FAILED|ERROR) (\S+?)(?:::(\S+))?(?: - (.*))?$", z))]
    fehler = [z[1:].strip() for z in zeilen if re.match(r"E\s{2,}\S", z)]
    if not fehler:
        fehler = [z.replace("##[error]", "").strip() for z in zeilen if z.startswith("##[error]") and "exit code" not in z]
    erster = gescheitert[0] if gescheitert else None
    return dict(test=(erster[2] or erster[1])[:ZEICHEN] if erster else "", datei=erster[1].split("/")[-1][:80] if erster else "",
                weitere=max(0, len(gescheitert) - 1), zeilen=[z[:ZEICHEN] for z in fehler if z][:ZEILEN])


def _erlaubt(p: dict[str, Any]) -> bool:
    projekt = bindung.projekt(ld.projekt_aus_branch(p.get("branch", "")))
    return p.get("fremd") is False and bool(projekt) and not chat_inspektor.ist_sensibles_thema(projekt) and not ld._sensibel(projekt)


def takt(repo: Path, uhr: Callable[[], float] = time.time, prs_fn: Callable[[], list[dict[str, Any]]] | None = None, run=ld._ausfuehren) -> None:
    """Höchstens ein Protokoll je Durchgang."""
    prs = prs_fn() if prs_fn else ld.prs_lesen(repo)
    alle, jetzt = _lesen(), uhr()
    vorher = json.dumps(alle, sort_keys=True)
    offen = {str(p["nummer"]): p for p in prs if _erlaubt(p)}
    for nr, z in list(alle.items()):
        p = offen.get(nr)
        if p is None or (z.get("gruen") and jetzt - z["gruen"] > NACHKLANG_S):
            del alle[nr]
        elif p["ci"] == "gruen" and not z.get("gruen"):
            z["gruen"] = jetzt
    for nr, p in offen.items():
        rot = p.get("rot") or []
        if p["ci"] != "rot" or not rot:
            continue
        z = alle.get(nr) or {}
        if z.get("oid") != p["oid"] or z.get("pruefung") != rot[0]["name"]:
            z = alle[nr] = dict(oid=p["oid"], pruefung=rot[0]["name"], pruefungen=len(rot), link=rot[0]["link"], versuche=0, naechster=0.0, fertig=False)
        if z["fertig"] or z["versuche"] >= VERSUCHE or jetzt < z["naechster"]:
            continue
        z.update(versuche=z["versuche"] + 1, naechster=jetzt + PAUSE_S)
        if job := _JOB.match(z["link"]):
            try:
                z.update(auswerten(run(["gh", "api", "--allow-escape-sequences", f"repos/{job[1]}/actions/jobs/{job[2]}/logs"], repo)), fertig=True)
            except Exception:  # noqa: BLE001 - Protokoll noch nicht da oder GitHub nicht erreichbar: später noch einmal
                pass
        break
    if json.dumps(alle, sort_keys=True) != vorher:
        signale._atomar_schreiben(_datei(), json.dumps(alle, ensure_ascii=False, indent=1))


def status(prs: list[dict[str, Any]], uhr: Callable[[], float] = time.time) -> dict[str, dict[str, Any]]:
    """Für die Leitwarte, je Pull Request. Rot ist nur, was das Board gerade als rot kennt; auch ohne gelesenes Protokoll."""
    alle, aus = _lesen(), {}
    for p in prs:
        if not _erlaubt(p):
            continue
        nr = str(p["nummer"])
        z = alle.get(nr) or {}
        rot = p.get("rot") or []
        if p.get("ci") == "rot" and rot:
            passt = z.get("oid") == p.get("oid") and z.get("pruefung") == rot[0]["name"]
            aus[nr] = dict(lage="rot", pruefung=rot[0]["name"], weitere_pruefungen=len(rot) - 1, link=rot[0]["link"],
                           **{k: z.get(k) if passt else None for k in ("test", "datei", "weitere", "zeilen")})
        elif z and p.get("ci") == "gruen" and z.get("gruen", uhr()) > uhr() - NACHKLANG_S:
            aus[nr] = dict(lage="war rot", pruefung=z["pruefung"], test=z.get("test") or "", link=z["link"])
    return aus
