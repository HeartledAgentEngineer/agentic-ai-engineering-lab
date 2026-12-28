"""Verdeckte Eingabe des 64-stelligen WhatsApp-Schluessels in Termux (Issue #734).

WhatsApp zeigt den Schluessel in Vierergruppen ueber mehrere Zeilen. ``getpass`` endet beim ersten
Zeilenumbruch. Hier wird gesammelt, bis 64 Zeichen da sind; Leerzeichen, Striche und Umbrueche zaehlen nicht.
Ein leeres Enter holt den Schluessel aus der Zwischenablage (braucht Termux:API). Zu sehen sind nur Sterne
und die Anzahl, nie ein Zeichen des Schluessels.
"""
import re
import subprocess
from typing import Callable, Optional, Tuple

LAENGE = 64
VERSUCHE = 5
PAUSE_S = 0.6                    # so lange auf den Rest eines eingefuegten Textes warten


def zerlegen(roh: str) -> Tuple[str, int]:
    """(gueltige Zeichen, Anzahl fremder Zeichen)."""
    roh = re.sub(r"\x1b\[20[01]~", "", roh)       # Einfuege-Klammern des Terminals
    while re.search(r"[^\x7f]\x7f", roh):         # Ruecktaste
        roh = re.sub(r"[^\x7f]\x7f", "", roh, count=1)
    return re.sub(r"[^0-9a-fA-F]", "", roh), len(re.findall(r"[^0-9a-fA-F\s\-\x00-\x1f\x7f]", roh))


def zwischenablage() -> str:
    try:
        lauf = subprocess.run(["termux-clipboard-get"], capture_output=True, text=True, timeout=8)
        return lauf.stdout if lauf.returncode == 0 else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def _runde(lesen: Callable[[Optional[float]], str]) -> str:
    """Eine Eingabe bis 64 Zeichen, Enter oder ein fremdes Zeichen. ``lesen(None)`` wartet, sonst Sekunden."""
    roh = ""
    while True:
        stueck = lesen(None)
        if not stueck or "\x04" in stueck:        # Eingabe zu Ende oder Strg-D
            raise EOFError
        roh += stueck
        while (rest := lesen(PAUSE_S)):
            roh += rest
        gut, fremd = zerlegen(roh)
        print(f"\r{'*' * min(len(gut), 40)} {len(gut)}/{LAENGE} ", end="", flush=True)
        if len(gut) >= LAENGE or fremd or stueck in ("\n", "\r"):
            return roh


def abfragen(lesen: Callable[[Optional[float]], str], ablage: Callable[[], str] = zwischenablage) -> str:
    """64 Zeichen oder nach fuenf Fehlversuchen beziehungsweise Abbruch ein leerer Text."""
    print("64-stelligen WhatsApp-Schluessel einfuegen (lange tippen, Paste) oder eintippen.")
    print("Ist er schon kopiert, reicht Enter. Es erscheinen nur Sterne.", flush=True)
    for _ in range(VERSUCHE):
        try:
            roh = _runde(lesen)
        except EOFError:
            break
        gut, fremd = zerlegen(roh if roh.strip() else ablage())
        if len(gut) == LAENGE and not fremd:
            print("\nVollstaendig: 64 Zeichen.")
            return gut
        print(f"\nPasst nicht: {len(gut)} von {LAENGE} gueltigen Zeichen, {fremd} fremde. Bitte noch einmal.", flush=True)
    return ""


def am_terminal() -> str:
    """Abfrage am echten Terminal ohne Echo. ``ImportError``/``OSError``, wenn es keines gibt."""
    import os
    import select
    import sys
    import termios
    import tty
    try:
        fd = sys.stdin.fileno()
        alt = termios.tcgetattr(fd)
    except (termios.error, ValueError) as fehler:
        raise OSError("kein Terminal") from fehler

    def lesen(warten: Optional[float]) -> str:
        if warten is not None and not select.select([fd], [], [], warten)[0]:
            return ""
        return os.read(fd, 4096).decode("utf-8", "ignore")

    try:
        tty.setcbreak(fd)
        return abfragen(lesen)
    finally:
        # FLUSH verwirft ueberzaehlige Zeichen, sonst landeten sie sichtbar in der Shell.
        termios.tcsetattr(fd, termios.TCSAFLUSH, alt)
