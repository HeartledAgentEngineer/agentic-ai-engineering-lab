"""#583: Nur belegte Chats in PC-Fenstern, ohne freien Befehl oder Auftrag."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import auftrag_chat, chat_inspektor, fortsetzen, leitwarte_bindung as lb, leitwarte_daten as ld, modelle, terminal_backend as tb

_SPERRE = threading.Lock()
_NAMEN = {"claude": "claude", "claude code": "claude", "codex": "codex",
          "antigravity": "agy", "agy": "agy", "hermes": "hermes"}
_FELDER = ("thema", "issue", "branch", "worktree")


class Halt(Exception):
    """Nur feste, für die Anzeige geeignete Gründe."""


def _programm(h: str) -> list[str]:
    if h == "codex":
        try:
            return [tb._codex_exe()]
        except tb.TerminalFehler:
            return []
    if h == "claude":
        return list(modelle.claude_programm() or ())
    pfad = shutil.which(h + ".exe", path=os.environ.get("PATH", ""))
    return [pfad] if pfad and os.path.isabs(pfad) else []


@dataclass(frozen=True)
class Ziel:
    programm: str
    sitzung: str = field(repr=False)
    ordner: str = field(repr=False)

    def marke(self) -> str:
        return "OrbitDesk-" + hashlib.sha256(f"{self.programm}:{self.sitzung}".encode()).hexdigest()

    def befehl(self) -> list[str]:
        exe = _programm(self.programm)
        if not exe:
            raise Halt("Programm fehlt")
        flag = ["--conversation"] if self.programm == "agy" else tb.RESUME_ARGUMENTE[self.programm]
        return [*exe, *flag, self.sitzung]


def ziel(thema, platz, baeume):
    if chat_inspektor.ist_sensibles_thema(thema):
        raise Halt("Projekt gesperrt")
    nr, zweig, ordner = (platz.get(k) for k in ("issue", "branch", "worktree"))
    if (platz.get("thema") != thema or type(nr) is not int or nr <= 0 or not ordner
            or not zweig or not zweig.endswith(f"-{nr}") or platz.get("nur_anzeige")
            or platz.get("quelle") or platz.get("status") not in ("aktiv", "unbekannt")):
        raise Halt("Auftrag nicht eindeutig")
    lokal = [w for w in baeume if w.get("name") == ordner]
    if (len(lokal) != 1 or lokal[0].get("branch") != zweig or lokal[0].get("gesperrt")
            or lb.projekt(lokal[0].get("projekt")) != thema or not lokal[0].get("pfad") or not Path(lokal[0]["pfad"]).is_dir()):
        raise Halt("Arbeitsbaum geändert oder gesperrt")
    signal = platz if platz["status"] == "aktiv" else platz.get("zuletzt") or {}
    if signal is not platz and (not signal.get("zeit") or any(signal.get(k) for k in ("quelle", "uebernommen", "gestartet"))):
        raise Halt("keine letzte Arbeit an diesem Auftrag belegt")
    h = _NAMEN.get(str(signal.get("harness")).lower())
    if not h:
        raise Halt("kein ausführendes Programm belegt")
    zu = platz.get("zugeordnet") or {}
    if zu and _NAMEN.get(str(zu.get("harness")).lower()) == h and (zu.get("aktiv") or signal is not platz):
        eintrag = auftrag_chat.laden().get(thema) or {}
        if (not zu.get("id") or zu["id"] != eintrag.get("id") or zu.get("harness") != eintrag.get("harness")
                or any(platz[k] != eintrag.get(k) for k in _FELDER)):
            raise Halt("Chatzuordnung geändert")
        sid = eintrag.get("sitzung")
    else:
        chat = chat_inspektor.gebundene_sitzung(thema, harness=h)
        sid = chat[1] if chat and chat[0] == h else None
    if (not sid or not tb._SITZUNGS_ID.fullmatch(sid) or sid.lower() in ("latest", "last", "auto")
            or (h == "codex" and not re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", sid, re.I))):
        raise Halt("keine eindeutige Sitzung")
    return Ziel(h, sid, lokal[0]["pfad"])


def raster(n, flaeche):
    """Nutzbare Fläche ohne Taskleiste, auch bei negativen Bildschirmkoordinaten."""
    links, oben, rechts, unten = flaeche
    breite, hoehe = rechts - links, unten - oben
    spalten = 1 if n == 1 else max(2, (n + 1) // 2)
    reihen = 1 if n <= 2 else 2
    if not 1 <= n <= 8 or breite < spalten or hoehe < reihen:
        raise ValueError("Keine passende Arbeitsfläche")
    felder = []
    for i in range(n):
        y, x = divmod(i, spalten)
        x0, y0 = x * breite // spalten, y * hoehe // reihen
        felder.append((links + x0, oben + y0, (x + 1) * breite // spalten - x0, (y + 1) * hoehe // reihen - y0))
    return felder


def oeffnen(body, board):
    gruppe = body == {"alle": True} and body["alle"] is True
    plaetze = board.get("belegungen") or {}
    if not gruppe:
        if not isinstance(body, dict) or set(body) != set(_FELDER) or type(body.get("issue")) is not int:
            raise Halt("Ungültige Auswahl")
        name = body["thema"]
        if not isinstance(name, str) or name not in plaetze or any(plaetze[name].get(k) != body[k] for k in _FELDER):
            raise Halt("Auftrag hat gewechselt")
        plaetze = {name: plaetze[name]}
    if not plaetze:
        return "Keine belegten Projekte."
    if board.get("stand_alter_s") is None or fortsetzen.board_sperre(board):
        return "Alle übersprungen – Stand veraltet oder unvollständig. Bitte aktualisieren."
    gelandet = {p.get("branch") for p in board.get("gelandet") or []}
    baeume = ld.worktrees_lesen(ld.repo_wurzel(), lokal=True)
    meldungen, ziele, gesehen = {}, {}, set()
    for name, platz in plaetze.items():
        try:
            if platz.get("branch") in gelandet:
                raise Halt("bereits gelandet")
            z = ziel(name, platz, baeume)
            if z.marke() in gesehen:
                raise Halt("Sitzung bereits berücksichtigt")
            if len(ziele) >= 8:
                raise Halt("maximal acht Fenster")
            gesehen.add(z.marke())
            ziele[name] = z
        except Halt as e:
            meldungen[name] = f"übersprungen – {e}"
    if ziele:
        meldungen.update(zip(ziele, _anzeigen(list(ziele.values()), gruppe), strict=True))
    return "\n".join(f"{n} · {m}" for n, m in meldungen.items())


def _anzeigen(ziele, gruppe):
    from . import pc_fenster
    return pc_fenster.anzeigen(ziele, gruppe)
