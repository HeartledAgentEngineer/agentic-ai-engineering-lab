"""Misst, wie lange MicTrigger.poll() mit dem echten Gate braucht (Ziel: << 50 ms).

    .venv/Scripts/python.exe tools/check_mic_poll_timing.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audio_sessions import com_thread_init  # noqa: E402
from src.mic_monitor import MicTrigger  # noqa: E402

com_thread_init()
fake = "--fake-gate" in sys.argv  # Vergleich: schnelles Schein-Gate im selben Thread-Modell
mic = MicTrigger(enabled=lambda: True, threshold=lambda: 0.05,
                 gate_fn=(lambda: (False, [])) if fake else None, async_gate=True)
print("Gate:", "Schein-Gate" if fake else "echtes WASAPI-Gate")
times = []
t_end = time.monotonic() + 3.0
while time.monotonic() < t_end:
    t = time.perf_counter()
    mic.poll(time.monotonic())
    times.append((time.perf_counter() - t) * 1000)
    time.sleep(0.05)
mic.close()
print(f"poll(): {len(times)} Aufrufe, max {max(times):.1f} ms, Mittel {sum(times) / len(times):.2f} ms")
rest = times[1:]
print(f"ohne 1. Aufruf: max {max(rest):.1f} ms | Aufrufe > 20 ms: {sum(t > 20 for t in rest)} "
      f"| 1. Aufruf: {times[0]:.1f} ms")
print(f"Gate-Thread sauber beendet: {mic._gate_thread is None}")
print(f"Mikro benutzt von: {mic.users or '-'}  | Fehler: {mic.error or '-'}")
