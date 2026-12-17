"""Offline-Tests: Funktionstaste 'Pause' steuert nur Sonos, mit YouTube-Schutz."""
import sys
from collections import deque
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.engine import Engine  # noqa: E402


class FakeSonos:
    def __init__(self, states, paused_by_us=()):
        self.selected_uids = set()
        self._groups = [SimpleNamespace(uid=u, transport_state=s, paused_by_us=u in paused_by_us)
                        for u, s in states.items()]
        self._rts = {g.uid: SimpleNamespace(paused_by_us=g.paused_by_us) for g in self._groups}
        self.toggled = []

    def groups(self):
        return self._groups

    def get_runtime(self, uid):
        return self._rts.get(uid)

    def toggle_play_pause(self, uid=None):
        self.toggled.append(uid)


def _engine(states, peaks=None, paused_by_us=()):
    eng = object.__new__(Engine)
    eng.cfg = SimpleNamespace(trigger_apps=["msedge.exe", "chrome.exe"], threshold=0.05)
    eng.sonos = FakeSonos(states, paused_by_us)
    eng.monitor = SimpleNamespace(process_peaks=peaks or {})
    eng.events = deque(maxlen=50)
    return eng


def test_pause_taste_pausiert_laufendes_sonos_auch_wenn_youtube_laeuft():
    eng = _engine({"g1": "PLAYING"}, peaks={"msedge.exe": 0.4})
    assert eng.media_key_pause() == "pause"
    assert eng.sonos.toggled == ["g1"]


def test_pause_taste_startet_sonos_nicht_mitten_ins_video():
    eng = _engine({"g1": "PAUSED_PLAYBACK"}, peaks={"msedge.exe": 0.4})
    assert eng.media_key_pause() == "blocked"
    assert eng.sonos.toggled == []


def test_pause_taste_startet_sonos_wenn_pc_still():
    eng = _engine({"g1": "PAUSED_PLAYBACK"}, peaks={"msedge.exe": 0.001, "spotify.exe": 0.5})
    assert eng.media_key_pause() == "play"
    assert eng.sonos.toggled == ["g1"]


def test_pause_taste_haelt_auto_pause_dauerhaft_an():
    # Auto-Pause hat Sonos angehalten -> Pause-Taste: bleibt aus, kein Auto-Fortsetzen
    eng = _engine({"g1": "PAUSED_PLAYBACK"}, paused_by_us={"g1"})
    assert eng.media_key_pause() == "pause"
    assert eng.sonos.toggled == []
    assert eng.sonos.get_runtime("g1").paused_by_us is False
