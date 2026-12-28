"""Arbeitsspeicher (#682) und Prozessor (#598) des Rechners. Ohne neue Abhängigkeit, je eine Abfrage an Windows."""
from __future__ import annotations

import ctypes
import sys


class _Stand(ctypes.Structure):
    _fields_ = [("laenge", ctypes.c_ulong), ("last", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in ("gesamt", "frei", "seite_gesamt", "seite_frei", "virtuell", "virtuell_frei", "erweitert")]


def speicher_gb() -> tuple[float, float] | None:
    """Freier und gesamter Speicher in GB."""
    if sys.platform != "win32":
        return None
    stand = _Stand()
    stand.laenge = ctypes.sizeof(stand)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stand)):
        return None
    return stand.frei / 1024 ** 3, stand.gesamt / 1024 ** 3


def speicher_frei_gb() -> float | None:
    """Freier Speicher in GB. `None`, wenn das System keine Auskunft gibt; dann hält der Speicher niemanden auf."""
    stand = speicher_gb()
    return stand[0] if stand else None


def prozessor_zaehler() -> tuple[int, int] | None:
    """Leerlauf und Gesamtzeit aller Kerne seit dem Start. Die Last ergibt sich aus dem Abstand zweier Messungen."""
    if sys.platform != "win32":
        return None
    leer, kern, nutzer = (ctypes.c_ulonglong() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(leer), ctypes.byref(kern), ctypes.byref(nutzer)):
        return None
    return leer.value, kern.value + nutzer.value      # die Kernzeit enthält den Leerlauf bereits
