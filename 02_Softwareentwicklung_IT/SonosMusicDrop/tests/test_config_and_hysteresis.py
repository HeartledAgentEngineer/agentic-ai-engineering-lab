"""Offline-Tests: Konfigurations-Roundtrip (inkl. Mikrofon-Felder) und Hysterese."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audio_monitor import Hysteresis, State  # noqa: E402
from src.config import Config  # noqa: E402


# ---------------------------------------------------------------- Config
def test_roundtrip_keeps_mic_fields(tmp_path):
    cfg = Config()
    cfg.mic_enabled = False
    cfg.mic_threshold = 0.075
    cfg.trigger_apps = ["chrome.exe", "powershell.exe"]
    path = tmp_path / "config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.mic_enabled is False
    assert again.mic_threshold == 0.075
    assert "powershell.exe" in again.trigger_apps


def test_old_config_without_mic_keys_gets_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"trigger_apps": ["chrome.exe"], "threshold": 0.02}),
                    encoding="utf-8")
    cfg = Config.load(path)
    assert cfg.mic_enabled is True
    assert cfg.mic_threshold == 0.05


# ------------------------------------------------------------ Hysterese
def test_speaking_immediately_and_hold_time():
    h = Hysteresis(2.0)
    assert h.update(True, 10.0) is State.SPEAKING
    assert h.update(False, 11.0) is None     # innerhalb der Hold-Time
    assert h.update(False, 11.9) is None
    assert h.update(False, 12.1) is State.IDLE


def test_reset():
    h = Hysteresis(1.0)
    h.update(True, 5.0)
    h.reset()
    assert h.state is State.IDLE
