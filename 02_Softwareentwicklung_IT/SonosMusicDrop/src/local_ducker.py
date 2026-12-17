"""Lokales Ducking von Windows-Audio-Sessions (z. B. Spotify.exe) via ISimpleAudioVolume.

Läuft als Tick-Hook im 50-ms-Loop des AudioMonitor (COM-Thread) – dadurch
kein eigener Thread nötig und die Wiederherstellungs-Rampe ist automatisch
im 50-ms-Raster.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable

from .audio_sessions import SessionInfo
from .recovery import RecoveryStore

log = logging.getLogger("local")

USER_CHANGE_TOLERANCE = 0.02


class LocalAppDucker:
    def __init__(
        self,
        process_names: Callable[[], set[str]],
        level: Callable[[], float],          # 0..1 Anteil der Original-Lautstärke
        ramp_seconds: Callable[[], float],
        enabled: Callable[[], bool],
        recovery: RecoveryStore | None = None,
        tick_interval: float = 0.05,
    ) -> None:
        self._names = process_names
        self._level = level
        self._ramp = ramp_seconds
        self._enabled = enabled
        self._recovery = recovery
        self._tick = tick_interval
        self._want_duck = False
        self._lock = threading.Lock()
        self._saved: dict[str, tuple[str, float]] = {}   # instance-id -> (prozess, original)
        self._last_set: dict[str, float] = {}

    # Thread-sicher aus jedem Thread aufrufbar
    def duck(self) -> None:
        with self._lock:
            self._want_duck = True

    def restore(self) -> None:
        with self._lock:
            self._want_duck = False

    @property
    def is_ducked(self) -> bool:
        return bool(self._saved)

    # ------------------------------------------------------------------
    def tick(self, sessions: list[SessionInfo], now: float) -> None:
        with self._lock:
            want = self._want_duck and self._enabled()
        names = {n.lower() for n in self._names()}
        seen: set[str] = set()
        for s in sessions:
            if s.name not in names:
                continue
            try:
                key = s.control.GetSessionInstanceIdentifier()
                sv = s.simple_volume()
                cur = float(sv.GetMasterVolume())
            except Exception:
                continue
            seen.add(key)
            if want:
                if key not in self._saved:
                    self._saved[key] = (s.name, cur)
                    if self._recovery:
                        self._recovery.put("local", s.name, cur)
                    log.info("Ducking %s: %.2f -> %.2f", s.name, cur, cur * self._level())
                target = self._saved[key][1] * self._level()
                if abs(cur - target) > 0.001:
                    sv.SetMasterVolume(target, None)
                self._last_set[key] = target
            elif key in self._saved:
                name, original = self._saved[key]
                last = self._last_set.get(key, cur)
                if abs(cur - last) > USER_CHANGE_TOLERANCE:
                    log.info("%s: Lautstärke manuell geändert – kein Restore", name)
                    self._forget(key)
                    continue
                steps = max(1.0, self._ramp() / self._tick)
                new = min(original, cur + original / steps)
                sv.SetMasterVolume(new, None)
                self._last_set[key] = new
                if new >= original - 1e-4:
                    log.info("Restore %s: -> %.2f", name, original)
                    self._forget(key)
        # Sessions, die verschwunden sind (App beendet), nicht ewig mitschleppen
        for key in [k for k in self._saved if k not in seen and not want]:
            self._forget(key)

    def _forget(self, key: str) -> None:
        name, _ = self._saved.pop(key, ("", 0.0))
        self._last_set.pop(key, None)
        if self._recovery and not any(n == name for n, _ in self._saved.values()):
            self._recovery.remove("local", name)

    def restore_now(self, sessions: list[SessionInfo]) -> None:
        """Sofort (ohne Rampe) zurücksetzen – beim Beenden. Muss im COM-Thread laufen."""
        for s in sessions:
            try:
                key = s.control.GetSessionInstanceIdentifier()
                if key in self._saved:
                    s.simple_volume().SetMasterVolume(self._saved[key][1], None)
                    self._forget(key)
            except Exception:
                pass

    def recover(self, sessions: list[SessionInfo]) -> None:
        """Nach Absturz: gespeicherte Original-Werte pro Prozessname wiederherstellen."""
        if not self._recovery:
            return
        pending = self._recovery.pending("local")
        for s in sessions:
            if s.name in pending:
                try:
                    s.simple_volume().SetMasterVolume(float(pending[s.name]), None)
                    log.info("Recovery %s -> %.2f", s.name, pending[s.name])
                except Exception:
                    pass
        for name in pending:
            if any(s.name == name for s in sessions):
                self._recovery.remove("local", name)
