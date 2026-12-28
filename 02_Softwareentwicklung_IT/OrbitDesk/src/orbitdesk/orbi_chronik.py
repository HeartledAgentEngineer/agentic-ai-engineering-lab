"""Orbis Chronik: das fortlaufende Log im Chat (#715).

Aus dem Kurzbericht entstehen Ereignisse mit Uhrzeit: gestartet, wartet auf dich, hakt, arbeitet weiter, gelandet. Sie bleiben wie das
Gespräch mit Orbi nach einem Neustart erhalten. Alles liegt nur in `orbi-chronik.json` im Datenordner. Nicht gespeichert werden
Gespräche, die die Datenschutzprüfung sperrt, und Antworten, die Chat-Inhalte tragen können (`nur_lokal`).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import orbi_bericht, signale, sprach_agent

DATEI = "orbi-chronik.json"
EREIGNISSE, GESPRAECHE, HINWEISE, NEUE = 300, 100, 300, 30
NUR_KURZ = "Diese Antwort stand nur bis zum Neustart im Chat."
RUHE = timedelta(minutes=10)      # dieselbe Meldung höchstens alle zehn Minuten
REIFE = timedelta(seconds=20)     # so lange kann ein Satz noch zurückgenommen werden
_sperre = threading.RLock()


def _pfad() -> Path:
    return signale.daten_ordner() / DATEI


def _lesen() -> dict[str, Any]:
    leer: dict[str, Any] = {"nr": 0, "lagen": {}, "ereignisse": [], "gespraeche": [], "hinweise": {}}
    try:
        roh = json.loads(_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return leer
    return {k: roh[k] if isinstance(roh, dict) and type(roh.get(k)) is type(v) else v for k, v in leer.items()}


def _schreiben(d: dict[str, Any]) -> None:
    d["ereignisse"] = sorted(d["ereignisse"], key=lambda e: str(e.get("zeit")))[-EREIGNISSE:]
    d["gespraeche"] = d["gespraeche"][-GESPRAECHE:]
    d["hinweise"] = dict(list(d["hinweise"].items())[-HINWEISE:])
    d["lagen"] = dict(list(d["lagen"].items())[-EREIGNISSE:])
    signale._atomar_schreiben(_pfad(), json.dumps(d, ensure_ascii=False))


def _iso(zeit: datetime) -> str:
    return zeit.astimezone(timezone.utc).isoformat(timespec="seconds")


def _titel(titel: str) -> str:
    return titel.split(": ", 1)[1] if ": " in titel and " " not in titel.split(": ", 1)[0] else titel


def fortschreiben(board: dict[str, Any], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Vergleicht den Kurzbericht mit dem letzten Stand, hält Neues fest und liefert die jüngsten Ereignisse."""
    jetzt = jetzt or datetime.now(timezone.utc)
    bericht = board.get("bericht") or {}
    with _sperre:
        d = _lesen()
        erstmals = not d["lagen"] and not d["ereignisse"]
        vorher = json.dumps(d, sort_keys=True)
        letzte = {e.get("kennung"): orbi_bericht._zeit(e.get("zeit")) for e in d["ereignisse"]}

        def neu(art: str, kennung: str, text: str, zeit: datetime, einmal: bool = False) -> None:
            alt = letzte.get(kennung)
            if alt and (einmal or zeit - alt < RUHE):
                return
            d["nr"] += 1
            letzte[kennung] = zeit
            d["ereignisse"].append(dict(nr=d["nr"], art=art, kennung=kennung, text=text, zeit=_iso(zeit)))

        for z in bericht.get("zeilen") or []:
            k, lage = f"{z['projekt']}#{z['nummer']}", z["lage"]
            war = d["lagen"].get(k)
            if war == lage or (war and lage == "still"):      # ein fehlendes Signal ist kein Ereignis
                continue
            d["lagen"][k] = "bekannt" if erstmals and lage == "still" else lage
            wer = z["projekt"] + (f" #{z['nummer']}" if z["nummer"] else "")
            if lage == "wartet":
                neu("wartet", k + "wartet", f"{wer} wartet auf dich. {z['satz']}", jetzt)
            elif lage == "hakt":
                neu("hakt", k + "hakt", f"{wer} hakt. {z['satz']}", jetzt)
            elif war in ("wartet", "hakt"):
                neu("weiter", k + "weiter", f"{wer} arbeitet weiter.", jetzt)
            elif lage == "arbeitet" and war in (None, "still") and z["nummer"] and not erstmals:
                neu("start", k + "start", f"{wer} ist gestartet: {z['thema']}.", jetzt)
        for p in orbi_bericht.gelandete(board, jetzt):
            neu("gelandet", f"gelandet{p.get('gemergt')}{p.get('titel')}", f"Gelandet, {p.get('projekt')}: {_titel(str(p.get('titel') or ''))}",
                orbi_bericht._zeit(p.get("gemergt")) or jetzt, einmal=True)
        if json.dumps(d, sort_keys=True) != vorher:
            _schreiben(d)
        return sorted(d["ereignisse"], key=lambda e: e["nr"])[-NEUE:]


def gespraeche(verlauf: list[dict[str, Any]], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Sichert fertige Wechsel der Sitzung und liefert die früheren, die nicht mehr in der Sitzung stehen."""
    jetzt = jetzt or datetime.now(timezone.utc)
    with _sperre:
        d = _lesen()
        da, neu = {g.get("id") for g in d["gespraeche"]}, False
        for e in verlauf:
            zeit = orbi_bericht._zeit(e.get("zeit"))
            if not e.get("id") or e["id"] in da or not e.get("fertig") or not e.get("antwort") or zeit is None or jetzt - zeit < REIFE or e.get("nicht_fern"):
                continue
            frage, antwort = str(e.get("aeusserung") or ""), str(e["antwort"])      # `nur_lokal` kann Chat-Inhalte tragen
            try:
                if sprach_agent.stt_blockiert_grund(text=f"{frage} {antwort}"):
                    continue
            except Exception:  # noqa: BLE001 - nicht prüfbar heißt: nicht speichern
                continue
            d["gespraeche"].append(dict(id=e["id"], aeusserung=frage, antwort=NUR_KURZ if e.get("nur_lokal") else antwort, zeit=str(e["zeit"])))
            neu = True
        if neu:
            _schreiben(d)
        offen = {e.get("id") for e in verlauf}
        return [g for g in d["gespraeche"] if g.get("id") not in offen]


def sitzung_sichern() -> None:
    """Läuft mit jedem Stand der Leitwarte mit, damit auch der letzte Satz vor einem Neustart erhalten bleibt."""
    from . import orbi_sitzung
    gespraeche([dict(e) for e in list(orbi_sitzung.sitzung().verlauf)])


def hinweise_datieren(hinweise: list[dict[str, Any]], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Jeder Hinweis behält die Uhrzeit, zu der er zuerst da war. Gespeichert wird nur seine Kennung, nicht der Text."""
    jetzt = jetzt or datetime.now(timezone.utc)
    with _sperre:
        d = _lesen()
        neu = [h for h in hinweise if h.get("kennung") and h["kennung"] not in d["hinweise"]]
        for h in neu:
            d["hinweise"][h["kennung"]] = _iso(jetzt)
        if neu:
            _schreiben(d)
        return [dict(h, zeit=d["hinweise"].get(h.get("kennung"), _iso(jetzt))) for h in hinweise]


def alle() -> list[dict[str, Any]]:
    with _sperre:
        return _lesen()["ereignisse"]


def text(stunden: int, jetzt: datetime | None = None) -> str:
    """Die Ereignisse der letzten Stunden als Grundlage für Rückfragen an Orbi."""
    ab = (jetzt or datetime.now(timezone.utc)) - timedelta(hours=stunden)
    zeilen = [f"{z.astimezone():%d.%m. %H:%M} {e['text']}" for e in alle() if (z := orbi_bericht._zeit(e.get("zeit"))) and z >= ab]
    return "\n".join(["Log der letzten Ereignisse:", *zeilen[-60:]]) if zeilen else ""
