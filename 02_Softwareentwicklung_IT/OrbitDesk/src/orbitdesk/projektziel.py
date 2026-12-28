"""Das Projektziel folgt dem Programm, das gerade arbeitet (#648).

Ein `/goal` gehört in Claude Code und Codex zu einem einzelnen Chat. OrbitDesk gleicht deshalb ab: Der Chat, der das Projekt laut
Besitzdatei führt, bekommt das gespeicherte Projektziel, im vorigen Chat wird es angehalten. Antigravity und ein gerade geöffneter
Claude-Chat lassen sich so nicht setzen, sie bekommen das Ziel einmal als Nachricht. Hermes bekommt nichts.

Schranken: nur in Projekten, in denen der Nutzer es einschaltet, nie in sensiblen. Verändert wird nur ein Ziel, das OrbitDesk selbst
gesetzt hat; ein von Hand gesetztes bleibt. Je Chat und Zieltext gibt es einen Versuch. Solange der bisherige Chat noch am Ziel arbeitet,
beginnt kein neuer. Ein offener Claude-Chat erfährt das Anhalten als Nachricht, seine Zielbedingung nennt sie als Ende.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import besitz, chat_inspektor, chat_nachricht, claude_wecken, codex_messen, codex_ziel, folge_dienst as fd, folgestart as fs
from . import leitwarte_bindung as bindung, paare, projekt_folge, ziele, zusammenhang

AKTIV, NACHRICHT, SETZT, ANGEHALTEN = "aktiv", "nachricht", "setzt", "angehalten"
ANHALTEN, ERREICHT, BEENDET, EIGENES, FEHLER = "anhalten", "erreicht", "beendet", "eigenes", "fehler"
TEXTE = {AKTIV: "Ziel läuft in {p}", NACHRICHT: "{p} kennt das Ziel als Nachricht", SETZT: "Ziel wird in {p} gesetzt",
         ANHALTEN: "Ziel wird in {p} angehalten", ANGEHALTEN: "Ziel ist in {p} angehalten", ERREICHT: "Ziel gilt in {p} als erfüllt", BEENDET: "Ziel wurde im Chat von {p} beendet",
         EIGENES: "Im Chat von {p} gilt schon ein eigenes Ziel, es bleibt", FEHLER: "Ziel ließ sich in {p} nicht setzen"}
NAMEN = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}
LAENGE = 1500
TAKT_S = 60.0
PRUEFEN_S = 300.0
SETZT_S = 600.0              # danach gilt ein abgebrochener Versuch als gescheitert
SCHEMA = """CREATE TABLE IF NOT EXISTS projektziel (projekt TEXT, agent TEXT, sitzung TEXT, thema TEXT, text TEXT, stand TEXT, wann REAL,
            PRIMARY KEY (projekt, agent, sitzung))"""
AUFTRAG = ("OrbitDesk: Für {thema} gilt ein Projektziel. Prüfe mit der Besitzdatei, ob du noch zuständig bist, und arbeite im selben Ordner "
           "und Branch nach AGENTS.md daran, bis es erreicht ist. Deine Freigaben und Grenzen bleiben unverändert. {bedingung}")
HALT = ("OrbitDesk: Das Projektziel für {thema} ist angehalten. Beginne nichts Neues, sichere nur, was offen ist, und antworte dann mit "
        "„Projektziel angehalten“.")
_zuletzt = {"zeit": 0.0}
_geprueft: dict[str, float] = {}      # das Protokoll eines Claude-Chats ist groß, deshalb nicht in jedem Takt lesen


def an() -> dict[str, str]:
    """Projekte, in denen der Nutzer das Mitgehen eingeschaltet hat."""
    return projekt_folge._freigaben("projektzielmit")


def schalten(projekt: str, wert: bool) -> None:
    projekt_folge._freigabe_setzen("projektzielmit", projekt, wert)
    if wert:      # bewusst neu eingeschaltet: Ein früherer Ausgang sperrt nicht mehr
        with fs._db() as db:
            db.execute(SCHEMA)
            db.execute("DELETE FROM projektziel WHERE projekt=? AND stand IN (?,?,?,?)",
                       (bindung.chat_projekt(projekt), ERREICHT, BEENDET, EIGENES, FEHLER))


def _zeilen(projekt: str | None = None) -> list[dict[str, Any]]:
    if not fs.ir.PFAD.is_file():
        return []
    with fs._db() as db:
        db.execute(SCHEMA)
        return [dict(z) for z in db.execute("SELECT * FROM projektziel ORDER BY wann") if projekt in (None, z["projekt"])]


def _merken(z: dict[str, Any], stand: str, wann: float | None = None) -> None:
    with fs._db() as db:
        db.execute(SCHEMA)
        db.execute("INSERT OR REPLACE INTO projektziel VALUES (:projekt,:agent,:sitzung,:thema,:text,:stand,:wann)",
                   {**z, "stand": stand, "wann": z["wann"] if wann is None else wann})


def _vergessen(z: dict[str, Any]) -> None:
    with fs._db() as db:
        db.execute("DELETE FROM projektziel WHERE projekt=? AND agent=? AND sitzung=?", (z["projekt"], z["agent"], z["sitzung"]))


def _sauber(text: str) -> str:
    """Nur Buchstaben, Ziffern und harmlose Satzzeichen: Unter Windows läuft der Aufruf über eine Batchdatei."""
    text = text.replace("%", " Prozent").replace("&", " und ").replace('"', "'")
    return " ".join(re.sub(r"[^\w\s.,:;?()/#+'=§€-]", " ", text).split())


def bedingung(thema: str, ziel: ziele.Goal) -> str:
    teile = [ziel.zieltext, *(f"Punkt {n}: {a}" for n, a in enumerate(ziel.abnahmekriterien, 1))]
    kern = _sauber(" . ".join(teile))
    if len(kern) > LAENGE:
        kern = kern[:LAENGE].rsplit(" ", 1)[0] + " (gekürzt, ganzer Text in OrbitDesk)"
    return (f"Projektziel {_sauber(thema)}: {kern}. Das Ziel gilt auch als erfüllt, sobald OrbitDesk es angehalten hat oder der Chat "
            "belegt, dass laut Besitzdatei ein anderes Programm das Projekt führt, oder wenn nur noch eine Entscheidung des Nutzers fehlt und sie klar benannt ist.")


def _marke(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:24]


def _claude_ziel(sitzung: str) -> dict[str, Any]:
    """Letzter Zielstand im Protokoll des Chats, leer ohne Ziel."""
    datei, letzter = claude_wecken._protokoll(sitzung), {}
    if datei is None:
        raise fs.Warten("Zielchat nicht eindeutig")
    with datei.open("rb") as f:
        for zeile in f:
            if b'"goal_status"' not in zeile:
                continue
            try:
                eintrag = json.loads(zeile)
                a = eintrag.get("attachment")
            except (ValueError, AttributeError):
                continue
            if isinstance(a, dict) and a.get("type") == "goal_status":
                letzter = {**a, "wann": eintrag.get("timestamp")}
    return letzter


def _codex_ziel(sitzung: str, rpc: Callable[..., Any]) -> dict[str, Any]:
    ziel = (rpc([("thread/goal/get", {"threadId": sitzung})]) or [None])[0]
    if ziel is None:
        raise fs.Warten("Codex hat nicht geantwortet")
    return ziel


def _zeit(wert: Any) -> float:
    """Zeitpunkt aus ISO-Text oder Zahl; unlesbar gilt als jetzt, also als nach jedem Wechsel."""
    try:
        return float(wert) if isinstance(wert, (int, float)) else datetime.fromisoformat(str(wert).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return time.time()


def _lage(agent: str, sitzung: str, rpc: Callable[..., Any]) -> tuple[str, str, float]:
    """(Zustand, Marke, Zeitpunkt) des Ziels im Chat: `offen`, `erreicht`, `pause` oder leer."""
    if agent == "codex":
        z = _codex_ziel(sitzung, rpc)
        zustand = {"complete": "erreicht", "paused": "pause"}.get(str(z.get("status")), "offen") if z.get("objective") else ""
        return zustand, _marke(str(z.get("objective") or "")), _zeit(z.get("updatedAt"))
    z = _claude_ziel(sitzung)
    zustand = "" if not z or (z.get("met") and z.get("sentinel")) else "erreicht" if z.get("met") else "offen"
    return zustand, _marke(str(z.get("condition") or "")), _zeit(z.get("wann"))


def _fuehrt_seit(repo: Path, thema: str) -> float:
    beginn = besitz.besitzzeit(besitz.lesen(besitz.pfad(repo, paare.laufend_bilden(thema))))
    return beginn.timestamp() if beginn else 0.0      # unbekannt: lieber noch einmal beginnen als ein Ziel fälschlich abhaken


def _codex_pause(sitzung: str, rpc: Callable[..., Any]) -> None:
    neu = (rpc([("thread/goal/set", {"threadId": sitzung, "status": "paused", "origin": "automatic"})]) or [None])[0]
    if (neu or {}).get("status") != "paused":
        raise fs.Warten("Das bisherige Codex-Ziel ließ sich nicht anhalten")


def _arbeitet(z: dict[str, Any]) -> bool:
    return bool(chat_inspektor.agent_ausfuehrungs_status(z["agent"], z["sitzung"], thema=z["thema"]).get("aktiv"))


def _halt_sagen(z: dict[str, Any]) -> bool:
    return chat_nachricht.senden(z["agent"], z["sitzung"], z["thema"], HALT.format(thema=z["thema"]), hintergrund=True, regeln=False).ok


def _anhalten(z: dict[str, Any], rpc: Callable[..., Any], seit: float) -> bool:
    """Nur das selbst gesetzte Ziel. `False` heißt: Der Chat arbeitet noch daran, ein anderer darf nicht beginnen."""
    if z["stand"] == NACHRICHT or (z["stand"] == ANHALTEN and z["agent"] not in ("claude", "codex")):
        if not _arbeitet(z):      # kein eigenes Ziel: Nur ein laufender Chat muss davon erfahren
            _merken(z, ANGEHALTEN)
            return True
        if z["stand"] == NACHRICHT and _halt_sagen(z):
            _merken(z, ANHALTEN)
        return False      # gesendet heißt nicht gelesen: Erst wenn der Chat ruht, darf ein anderer beginnen
    if z["stand"] not in (AKTIV, SETZT, ANHALTEN):
        return True
    zustand, marke, wann = _lage(z["agent"], z["sitzung"], rpc)
    if zustand != "offen" or marke != z["text"]:
        if z["stand"] == ANHALTEN and z["agent"] == "claude" and _arbeitet(z):
            return False
        # Nach dem Wechsel endet das Ziel schon deshalb, weil ein anderes Programm führt. Erreicht ist es nur, wenn das vorher war.
        _merken(z, ERREICHT if zustand == "erreicht" and marke == z["text"] and z["stand"] == AKTIV and wann < seit else ANGEHALTEN)
        return True
    if z["agent"] == "codex":
        _codex_pause(z["sitzung"], rpc)
        _merken(z, ANGEHALTEN)
        return True
    lage = claude_wecken.lage(z["sitzung"])
    if lage == "beendet":
        ordner = claude_wecken._startordner(claude_wecken._protokoll(z["sitzung"]))
        if ordner:
            claude_wecken._ausfuehren(["-p", "--resume", z["sitzung"], "/goal clear"], ordner)
            if _lage("claude", z["sitzung"], rpc)[0] == "":
                _merken(z, ANGEHALTEN)
        return True
    if z["stand"] != ANHALTEN and lage != "unbekannt" and _halt_sagen(z):
        _merken(z, ANHALTEN)
    return lage in ("ruht", "wartet")      # etwa am Limit: Der Chat tut nichts und beendet das Ziel, sobald er die Nachricht liest


def _setzen(repo: Path, z: dict[str, Any], text: str, rpc: Callable[..., Any], jetzt: float) -> None:
    ziel, thema = (z["agent"], z["sitzung"]), z["thema"]
    fd._frei(z["agent"], thema)
    lage = claude_wecken.lage(z["sitzung"]) if z["agent"] == "claude" else ""
    if lage not in ("", "ruht", "beendet") or chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=thema).get("aktiv") \
            or not zusammenhang.chat_ruht(*ziel, datetime.fromtimestamp(jetzt, timezone.utc)):
        raise fs.Warten("Der Chat arbeitet gerade")
    if z["agent"] in ("claude", "codex"):
        zustand, marke, _wann = _lage(*ziel, rpc)
        if zustand in ("offen", "pause") and not (marke == z["text"] or any(
                a["text"] == marke and (a["agent"], a["sitzung"]) == ziel for a in _zeilen(z["projekt"]))):
            _merken(z, EIGENES, jetzt)
            return
    if fd._bindung(repo, thema, freigegeben=True) != ziel:      # die Abfragen dauern Sekunden
        raise fs.Warten("Das Projekt hat gerade das Programm gewechselt")
    vorher = [a for a in _zeilen(z["projekt"]) if (a["agent"], a["sitzung"]) == ziel]
    _merken(z, SETZT, jetzt)      # vor dem Eingriff: nie doppelt
    if lage == "beendet":
        erg = claude_wecken._wecken(z["sitzung"], f"ziel-{_marke(z['sitzung'] + z['text'] + str(jetzt))}", "/goal " + text)
        if not erg:      # eben noch aktiv: kein Versuch
            _merken(vorher[0], vorher[0]["stand"]) if vorher else _vergessen(z)
            raise fs.Warten("Der Chat arbeitet gerade")
        _merken(z, AKTIV if erg == "geweckt" else FEHLER, jetzt)
        return
    if z["agent"] == "codex":
        neu = (rpc([("thread/goal/set", {"threadId": z["sitzung"], "objective": text, "status": "active", "origin": "user"})]) or [None])[0]
        if (neu or {}).get("status") != "active":
            _merken(z, FEHLER, jetzt)
            return
        _merken(z, AKTIV, jetzt)
        if fd._bindung(repo, thema, freigegeben=True) != ziel:
            raise fs.Warten("Das Projekt hat gerade das Programm gewechselt, der Chat wurde nicht geweckt")
    erg = chat_nachricht.senden(*ziel, thema, AUFTRAG.format(thema=thema, bedingung=text), hintergrund=True)
    if z["agent"] != "codex":
        _merken(z, NACHRICHT if erg.ok else FEHLER, jetzt)
    elif not erg.ok or erg.status == "wartet_auf_weckung":      # aktiv, aber schlafend: zurücknehmen, statt „läuft“ zu behaupten
        _merken(z, ANHALTEN, jetzt)      # gelingt auch das Pausieren nicht, versucht es der nächste Takt
        _codex_pause(z["sitzung"], rpc)
        _merken(z, FEHLER, jetzt)


def abgleichen(repo: Path, projekt: str, *, rpc: Callable[..., Any] = codex_ziel._ziel_rpc, uhr: Callable[[], float] = time.time) -> None:
    """Bringt Chats und Projektziel in Einklang. `Warten` nennt den Grund, warum es gerade nicht geht."""
    projekt, jetzt = bindung.chat_projekt(projekt), uhr()
    zeilen, eingeschaltet = _zeilen(projekt), projekt in an()
    thema = fd._chat(projekt)
    if chat_inspektor.ist_sensibles_thema(thema):
        return
    ziel = ziele.goal_lesen(thema) if eingeschaltet else None
    text = bedingung(thema, ziel) if ziel and ziel.zieltext.strip() and ziel.status in (ziele.STATUS_IN_ARBEIT, ziele.STATUS_OFFEN) else ""
    fuehrt = fd._bindung(repo, thema, freigegeben=True) if text else None      # unklar, wer führt: nichts anfassen
    seit = _fuehrt_seit(repo, thema) if fuehrt else float("inf")
    fertig = [_anhalten(z, rpc, seit) for z in zeilen if (z["agent"], z["sitzung"]) != fuehrt or z["stand"] == ANHALTEN]
    if not all(fertig):
        raise fs.Warten("Der bisherige Chat arbeitet noch am Ziel")
    if not fuehrt or fuehrt[0] == "hermes":
        return
    zeilen = _zeilen(projekt)
    neu = dict(projekt=projekt, agent=fuehrt[0], sitzung=fuehrt[1], thema=thema, text=_marke(text), stand="", wann=jetzt)
    alt = next((z for z in zeilen if (z["agent"], z["sitzung"]) == fuehrt), None)
    if alt and alt["text"] == neu["text"] and alt["stand"] not in (ANGEHALTEN, ANHALTEN):
        _verfolgen(alt, rpc, jetzt)
        return
    if any(z["stand"] == ERREICHT and z["text"] == neu["text"] for z in zeilen):
        return      # schon in einem anderen Chat erreicht
    _setzen(repo, neu, text, rpc, jetzt)


def _verfolgen(z: dict[str, Any], rpc: Callable[..., Any], jetzt: float) -> None:
    if z["stand"] == SETZT and jetzt - z["wann"] > SETZT_S:
        zustand, marke, _wann = _lage(z["agent"], z["sitzung"], rpc) if z["agent"] in ("claude", "codex") else ("", "", 0.0)
        _merken(z, AKTIV if zustand and marke == z["text"] else FEHLER)
    elif z["stand"] == AKTIV and z["agent"] == "claude" and jetzt - max(z["wann"], _geprueft.get(z["sitzung"], 0.0)) > PRUEFEN_S:
        _geprueft[z["sitzung"]] = jetzt
        zustand, marke, _wann = _lage("claude", z["sitzung"], rpc)
        if marke != z["text"] or zustand != "offen":
            _merken(z, ERREICHT if zustand == "erreicht" and marke == z["text"] else BEENDET)
    elif z["stand"] == AKTIV and z["agent"] == "codex":
        c = codex_ziel._zeilen().get(z["projekt"]) or {}      # liest der Codex-Takt ohnehin alle fünf Minuten
        if c.get("stand") == "complete" and c.get("sitzung") == z["sitzung"] and c["seit"] >= z["wann"] - 5:
            zustand, marke, _wann = _lage("codex", z["sitzung"], rpc)
            if zustand == "erreicht" and marke == z["text"]:
                _merken(z, ERREICHT)


def takt(repo: Path, darf: Callable[[], bool] = lambda: True, uhr: Callable[[], float] = time.time) -> None:
    """Nur vom Hauptstand aus und nur für eingeschaltete Projekte oder solche, in denen noch ein Ziel anzuhalten ist."""
    jetzt = uhr()
    if 0 <= jetzt - _zuletzt["zeit"] < TAKT_S:
        return
    _zuletzt["zeit"] = jetzt
    projekte = set(an()) | {z["projekt"] for z in _zeilen() if z["stand"] in (AKTIV, SETZT, NACHRICHT, ANHALTEN)}
    if not projekte or not darf():
        return
    for projekt in sorted(projekte):
        try:
            abgleichen(repo, projekt, uhr=uhr)
        except (fs.Warten, codex_messen.MessFehler, ziele.ZielFehler, OSError, ValueError, subprocess.SubprocessError,
                projekt_folge.sqlite3.Error):
            continue      # keine privaten Texte, ein Projekt hält die anderen nicht auf


def status() -> dict[str, str]:
    """Ein Satz je eingeschaltetem Projekt, ohne den Zieltext."""
    ergebnis = {p: "Das Ziel wartet, bis der Chat ruht und das Programm frei ist." for p in an()}
    for z in _zeilen():      # die neueste Zeile gewinnt
        if z["projekt"] in ergebnis:
            ergebnis[z["projekt"]] = TEXTE.get(z["stand"], "").format(p=NAMEN.get(z["agent"], z["agent"])) + "."
    return ergebnis
