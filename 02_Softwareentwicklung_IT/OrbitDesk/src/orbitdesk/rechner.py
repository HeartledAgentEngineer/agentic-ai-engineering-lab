"""Freier Arbeitsspeicher des Rechners (#682). Ohne neue Abhängigkeit, eine Abfrage an Windows."""
from __future__ import annotations

import ctypes
import sys


class _Stand(ctypes.Structure):
    _fields_ = [("laenge", ctypes.c_ulong), ("last", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in ("gesamt", "frei", "seite_gesamt", "seite_frei", "virtuell", "virtuell_frei", "erweitert")]


def speicher_frei_gb() -> float | None:
    """Freier Speicher in GB. `None`, wenn das System keine Auskunft gibt; dann hält der Speicher niemanden auf."""
    if sys.platform != "win32":
        return None
    stand = _Stand()
    stand.laenge = ctypes.sizeof(stand)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stand)):
        return None
    return stand.frei / 1024 ** 3
