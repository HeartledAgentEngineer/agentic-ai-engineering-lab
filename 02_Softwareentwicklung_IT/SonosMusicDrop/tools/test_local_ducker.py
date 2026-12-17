"""Test: LocalAppDucker an einer stummgeschalteten Test-Session (statt Spotify)."""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.audio_sessions import SessionScanner, com_thread_init  # noqa: E402
from src.local_ducker import LocalAppDucker  # noqa: E402

tone = subprocess.Popen([sys.executable, str(ROOT / "tools" / "silent_tone.py"), "--pattern", "6"])
com_thread_init()
sc = SessionScanner()


def vol():
    for s in sc.scan():
        if s.pid == tone.pid or s.name == "python.exe" and s.pid != __import__("os").getpid():
            return round(s.simple_volume().GetMasterVolume(), 3)


for _ in range(100):
    if vol() is not None:
        break
    time.sleep(0.05)
time.sleep(0.3)
d = LocalAppDucker(lambda: {"python.exe"}, lambda: 0.15, lambda: 0.5, lambda: True)
print("vorher", vol())
d.duck()
for _ in range(3):
    d.tick(sc.scan(), time.monotonic())
    time.sleep(0.05)
print("gedimmt", vol())
d.restore()
for i in range(14):
    d.tick(sc.scan(), time.monotonic())
    time.sleep(0.05)
    if i in (2, 5, 13):
        print(f"restore t={0.05 * (i + 1):.2f}s", vol())
print("ducked-flag", d.is_ducked)
tone.wait()
