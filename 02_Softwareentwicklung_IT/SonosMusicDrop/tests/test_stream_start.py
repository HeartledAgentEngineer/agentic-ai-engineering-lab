"""Offline-Tests: Stream-Start, wenn der Coordinator nicht antwortet (Befund 10.11.2026,
18:06: Moves .32 im Akku-Schlaf -> ConnectTimeout an /ZoneGroupTopology/Control)."""
import sys
import threading
from collections import deque
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.engine as engine_mod  # noqa: E402
from src.engine import Engine, StreamError  # noqa: E402
from src.sonos_controller import GroupInfo, PairMember  # noqa: E402


def _gruppe(uid, ip, member_uids):
    return GroupInfo(uid=uid, name="Moves", label="Moves", member_names=["Moves"],
                     coordinator_ip=ip,
                     members=[PairMember(uid=u, ip=ip, name="Moves", side="R") for u in member_uids])


class FakeRuntime:
    def __init__(self, info):
        self.info = info


class FakeSonos:
    def __init__(self, gruppen, nach_discover=None, schlafend=()):
        self._gruppen = {g.uid: g for g in gruppen}
        self._nach = nach_discover
        self.schlafend = set(schlafend)
        self.excluded_uids, self.discovers, self.stops, self.played = set(), 0, [], []

    def get_runtime(self, uid):
        g = self._gruppen.get(uid)
        return FakeRuntime(g) if g else None

    def groups(self):
        return list(self._gruppen.values())

    def discover(self):
        self.discovers += 1
        if self._nach is not None:
            self._gruppen = {g.uid: g for g in self._nach}
        return self.groups()

    def play_uri(self, uid, url, title=""):
        if uid in self.schlafend:
            raise requests.exceptions.ConnectTimeout("Connection to 192.168.178.32 timed out.")
        self.played.append(uid)

    def stop_now(self, uids):
        self.stops.append(list(uids))


class FakeStream:
    running = False

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def url(self, ip):
        return f"http://{ip}:8765/pc.mp3"


def _engine(sonos, monkeypatch):
    monkeypatch.setattr(engine_mod, "local_ip_towards", lambda ip: "192.168.178.2")
    eng = Engine.__new__(Engine)                     # ohne Audio/COM/Recovery-Datei
    eng.sonos, eng.stream = sonos, FakeStream()
    eng.stream_uid, eng._stream_started_at = None, 0.0
    eng.events, eng._discover_lock, eng.discovering = deque(maxlen=50), threading.Lock(), False
    return eng


def test_neuer_coordinator_nach_neu_einlesen_wird_genutzt(monkeypatch):
    alt = _gruppe("uR", "192.168.178.32", ["uR", "uL"])
    neu = _gruppe("uL", "192.168.178.130", ["uL", "uR"])    # Partner hat übernommen
    sonos = FakeSonos([alt], nach_discover=[neu], schlafend={"uR"})
    eng = _engine(sonos, monkeypatch)
    url = eng.start_stream("uR")
    assert sonos.discovers == 1 and sonos.played == ["uL"]
    assert eng.stream_uid == "uL" and url.endswith("/pc.mp3")
    assert sonos.stops == []                                # kein Stopp an die schlafende Box


def test_box_schlaeft_weiter_verstaendliche_meldung(monkeypatch):
    g = _gruppe("uR", "192.168.178.32", ["uR"])
    sonos = FakeSonos([g], schlafend={"uR"})
    eng = _engine(sonos, monkeypatch)
    with pytest.raises(StreamError, match="schläft die Box"):
        eng.start_stream("uR")
    assert sonos.discovers == 1 and sonos.stops == []
    assert not eng.stream.running and eng.stream_uid is None
    assert "uR" not in sonos.excluded_uids                  # Ducking wieder freigegeben


def test_gruppe_nach_neu_einlesen_verschwunden(monkeypatch):
    g = _gruppe("uR", "192.168.178.32", ["uR"])
    sonos = FakeSonos([g], nach_discover=[], schlafend={"uR"})
    eng = _engine(sonos, monkeypatch)
    with pytest.raises(StreamError, match="nicht erreichbar"):
        eng.start_stream("uR")


def test_anderer_fehler_wird_nicht_wiederholt(monkeypatch):
    g = _gruppe("uR", "192.168.178.32", ["uR"])
    sonos = FakeSonos([g])

    def kaputt(uid, url, title=""):
        raise ValueError("UPnP Error 714")
    sonos.play_uri = kaputt
    eng = _engine(sonos, monkeypatch)
    with pytest.raises(ValueError):
        eng.start_stream("uR")
    assert sonos.discovers == 0 and sonos.stops == [["uR"]]   # bisheriger Aufräumweg
