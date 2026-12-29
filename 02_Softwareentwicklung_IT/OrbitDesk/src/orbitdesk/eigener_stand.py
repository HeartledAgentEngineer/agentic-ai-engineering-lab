"""Hängt ein Update von OrbitDesk, und woran (#471).

Verglichen werden drei Versionen: die laufende, die im Hauptordner und die auf GitHub. Gelesen wird GitHub alle zehn Minuten im
Takt von `folge_dienst`. Gemeldet wird erst, was zehn Minuten anhält, denn kurz nach einem Merge ist ein Rückstand normal.
Von selbst ändert dieses Modul nichts. Eine alte Sperrdatei legt es nur auf Ansage beiseite und nur, wenn kein Git läuft.
"""
from __future__ import annotations

import hashlib
import os
import stat
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import __version__, hook_reste, leitwarte_daten as ld

GITHUB_S, GEDULD_S, ALT_S = 600.0, 600.0, 3600.0
_DATEI = "02_Softwareentwicklung_IT/OrbitDesk/src/orbitdesk/__init__.py"
_sperre = threading.Lock()
_stand: dict[str, Any] = {}


def _zahl(version: str) -> tuple[int, ...]:
    return tuple(int(t) for t in re.findall(r"\d+", version)[:3])


def _version(text: str) -> str:
    treffer = re.search(r"^__version__\s*=\s*[\"'](\d+\.\d+\.\d+)[\"']", text, re.M)
    return treffer[1] if treffer else ""


def sperrdatei(repo: Path) -> Path:
    return repo / ".git" / "index.lock"


def _dauer(sekunden: float) -> str:
    minuten = max(1, int(sekunden // 60))
    if minuten < 120:
        return "einer Minute" if minuten == 1 else f"{minuten} Minuten"
    return f"{minuten // 60} Stunden" if minuten < 2880 else f"{minuten // 1440} Tagen"


def takt(repo: Path, uhr: Callable[[], float] = time.time, run=ld._ausfuehren) -> None:
    """Liest die Version auf GitHub. Ein Fehler lässt den letzten Stand stehen, bis er zu alt ist."""
    with _sperre:
        if uhr() < _stand.get("naechster", 0.0):
            return
        _stand.update(naechster=uhr() + GITHUB_S, repo=repo)
    github = _version(run(["gh", "api", "-H", "Accept: application/vnd.github.raw", f"repos/{{owner}}/{{repo}}/contents/{_DATEI}?ref=main"], repo))
    if github:
        with _sperre:
            _stand.update(github=github, zeit=uhr())


def status(uhr: Callable[[], float] = time.time, laufend: str = __version__) -> dict[str, Any] | None:
    """Ein Satz mit Grund, wenn ein Update seit zehn Minuten hängt. Sonst nichts."""
    jetzt = uhr()
    with _sperre:
        repo, github = _stand.get("repo"), _stand.get("github", "") if jetzt - _stand.get("zeit", 0.0) < ALT_S else ""
    if repo is None:
        return None
    try:
        ordner = _version((repo / _DATEI).read_text(encoding="utf-8"))
    except OSError:
        ordner = ""
    alt = None
    try:
        alt = jetzt - sperrdatei(repo).stat().st_mtime
    except OSError:
        pass
    gesperrt = alt is not None and alt >= GEDULD_S
    if github and ordner and _zahl(github) > _zahl(ordner):
        lage, text = "pull", f"Version {github} ist fertig, liegt aber noch nicht im Hauptordner. Es läuft {laufend}."
        text += (f" Grund: Git ist dort seit {_dauer(alt)} gesperrt." if gesperrt else " Es fehlt das Abholen von GitHub (git pull --ff-only).")
    elif ordner and _zahl(ordner) > _zahl(laufend):
        lage, text = "neustart", f"Version {ordner} liegt bereit, es läuft aber noch {laufend}. OrbitDesk muss neu starten."
    elif gesperrt:
        lage, text = "sperre", f"Git ist im Hauptordner seit {_dauer(alt)} gesperrt. Neue Versionen kommen so nicht an."
    else:
        lage, text = "", ""
    with _sperre:
        merkmal = (lage, github if lage == "pull" else ordner if lage == "neustart" else "")
        if _stand.get("merkmal") != merkmal:
            _stand.update(merkmal=merkmal, seit=jetzt)
        seit = _stand["seit"]
    if not lage or (lage != "sperre" and jetzt - seit < GEDULD_S):      # die Sperre selbst ist schon zehn Minuten alt
        return None
    return {"lage": lage, "text": text, "sperre": gesperrt}


def git_laeuft() -> bool:
    """Irgendein Git auf diesem PC. Lässt sich das nicht feststellen, gilt es als laufend."""
    if os.name != "nt":
        return True
    liste = hook_reste._liste(hook_reste._api())
    return not liste or any(name in ("git.exe", "git-remote-https.exe") for _eltern, name in liste.values())


def sperre_pruefen(repo: Path, uhr: Callable[[], float] = time.time, laeuft: Callable[[], bool] = git_laeuft) -> tuple[os.stat_result | None, str]:
    """(Merkmale der Datei, "") oder (None, Grund, warum sie liegen bleibt)."""
    try:
        merkmale = sperrdatei(repo).stat()
    except OSError:
        return None, "Im Hauptordner liegt keine Sperrdatei."
    if not stat.S_ISREG(merkmale.st_mode) or sperrdatei(repo).is_symlink():
        return None, "Die Git-Sperre ist keine reguläre Datei."
    if (alt := uhr() - merkmale.st_mtime) < GEDULD_S:
        return None, f"Die Sperrdatei ist erst {_dauer(alt).replace('einer Minute', 'eine Minute')} alt. Git arbeitet vielleicht noch."
    if laeuft():
        return None, "Gerade läuft ein Git-Befehl auf diesem PC. Versuch es gleich noch einmal."
    return merkmale, ""


def sperrbeleg(info: os.stat_result) -> str:
    """Bindet das Ja an dieselbe Sperrdatei, ohne lokale Dateikennungen zu übertragen."""
    daten = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return hashlib.sha256(repr(daten).encode()).hexdigest()


def sperre_loesen(repo: Path, uhr: Callable[[], float] = time.time, laeuft: Callable[[], bool] = git_laeuft,
                  *, beleg: str | None = None) -> str:
    """Legt die Sperrdatei beiseite, statt sie zu löschen. Gibt den Grund zurück, falls sie liegen bleibt."""
    merkmale, grund = sperre_pruefen(repo, uhr, laeuft)
    if merkmale is None:
        return grund
    datei = sperrdatei(repo)
    try:
        ziel = datei.with_name(f"index.lock.beiseite-{int(uhr())}")
        if os.path.lexists(ziel):
            return "Die Sicherung existiert bereits. Bitte erneut prüfen."
        jetzt = datei.lstat()
        if sperrbeleg(jetzt) != sperrbeleg(merkmale) or (beleg is not None and beleg != sperrbeleg(jetzt)):
            return "Die Sperrdatei hat sich gerade geändert, Git arbeitet noch."
        datei.rename(ziel)
    except OSError as fehler:
        return f"Die Sperrdatei ließ sich nicht beiseitelegen ({type(fehler).__name__})."
    return ""
