"""Prüft, ob der AudioMonitor im GUI-Prozess einen (stummen) Testton erkennt.

    python tools/test_gui_detect.py [--no-gui]
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.audio_monitor import AudioMonitor  # noqa: E402

no_gui = "--no-gui" in sys.argv
mon = AudioMonitor(lambda: ["python.exe"], lambda: 0.015, lambda: 1.0)
mon.start()

tone = subprocess.Popen([sys.executable, str(ROOT / "tools" / "silent_tone.py"), "--pattern", "4"],
                        stdout=subprocess.PIPE, text=True)
line = tone.stdout.readline().strip()   # "pid=... muted=True" -> Ton läuft ab jetzt
t_play = time.monotonic()
samples = []


def sample():
    samples.append((round(time.monotonic() - t_play, 2), mon.state.value,
                    round(mon.process_peaks.get("python.exe", -1), 3)))


if no_gui:
    for _ in range(6):
        time.sleep(0.5)
        sample()
else:
    import customtkinter as ctk

    app = ctk.CTk()
    app.geometry("300x100")

    def tick(n=[0]):
        sample()
        n[0] += 1
        if n[0] < 6:
            app.after(500, tick)
        else:
            app.destroy()

    app.after(500, tick)
    app.mainloop()

tone.wait()
mon.stop()
print("GUI" if not no_gui else "ohne GUI", "| Ton:", line)
for s in samples:
    print("  t=%.2fs  %-9s python.exe-peak=%s" % s)
