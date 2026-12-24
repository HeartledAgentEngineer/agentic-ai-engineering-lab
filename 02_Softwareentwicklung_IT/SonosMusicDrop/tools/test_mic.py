"""Live-Anzeige des Mikrofon-Triggers: wer nimmt auf (Gate) + Sprech-Pegel.

    .venv\\Scripts\\python.exe tools\\test_mic.py [--seconds N]

Zum Kalibrieren sprich normal ins Mikrofon und lies den angezeigten Peak ab –
er sollte über der Mikrofon-Schwelle liegen (Dashboard-Slider bzw.
``mic_threshold`` in config.json), damit das Ducking auslöst.

Es wird nichts aufgezeichnet oder gespeichert – nur der Block-Peak gemessen.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.audio_sessions import com_thread_init  # noqa: E402
from src.config import Config  # noqa: E402
from src.mic_monitor import MicTrigger  # noqa: E402


def bar(v: float, width: int = 30) -> str:
    n = min(width, int(round(v * width * 4)))
    return "#" * n + "." * (width - n)


def main() -> None:
    p = argparse.ArgumentParser(description="Mikrofon-Trigger live anzeigen")
    p.add_argument("--seconds", type=float, default=0, help="nach N Sekunden beenden (0 = Strg+C)")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

    cfg = Config.load()
    com_thread_init()
    mic = MicTrigger(enabled=lambda: True, threshold=lambda: cfg.mic_threshold,
                     hold=lambda: cfg.mic_hold_seconds)

    print(f"Mikrofon-Schwelle: {cfg.mic_threshold:.3f}  |  Nachlauf: "
          f"{cfg.mic_hold_seconds:.1f} s (GUI-Slider)  –  Strg+C beendet")
    t_end = time.monotonic() + args.seconds if args.seconds else None
    try:
        while t_end is None or time.monotonic() < t_end:
            mic.poll(time.monotonic())
            state = "SPRICHT" if mic.speaking else ""
            users = ", ".join(mic.users) if mic.users else "frei"
            line = f"{mic.peak:6.3f} |{bar(mic.peak)}| {state:8s} Gate: {users[:36]:36s}"
            if mic.error:
                line += f"  Fehler: {mic.error[:50]}"
            print("\r" + line[:150], end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        mic.close()
        print()


if __name__ == "__main__":
    main()
