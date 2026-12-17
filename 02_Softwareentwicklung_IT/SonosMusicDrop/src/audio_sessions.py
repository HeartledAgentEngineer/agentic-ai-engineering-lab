"""Schlanke WASAPI-Session-Enumeration (schneller als pycaw.GetAllSessions).

pycaw.AudioUtilities.GetAllSessions() braucht auf manchen Systemen >150 ms,
weil es für jede Session ein psutil.Process-Objekt neu anlegt und das Gerät
jedes Mal neu öffnet. Für einen 50-ms-Loop cachen wir daher:
  * die IAudioSessionManager2-Instanzen aller aktiven Wiedergabegeräte
    (Refresh alle paar Sekunden, damit Gerätewechsel erkannt werden),
  * die PID -> Prozessname Zuordnung.

Alle Funktionen müssen in einem Thread laufen, in dem COM initialisiert ist
(siehe ``com_thread_init``).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import comtypes
import psutil
from comtypes import CLSCTX_ALL
from pycaw.pycaw import (
    AudioUtilities,
    IAudioMeterInformation,
    IAudioSessionControl2,
    IAudioSessionManager2,
    ISimpleAudioVolume,
)
from pycaw.callbacks import AudioSessionNotification

# EDataFlow / DEVICE_STATE Konstanten
E_RENDER = 0
DEVICE_STATE_ACTIVE = 0x1


def com_thread_init() -> None:
    """COM im aktuellen Thread initialisieren (Multithreaded Apartment)."""
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except OSError:
        # Bereits initialisiert (evtl. mit anderem Apartment-Modell) – ok.
        pass


@dataclass
class SessionInfo:
    pid: int
    name: str            # Prozessname in Kleinbuchstaben, z. B. "chrome.exe"
    peak: float          # 0.0 – 1.0
    control: object      # IAudioSessionControl2
    meter: object        # IAudioMeterInformation

    def simple_volume(self):
        return self.control.QueryInterface(ISimpleAudioVolume)


class _NewSessionFlag(AudioSessionNotification):
    """Setzt ein Flag, sobald irgendwo eine neue Audio-Session entsteht.

    Hintergrund: Ein einmal geholter IAudioSessionManager2 liefert über
    GetSessionEnumerator() neu entstandene Sessions nicht zuverlässig mit
    (beobachtet z. B., sobald im Prozess Tk/customtkinter geladen ist). Mit
    registrierter Notification werden neue Sessions sofort gemeldet und wir
    bauen die Enumeration im nächsten 50-ms-Tick neu auf.
    """

    def __init__(self, scanner: "SessionScanner") -> None:
        super().__init__()
        self._scanner = scanner

    def on_session_created(self, new_session) -> None:
        self._scanner._dirty = True


class SessionScanner:
    """Liefert schnell alle Audio-Sessions inkl. Peak-Wert."""

    DEVICE_REFRESH_S = 3.0

    def __init__(self) -> None:
        self._managers: list = []
        self._callbacks: list = []
        self._dirty = True
        self._last_device_refresh = 0.0
        self._names: dict[int, str] = {}

    # -- Geräte ---------------------------------------------------------
    def _unregister(self) -> None:
        for mgr, cb in self._callbacks:
            try:
                mgr.UnregisterSessionNotification(cb)
            except Exception:
                pass
        self._callbacks = []

    def _refresh_devices(self) -> None:
        self._unregister()
        managers = []
        try:
            enumerator = AudioUtilities.GetDeviceEnumerator()
            collection = enumerator.EnumAudioEndpoints(E_RENDER, DEVICE_STATE_ACTIVE)
            for i in range(collection.GetCount()):
                dev = collection.Item(i)
                iface = dev.Activate(IAudioSessionManager2._iid_, CLSCTX_ALL, None)
                mgr = iface.QueryInterface(IAudioSessionManager2)
                try:
                    cb = _NewSessionFlag(self)
                    mgr.RegisterSessionNotification(cb)
                    self._callbacks.append((mgr, cb))
                except Exception:
                    pass  # ohne Notification bleibt der periodische Refresh
                managers.append(mgr)
        except Exception:
            managers = []
        self._managers = managers
        self._dirty = False
        self._last_device_refresh = time.monotonic()

    def close(self) -> None:
        self._unregister()
        self._managers = []

    # -- Prozessnamen ---------------------------------------------------
    def _name_for(self, pid: int) -> str:
        name = self._names.get(pid)
        if name is None:
            if pid == 0:
                name = "system"
            else:
                try:
                    name = psutil.Process(pid).name().lower()
                except Exception:
                    name = f"pid-{pid}"
            self._names[pid] = name
            if len(self._names) > 512:
                self._names.clear()
        return name

    # -- Scan -----------------------------------------------------------
    def scan(self) -> list[SessionInfo]:
        if (self._dirty or not self._managers
                or time.monotonic() - self._last_device_refresh > self.DEVICE_REFRESH_S):
            self._refresh_devices()
        result: list[SessionInfo] = []
        for mgr in self._managers:
            try:
                enum = mgr.GetSessionEnumerator()
                count = enum.GetCount()
            except Exception:
                self._managers = []  # beim nächsten Scan neu aufbauen
                break
            for i in range(count):
                try:
                    ctl = enum.GetSession(i).QueryInterface(IAudioSessionControl2)
                    pid = ctl.GetProcessId()
                    if pid == 0:
                        continue  # Systemklänge
                    meter = ctl.QueryInterface(IAudioMeterInformation)
                    peak = float(meter.GetPeakValue())
                except Exception:
                    continue
                result.append(SessionInfo(pid, self._name_for(pid), peak, ctl, meter))
        return result


def aggregate_by_process(sessions: list[SessionInfo]) -> dict[str, float]:
    """Maximaler Peak pro Prozessname (ein Browser hat oft mehrere Sessions)."""
    peaks: dict[str, float] = {}
    for s in sessions:
        if s.peak > peaks.get(s.name, -1.0):
            peaks[s.name] = s.peak
    return peaks
