"""Eigenständige Chat-Zustellung des ExamTrainers (#426) – nur Standardbibliothek.

Die Mechanik ist aus OrbitDesk (`master-schalter`) übernommen, aber KOPIERT statt importiert:
der ExamTrainer läuft ohne OrbitDesk-Code. Gelesen (nie geschrieben) wird nur die vorhandene
Chat-Zuordnung (`zuordnung.json`, `paare.json`) im OrbitDesk-Datenordner.

Claude-Zustellung (eigenes Postfach unter `~/.examtrainer/chat/claude/<sitzung>/`):
- `senden_claude` legt die Nachricht als `msg-*.json` ab und schreibt `wake.json` (Wecksignal).
- Der eigene Hook (`claude_hook.py`) gibt offene Nachrichten über `additionalContext`
  (SessionStart/UserPromptSubmit/PostToolUse) oder als Stop-`reason` aus und hakt sie ERST
  DANACH ab (`erledigt/`). Das Wecksignal (FileChanged) weckt nur und hakt nichts ab –
  so geht eine Nachricht nicht mehr verloren, wenn der Weckweg im Chat nicht sichtbar wird.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KENNUNG_MUSTER = re.compile(r"[A-Za-z0-9_-]{1,80}")
NULL_THREAD = "00000000-0000-0000-0000-000000000000"
ERLEDIGT = "erledigt"
WECKDATEI = "wake.json"
TIMEOUT_SEKUNDEN = 60
HARNESS_KANONISCH = {
    "antigravity": "agy", "agy": "agy", "gemini": "agy",
    "hermes": "hermes", "openrouter": "hermes", "deepseek": "hermes",
    "codex": "codex", "chatgpt": "codex",
    "claude": "claude", "claude-code": "claude", "anthropic": "claude",
}

Transport = Callable[[list[str], int], int]


# ---------------------------------------------------------------- Ordner

def orbitdesk_daten() -> Path:
    """OrbitDesk-Datenordner (nur lesend): `MASTER_SCHALTER_DATEN` oder `~/.master-schalter`."""
    eigen = os.environ.get("MASTER_SCHALTER_DATEN")
    return Path(eigen) if eigen else Path.home() / ".master-schalter"


def examtrainer_chat() -> Path:
    """Eigener Datenordner: `EXAMTRAINER_CHAT_DATEN` oder `~/.examtrainer/chat` (nicht unter AppData: MSIX)."""
    eigen = os.environ.get("EXAMTRAINER_CHAT_DATEN")
    return Path(eigen) if eigen else Path.home() / ".examtrainer" / "chat"


def _atomar_schreiben(pfad: Path, text: str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f".{pfad.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, pfad)


def claude_ordner(sitzung: str) -> Path:
    if not isinstance(sitzung, str) or KENNUNG_MUSTER.fullmatch(sitzung) is None:
        raise ValueError("Sitzungskennung unzulässig")
    basis = (examtrainer_chat() / "claude").resolve()
    ziel = (basis / sitzung).resolve()
    if not ziel.is_relative_to(basis):
        raise ValueError("Ungültiger Postfachpfad")
    return ziel


def weckpfad(sitzung: str) -> Path:
    return claude_ordner(sitzung) / WECKDATEI


# ---------------------------------------------------------------- Zuordnung (nur lesen)

def normalisiere_thema(thema: str | None) -> str:
    roh = (thema or "").strip().lower().replace("_", "-").replace(" ", "-")
    return re.sub(r"-+", "-", roh).strip("-")


def _json_lesen(pfad: Path) -> Any:
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def eigene_bindungen():
    pfad = examtrainer_chat() / "bindungen.json"
    if not pfad.exists():
        return None
    daten = _json_lesen(pfad)
    if not isinstance(daten, dict) or daten.get("sensibel") is not False:
        return {}
    return {k: v for k, v in daten.items() if k in {"claude", "codex", "hermes", "agy"}
            and isinstance(v, str) and KENNUNG_MUSTER.fullmatch(v) and v != NULL_THREAD and not v.startswith("-")}


def gebundene_sitzungen(thema: str, harness: str | None = None) -> list[tuple[str, str]]:
    """Alle `(harness, sitzung)` für ein Thema aus `zuordnung.json` (claude/hermes/agy) und `paare.json` (codex)."""
    norm = normalisiere_thema(thema)
    ziel = HARNESS_KANONISCH.get((harness or "").strip().lower()) if harness else None
    lokal = eigene_bindungen()
    if lokal is not None:
        return [(k, v) for k, v in lokal.items() if norm == "weiterbildung" and (not ziel or ziel == k)]
    treffer: list[tuple[str, str]] = []
    zuordnung = _json_lesen(orbitdesk_daten() / "zuordnung.json")
    if isinstance(zuordnung, dict):
        for schluessel, zthema in zuordnung.items():
            werkzeug, _, sitzung = str(schluessel).partition(":")
            w = HARNESS_KANONISCH.get(werkzeug.strip().lower(), werkzeug.strip().lower())
            if w == "codex" or not isinstance(zthema, str) or normalisiere_thema(zthema) != norm:
                continue  # für Codex gilt allein paare.json
            if ziel and w != ziel:
                continue
            if KENNUNG_MUSTER.fullmatch(sitzung) and (w, sitzung) not in treffer:
                treffer.append((w, sitzung))
    if ziel in (None, "codex"):
        paare = _json_lesen(orbitdesk_daten() / "paare.json")
        for p in paare if isinstance(paare, list) else []:
            if not isinstance(p, dict) or normalisiere_thema(p.get("thema")) != norm:
                continue
            thread = p.get("codex_thread")
            if isinstance(thread, str) and thread != NULL_THREAD and KENNUNG_MUSTER.fullmatch(thread):
                if ("codex", thread) not in treffer:
                    treffer.append(("codex", thread))
    return treffer


def gebundene_sitzung(thema: str, harness: str) -> tuple[str, str] | None:
    """Eindeutige Bindung oder None (fehlend oder mehrdeutig)."""
    treffer = gebundene_sitzungen(thema, harness)
    return treffer[0] if len(treffer) == 1 else None


def claude_thema(sitzung: str) -> str | None:
    """Thema, an das eine Claude-Sitzung gebunden ist (für den Hook)."""
    lokal = eigene_bindungen()
    if lokal is not None:
        return "weiterbildung" if lokal.get("claude") == sitzung else None
    zuordnung = _json_lesen(orbitdesk_daten() / "zuordnung.json")
    if not isinstance(zuordnung, dict):
        return None
    thema = zuordnung.get(f"claude:{sitzung}")
    return normalisiere_thema(thema) if isinstance(thema, str) and thema.strip() else None


# ---------------------------------------------------------------- Sender

def _ergebnis(ok: bool, status: str, meldung: str, nachricht_id: str = "") -> dict[str, Any]:
    return {"ok": ok, "status": status, "meldung": meldung, "nachricht_id": nachricht_id}


def _standard_transport(liste: list[str], timeout: int) -> int:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(liste, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=timeout, creationflags=flags).returncode


def codex_programm() -> str | None:
    """Neuestes `codex.exe` der Codex-App; `EXAMTRAINER_CODEX` hat Vorrang."""
    eigen = os.environ.get("EXAMTRAINER_CODEX")
    if eigen:
        return eigen
    basis = Path(os.environ.get("LOCALAPPDATA", "")) / "OpenAI" / "Codex" / "bin"
    try:
        treffer = sorted(basis.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    return str(treffer[0]) if treffer else None


def senden_codex(sitzung: str, text: str, *, transport: Transport | None = None) -> dict[str, Any]:
    exe = codex_programm()
    if not exe:
        return _ergebnis(False, "fehler", "Codex-Programm nicht gefunden.")
    lauf = transport or _standard_transport
    try:
        # `codex queue --resume` stellt nur über den lokalen Daemon zu; läuft keiner, kommt nur eine Warnung.
        if lauf([exe, "app-server", "daemon", "version"], 10) != 0:
            lauf([exe, "app-server", "daemon", "start"], 30)
        rc = lauf([exe, "queue", "--thread", sitzung, "--message", text, "--resume"], TIMEOUT_SEKUNDEN)
    except Exception as fehler:  # noqa: BLE001 - klare Meldung statt Absturz
        return _ergebnis(False, "fehler", f"Codex-Zustellung fehlgeschlagen ({type(fehler).__name__}).")
    if rc == 0:
        return _ergebnis(True, "eingereiht", "Nachricht für Codex eingereiht.")
    return _ergebnis(False, "fehler", f"Codex-Queue lieferte Exit {rc}.")


def hermes_programm() -> str | None:
    eigen = os.environ.get("EXAMTRAINER_HERMES")
    if eigen:
        return eigen
    for name in ("hermes.exe", "hermes"):
        kandidat = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / "bin" / name
        if kandidat.is_file():
            return str(kandidat)
    from shutil import which
    return which("hermes")


def senden_hermes(sitzung: str, text: str, *, starter: Callable[[list[str]], None] | None = None) -> dict[str, Any]:
    exe = hermes_programm()
    if not exe:
        return _ergebnis(False, "fehler", "Hermes-Programm nicht gefunden.")
    befehl = [exe, "chat", "--resume", sitzung, "-q", text]
    try:
        (starter or _hermes_abgekoppelt)(befehl)
    except Exception as fehler:  # noqa: BLE001
        return _ergebnis(False, "fehler", f"Hermes-Auftrag konnte nicht gestartet werden ({type(fehler).__name__}).")
    return _ergebnis(True, "eingereiht", "Hermes-Auftrag gestartet; die Antwort entsteht im Zielchat.")


def _hermes_abgekoppelt(befehl: list[str]) -> None:
    log = examtrainer_chat() / "hermes-auftraege.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    zusatz: dict[str, Any] = {}
    if os.name == "nt":
        # Kein DETACHED_PROCESS: das hebt CREATE_NO_WINDOW auf, und Windows oeffnet
        # fuer das Konsolenprogramm ein neues, sichtbares Fenster. CREATE_NO_WINDOW
        # allein gibt dem Kind eine versteckte Konsole.
        zusatz["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        zusatz["start_new_session"] = True
    with open(log, "ab") as ausgabe:
        subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=ausgabe, stderr=ausgabe,  # noqa: S603
                         close_fds=True, **zusatz)


def senden_claude(sitzung: str, thema: str, text: str) -> dict[str, Any]:
    """Legt die Nachricht ins eigene Postfach und löst das Wecksignal aus."""
    ordner = claude_ordner(sitzung)
    nid = "msg-" + uuid.uuid4().hex[:12]
    jetzt = datetime.now(timezone.utc).isoformat(timespec="seconds")
    eintrag = {"art": "examtrainer", "id": nid, "thema": thema, "sitzung_id": sitzung, "nachricht": text, "zeit": jetzt}
    status = re.search(r"\nExamTrainer-Status: Melde den Beginn sofort mit curl -s -X POST http://127\.0\.0\.1:(\d{1,5})/api/fortschritt/(lw-[\w-]{12})/arbeitet\n[^\n]+\Z", text)
    if status:
        eintrag["status_port"] = int(status[1])
        eintrag["auftrag"] = status[2]
    _atomar_schreiben(ordner / f"{nid}.json", json.dumps(eintrag, ensure_ascii=False, indent=2))
    _atomar_schreiben(ordner / WECKDATEI, json.dumps({"sitzung": sitzung, "zeit": jetzt}, separators=(",", ":")))
    return _ergebnis(True, "eingereiht",
                     "Für Claude eingereiht; erscheint mit der nächsten Aktivität im Chat (Wecksignal ausgelöst).", nid)


# ---------------------------------------------------------------- Postfach (Claude)

def offene_nachrichten(sitzung: str) -> list[dict[str, Any]]:
    """Offene Nachrichten (ältere zuerst), ohne sie zu verschieben."""
    try:
        ordner = claude_ordner(sitzung)
    except ValueError:
        return []
    treffer = []
    for datei in sorted(ordner.glob("msg-*.json")):
        roh = _json_lesen(datei)
        if isinstance(roh, dict) and roh.get("sitzung_id") == sitzung and str(roh.get("nachricht") or "").strip():
            roh.setdefault("id", datei.stem)
            treffer.append(roh)
    return sorted(treffer, key=lambda e: str(e.get("zeit") or ""))


def abhaken(sitzung: str, eintraege: list[dict[str, Any]]) -> int:
    """Verschiebt AUSGEGEBENE Nachrichten nach `erledigt/` (Aufruf erst nach der Ausgabe)."""
    try:
        ordner = claude_ordner(sitzung)
    except ValueError:
        return 0
    ziel = ordner / ERLEDIGT
    ziel.mkdir(parents=True, exist_ok=True)
    n = 0
    for e in eintraege:
        nid = str(e.get("id") or "")
        quelle = ordner / f"{nid}.json"
        if KENNUNG_MUSTER.fullmatch(nid) and quelle.is_file():
            try:
                os.replace(quelle, ziel / quelle.name)
                n += 1
            except OSError:
                continue
    return n


def formatieren(eintraege: list[dict[str, Any]]) -> str:
    teile = []
    for e in eintraege:
        kopf = f"ExamTrainer-Nachricht ({e.get('thema') or 'weiterbildung'}, {e.get('id')}):"
        teile.append(f"{kopf}\n{str(e.get('nachricht') or '').strip()}")
    return "\n\n".join(teile)

def senden_agy(sitzung: str, text: str, *, transport: Transport | None = None):
    """Optionaler direkter Aufruf bei bereits eingerichteter Agent-API-Umgebung."""
    exe = Path(os.environ.get("EXAMTRAINER_AGY_SERVER", ""))
    if not exe.is_absolute() or exe.name.lower() not in ("language_server.exe", "language_server") or not exe.is_file():
        return _ergebnis(False, "fehler", "Antigravity: EXAMTRAINER_AGY_SERVER ist nicht eingerichtet.")
    lauf = transport or _standard_transport
    status = lauf([str(exe), "agentapi", "send-message", sitzung, text], TIMEOUT_SEKUNDEN)
    if status != 0:
        return _ergebnis(False, "fehler", "Antigravity: Übergabe nicht bestätigt.")
    return _ergebnis(True, "eingereiht", "An Antigravity übergeben. Arbeitsbeginn noch unbestätigt.")
