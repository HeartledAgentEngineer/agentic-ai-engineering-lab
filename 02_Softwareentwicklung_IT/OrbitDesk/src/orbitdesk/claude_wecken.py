"""Schlafende Claude-Chats wecken (#597).

Der Weckruf über `wake.json` erreicht nur einen Chat, dessen Claude-Prozess noch läuft. Ist er beendet, setzt OrbitDesk
ihn mit `claude --bg --resume <Kennung>` unter derselben Kennung im Hintergrund fort. Den Auftrag selbst holt der Chat wie
immer aus dem Postfach, der Aufruf ist nur ein fester Anstoß.

Schranken: Geweckt wird je Auftrag höchstens einmal, nur ein dem Projekt zugeordneter Chat und nur, wenn die Prozessliste
von Claude Code lesbar ist und ihn als beendet zeigt. Weitere Schalter sind verboten, sie erzeugen eine Kopie des Chats.
Ein geweckter Chat, der länger ruht, wird wieder beendet, damit die Claude-App ihn normal öffnen kann.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from . import chat_inspektor, chat_nachricht as cn, chat_zuordnung, signale

ANSTOSS = ("OrbitDesk hat einen Auftrag in dein Postfach gelegt, er steht als Zusatz bei dieser Nachricht. "
           "Fehlt der Zusatz, antworte nur kurz und beende.")
MINDESTALTER = 20.0          # so lange hat der normale Weckruf Zeit
HOECHSTALTER = 6 * 3600.0    # ältere Aufträge weckt niemand mehr
STILLE = 120.0               # wer gerade noch ins Protokoll schrieb, ist nicht sicher beendet
WIRKUNG = 180.0              # danach gilt ein Weckversuch ohne Abholung als wirkungslos
FEIERABEND = 600.0           # so lange ruht ein geweckter Chat, bevor OrbitDesk ihn wieder beendet
LISTE_FRISCH, LISTE_RUHIG = 20.0, 300.0
GEMERKT = 600.0              # so lange gilt die gemerkte Liste für Anzeigen
_sperre = threading.Lock()
_liste: tuple[float, dict[str, dict[str, Any]]] | None = None


def _ausfuehren(args: list[str], ordner: str | None = None, frist: float = 45.0) -> str:
    """Claude Code ohne API-Schlüssel in der Umgebung und ohne Fenster aufrufen."""
    from . import terminal_backend
    exe = shutil.which("claude")
    if not exe:
        raise OSError("claude fehlt")
    r = subprocess.run([exe, *args], cwd=ordner, env=terminal_backend.umgebung_bauen(), stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=frist, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout if args[0] == "agents" else r.stdout + r.stderr


def liste(hoechstalter: float = LISTE_FRISCH) -> dict[str, dict[str, Any]] | None:
    """Chats laut Claude Code, je Kennung. `None` heißt: nicht lesbar, dann wird nichts entschieden."""
    global _liste
    with _sperre:
        if _liste and time.monotonic() - _liste[0] < hoechstalter:
            return _liste[1]
        try:
            roh = json.loads(_ausfuehren(["agents", "--json", "--all"], frist=20))
            chats: dict[str, dict[str, Any]] = {}
            for e in roh:
                if e.get("pid") or e["sessionId"] not in chats:
                    chats[e["sessionId"]] = {k: e.get(k) for k in ("pid", "id", "kind", "status")}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            _liste = None
            return None
        _liste = (time.monotonic(), chats)
        return chats


def _lage(chats: dict[str, dict[str, Any]] | None, sitzung: str) -> str:
    if chats is None:
        return "unbekannt"
    e = chats.get(sitzung)
    if not e or not e["pid"]:
        return "beendet"
    return {"idle": "ruht", "busy": "arbeitet", "waiting": "wartet"}.get(str(e["status"]), "unbekannt")


def lage(sitzung: str) -> str:
    """`beendet`, `ruht`, `arbeitet`, `wartet` (auf den Nutzer) oder `unbekannt`."""
    return _lage(liste(), sitzung)


def _gemerkte_lage(sitzung: str) -> str:
    """Wie `lage`, startet aber nie einen Prozess (für Anzeigen)."""
    gemerkt = _liste
    return _lage(gemerkt[1] if gemerkt and time.monotonic() - gemerkt[0] < GEMERKT else None, sitzung)


def wartende() -> dict[str, dict[str, str]]:
    """Projekte, deren verbundener Claude-Chat auf eine Antwort des Nutzers wartet."""
    from . import leitwarte_bindung
    return {leitwarte_bindung.chat_projekt(thema): {"text": "Chat wartet auf dich"}
            for schluessel, thema in chat_zuordnung.zuordnung_lesen().items()
            if schluessel.startswith("claude:") and _gemerkte_lage(schluessel[7:]) == "wartet"}


def _ordner() -> Path:
    return signale.daten_ordner() / "claude_wecken"


def _lesen(datei: Path) -> dict[str, Any]:
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
        return roh if isinstance(roh, dict) else {}
    except (OSError, ValueError):
        return {}


def stand(sitzung: str, nid: str) -> tuple[str, str] | None:
    """Status und Satz zu einem nicht abgeholten Auftrag. `None`: Hier ist nichts Genaueres bekannt."""
    marke = _lesen(_ordner() / f"{nid}.json")
    if marke.get("status") == "geweckt" and time.time() - marke.get("zeit", 0) < WIRKUNG:
        return "eingereiht", "Der Chat war geschlossen. OrbitDesk hat ihn im Hintergrund geweckt."
    if marke:
        return "wartet_auf_weckung", {
            "geweckt": "Der Chat war geschlossen, das Wecken blieb ohne Wirkung.",
            "ordner": "Der Chat ist geschlossen und sein Ordner in Claude Code nicht freigegeben.",
        }.get(str(marke.get("status")), "Der Chat ist geschlossen und ließ sich nicht wecken.")
    return {"arbeitet": ("eingereiht", "Der Chat arbeitet noch und holt den Auftrag beim nächsten Schritt ab."),
            "wartet": ("wartet_auf_weckung", "Der Chat wartet auf eine Freigabe oder Antwort von dir."),
            "ruht": ("wartet_auf_weckung", "Der Chat ist offen, hat den Weckruf aber nicht gehört."),
            }.get(_gemerkte_lage(sitzung))


def _protokoll(sitzung: str) -> Path | None:
    treffer = list((Path.home() / ".claude" / "projects").glob(f"*/{sitzung}.jsonl"))
    return treffer[0] if len(treffer) == 1 else None


def _startordner(protokoll: Path) -> str | None:
    """Claude Code findet einen Chat nur in dem Ordner wieder, in dem er begann; dessen Name steckt im Protokollordner."""
    with protokoll.open(encoding="utf-8", errors="replace") as f:
        for _, zeile in zip(range(400), f):
            try:
                ordner = json.loads(zeile).get("cwd")
            except (ValueError, AttributeError):
                continue
            if isinstance(ordner, str) and re.sub(r"[^A-Za-z0-9]", "-", ordner) == protokoll.parent.name and Path(ordner).is_dir():
                return ordner
    return None


def _im_limit(thema: str) -> bool:
    from . import kaskade
    s = kaskade.alle_verfuegbarkeiten(thema=thema).get("claude")
    return s is not None and s.zustand == kaskade.LIMIT


def _offene() -> list[tuple[str, str]]:
    """Nicht abgeholte Aufträge an zugeordnete Chats, je Chat nur der älteste: (Kennung, Auftrag)."""
    gefunden = []
    for schluessel, thema in chat_zuordnung.zuordnung_lesen().items():
        if not schluessel.startswith("claude:"):
            continue
        sitzung, faellig = schluessel[7:], []
        try:
            dateien = list(cn._sitzung_ordner("claude", sitzung).glob("*.json"))
        except ValueError:
            continue
        for datei in dateien:
            roh = _lesen(datei) if datei.name != cn.WATCH_MARKER else {}
            try:
                alter = time.time() - datetime.fromisoformat(roh["zeit"]).timestamp()
            except (KeyError, ValueError, TypeError):
                continue
            if MINDESTALTER <= alter <= HOECHSTALTER and \
                    chat_inspektor._normalisiere_thema(str(roh.get("thema"))) == chat_inspektor._normalisiere_thema(thema):
                faellig.append((-alter, datei.stem))
        if faellig:
            gefunden.append((sitzung, min(faellig)[1], thema))
    return [(s, n) for s, n, t in gefunden if not (_ordner() / f"{n}.json").exists() and not _im_limit(t)]


def _wecken(sitzung: str, nid: str) -> str:
    protokoll = _protokoll(sitzung)
    if protokoll is None or time.time() - protokoll.stat().st_mtime < STILLE:
        return ""
    ordner = _startordner(protokoll)
    marke = _ordner() / f"{nid}.json"
    marke.parent.mkdir(parents=True, exist_ok=True)
    eintrag = {"sitzung": sitzung, "zeit": time.time(), "status": "fehler"}
    try:
        with marke.open("x", encoding="utf-8") as f:      # zuerst belegen: höchstens ein Versuch je Auftrag
            json.dump(eintrag, f)
    except FileExistsError:
        return ""
    if ordner:
        try:
            aus = _ausfuehren(["--bg", "--resume", sitzung, ANSTOSS], ordner)
            kurz = re.search(r"backgrounded\W+([0-9a-f]{6,})", aus)
            if kurz and sitzung.startswith(kurz[1]):
                eintrag.update(status="geweckt", bg=kurz[1])
            elif kurz:      # Claude Code hat doch eine Kopie angelegt: sofort beenden, sonst arbeiten zwei
                eintrag.update(status="kopie")
                _ausfuehren(["stop", kurz[1]])
            elif "not trusted" in aus:
                eintrag.update(status="ordner")
        except (OSError, subprocess.SubprocessError):
            pass
    signale._atomar_schreiben(marke, json.dumps(eintrag))
    return eintrag["status"]


def _feierabend(chats: dict[str, dict[str, Any]], marken: list[Path]) -> None:
    for datei in marken:
        m = _lesen(datei)
        e = chats.get(str(m.get("sitzung"))) or {}
        if e.get("kind") != "background" or e.get("id") != m["bg"] or not e.get("pid"):      # beendet oder von der App übernommen
            signale._atomar_schreiben(datei, json.dumps({**m, "zu": True}))
            continue
        protokoll = _protokoll(m["sitzung"])
        if e.get("status") == "idle" and protokoll and time.time() - protokoll.stat().st_mtime > FEIERABEND:
            _ausfuehren(["stop", m["bg"]])


def takt() -> None:
    """Alle 30 Sekunden im Webserver. Ohne Auftrag wird die Prozessliste nur alle fünf Minuten gelesen."""
    offen = _offene()
    marken = [d for d in _ordner().glob("*.json") if (m := _lesen(d)).get("status") == "geweckt" and m.get("bg") and not m.get("zu")]
    chats = liste(LISTE_FRISCH if offen else LISTE_RUHIG)
    if chats is None:
        return
    for sitzung, nid in offen:
        if _lage(chats, sitzung) == "beendet":
            _wecken(sitzung, nid)
    _feierabend(chats, [d for d in marken if time.time() - _lesen(d).get("zeit", 0) > WIRKUNG])
