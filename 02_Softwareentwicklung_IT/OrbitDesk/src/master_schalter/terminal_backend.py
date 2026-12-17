"""Terminal-Backend (#161): echte Kindprozesse aus fester Allowlist, ohne Schluessel-Vererbung.

Bewusste Abweichung von der Spec (WebSocket): Ausgabe wird **gepolt** (GET /api/terminal/<id>?seit=N).
Das haelt den Server ohne neue Abhaengigkeit, bleibt CSP-konform (`connect-src 'self'`) und ist mit
dem vorhandenen Bearer-/Loopback-Schutz testbar. Die Oberflaeche (#162) darf spaeter auf WebSocket
wechseln, ohne dass sich die Prozessverwaltung aendert.

Schutzgrenzen:
- nur die Programme aus `ERLAUBTE_PROGRAMME` (Allowlist, keine freien Befehlszeilen),
- Umgebung wird **neu aufgebaut** statt geerbt: keine API-Schluessel der Elternprozesse,
- hoechstens `MAX_SITZUNGEN` Sitzungen, Puffer je Sitzung `MAX_BYTES`, Leerlauf-Abbau nach `LEERLAUF_S`.
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field

MAX_SITZUNGEN = 3
MAX_BYTES = 200_000
LEERLAUF_S = 300

ERLAUBTE_PROGRAMME: dict[str, list[str]] = {
    "powershell": ["powershell.exe", "-NoLogo", "-NoProfile", "-NoExit", "-Command", "-"],
    "claude": ["claude"],
    "codex": ["codex"],
    "agy": ["agy"],
    "hermes": ["hermes"],
}

# #232: einen bestehenden Chat im Terminal fortsetzen (nur mit gepruefter Kennung)
RESUME_ARGUMENTE: dict[str, list[str]] = {
    "claude": ["--resume"],
    "codex": ["resume"],
    "hermes": ["--resume"],
    "agy": ["--resume"],
}
_SITZUNGS_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{3,63}$")

# Nur diese Variablen erreichen das Kind; alles andere (Schluessel, Tokens) faellt weg.
_ERLAUBTE_UMGEBUNG = (
    "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE",
    "APPDATA", "LOCALAPPDATA", "COMSPEC", "PYTHONIOENCODING", "LANG", "LC_ALL",
)


class TerminalFehler(Exception):
    """Ungueltiges Programm, zu viele Sitzungen oder unbekannte Sitzung."""


@dataclass
class Sitzung:
    id: str
    programm: str
    prozess: subprocess.Popen
    puffer: list[tuple[int, str]] = field(default_factory=list)
    naechste: int = 1
    bytes: int = 0
    letzte: float = field(default_factory=time.monotonic)
    sperre: threading.Lock = field(default_factory=threading.Lock)


_sitzungen: dict[str, Sitzung] = {}
_verwaltung = threading.Lock()


def umgebung_bauen(quelle: dict[str, str] | None = None) -> dict[str, str]:
    """Baut eine frische Umgebung nur aus `_ERLAUBTE_UMGEBUNG`; keine Schluessel der Eltern."""
    import os
    roh = os.environ if quelle is None else quelle
    return {k: roh[k] for k in _ERLAUBTE_UMGEBUNG if k in roh}


def _leser(sitzung: Sitzung, strom) -> None:
    try:
        for zeile in strom:
            with sitzung.sperre:
                sitzung.puffer.append((sitzung.naechste, zeile.rstrip("\r\n")))
                sitzung.naechste += 1
                sitzung.bytes += len(zeile)
                sitzung.letzte = time.monotonic()
                while sitzung.bytes > MAX_BYTES and sitzung.puffer:
                    alt = sitzung.puffer.pop(0)
                    sitzung.bytes -= len(alt[1]) + 1
    except (OSError, ValueError):
        return


def starte(programm: str, programme: dict[str, list[str]] | None = None,
           umgebung: dict[str, str] | None = None, resume: str | None = None) -> str:
    """Startet ein erlaubtes Programm und liefert die Sitzungs-ID."""
    tabelle = programme or ERLAUBTE_PROGRAMME
    befehl = tabelle.get(programm)
    if not befehl:
        raise TerminalFehler(f"Programm nicht erlaubt (erlaubt: {', '.join(sorted(tabelle))}).")
    befehl = list(befehl)
    if resume:
        argumente = RESUME_ARGUMENTE.get(programm)
        if not argumente or not _SITZUNGS_ID.match(str(resume)):
            raise TerminalFehler("Fortsetzen ist fuer dieses Programm nicht erlaubt.")
        befehl.extend(argumente + [str(resume)])
    _leerlauf_abbuen()
    with _verwaltung:
        if len(_sitzungen) >= MAX_SITZUNGEN:
            raise TerminalFehler(f"Zu viele Sitzungen (max {MAX_SITZUNGEN}).")
        prozess = subprocess.Popen(
            befehl, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, encoding="utf-8", errors="replace",
            env=umgebung_bauen(umgebung), cwd=None,
        )
        sitzung = Sitzung(id=uuid.uuid4().hex[:12], programm=programm, prozess=prozess)
        _sitzungen[sitzung.id] = sitzung
    threading.Thread(target=_leser, args=(sitzung, prozess.stdout), daemon=True).start()
    return sitzung.id


def _holen(sitzung_id: str) -> Sitzung:
    sitzung = _sitzungen.get(sitzung_id)
    if sitzung is None:
        raise TerminalFehler("Unbekannte Sitzung.")
    return sitzung


def lies(sitzung_id: str, seit: int = 0) -> dict:
    """Liefert neue Zeilen ab Sequenznummer `seit` und den Laufzustand."""
    sitzung = _holen(sitzung_id)
    with sitzung.sperre:
        zeilen = [(n, t) for (n, t) in sitzung.puffer if n > max(0, seit)]
        sitzung.letzte = time.monotonic()
        return {
            "id": sitzung.id,
            "programm": sitzung.programm,
            "zeilen": [{"nr": n, "text": t} for n, t in zeilen],
            "naechste": sitzung.naechste,
            "laeuft": sitzung.prozess.poll() is None,
        }


def schreibe(sitzung_id: str, text: str) -> dict:
    sitzung = _holen(sitzung_id)
    if sitzung.prozess.poll() is not None:
        raise TerminalFehler("Sitzung ist beendet.")
    if not isinstance(text, str) or "\x00" in text:
        raise TerminalFehler("Ungueltige Eingabe.")
    try:
        sitzung.prozess.stdin.write(text + "\n")
        sitzung.prozess.stdin.flush()
    except (OSError, ValueError) as fehler:
        raise TerminalFehler(f"Eingabe nicht moeglich ({type(fehler).__name__}).") from fehler
    return {"ok": True}


def stoppe(sitzung_id: str) -> dict:
    sitzung = _holen(sitzung_id)
    with _verwaltung:
        _sitzungen.pop(sitzung.id, None)
    try:
        sitzung.prozess.terminate()
        sitzung.prozess.wait(timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        try:
            sitzung.prozess.kill()
        except OSError:
            pass
    return {"ok": True}


def sitzungen() -> list[dict]:
    return [{"id": s.id, "programm": s.programm, "laeuft": s.prozess.poll() is None} for s in _sitzungen.values()]


def _leerlauf_abbuen() -> None:
    jetzt = time.monotonic()
    for sitzung in list(_sitzungen.values()):
        if sitzung.prozess.poll() is not None and jetzt - sitzung.letzte > 30:
            with _verwaltung:
                _sitzungen.pop(sitzung.id, None)
        elif jetzt - sitzung.letzte > LEERLAUF_S:
            try:
                sitzung.prozess.terminate()
            except OSError:
                pass
            with _verwaltung:
                _sitzungen.pop(sitzung.id, None)


def alle_beenden() -> None:
    for sitzung_id in list(_sitzungen):
        try:
            stoppe(sitzung_id)
        except TerminalFehler:
            continue
