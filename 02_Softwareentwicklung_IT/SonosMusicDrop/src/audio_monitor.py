"""WASAPI-Session-Peak-Detektor mit Hysterese-State-Machine.

* 50-ms-Loop über alle Audio-Sessions aller aktiven Wiedergabegeräte.
* ``IDLE -> SPEAKING`` sofort, sobald eine Trigger-App ``peak > threshold`` hat.
* Zweite Quelle: der Mikrofon-Trigger (``mic_monitor.MicTrigger``) – eigenes
  Sprechen dämpft, egal in welcher App aufgenommen wird (Gate + Pegel).
* ``SPEAKING -> IDLE`` erst, wenn ``hold_time_seconds`` lang ununterbrochen
  Stille herrscht (Sprechpausen beim Vorlesen lassen die Musik nicht pumpen).

CLI:  python -m src.audio_monitor [--trigger chrome.exe ...]
"""
from __future__ import annotations

import logging
import os
import threading
import time
from enum import Enum
from typing import Callable, Iterable

from .audio_sessions import SessionInfo, SessionScanner, aggregate_by_process, com_thread_init
from .mic_monitor import MicTrigger

log = logging.getLogger("monitor")

# Diese Prozesse lösen nie aus (sie SIND die Musik bzw. System-Sounds)
NEVER_TRIGGER = {"spotify.exe", "system", "audiodg.exe"}


class State(str, Enum):
    IDLE = "IDLE"
    SPEAKING = "SPEAKING"


class Hysteresis:
    """Reine Logik, ohne Seiteneffekte – leicht testbar."""

    def __init__(self, hold_time_seconds: float = 2.5) -> None:
        self.hold_time_seconds = hold_time_seconds
        self.state = State.IDLE
        self._last_active = 0.0

    def update(self, active: bool, now: float) -> State | None:
        """Gibt den neuen Zustand zurück, falls ein Wechsel stattfand, sonst None."""
        if active:
            self._last_active = now
            if self.state is State.IDLE:
                self.state = State.SPEAKING
                return self.state
        elif self.state is State.SPEAKING and now - self._last_active >= self.hold_time_seconds:
            self.state = State.IDLE
            return self.state
        return None

    def reset(self) -> None:
        self.state = State.IDLE
        self._last_active = 0.0


TickHook = Callable[[list[SessionInfo], float], None]


class AudioMonitor:
    """Hintergrund-Thread: misst Peaks, treibt die State-Machine, ruft Callbacks.

    Alle Callbacks laufen im Monitor-Thread (COM ist dort initialisiert) und
    müssen schnell zurückkehren – Netzwerkzugriffe gehören in eigene Threads.
    """

    def __init__(
        self,
        triggers: Callable[[], Iterable[str]],
        threshold: Callable[[], float],
        hold_time: Callable[[], float],
        on_speech_start: Callable[[str], None] | None = None,
        on_speech_end: Callable[[], None] | None = None,
        mic: MicTrigger | None = None,
        interval: float = 0.05,
    ) -> None:
        self._triggers = triggers
        self._threshold = threshold
        self._hold_time = hold_time
        self.on_speech_start = on_speech_start
        self.on_speech_end = on_speech_end
        self.mic = mic
        self.interval = interval
        self.tick_hooks: list[TickHook] = []
        self.hysteresis = Hysteresis(hold_time())
        # Für GUI/CLI lesbare Momentaufnahme
        self.process_peaks: dict[str, float] = {}
        self.trigger_peak = 0.0
        self.active_trigger: str | None = None
        self.loop_ms = 0.0
        self._own_pid = os.getpid()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def state(self) -> State:
        return self.hysteresis.state

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="audio-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        if self.mic is not None:
            self.mic.close()

    def force_idle(self) -> None:
        """State zurücksetzen (z. B. bei Bypass), ohne on_speech_end auszulösen."""
        self.hysteresis.reset()

    # ------------------------------------------------------------------
    def _run(self) -> None:
        com_thread_init()
        scanner = SessionScanner()
        next_tick = time.perf_counter()
        while not self._stop.is_set():
            t0 = time.perf_counter()
            try:
                self._tick(scanner, time.monotonic())
            except Exception:
                log.exception("Fehler im Monitor-Loop")
            self.loop_ms = (time.perf_counter() - t0) * 1000
            next_tick += self.interval
            delay = next_tick - time.perf_counter()
            if delay < 0:  # hinterher -> nicht nachholen, neu takten
                next_tick = time.perf_counter()
                delay = 0
            self._stop.wait(delay)

    def _tick(self, scanner: SessionScanner, now: float) -> None:
        sessions = [s for s in scanner.scan() if s.pid != self._own_pid]
        peaks = aggregate_by_process(sessions)
        self.process_peaks = peaks

        triggers = {t.lower() for t in self._triggers()} - NEVER_TRIGGER
        threshold = self._threshold()
        best_name, best_peak = None, 0.0
        for name in triggers:
            p = peaks.get(name, 0.0)
            if p > best_peak:
                best_name, best_peak = name, p
        app_active = best_peak > threshold

        mic_active = False
        if self.mic is not None:
            try:
                self.mic.poll(now)
                mic_active = self.mic.speaking
            except Exception:
                log.exception("Mikrofon-Trigger fehlgeschlagen")

        active = app_active or mic_active
        if app_active:
            self.active_trigger = best_name
        elif mic_active:
            self.active_trigger = "Mikrofon"
        self.trigger_peak = max(
            best_peak, self.mic.peak if (self.mic is not None and self.mic.in_use) else 0.0)

        self.hysteresis.hold_time_seconds = self._hold_time()
        changed = self.hysteresis.update(active, now)
        if changed is State.SPEAKING:
            source = self.active_trigger or "?"
            log.info("SPEAKING (%s, peak=%.3f)", source, self.trigger_peak)
            if self.on_speech_start:
                self.on_speech_start(source)
        elif changed is State.IDLE:
            log.info("IDLE")
            self.active_trigger = None
            if self.on_speech_end:
                self.on_speech_end()

        for hook in self.tick_hooks:
            try:
                hook(sessions, now)
            except Exception:
                log.exception("Tick-Hook fehlgeschlagen")


# ----------------------------------------------------------------------
# CLI: Live-Peaks im Terminal
# ----------------------------------------------------------------------
def _bar(value: float, width: int = 30) -> str:
    n = min(width, int(round(value * width * 4)))  # x4, damit leise Sprache sichtbar ist
    return "█" * n + "·" * (width - n)


def _cli() -> None:
    import argparse
    import sys

    from .config import Config

    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    p = argparse.ArgumentParser(description="Audio-Sessions und Peaks live anzeigen")
    p.add_argument("--trigger", nargs="*", help="Trigger-Prozesse (Default: aus config.json)")
    p.add_argument("--seconds", type=float, default=0, help="Nach N Sekunden beenden (0 = Strg+C)")
    args = p.parse_args()
    cfg = Config.load()
    triggers = [t.lower() for t in (args.trigger if args.trigger is not None else cfg.trigger_apps)]

    mon = AudioMonitor(lambda: triggers, lambda: cfg.threshold, lambda: cfg.hold_time_seconds)
    mon.start()
    print(f"Trigger: {', '.join(triggers) or '–'} | Schwelle {cfg.threshold} | "
          f"Hold {cfg.hold_time_seconds}s   (Strg+C beendet)\n")
    t_end = time.monotonic() + args.seconds if args.seconds else None
    lines_printed = 0
    try:
        while t_end is None or time.monotonic() < t_end:
            time.sleep(0.2)
            peaks = dict(sorted(mon.process_peaks.items()))
            out = [f"Zustand: {mon.state.value:9s} Trigger-Peak {mon.trigger_peak:.3f}  "
                   f"Loop {mon.loop_ms:.1f} ms"]
            if not peaks:
                out.append("  (keine Audio-Sessions)")
            for name, peak in peaks.items():
                mark = "*" if name in triggers else " "
                out.append(f" {mark}{name:28s} {peak:6.3f} {_bar(peak)}")
            if lines_printed:
                sys.stdout.write(f"\x1b[{lines_printed}F\x1b[J")  # Cursor hoch, Rest löschen
            sys.stdout.write("\n".join(out) + "\n")
            sys.stdout.flush()
            lines_printed = len(out)
    except KeyboardInterrupt:
        pass
    finally:
        mon.stop()


if __name__ == "__main__":
    _cli()
