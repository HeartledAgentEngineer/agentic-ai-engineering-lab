"""Liegen gebliebene Hook-Prozesse aufräumen (#472).

Bricht Claude Code einen Hook wegen Zeitüberschreitung genau beim Start ab, kann unter Windows ein angehaltener Python-Prozess
übrig bleiben. Er hat nie eine Zeile ausgeführt, belegt nur seinen Eintrag und beendet sich nie von selbst.

Beendet wird nur, was alle Merkmale trägt: eigener Hook (`orbitdesk.claude_hook` oder der alte Paketname), älter als zehn Minuten,
null Sekunden Rechenzeit und kein lebender Elternprozess. Geprüft und beendet wird über dasselbe Handle, eine inzwischen neu vergebene
Prozessnummer kann also nicht getroffen werden. Hooks anderer Projekte bleiben unberührt. Von selbst wird nichts beendet, nur auf Ansage.
"""
from __future__ import annotations

import os
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

MINDESTALTER_S = 600.0
_HOOK = re.compile(r"""-m\s+(?:orbitdesk|master_schalter)\.claude_hook\s*$
                       |run_module\('(?:orbitdesk|master_schalter)\.claude_hook'""", re.X)
_EPOCHE = 11644473600.0      # Sekunden zwischen 1601 und 1970


@dataclass(frozen=True)
class Prozess:
    pid: int
    befehl: str
    gestartet: float
    rechenzeit: float
    eltern_leben: bool


def ist_rest(p: Prozess, jetzt: float) -> bool:
    return bool(_HOOK.search(p.befehl)) and jetzt - p.gestartet > MINDESTALTER_S and p.rechenzeit == 0 and not p.eltern_leben


def _api() -> Any:
    import ctypes
    from ctypes import wintypes as w

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = w.HANDLE
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
    k.GetProcessTimes.argtypes = [w.HANDLE, *[ctypes.POINTER(w.FILETIME)] * 4]
    k.CreateToolhelp32Snapshot.restype = w.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    return k


def _liste(k: Any) -> dict[int, tuple[int, str]]:
    """Prozessnummer → (Elternnummer, Programmname)."""
    import ctypes
    from ctypes import wintypes as w

    class Eintrag(ctypes.Structure):
        _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("modul", w.DWORD),
                    ("faeden", w.DWORD), ("eltern", w.DWORD), ("prio", w.LONG), ("flags", w.DWORD), ("name", w.WCHAR * 260)]

    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Eintrag)]
    bild = k.CreateToolhelp32Snapshot(0x2, 0)
    if bild in (None, ctypes.c_void_p(-1).value):
        return {}
    ergebnis: dict[int, tuple[int, str]] = {}
    try:
        e = Eintrag()
        e.dwSize = ctypes.sizeof(e)
        da = k.Process32FirstW(bild, ctypes.byref(e))
        while da:
            ergebnis[e.pid] = (e.eltern, e.name.lower())
            da = k.Process32NextW(bild, ctypes.byref(e))
    finally:
        k.CloseHandle(bild)
    return ergebnis


def _zeiten(k: Any, handle: Any) -> tuple[float, float] | None:
    """(Startzeit, Rechenzeit) in Sekunden."""
    import ctypes
    from ctypes import wintypes as w

    start, ende, kern, nutzer = (w.FILETIME() for _ in range(4))
    if not k.GetProcessTimes(handle, *(ctypes.byref(t) for t in (start, ende, kern, nutzer))):
        return None
    s, a, b = (((t.dwHighDateTime << 32) | t.dwLowDateTime) / 1e7 for t in (start, kern, nutzer))
    return s - _EPOCHE, a + b


def _befehl(handle: Any) -> str:
    import ctypes
    from ctypes import wintypes as w

    class Text(ctypes.Structure):
        _fields_ = [("laenge", w.USHORT), ("platz", w.USHORT), ("zeiger", ctypes.c_void_p)]

    nt = ctypes.WinDLL("ntdll")
    nt.NtQueryInformationProcess.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.POINTER(w.ULONG)]
    puffer, n = ctypes.create_string_buffer(70000), w.ULONG()
    if nt.NtQueryInformationProcess(handle, 60, puffer, len(puffer), ctypes.byref(n)) != 0:      # 60: Befehlszeile
        return ""
    t = Text.from_buffer(puffer)
    return ctypes.wstring_at(t.zeiger, t.laenge // 2) if t.zeiger else ""


@contextmanager
def _offen(k: Any, pid: int, rechte: int) -> Iterator[Any]:
    handle = k.OpenProcess(rechte, False, pid)
    try:
        yield handle
    finally:
        if handle:
            k.CloseHandle(handle)


def _eltern_leben(k: Any, eltern: int, liste: dict[int, tuple[int, str]], gestartet: float) -> bool:
    """Eine neu vergebene Nummer ist kein Elternteil: Der wäre älter als das Kind."""
    if eltern not in liste:
        return False
    with _offen(k, eltern, 0x1000) as h:
        zeiten = _zeiten(k, h) if h else None
    return zeiten is None or zeiten[0] <= gestartet      # nicht lesbar gilt als lebend


def aufraeumen(beenden: bool = False, uhr: Any = time.time) -> list[int]:
    """Prozessnummern der gefundenen Reste. Ohne `beenden` wird nur nachgesehen."""
    if os.name != "nt":
        return []
    k = _api()
    liste, gefunden = _liste(k), []
    for pid, (eltern, name) in liste.items():
        if name not in ("python.exe", "pythonw.exe") or pid == os.getpid():
            continue
        with _offen(k, pid, 0x1000 | (0x1 if beenden else 0)) as h:      # abfragen, beenden
            zeiten = _zeiten(k, h) if h else None
            if zeiten is None:
                continue
            p = Prozess(pid, _befehl(h), *zeiten, _eltern_leben(k, eltern, liste, zeiten[0]))
            if ist_rest(p, uhr()) and (not beenden or k.TerminateProcess(h, 0)):
                gefunden.append(pid)
    return gefunden


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="Liegen gebliebene Hook-Prozesse von OrbitDesk zeigen oder beenden")
    p.add_argument("--beenden", action="store_true")
    a = p.parse_args(argv)
    reste = aufraeumen(beenden=a.beenden)
    print(f"{len(reste)} hängende Hook-Prozesse {'beendet' if a.beenden else 'gefunden'}: {', '.join(map(str, reste)) or 'keine'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
