"""Windows-Konsole für #583. Nur das eigene, zur Sitzung markierte Fenster bewegen."""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import subprocess
import sys
import time

from .pc_terminal import Halt, raster
from .terminal_backend import umgebung_bauen

# Prozesshandle behalten, auch falls Windows das Fenster erst nach dem Timeout anzeigt.
_starts = {}


class Desktop:
    def __init__(self):
        self.api = c.WinDLL("user32", use_last_error=True)
        self.api.GetPropW.restype = w.HANDLE
        r = w.RECT()
        if not self.api.SystemParametersInfoW(48, 0, c.byref(r), 0):  # SPI_GETWORKAREA
            raise Halt("Arbeitsfläche fehlt")
        self.flaeche = r.left, r.top, r.right, r.bottom

    def _pid(self, hwnd):
        pid = w.DWORD()
        self.api.GetWindowThreadProcessId(w.HWND(hwnd), c.byref(pid))
        return pid.value

    def _fenster(self, marke):
        treffer = []

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def pruefen(hwnd, _):
            win = w.HWND(hwnd)
            if not self.api.IsWindowVisible(win):
                return True
            nummer = self._pid(hwnd)
            if not nummer or nummer != self.api.GetPropW(win, marke):
                return True
            name = c.create_unicode_buffer(80)
            self.api.GetClassNameW(win, name, len(name))
            if name.value == "ConsoleWindowClass":
                treffer.append(hwnd)
            return True

        if not self.api.EnumWindows(pruefen, 0) or len(treffer) > 1:
            raise Halt("Fenster nicht eindeutig")
        return treffer[0] if treffer else None

    def oeffnen(self, z):
        marke = z.marke()
        hwnd = self._fenster(marke)
        if hwnd:
            return hwnd, "wiederverwendet"
        prozess = _starts.get(marke)
        neu = not prozess or prozess.poll() is not None
        if neu:
            host = Path(os.environ["SystemRoot"]) / "System32" / "conhost.exe"
            python = Path(sys.executable).with_name("python.exe")
            helfer = Path(__file__).with_name("pc_konsole.py")
            prozess = subprocess.Popen([str(host), str(python), "-I", "-S", str(helfer), marke, *z.befehl()],
                                       cwd=z.ordner, env=umgebung_bauen(), shell=False)
            _starts[marke] = prozess
        ende = time.monotonic() + 2
        while prozess.poll() is None and time.monotonic() < ende:
            hwnd = self._fenster(marke)
            if hwnd and prozess.poll() is None:
                return hwnd, "geöffnet" if neu else "wiederverwendet"
            time.sleep(0.05)
        raise Halt("kein bestätigtes Fenster")

    def stellen(self, z, hwnd, feld):
        win = w.HWND(hwnd)
        if not self._pid(hwnd) or self.api.GetPropW(win, z.marke()) != self._pid(hwnd):
            raise Halt("Fenster nicht mehr zugeordnet")
        if self.api.IsIconic(win) or (feld and self.api.IsZoomed(win)):
            self.api.ShowWindow(win, 9)  # SW_RESTORE
        if feld:
            if not self.api.MoveWindow(win, *feld, True):
                raise Halt("Anordnung fehlgeschlagen")
        else:
            self.api.SetForegroundWindow(win)


def anzeigen(ziele, gruppe):
    try:
        desktop = Desktop()
    except (AttributeError, OSError, Halt):
        return ["übersprungen – Windows-Desktop nicht verfügbar"] * len(ziele)
    fenster, resultate = {}, []
    for i, z in enumerate(ziele):
        try:
            hwnd, was = desktop.oeffnen(z)
            if hwnd in fenster:
                raise Halt("Fenster bereits berücksichtigt")
            fenster[hwnd] = i
            resultate.append(f"{z.programm} · {was}")
        except Halt as e:
            resultate.append(f"übersprungen – {e}")
        except (OSError, ValueError):
            resultate.append("übersprungen – Start fehlgeschlagen")
    if fenster:
        felder = raster(len(fenster), desktop.flaeche) if gruppe else [None] * len(fenster)
        for (hwnd, i), feld in zip(fenster.items(), felder):
            try:
                desktop.stellen(ziele[i], hwnd, feld)
            except (Halt, OSError):
                resultate[i] += " – Fenster nicht angeordnet"
    return resultate
