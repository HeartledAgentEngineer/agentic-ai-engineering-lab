"""Nur von pc_fenster gestartete Konsole. Markierung vor CLI-Start, auch bei Serverneustart."""
import ctypes as c
from ctypes import wintypes as w
import subprocess
import sys


def main():
    kernel = c.WinDLL("kernel32", use_last_error=True)
    api = c.WinDLL("user32")
    kernel.GetConsoleWindow.restype = w.HWND
    kernel.CreateMutexW.restype = w.HANDLE
    marke = sys.argv[1]
    # Bis zum Prozessende halten. Auch zwei gleichzeitige Aufrufe starten nur eine CLI.
    if not kernel.CreateMutexW(None, False, "Local\\" + marke) or c.get_last_error() == 183:
        return 2
    win = w.HWND(kernel.GetConsoleWindow())
    name, pid = c.create_unicode_buffer(80), w.DWORD()
    api.GetClassNameW(win, name, len(name))
    api.GetWindowThreadProcessId(win, c.byref(pid))
    if (name.value != "ConsoleWindowClass" or not pid.value or not api.IsWindowVisible(win)
            or not api.SetPropW(win, marke, w.HANDLE(pid.value))):
        return 3
    with subprocess.Popen(sys.argv[2:], shell=False) as kind:
        while True:
            try:
                return kind.wait()
            except KeyboardInterrupt:
                continue  # Strg+C gehört dem interaktiven Programm.


if __name__ == "__main__":
    sys.exit(main())
