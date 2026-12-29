"""Nach einem Wechsel schreibt nur noch das neue Programm (#827).

Löst OrbitDesk einen Chat beim Limit ab, merkt es sich dessen Kennung in `abgeloest/<kennung>`. Der abgelöste Claude-Chat erfährt es einmal
beim nächsten Werkzeugaufruf, und `.githooks/pre-commit` hält seine Commits im Arbeitsordner an. Beides gilt nur, solange laut Besitzdatei
ein anderes Programm zuständig ist. Kommt der Besitz zurück, ist der Vermerk ohne Wirkung. Der Hook liest die Zeilen der Reihe nach:
Programm, Besitzdatei, Name des Arbeitsordners.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import besitz, signale

PROGRAMME = {besitz.CLAUDE: "Claude Code", besitz.CODEX: "Codex", besitz.AGY: "Antigravity", besitz.HERMES: "Hermes"}
FREMDE_KENNUNGEN = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")
_KENNUNG = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]{0,99}")
_SCHREIBT = re.compile(r"\s(?:commit|push|merge|rebase|cherry-pick|am|receive-pack|send-pack)(?:\s|$)")
GIT_HOECHSTENS_S = 600.0      # ein hängender Git-Prozess hält den Wechsel nicht für immer auf


def _datei(kennung: str) -> Path | None:
    return signale.daten_ordner() / "abgeloest" / kennung if _KENNUNG.fullmatch(kennung) else None


def merken(programm: str, kennung: str, master: Path, ordner: str) -> None:
    """Fehler halten den Wechsel nicht auf: Dann fehlt nur der zusätzliche Schutz."""
    datei = _datei(kennung)
    if datei is None:
        return
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        signale._atomar_schreiben(datei, "\n".join((programm, master.as_posix(), ordner)) + "\n")
        datei.with_name(datei.name + ".gesagt").unlink(missing_ok=True)
    except OSError:
        pass


def hinweis(kennung: str) -> str:
    """Einmal je Wechsel, und nur solange wirklich ein anderes Programm zuständig ist."""
    datei = _datei(kennung)
    if datei is None or not datei.is_file():
        return ""
    programm, master = datei.read_text(encoding="utf-8").splitlines()[:2]
    neu = besitz.besitzer(besitz.lesen(Path(master)))
    if neu == programm or neu not in PROGRAMME:
        return ""
    try:
        datei.with_name(datei.name + ".gesagt").touch(exist_ok=False)
    except FileExistsError:
        return ""
    return (f"OrbitDesk: Dein Limit war erreicht, dieses Projekt führt jetzt {PROGRAMME[neu]}. Schreib nichts mehr im Arbeitsordner, auch keinen "
            "Commit und keinen Push, und beende deine laufenden Hintergrundaufgaben dafür. Nichts verwerfen: Offene Änderungen bleiben liegen, "
            "das neue Programm arbeitet damit weiter. Steht in der Besitzdatei später wieder dein Programm, gilt das nicht mehr.")


def git_schreibt(jetzt: float | None = None) -> bool:
    """Läuft gerade ein Commit oder Push? Zu welchem Ordner er gehört, ist nicht sichtbar, deshalb zählt jeder. Es kostet nur einen Takt."""
    if os.name != "nt":
        return False
    from . import hook_reste
    jetzt = time.time() if jetzt is None else jetzt
    try:
        k = hook_reste._api()
        for pid, (_, name) in hook_reste._liste(k).items():
            if name != "git.exe":
                continue
            with hook_reste._offen(k, pid, 0x1000) as h:
                zeiten = hook_reste._zeiten(k, h) if h else None
                if zeiten and jetzt - zeiten[0] < GIT_HOECHSTENS_S and _SCHREIBT.search(hook_reste._befehl(h)):
                    return True
    except Exception:  # noqa: BLE001 - nicht prüfbar: wie bisher entscheiden die anderen Belege
        pass
    return False


def umgebung_saeubern() -> None:
    """Startet ein Agent OrbitDesk neu, erben sonst alle von OrbitDesk gestarteten Programme dessen Chatkennung."""
    for name in FREMDE_KENNUNGEN:
        os.environ.pop(name, None)
