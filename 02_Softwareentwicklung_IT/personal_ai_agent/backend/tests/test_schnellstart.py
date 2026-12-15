"""Tests fuer Schnellstart (Lazy-Imports, Hintergrund-Startup) und asynchrone Aktualisierung."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
TERMUX = REPO / "termux"


def _bash() -> str:
    bash = shutil.which("bash")
    if not bash or "system32" in bash.lower():
        pytest.skip("Git Bash nicht vorhanden")
    p = Path(bash)
    if p.parent.name.lower() == "bin" and p.parent.parent.name.lower() == "git":
        usr_bash = p.parent.parent / "usr" / "bin" / p.name
        if usr_bash.exists():
            return str(usr_bash)
    return bash


def _posix(pfad: Path) -> str:
    return str(pfad).replace("\\", "/")


def _saubere_bash_umgebung(bin_ordner: Path, heim: Path, **extra: str) -> dict:
    env = dict(
        os.environ,
        HOME=_posix(heim),
        PATH=_posix(bin_ordner) + os.pathsep + os.environ.get("PATH", ""),
    )
    for key in list(env.keys()):
        if key.startswith("GIT_") or key in ("PORT", "HOST_BIND", "PROJEKT", "MSYS2_ARG_CONV_EXCL", "MSYS_NO_PATHCONV"):
            env.pop(key, None)
    env.update(extra)
    return env


def test_import_app_main_laedt_keine_schweren_pakete():
    """Ein frischer Python-Prozess importiert app.main, ohne openai/numpy/PIL/pdfminer/pypdfium2 zu laden."""
    code = (
        "import sys; "
        "import app.main; "
        "geladen = [m for m in ('openai', 'numpy', 'PIL', 'pdfminer', 'pypdfium2') if m in sys.modules]; "
        "assert not geladen, f'Unerwartet frueh geladen: {geladen}'; "
        "print('OK')"
    )
    lauf = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(BACKEND),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "OK" in lauf.stdout


def test_llm_service_is_configured_und_vorwaermen_ohne_fruehen_openai_import(monkeypatch):
    """LLMService.is_configured prueft den Key, und setter + vorwaermen + fehlertext greifen sauber."""
    from app.config import settings
    from app.services.llm_service import LLMService, _ist_api_status_fehler

    monkeypatch.setattr(settings, "openrouter_api_key", "")
    svc_leer = LLMService()
    assert svc_leer.is_configured is False
    assert svc_leer.client is None
    assert svc_leer.vorwaermen() is False

    monkeypatch.setattr(settings, "openrouter_api_key", "«redacted:sk-…»")
    svc = LLMService()
    assert svc.is_configured is True
    attrappe = object()
    svc.client = attrappe
    assert svc.client is attrappe
    assert svc.vorwaermen() is False  # ueberschriebener Test-Client wird nicht ueberschrieben

    class APIStatusError(Exception):
        def __init__(self, status_code: int, message: str = "limit exceeded"):
            super().__init__(message)
            self.status_code = status_code
            self.message = message
            self.response = SimpleNamespace(text=message)

    err = APIStatusError(429, "Key limit exceeded")
    assert _ist_api_status_fehler(err) is True
    assert "Nutzungslimit" in svc.fehlertext(err)


def test_agent_ensure_kaltstart_blockiert_nicht_waehrend_vorbereitung_schlaeft(tmp_path):
    """Sandkasten in Git Bash: start-vorbereiten.sh schlaeft 6 s (Robot-Fix #216: war 4 s, jetzt 6 s fuer Last-robuste Abstaende), aber agent-ensure.sh
    startet backend-starten.sh sofort und kehrt zurueck, bevor die Vorbereitung endet (non-blocking, #256).
    Ohne AUFTRAG laeuft --nur-sicherung nicht; mit AUFTRAG laeuft sie vor dem Start."""
    projekt = tmp_path / "projekt"
    termux = projekt / "termux"
    termux.mkdir(parents=True)
    (projekt / "backend").mkdir()
    shutil.copy(TERMUX / "agent-ensure.sh", termux / "agent-ensure.sh")
    shutil.copy(TERMUX / "hintergrund-aktualisieren.sh", termux / "hintergrund-aktualisieren.sh")

    events = tmp_path / "events.log"
    (termux / "start-vorbereiten.sh").write_bytes(
        (
            '#!/bin/sh\n'
            'if [ "$1" = "--nur-sicherung" ]; then\n'
            '  echo "NUR_SICHERUNG" >> "$EVENTS"\n'
            '  exit 0\n'
            'fi\n'
            'echo "VORB_START:$*" >> "$EVENTS"\n'
            'sleep 6\n'
            'echo "VORB_ENDE:$*" >> "$EVENTS"\n'
            'exit 0\n'
        ).encode("utf-8")
    )
    (termux / "backend-starten.sh").write_bytes(
        b'#!/bin/sh\necho "SERVER_START:$*" >> "$EVENTS"\nexit 0\n'
    )
    (termux / "tls-umstellung.sh").write_bytes(
        b'#!/bin/sh\necho "TLS_CHECK:$*" >> "$EVENTS"\nexit 0\n'
    )

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "curl").write_bytes(b"#!/bin/sh\nexit 7\n")
    (bin_dir / "setsid").write_bytes(b'#!/bin/sh\n"$@"\n')
    (bin_dir / "git").write_bytes(b"#!/bin/sh\necho abc1234\n")
    for p in list(termux.iterdir()) + list(bin_dir.iterdir()):
        p.chmod(0o755)

    heim = tmp_path / "heim"
    (heim / "storage" / "downloads").mkdir(parents=True)
    sicherung_dir = tmp_path / "sicherung"
    sicherung_dir.mkdir()

    env = _saubere_bash_umgebung(
        bin_dir, heim, EVENTS=_posix(events), SICHERUNG_ZIEL=_posix(sicherung_dir)
    )
    # Mit expliziter Test-Subshell + setsid-Stub blockiert setsid hier im Subprozess nicht das Test-Popen,
    # stattdessen pruefen wir direkt hintergrund-aktualisieren.sh --abloesen per Echtwait und Time-Gate.
    (bin_dir / "setsid").write_bytes(b'#!/bin/sh\nexec "$@" &\n')
    (bin_dir / "setsid").chmod(0o755)

    t0 = time.monotonic()
    # #216: Ausgabe in DATEIEN umleiten statt in Pipes (capture_output). Der
    # abgekoppelt gestartete Hintergrund-Sleep erbte sonst das Pipe-Handle und
    # subprocess.run wartete unter Last bis zum Sleep-Ende (gemessen 6.5 s statt
    # ~1.5 s) — die 3-s-Schwelle lag mitten im Schwankungsbereich und war flaky.
    aus1 = tmp_path / "ensure1.out"
    err1 = tmp_path / "ensure1.err"
    with open(aus1, "wb") as _a, open(err1, "wb") as _e:
        lauf1 = subprocess.run(
            [_bash(), _posix(termux / "agent-ensure.sh")],
            env=env,
            stdout=_a,
            stderr=_e,
            timeout=15,
        )
    dauer1 = time.monotonic() - t0
    assert lauf1.returncode == 0, aus1.read_text(encoding="utf-8", errors="replace") + err1.read_text(encoding="utf-8", errors="replace")
    # #256: Kein Uhrvergleich mehr (3,0 s kippte unter -n auto bei 3,61 s). Gepruefter Kern:
    # agent-ensure.sh kehrt zurueck, BEVOR die 6-s-Vorbereitung fertig ist. Last verlangsamt
    # den Bash-Start, aber nicht das Schlafen im Stub - die Reihenfolge bleibt lastfest.
    # Ein blockierender Kaltstart haette VORB_ENDE schon geschrieben (Gegenprobe im PR).
    text1 = events.read_text(encoding="utf-8")
    assert "VORB_ENDE" not in text1, (
        f"agent-ensure.sh hat auf die Vorbereitung gewartet (blockierender Kaltstart, {dauer1:.2f}s)"
    )
    assert "SERVER_START:" in text1
    assert "NUR_SICHERUNG" not in text1

    # Warten bis die abgekoppelt gestartete Vorbereitung fertig geschrieben hat.
    ende = time.monotonic() + 15.0
    while time.monotonic() < ende and "VORB_ENDE:--laufend" not in events.read_text(encoding="utf-8"):
        time.sleep(0.2)
    text1_final = events.read_text(encoding="utf-8")
    assert "VORB_ENDE:--laufend" in text1_final
    assert text1_final.index("SERVER_START:") < text1_final.index("VORB_ENDE:--laufend")

    # Gegenprobe mit AUFTRAG: --nur-sicherung laeuft VOR SERVER_START.
    events.write_text("", encoding="utf-8")
    (sicherung_dir / "AUFTRAG").write_text("job1", encoding="utf-8")
    # #216: auch hier Dateien statt Pipes (gleicher Grund wie oben).
    aus2 = tmp_path / "ensure2.out"
    err2 = tmp_path / "ensure2.err"
    with open(aus2, "wb") as _a2, open(err2, "wb") as _e2:
        lauf2 = subprocess.run(
            [_bash(), _posix(termux / "agent-ensure.sh")],
            env=env,
            stdout=_a2,
            stderr=_e2,
            timeout=15,
        )
    assert lauf2.returncode == 0, aus2.read_text(encoding="utf-8", errors="replace") + err2.read_text(encoding="utf-8", errors="replace")
    ende2 = time.monotonic() + 15.0
    while time.monotonic() < ende2 and "VORB_ENDE:--laufend" not in events.read_text(encoding="utf-8"):
        time.sleep(0.2)
    text2 = events.read_text(encoding="utf-8")
    assert "NUR_SICHERUNG" in text2
    assert text2.index("NUR_SICHERUNG") < text2.index("SERVER_START:")


def test_hintergrund_aktualisieren_lock_und_update_bereit(tmp_path):
    """Prueft verwaisten Lock-Takeover, aktiven Lock-Schutz und update_bereit.txt."""
    projekt = tmp_path / "projekt"
    termux = projekt / "termux"
    termux.mkdir(parents=True)
    (projekt / "backend").mkdir()
    shutil.copy(TERMUX / "hintergrund-aktualisieren.sh", termux / "hintergrund-aktualisieren.sh")
    shutil.copy(TERMUX / "start-vorbereiten.sh", termux / "start-vorbereiten.sh")

    # Minimaler start-vorbereiten-Stub fuer deterministische HEAD-Simulation
    counter = tmp_path / "git_calls.txt"
    (termux / "start-vorbereiten.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
    (termux / "tls-umstellung.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "git").write_bytes(
        (
            '#!/bin/sh\n'
            'c=$(cat "$CNT" 2>/dev/null || echo 0)\n'
            'c=$((c + 1))\n'
            'echo "$c" > "$CNT"\n'
            'if [ "$c" = "1" ]; then echo "111aaaa"; else echo "222bbbb"; fi\n'
        ).encode("utf-8")
    )
    for p in list(termux.iterdir()) + list(bin_dir.iterdir()):
        p.chmod(0o755)

    heim = tmp_path / "heim"
    downloads = heim / "storage" / "downloads"
    downloads.mkdir(parents=True)
    env = _saubere_bash_umgebung(bin_dir, heim, CNT=_posix(counter))

    # 1. Verwaisten Lock (nicht existierende PID) anlegen -> wird uebernommen
    lock = termux / ".hintergrund-update.lock"
    lock.mkdir()
    (lock / "pid").write_text("999999\n", encoding="utf-8")
    (lock / "zeit").write_text("1\n", encoding="utf-8")

    lauf = subprocess.run(
        [_bash(), _posix(termux / "hintergrund-aktualisieren.sh"), _posix(projekt)],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert not lock.exists()
    diag_log = (downloads / "hermes_diag" / "hintergrund_update.log").read_text(encoding="utf-8")
    assert "Verwaisten Lock übernommen" in diag_log
    assert "Neuer Stand gezogen: 111aaaa -> 222bbbb" in diag_log
    marker = (downloads / "hermes_diag" / "update_bereit.txt").read_text(encoding="utf-8")
    assert "vorher=111aaaa" in marker and "nachher=222bbbb" in marker

    # 2. Aktiver Lock (echter lebender Kindprozess in derselben MSYS2-Umgebung) -> zweiter Lauf ueberspringt sauber
    lock.mkdir()
    (lock / "zeit").write_text(str(int(time.time())), encoding="utf-8")
    halter = subprocess.Popen(
        [_bash(), "-c", f'echo $$ > "{_posix(lock / "pid")}"; exec sleep 60'],
        env=env,
    )
    try:
        ende_pid = time.monotonic() + 15.0
        while time.monotonic() < ende_pid and not (lock / "pid").exists():
            time.sleep(0.05)
        lauf2 = subprocess.run(
            [_bash(), _posix(termux / "hintergrund-aktualisieren.sh"), _posix(projekt)],
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert lauf2.returncode == 0
        diag_log2 = (downloads / "hermes_diag" / "hintergrund_update.log").read_text(encoding="utf-8")
        assert "bereits — übersprungen" in diag_log2 or "uebersprungen" in diag_log2
    finally:
        halter.terminate()
        halter.wait(timeout=5)
        shutil.rmtree(lock, ignore_errors=True)


def test_start_vorbereiten_nur_sicherung_fuehrt_nur_schritt8_aus(tmp_path):
    """--nur-sicherung startet ausschliesslich sicherung-auftrag.sh (kein Pull, kein pCloud)."""
    projekt = tmp_path / "projekt"
    termux = projekt / "termux"
    termux.mkdir(parents=True)
    (projekt / "backend").mkdir()
    shutil.copy(TERMUX / "start-vorbereiten.sh", termux / "start-vorbereiten.sh")

    spur = tmp_path / "spur.log"
    (termux / "sicherung-auftrag.sh").write_bytes(b'#!/bin/sh\necho "SICHERUNG" >> "$SPUR"\nexit 0\n')
    (termux / "pcloud-uebernehmen.sh").write_bytes(b'#!/bin/sh\necho "PCLOUD" >> "$SPUR"\nexit 0\n')
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "git").write_bytes(b'#!/bin/sh\necho "GIT" >> "$SPUR"\nexit 0\n')
    for p in list(termux.iterdir()) + list(bin_dir.iterdir()):
        p.chmod(0o755)

    heim = tmp_path / "heim"
    heim.mkdir()
    env = _saubere_bash_umgebung(bin_dir, heim, SPUR=_posix(spur))
    lauf = subprocess.run(
        [_bash(), _posix(termux / "start-vorbereiten.sh"), "--nur-sicherung", _posix(projekt)],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert lauf.returncode == 0
    assert spur.read_text(encoding="utf-8").splitlines() == ["SICHERUNG"]