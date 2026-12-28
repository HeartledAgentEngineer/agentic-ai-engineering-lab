"""Tor mit Sperre und selektivem Testlauf: fuehrt den Pruefbefehl aus, aber nur einer zur Zeit.

Warum: mehrere Agenten (Hermes, Claude Code, Nachtlauf) teilen sich einen
Arbeitsbaum. Laufen zwei Test-Serien gleichzeitig, schreiben Tests
Laufzeitdateien neu (z. B. auftraege.json ueber .tmp) und die Dateibaum-Pruefungen
schlagen fehl - das Tor wird rot, obwohl der Code in Ordnung ist.

Best Practice (31.10.2026):
  * Kurztest vor dem Commit (#666): Grundtest, geaenderte Testdateien und die Tests
    geaenderter Module, auch bei zentralen Dateien. Die volle Suite laeuft bei jedem
    Pull Request auf GitHub (Pflicht-Check "Personal AI Agent ok").
  * Parallelisierung: Bei Gesamttests nutzt pytest -n auto alle CPU-Kerne.
  * Uebersteuern: `--alle` oder TOR_ALLE=1 erzwingt die vollstaendige Suite; gezielte Pfade
    koennen direkt uebergeben werden: `tor.py tests/test_gruppen_quiz.py`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
REPO = HIER.parents[1]                      # .../personal_ai_agent
BACKEND = REPO / "backend"
TESTS_DIR = BACKEND / "tests"


def windows_pfad(text: str) -> str:
    """MSYS-Pfade (/c/Users/...) in Windows-Pfade (C:/Users/...) uebersetzen.

    Der pre-commit-Hook laeuft in der Git-Shell und setzt TOR_PYTHON im
    MSYS-Format. Path('/c/...') deutet das unter Windows als Laufwerkspfad
    '\\c\\...' — das venv wirkt dann nicht vorhanden (Issue #251).
    """
    if os.name == "nt" and re.match(r"^/[A-Za-z]/", text):
        return text[1].upper() + ":" + text[2:]
    return text


# Projekt-venv. In einem Arbeitsbaum (git worktree) ohne eigenes venv setzt der pre-commit-Hook
# TOR_PYTHON auf das venv des Hauptordners (Issue #58); sonst bliebe das Tor dort ungeprueft.
PYTHON = Path(windows_pfad(os.environ.get("TOR_PYTHON")
                           or str(BACKEND / ".venv" / "Scripts" / "python.exe")))
WORKSPACE_ROOT = REPO.parents[1]


def _git_sperre() -> Path:
    entry = WORKSPACE_ROOT / ".git"
    if entry.is_file():
        try:
            line = entry.read_text(encoding="utf-8").strip()
            if line.startswith("gitdir:"):
                return Path(line.split("gitdir:", 1)[1].strip()).resolve() / "tor.lock"
        except OSError:
            pass
    return entry / "tor.lock"


SPERRE = _git_sperre()   # Workspace-Wurzel/.git/tor.lock (auch im Worktree)
TOT_NACH = 3600                              # aeltere Sperre gilt als tot

# Laeuft bei jeder Code-Aenderung mit: laedt die ganze App und faengt so kaputte Importe zentraler Dateien ab.
GRUNDTEST = "tests/test_grundtest.py"

# Allerweltsnamen: Fast jeder Test nennt sie, deshalb zaehlt hier nur der gleichnamige Test.
ALLERWELT = {"config", "main", "models", "sicherheit", "conftest", "database", "__init__"}


def _lebt(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except (OSError, SystemError):
        # Windows: fuer eine tote PID wirft os.kill(pid, 0) je nach Lage OSError
        # (WinError 87) ODER SystemError ("returned a result with an exception
        # set"). Beides heisst: der Prozess lebt nicht.
        return False


def sperre_holen(wartezeit: int) -> bool:
    ende = time.time() + wartezeit
    while True:
        try:
            fd = os.open(SPERRE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            inhalt = {}
            try:
                inhalt = json.loads(SPERRE.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
            pid = int(inhalt.get("pid") or 0)
            alter = time.time() - float(inhalt.get("zeit") or 0)
            if not _lebt(pid) or alter > TOT_NACH:
                print(f"[Tor] tote Sperre von PID {pid} ({alter:.0f} s alt) - uebernehmen", flush=True)
                try:
                    SPERRE.unlink()
                except OSError:
                    pass
                continue
            if time.time() >= ende:
                print(f"[Tor] Zeit abgelaufen: PID {pid} testet seit {alter:.0f} s", flush=True)
                return False
            print(f"[Tor] warte auf laufendes Tor (PID {pid}, {alter:.0f} s)", flush=True)
            time.sleep(10)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "zeit": time.time(),
                       "rechner": os.environ.get("COMPUTERNAME", ""),
                       "wer": os.environ.get("TOR_WER", "")}, fh)
        return True


def sperre_freigeben() -> None:
    try:
        daten = json.loads(SPERRE.read_text(encoding="utf-8"))
        if int(daten.get("pid") or 0) == os.getpid():
            SPERRE.unlink()
    except (OSError, json.JSONDecodeError):
        pass


def hat_xdist() -> bool:
    """Prueft, ob pytest-xdist fuer Parallelisierung installiert ist."""
    try:
        import xdist  # noqa: F401
        return True
    except ImportError:
        return False


def geaenderte_git_dateien() -> list[str]:
    """Liest geaenderte Dateien aus dem Git-Index (staged) oder Working Tree."""
    try:
        res = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRD"],
                             cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, check=False)
        dateien = [z.strip() for z in res.stdout.splitlines() if z.strip()]
        if not dateien:
            res = subprocess.run(["git", "diff", "HEAD", "--name-only", "--diff-filter=ACMRD"],
                                 cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, check=False)
            dateien = [z.strip() for z in res.stdout.splitlines() if z.strip()]

        # Neu angelegte Dateien (untracked) fuer selektive Tests erfassen
        res_un = subprocess.run(["git", "status", "--porcelain"],
                                cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, check=False)
        for line in res_un.stdout.splitlines():
            if line.startswith("?? "):
                pfad = line[3:].strip()
                if "personal_ai_agent" in pfad and pfad not in dateien:
                    dateien.append(pfad)

        return dateien
    except Exception:
        return []


def _tests_zum_modul(modul: str, alle_tests: list[str], auch_genannt: bool) -> set[str]:
    """Gleichnamige Tests, auf Wunsch auch solche, die das Modul im Text nennen."""
    basis = modul.replace("_service", "").replace("_router", "")
    teil = basis.split("_")[0]
    staemme = {f"test_{modul}", f"test_{basis}"} | ({f"test_{teil}"} if len(teil) >= 4 else set())
    treffer = {t for t in alle_tests if t.startswith(tuple(staemme))}
    if auch_genannt and modul not in ALLERWELT:
        wort = re.compile(rf"\b{re.escape(modul)}\b")
        treffer |= {t for t in alle_tests
                    if wort.search((TESTS_DIR / t).read_text(encoding="utf-8", errors="replace"))}
    return treffer


def finde_relevante_tests(geaenderte_dateien: list[str]) -> list[str]:
    """Waehlt den Kurztest: Grundtest, geaenderte Testdateien und Tests geaenderter Module.

    Ohne Aenderung in diesem Projekt (Aufruf von Hand) laeuft alles: ['tests/'].
    """
    alle_tests = sorted(f.name for f in TESTS_DIR.glob("test_*.py"))
    gefunden: set[str] = set()
    eigene = code = False

    for datei in geaenderte_dateien:
        d = datei.replace("\\", "/")
        if not ("personal_ai_agent" in d or d.startswith(("backend/", "frontend/", "tests/"))):
            continue
        eigene = True
        if d.endswith(".md") or "/docs/" in d:
            continue
        code = True
        name = d.rsplit("/", 1)[-1]

        if d.endswith("tools/gate/tor.py"):
            gefunden.add("test_tor.py")
        elif re.search(r"(^|/)tests/test_[a-zA-Z0-9_]+\.py$", d):
            gefunden.add(name)
        elif "/frontend/" in d or d.startswith("frontend/"):
            gefunden.add("test_frontend_node.py")
            m_fe = re.search(r"frontend/([a-zA-Z0-9_]+)\.js$", d)
            if m_fe:
                fe_basis = m_fe.group(1).split("_")[0]
                gefunden |= {t for t in alle_tests if f"test_{m_fe.group(1)}" in t
                             or (len(fe_basis) >= 5 and f"test_{fe_basis}_" in t)}
        elif name.endswith(".py"):
            # Dienste und Router haben gleichnamige Tests; Skripte und Werkzeuge erkennt man an der Nennung.
            in_app = re.search(r"backend/app/(router|services)/", d) is not None
            modul = name[:-3]
            treffer = _tests_zum_modul(modul, alle_tests, auch_genannt=not in_app)
            gefunden |= treffer or _tests_zum_modul(modul, alle_tests, auch_genannt=True)
        elif name.endswith(".sh"):
            gefunden |= {t for t in alle_tests
                         if name in (TESTS_DIR / t).read_text(encoding="utf-8", errors="replace")}

    if not eigene:
        return ["tests/"]
    if not code:
        return ["tests/test_tor.py"]     # reine Dokumentation
    return sorted({GRUNDTEST} | {f"tests/{t}" for t in gefunden if t in alle_tests})


def pruefen(test_ziele: list[str] | None = None, erzwinge_parallel: bool = False) -> int:
    ziele = test_ziele or ["tests/"]
    befehl = [str(PYTHON), "-m", "pytest"]

    # Parallelisierung mit xdist:
    # Nur bei Gesamttests oder explizitem Wunsch aktivieren, da Einzeltests ohne Overhead schneller sind
    voll_lauf = (ziele == ["tests/"] or len(ziele) > 15)
    if (voll_lauf or erzwinge_parallel) and hat_xdist():
        befehl.extend(["-n", "auto"])

    befehl.extend(ziele)
    befehl.append("-q")

    print(f"[Tor] fuehre aus: {' '.join(befehl)} (in {BACKEND})", flush=True)
    ergebnis = subprocess.run(befehl, cwd=str(BACKEND))
    return ergebnis.returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wartezeit", type=int, default=900)
    ap.add_argument("--auch-ohne-sperre", action="store_true",
                    help="nur ausfuehren, nicht sperren (Notfall)")
    ap.add_argument("--alle", action="store_true",
                    help="Gesamte Testsuite erzwingen (keine selektive Auswahl)")
    ap.add_argument("--parallel", action="store_true",
                    help="Parallelisierung (pytest -n auto) erzwingen")
    ap.add_argument("tests", nargs="*",
                    help="Spezifische Testdateien oder -ordner (uebersteuert automatische Erkennung)")
    a = ap.parse_args(argv)

    if not PYTHON.exists():
        print(f"[Tor] Pruefbefehl nicht gefunden: {PYTHON}")
        return 2

    # Testziele bestimmen
    if a.tests:
        ziele = a.tests
        print(f"[Tor] Gezielte Testauswahl: {len(ziele)} Pfad(e) angegeben.")
    elif a.alle or os.environ.get("TOR_ALLE") == "1":
        ziele = ["tests/"]
        print("[Tor] Gesamte Testsuite angefordert (--alle / TOR_ALLE).")
    else:
        dateien = geaenderte_git_dateien()
        ziele = finde_relevante_tests(dateien)
        if ziele == ["tests/"]:
            print("[Tor] Vollstaendiger Testlauf (keine Aenderung in diesem Projekt).")
        else:
            print(f"[Tor] Kurztest: {len(ziele)} Testdatei(en), die volle Suite laeuft auf GitHub:")
            for z in ziele:
                print(f"  * {z}")

    if a.auch_ohne_sperre:
        return pruefen(ziele, a.parallel)
    if not sperre_holen(a.wartezeit):
        return 2
    try:
        return pruefen(ziele, a.parallel)
    finally:
        sperre_freigeben()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
