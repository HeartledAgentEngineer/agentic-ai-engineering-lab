"""End-to-End-Test der Engine ohne Hörbares:

* Stummer Testton (python.exe) dient als Trigger-App.
* Sonos wird auch im Zustand STOPPED gedimmt (ignore_transport_state), damit
  der Lautstärke-Pfad geprüft werden kann, ohne Musik abzuspielen.
* Ablauf: Ton 1 s, Pause 0.6 s (< Hold), Ton 1 s, danach Stille -> nach Hold-Time Restore.
"""
import logging
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
logging.basicConfig(level=logging.INFO, format="%(asctime)s.%(msecs)03d %(name)-7s %(message)s",
                    datefmt="%H:%M:%S")
logging.getLogger("soco").setLevel(logging.WARNING)

from src import recovery  # noqa: E402
from src.config import Config  # noqa: E402
from src.engine import Engine  # noqa: E402

cfg = Config(trigger_apps=["python.exe"], hold_time_seconds=1.0, duck_volume_percent=5,
             spotify_local_enabled=False)
cfg.save = lambda *a, **k: None  # echte config.json nicht anfassen
recovery.RECOVERY_PATH = Path(tempfile.gettempdir()) / "sonosmusicdrop_test_state.json"

eng = Engine(cfg)
eng.sonos.ignore_transport_state = True
eng.start()
time.sleep(2.5)  # Discovery + erster Poll (Vorab-Snapshot)


def vol():
    g = eng.sonos.groups()
    return [(x.name, x.volume, x.ducked) for x in g]


print("Start:", vol(), eng.state.value)
tone = subprocess.Popen([sys.executable, str(ROOT / "tools" / "silent_tone.py"),
                         "--pattern", "1,0.6,1"], stdout=subprocess.DEVNULL)
t0 = time.monotonic()
while time.monotonic() - t0 < 6:
    time.sleep(0.5)
    print(f"t={time.monotonic() - t0:4.1f}s  {eng.state.value:9s} {vol()}")
tone.wait()
eng.shutdown()
print("Ende:", vol())
