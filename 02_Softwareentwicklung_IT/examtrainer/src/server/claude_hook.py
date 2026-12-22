"""Eigener Claude-Code-Hook des ExamTrainers (#426) – stellt Nachrichten aus dem ExamTrainer-Postfach zu.

Regel: Abgehakt (`erledigt/`) wird eine Nachricht erst, NACHDEM sie über einen sichtbaren Kanal
ausgegeben wurde:
- SessionStart / UserPromptSubmit / PostToolUse: `hookSpecificOutput.additionalContext`
- Stop: `{"decision": "block", "reason": …}` – Claude arbeitet mit der Nachricht weiter
FileChanged (Wecksignal `wake.json`, asyncRewake) weckt nur einen ruhenden Chat (Exit 2 mit kurzem
Hinweis) und hakt NICHTS ab; die Nachricht selbst folgt spätestens beim Stop des geweckten Zugs.
CwdChanged meldet das Wecksignal neu an: Claude Code verwirft die `watchPaths` aus SessionStart, sobald
ein Shell-Befehl das Verzeichnis wechselt (#308).

Der Hook schreibt nie etwas anderes als sein JSON auf stdout und endet bei jedem Fehler still mit 0.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chat_bruecke as cb  # noqa: E402

MAX_EINGABE = 1_000_000
WECK_HINWEIS = (
    "ExamTrainer: Eine neue Nachricht aus dem ExamTrainer wartet. "
    "Sie wird dir gleich als Hook-Kontext zugestellt – bitte dann beantworten.\n"
)


def _gleich(a: str, b: Path) -> bool:
    return os.path.normcase(os.path.normpath(str(Path(a).resolve(strict=False)))) == os.path.normcase(
        os.path.normpath(str(b.resolve(strict=False)))
    )


def verarbeiten(roh: bytes) -> tuple[str, str, int]:
    """Liefert (stdout, stderr, exitcode)."""
    if len(roh) > MAX_EINGABE:
        return "", "", 0
    ereignis = json.loads(roh.decode("utf-8"))
    if not isinstance(ereignis, dict):
        return "", "", 0
    art = ereignis.get("hook_event_name")
    sitzung = ereignis.get("session_id")
    if not isinstance(sitzung, str) or cb.KENNUNG_MUSTER.fullmatch(sitzung) is None:
        return "", "", 0

    if art == "FileChanged":
        pfad = ereignis.get("file_path")
        if isinstance(pfad, str) and _gleich(pfad, cb.weckpfad(sitzung)) and cb.offene_nachrichten(sitzung):
            return "", WECK_HINWEIS, 2  # nur wecken, nicht abhaken
        return "", "", 0

    offen = cb.offene_nachrichten(sitzung)

    if art in ("SessionStart", "CwdChanged"):
        if cb.claude_thema(sitzung) is None:
            return "", "", 0
        weck = cb.weckpfad(sitzung)
        if not weck.exists():
            cb._atomar_schreiben(weck, json.dumps({"sitzung": sitzung, "registriert": True}))
        ausgabe: dict = {"hookEventName": art, "watchPaths": [str(weck.resolve(strict=False))]}
        if offen and art == "SessionStart":  # CwdChanged kennt kein additionalContext
            ausgabe["additionalContext"] = cb.formatieren(offen)
        text = json.dumps({"hookSpecificOutput": ausgabe}, ensure_ascii=False)
        return text, "", 0

    if not offen:
        return "", "", 0
    if art in ("UserPromptSubmit", "PostToolUse"):
        return json.dumps(
            {"hookSpecificOutput": {"hookEventName": art, "additionalContext": cb.formatieren(offen)}},
            ensure_ascii=False,
        ), "", 0
    if art == "Stop":
        return json.dumps({"decision": "block", "reason": cb.formatieren(offen)}, ensure_ascii=False), "", 0
    return "", "", 0


def melde_abholung(eintrag):
    import http.client
    import re
    port = eintrag.get("status_port")
    auftrag = eintrag.get("auftrag")
    if not isinstance(port, int) or not 1 <= port <= 65535 or not re.fullmatch(r"lw-[\w-]{12}", str(auftrag)):
        return
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.25)
    try:
        conn.request("POST", f"/api/fortschritt/{auftrag}/abgeholt")
        conn.getresponse().read()
    except (OSError, http.client.HTTPException):
        pass
    finally:
        conn.close()


def main() -> int:
    try:
        roh = sys.stdin.buffer.read(MAX_EINGABE + 1)
        stdout, stderr, code = verarbeiten(roh)
        if stdout:
            sys.stdout.buffer.write(stdout.encode("utf-8"))
            sys.stdout.flush()
            # Erst nach erfolgreicher Ausgabe abhaken.
            ereignis = json.loads(roh.decode("utf-8"))
            sitzung = ereignis.get("session_id")
            offen = cb.offene_nachrichten(sitzung)
            ausgegeben = [e for e in offen if str(e.get("id")) in stdout]
            cb.abhaken(sitzung, ausgegeben)
            for eintrag in ausgegeben:
                melde_abholung(eintrag)
        if stderr:
            sys.stderr.buffer.write(stderr.encode("utf-8"))
            sys.stderr.flush()
        return code
    except Exception:  # noqa: BLE001 - ein Hook darf den Chat nie blockieren
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
