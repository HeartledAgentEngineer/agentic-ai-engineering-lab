"""Gespraeche mit Claude Code, Codex, Antigravity und Hermes am PC fuers Archiv zusammenstellen (Issue #653).

Liest die lokalen Verlaeufe nur und behaelt, was im Chat zu sehen war: alle Eingaben des Nutzers, auch mitten in
einer Antwort, alle Texte des Agenten samt Zwischenmeldungen, vorgelegte Plaene sowie Rueckfragen mit der
gewaehlten Antwort. So bleibt nachvollziehbar, wie eine Entscheidung zustande kam. Gedankengaenge und
Werkzeugausgaben bleiben draussen, ebenso Systemtexte, Unteragenten, Zeitplan-Laeufe und reine Prueflaeufe.
Zugangsdaten werden vor dem Speichern ersetzt. Kein Netz, kein Sprachmodell.

Ohne ``--schreiben`` ein Probelauf. Ausgabe nur Zahlen, nie Titel, Text oder Pfad.

    python tools/archiv/agentenverlaeufe_lesen.py                 # Probelauf
    python tools/archiv/agentenverlaeufe_lesen.py --schreiben     # Paket unter ~/agent_uebergabe ablegen

Exit: 0 = fertig, 1 = Fehler beim Schreiben, 2 = Aufruf- oder Schutzfehler, 3 = keine Verlaeufe gefunden.
"""
import argparse
import collections
import gzip
import json
import os
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

PAKET = "agentenverlaeufe.jsonl.gz"
MAX_TEXT = 6000
HERMES_CHATS = ("cli", "desktop", "gui", "local", "telegram")      # ohne Zeitplan, Unteragenten, Einzellaeufe
ERSATZ = "[Zugangsdaten entfernt]"

_WERT = r"""(\\?"[^"\n]{3,}"|\\?'[^'\n]{3,}'|[^\s"',;]{%d,})"""

_GEHEIM = [re.compile(m) for m in (
    r"(?s)-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
    r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}",
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}|hf_[A-Za-z0-9]{16,})",
    r"\bAIza[A-Za-z0-9_-]{30,}",
    r"\bA(?:KIA|SIA)[A-Z0-9]{16}\b",
    r"\bxox[a-z]-[A-Za-z0-9-]{10,}",
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]*)?",
    r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,}",                      # Telegram-Bot
    r"\b(?:[0-9a-fA-F]{4}[\s-]+){15}[0-9a-fA-F]{4}\b",          # WhatsApp-Schluessel in Vierergruppen
    r"\b[0-9a-fA-F]{40,}\b",
)]
# Jeweils: Gruppe 1 bleibt stehen, der Rest wird ersetzt.
_NACH_NAME = [re.compile(m) for m in (
    r"(?i)(\bauthorization\\?[\"']?\s*[:=]\s*\\?[\"']?(?:\w+\s+)?)[^\s\"'\\]{6,}",
    r"(?i)(\b(?:bearer|basic)\s+)[A-Za-z0-9._~+/=-]{12,}",
    r"(\b\w{2,12}://)[^\s/:@]{0,200}:[^\s/@]{1,200}(?=@)",
    r"(?i)((?<![\w-])--?(?:u|user|[\w-]{0,30}(?:pass|passwor[dt]|token|secret|key|pin))\s+)" + _WERT % 6,
    r"(?i)((?<![\w-])[\w-]{0,40}(?:passwor[dt]|passwd|pwd|kennwort|secret|token|api[_-]?key|schl(?:ue|ü)ssel)\w{0,20}"
    r"\\?[\"']?\s*(?::=|=|:)\s*)" + _WERT % 6,
    r"(?i)((?<![\w-])[\w-]{1,40}key\\?[\"']?\s*(?::=|=|:)\s*)" + _WERT % 8,
    r"(?i)(\bpin\\?[\"']?\s*(?:[:=]|ist|lautet)?\s*\\?[\"']?)\d{4,8}\b",
)]

_HINWEISE = re.compile(r"<(system-reminder|local-command-[a-z]+|command-[a-z]+|ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)>"
                       r".*?</\1>", re.S)
_KEINE_EINGABE = re.compile(
    r"\s*(?:<(?:task-notification|environment_context|permissions|user_instructions|turn_aborted|side-sessions-event|"
    r"ci-monitor-event|cross-session-message|subagent_notification|skill|INSTRUCTIONS)\b|# AGENTS\.md instructions|"
    r"This session is being continued from|\[Request interrupted|\[SYSTEM NOTIFICATION)")
_PRUEFLAUF = re.compile(r"(?i)unabh(?:ae|ä)ngiger?\s+(?:\w+\s+)?pr(?:ue|ü)fer|^\s*Nachpr(?:ue|ü)fung")


def bereinigen(text: str) -> Tuple[str, int]:
    """Text ohne Zugangsdaten und die Zahl der Ersetzungen. Im Zweifel wird zu viel ersetzt."""
    text = text.encode("utf-8", "replace").decode("utf-8")       # halbe Emojis liessen sich nicht speichern
    anzahl = 0
    for muster in _GEHEIM:
        text, n = muster.subn(ERSATZ, text)
        anzahl += n

    def wert(t: "re.Match[str]") -> str:
        nonlocal anzahl
        if ERSATZ[:13] in t.group(0):
            return t.group(0)
        anzahl += 1
        return t.group(1) + ERSATZ
    for muster in _NACH_NAME:
        text = muster.sub(wert, text)
    return text, anzahl


def _zeilen(pfad: Path, vorfilter: Callable[[bytes], bool]) -> Iterator[Dict[str, Any]]:
    """Gueltige JSON-Objekte; eine halb geschriebene letzte Zeile ist kein Fehler.

    Die Ordner sind mehrere Gigabyte gross, fast alles davon Werkzeugausgaben. ``vorfilter`` verwirft sie
    am rohen Text, bevor die Zeile teuer zerlegt wird.
    """
    with open(pfad, "rb") as datei:
        for zeile in datei:
            if not vorfilter(zeile):
                continue
            try:
                wert = json.loads(zeile.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(wert, dict):
                yield wert


def _art(name: str) -> Callable[[bytes], bool]:
    eng, weit = f'"type":"{name}"'.encode(), f'"type": "{name}"'.encode()
    return lambda zeile: eng in zeile or weit in zeile


_ist_nutzer, _ist_antwort, _ist_titel, _ist_text = map(_art, ("user", "assistant", "custom-title", "text"))
_ist_werkzeug, _ist_nachricht, _ist_kopf = map(_art, ("tool_result", "message", "session_meta"))


def _claude_zeile(zeile: bytes) -> bool:
    if b'"queued_command"' in zeile:
        return True
    if _ist_antwort(zeile):
        return _ist_text(zeile) or b'"ExitPlanMode"' in zeile
    if _ist_nutzer(zeile):
        return not _ist_werkzeug(zeile) or (b'"answers"' in zeile and b'"questions"' in zeile)
    return _ist_titel(zeile)


def _textteile(inhalt: Any, arten: Tuple[str, ...]) -> str:
    if isinstance(inhalt, str):
        return inhalt
    if not isinstance(inhalt, list):
        return ""
    return "\n".join(t["text"] for t in inhalt
                     if isinstance(t, dict) and t.get("type") in arten and isinstance(t.get("text"), str))


def projekt_aus_ordner(ordner: Any) -> str:
    """Kurzer Projektname statt Pfad: ``wt-personal-ai`` wird ``personal-ai``."""
    teile = [t for t in re.split(r"[\\/]+", str(ordner or "")) if t]
    for teil in teile:
        if teil.startswith("wt-") and len(teil) > 3:
            return teil[3:]
    for teil, danach in zip(teile, teile[1:]):
        if re.match(r"0\d_", teil):
            return danach
    return "workspace" if "workspace" in str(ordner or "").lower() else "unbekannt"


def _auswahl(ergebnis: Any) -> List[Tuple[str, str]]:
    """Rueckfrage mit Optionen und die Wahl des Nutzers, denn dort fallen die Entscheidungen."""
    if not isinstance(ergebnis, dict) or not isinstance(ergebnis.get("answers"), dict):
        return []
    teile = []
    for f in ergebnis.get("questions") or []:
        antwort = ergebnis["answers"].get(f.get("question")) if isinstance(f, dict) else None
        if not antwort:
            continue
        optionen = [f"- {o.get('label')}: {o.get('description') or ''}" for o in f.get("options") or []
                    if isinstance(o, dict)]
        teile.append(("assistant", "\n".join([f"Frage: {f['question']}", *optionen])))
        teile.append(("user", "Entscheidung: " + (", ".join(map(str, antwort)) if isinstance(antwort, list)
                                                  else str(antwort))))
    return teile


def _claude(pfad: Path, gesehen: Set[str]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"nachrichten": [], "titel": "", "ordner": ""}
    for z in _zeilen(pfad, _claude_zeile):
        if z.get("type") == "custom-title":
            s["titel"] = str(z.get("customTitle") or "")
        anhang = z.get("attachment")
        if isinstance(anhang, dict):     # Eingabe, waehrend der Agent noch arbeitete
            herkunft = anhang.get("origin")
            mensch = isinstance(herkunft, dict) and herkunft.get("kind") == "human"
            if mensch and anhang.get("type") == "queued_command" and not z.get("isSidechain") \
                    and z.get("uuid") not in gesehen:
                gesehen.add(z.get("uuid"))
                s["nachrichten"].append(("user", z.get("timestamp"), _textteile(anhang.get("prompt"), ("text",))))
            continue
        if z.get("type") not in ("user", "assistant") or z.get("isSidechain") or z.get("isMeta") \
                or z.get("isCompactSummary") or not isinstance(z.get("message"), dict):
            continue
        s["ordner"] = s["ordner"] or z.get("cwd") or ""
        kennung = z.get("uuid")
        if kennung in gesehen:           # abgezweigte Sitzungen tragen den alten Verlauf noch einmal
            continue
        if kennung:
            gesehen.add(kennung)
        inhalt = z["message"].get("content")
        s["nachrichten"].append((z["type"], z.get("timestamp"), _textteile(inhalt, ("text",))))
        for t in inhalt if isinstance(inhalt, list) else []:
            if isinstance(t, dict) and t.get("name") == "ExitPlanMode" and isinstance(t.get("input"), dict):
                s["nachrichten"].append(("assistant", z.get("timestamp"), "Plan: " + str(t["input"].get("plan") or "")))
        s["nachrichten"] += [(rolle, z.get("timestamp"), text) for rolle, text in _auswahl(z.get("toolUseResult"))]
    return s


def _codex(pfad: Path, gesehen: Set[str]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"nachrichten": [], "titel": "", "ordner": ""}
    for z in _zeilen(pfad, lambda b: _ist_nachricht(b) or _ist_kopf(b)):
        p = z.get("payload")
        if not isinstance(p, dict):
            continue
        if z.get("type") == "session_meta":
            if isinstance(p.get("source"), dict) or p.get("source") == "exec":
                return {"nachrichten": [], "titel": "", "ordner": ""}     # Unteragent oder Lauf ohne Nutzer
            s["ordner"] = s["ordner"] or p.get("cwd") or ""
        elif z.get("type") == "response_item" and p.get("type") == "message" and p.get("role") in ("user", "assistant"):
            text = _textteile(p.get("content"), ("input_text", "output_text"))
            s["nachrichten"].append((p["role"], z.get("timestamp"), text))
    return s


def _antigravity(pfad: Path, gesehen: Set[str]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"nachrichten": [], "titel": "", "ordner": ""}
    for z in _zeilen(pfad, lambda b: b"USER_INPUT" in b or b"PLANNER_RESPONSE" in b):
        text = z.get("content") if isinstance(z.get("content"), str) else ""
        if z.get("type") == "USER_INPUT" and z.get("source") == "USER_EXPLICIT":
            innen = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", text, re.S)
            s["nachrichten"].append(("user", z.get("created_at"), innen.group(1) if innen else text))
        elif z.get("type") == "PLANNER_RESPONSE" and z.get("status") == "DONE":
            s["nachrichten"].append(("assistant", z.get("created_at"), text))
    return s


def _hermes(pfad: Path, gesehen: Set[str]) -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Alle Chats aus der Hermes-Datenbank, nur lesend geoeffnet.

    Zurueckgenommene Nachrichten (weder aktiv noch durchs Komprimieren abgeloest) und Zusammenfassungen fehlen.
    """
    with closing(sqlite3.connect(f"{pfad.resolve().as_uri()}?mode=ro", uri=True, timeout=10)) as con:
        marken = ",".join("?" * len(HERMES_CHATS))
        sitzungen = con.execute(f"SELECT id, title, cwd FROM sessions WHERE source IN ({marken}) "
                                "AND NOT coalesce(hidden, 0) ORDER BY started_at, id", HERMES_CHATS).fetchall()
        for kennung, titel, ordner in sitzungen:
            s: Dict[str, Any] = {"nachrichten": [], "titel": titel or "", "ordner": ordner or ""}
            for rolle, zeit, text in con.execute(
                    "SELECT role, timestamp, content FROM messages WHERE session_id = ? AND role IN ('user', 'assistant') "
                    "AND (active = 1 OR compacted = 1) AND NOT coalesce(_compressed_summary, 0) "
                    "AND (display_kind IS NULL OR display_kind = 'steer') ORDER BY timestamp, id", (kennung,)):
                schluessel = f"{rolle}|{zeit}|{text}"
                if not isinstance(text, str) or text.startswith("\x00") or schluessel in gesehen:
                    continue             # fortgesetzte Chats tragen alte Nachrichten noch einmal
                gesehen.add(schluessel)
                s["nachrichten"].append((rolle, _iso(zeit), text))
            yield str(kennung), s


def _iso(sekunden: Any) -> str:
    try:
        return datetime.fromtimestamp(float(sekunden), timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def sichtbar(roh: List[Tuple[str, Any, str]]) -> List[Dict[str, str]]:
    """Gespraech ohne Hinweise des Programms; beginnt mit der ersten Eingabe des Nutzers."""
    fertig: List[Dict[str, str]] = []
    for rolle, zeit, text in roh:
        text = _HINWEISE.sub("", text).strip()
        try:
            datetime.fromisoformat(str(zeit).replace("Z", "+00:00"))
        except ValueError:
            continue
        if not text or (rolle == "user" and _KEINE_EINGABE.match(text)) or (rolle == "assistant" and not fertig):
            continue
        fertig.append({"rolle": rolle, "zeit": str(zeit), "text": text})
    return fertig


def quellen(heim: Path) -> Iterator[Tuple[str, str, Path, Any]]:
    """(Programm, Sitzungskennung, Datei, Leser). Bei Hermes stecken alle Sitzungen in einer Datei."""
    for p in sorted((heim / ".claude" / "projects").glob("*/*.jsonl")):
        yield "claude-code", p.stem, p, _claude
    for ordner in ("sessions", "archived_sessions"):
        for p in sorted((heim / ".codex" / ordner).rglob("*.jsonl")):
            yield "codex", p.stem, p, _codex
    for ordner in ("antigravity", "antigravity-cli"):
        for p in sorted((heim / ".gemini" / ordner / "brain").glob("*/.system_generated/logs/transcript.jsonl")):
            yield "antigravity", p.parents[2].name, p, _antigravity
    for p in (heim / "AppData" / "Local" / "hermes" / "state.db", heim / ".hermes" / "state.db"):
        if p.is_file():
            yield "hermes", "", p, _hermes


def _sitzungen(heim: Path, zahlen: Dict[str, collections.Counter]) -> Iterator[Tuple[str, str, Dict[str, Any]]]:
    gesehen: Set[str] = set()
    for programm, kennung, pfad, leser in quellen(heim):
        z = zahlen.setdefault(programm, collections.Counter())
        z["dateien"] += 1
        try:
            if leser is _hermes:
                for nr, roh in _hermes(pfad, gesehen):
                    yield programm, nr, roh
            else:
                yield programm, kennung, leser(pfad, gesehen)
        except (OSError, sqlite3.Error):
            z["unlesbar"] += 1


def sammeln(heim: Path) -> Tuple[List[Dict[str, Any]], Dict[str, collections.Counter]]:
    zahlen: Dict[str, collections.Counter] = {}
    sitzungen = []
    for programm, kennung, roh in _sitzungen(heim, zahlen):
        z = zahlen[programm]
        nachrichten = sichtbar(roh["nachrichten"])
        if not nachrichten:
            continue
        if _PRUEFLAUF.search(nachrichten[0]["text"][:400]):
            z["prueflaeufe"] += 1
            continue
        # Erst bereinigen, dann kuerzen: Ein abgeschnittener Schluessel wuerde nicht mehr erkannt.
        titel = " ".join(bereinigen(roh["titel"] or nachrichten[0]["text"])[0].split())[:80]
        for n in nachrichten:
            n["text"], ersetzt = bereinigen(n["text"])
            n["text"] = n["text"][:MAX_TEXT]
            z["ersetzt"] += ersetzt
            z["zeichen"] += len(n["text"])
        z["sitzungen"] += 1
        z["nachrichten"] += len(nachrichten)
        sitzungen.append({"id": f"{programm}:{kennung}", "programm": programm, "titel": titel,
                          "projekt": projekt_aus_ordner(roh["ordner"]), "nachrichten": nachrichten})
    return sitzungen, zahlen


def _im_repo(ordner: Path) -> bool:
    return any((o / ".git").exists() for o in (ordner, *ordner.parents))


def _speichern(ziel: Path, sitzungen: List[Dict[str, Any]]) -> None:
    ziel.mkdir(parents=True, exist_ok=True)
    fd, vorlaeufig = tempfile.mkstemp(dir=ziel, prefix=".verlaeufe-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as datei, gzip.GzipFile("", "wb", fileobj=datei, mtime=0) as paket:
            for s in sitzungen:          # ohne Zeitstempel: gleicher Inhalt ergibt dieselbe Datei
                paket.write((json.dumps(s, ensure_ascii=False) + "\n").encode("utf-8"))
        os.replace(vorlaeufig, ziel / PAKET)
    except BaseException:
        try:
            os.unlink(vorlaeufig)        # nur die eigene unfertige Datei
        except OSError:
            pass
        raise


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Agentenverlaeufe am PC fuers Archiv zusammenstellen.")
    p.add_argument("--schreiben", action="store_true", help="Paket ablegen (sonst Probelauf)")
    p.add_argument("--ziel", type=Path, default=Path.home() / "agent_uebergabe")
    p.add_argument("--heim", type=Path, default=Path.home(), help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if _im_repo(args.ziel.expanduser().resolve()):
        print("Zielordner liegt in einem Git-Projekt - nichts geschrieben", file=sys.stderr)
        return 2
    sitzungen, zahlen = sammeln(args.heim)
    if not sitzungen:
        print("Keine Verlaeufe gefunden")
        return 3
    for programm, z in zahlen.items():
        print(f"{programm}: {z['sitzungen']} Sitzungen, {z['nachrichten']} Nachrichten, {z['zeichen']} Zeichen, "
              f"{z['ersetzt']} Zugangsdaten ersetzt, {z['prueflaeufe']} Prueflaeufe uebersprungen, "
              f"{z['unlesbar']} von {z['dateien']} Dateien unlesbar")
    if not args.schreiben:
        print("Probelauf, nichts gespeichert. Speichern mit --schreiben")
        return 0
    try:
        _speichern(args.ziel.expanduser(), sitzungen)
    except OSError:
        print("Paket konnte nicht gespeichert werden", file=sys.stderr)
        return 1
    print("gespeichert")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
