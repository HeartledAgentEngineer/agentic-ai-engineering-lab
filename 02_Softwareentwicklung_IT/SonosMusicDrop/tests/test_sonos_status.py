"""Offline-Tests: Status-Toleranz (schlafende Akku-Boxen), Auto-Topologie-Refresh
und getrennt gemeldete Stereopaar-Partner (Befund Moves 10.11.2026)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.sonos_controller as sc  # noqa: E402
from src.sonos_controller import (  # noqa: E402
    OFFLINE_AFTER_FAILS, GroupInfo, PairMember, SonosController, StereoPair, _GroupRuntime,
)


class FakeGRC:
    def SnapshotGroupVolume(self, args):
        pass

    def GetGroupVolume(self, args):
        return {"CurrentVolume": "9"}


class FakeDevice:
    def __init__(self, uid="uR", ip="10.0.0.1", channel="RF,RF", channel_map="",
                 visible=True, ok=True):
        self.uid, self.ip_address, self.player_name = uid, ip, "Sonos Moves Stereo"
        self._channel, self._channel_map, self._mic_enabled = channel, channel_map, "1"
        self._visible, self.ok = visible, ok
        self.groupRenderingControl = FakeGRC()

    @property
    def is_visible(self):
        return self._visible

    def get_current_transport_info(self):
        if not self.ok:
            raise TimeoutError("Box schläft")
        return {"current_transport_state": "STOPPED"}


class FakeGroup:
    def __init__(self, members, uid):
        self.members, self.uid = members, uid
        self.coordinator = members[0]


def _controller_with(device, pairs=()):
    ctl = SonosController()
    info = GroupInfo(uid="g1", name="Moves", label="Moves", member_names=["Moves"],
                     coordinator_ip=device.ip_address, pairs=list(pairs))
    ctl._groups["g1"] = _GroupRuntime(group=FakeGroup([device], "g1"), info=info)
    return ctl


def test_einzelner_fehlschlag_ist_nicht_offline():
    dev = FakeDevice(ok=False)
    ctl = _controller_with(dev)
    ctl._refresh_states()
    assert ctl.groups()[0].transport_state == "NO_RESPONSE"


def test_offline_erst_nach_mehreren_fehlschlaegen_und_auto_refresh_gedrosselt():
    dev = FakeDevice(ok=False)
    ctl = _controller_with(dev)
    calls = []
    ctl.request_rediscover = lambda: calls.append(1)
    for _ in range(OFFLINE_AFTER_FAILS):
        ctl._refresh_states()
    assert ctl.groups()[0].transport_state == "OFFLINE"
    assert calls == [1]
    for _ in range(3):              # weitere Fehlschläge: Drosselung greift
        ctl._refresh_states()
    assert calls == [1]


def test_erfolg_setzt_fehlerzaehler_zurueck():
    dev = FakeDevice(ok=False)
    ctl = _controller_with(dev)
    ctl._refresh_states()
    ctl._refresh_states()
    dev.ok = True
    ctl._refresh_states()
    rt = ctl.get_runtime("g1")
    assert rt.fail_count == 0
    assert rt.info.transport_state == "STOPPED"
    assert rt.info.volume == 9


def test_streikender_paar_partner_macht_gruppe_nicht_offline():
    dev = FakeDevice()
    kaputt = StereoPair(key="a|b", primary_uid="gibt-es-nicht",
                        members=[PairMember(uid="gibt-es-nicht", ip="x", name="x", side="L")])
    ctl = _controller_with(dev, pairs=[kaputt])
    ctl._refresh_states()
    assert ctl.groups()[0].transport_state == "STOPPED"


def test_getrennt_gemeldeter_partner_wird_dem_paar_zugeordnet(monkeypatch):
    # Wie bei den Moves: rechte Box sichtbar in Gruppe A, linke Box unsichtbar in eigener Gruppe B
    cm = "uR:RF,RF;uL:LF,LF"
    rechts = FakeDevice("uR", "10.0.0.32", "RF,RF", cm, visible=True)
    links = FakeDevice("uL", "10.0.0.130", "LF,LF", cm, visible=False)
    gruppe_a = FakeGroup([rechts], "A")
    gruppe_b = FakeGroup([links], "B")

    class Zone:
        ip_address = "10.0.0.32"
        all_groups = [gruppe_a, gruppe_b]

    monkeypatch.setattr(sc.soco, "discover", lambda timeout=3: {Zone()})
    ctl = SonosController()
    groups = ctl.discover()
    assert len(groups) == 1                               # Gruppe B bleibt unsichtbar
    g = groups[0]
    assert "Stereopaar" in g.label
    assert {m.ip for m in g.members} == {"10.0.0.32", "10.0.0.130"}
    assert any(m.separate for m in g.members if m.ip == "10.0.0.130")
    assert len(g.pairs) == 1 and {m.side for m in g.pairs[0].members} == {"L", "R"}
    rt = ctl.get_runtime(g.uid)
    assert ctl._member_device(rt, "uL") is links          # Lese-/Schreibzugriff erreicht den Partner
    ctl.stop(timeout=0.5)


def test_track_info_skip_and_group_volume():
    """Aktueller Song + Cover wird gelesen, Play/Pause & Skip/Zurück schalten um, Gesamtlautstärke setzt Gruppenwert."""
    dev = FakeDevice()
    tracks = [
        {"artist": "Daft Punk", "title": "Get Lucky", "album_art": "https://i.scdn.co/image/cover1.jpg"},
        {"artist": "Justice", "title": "D.A.N.C.E.", "album_art": "/getaa?s=1&u=spotify"},
    ]
    idx = {"i": 0, "vol": 9, "state": "STOPPED"}
    dev.get_current_track_info = lambda: tracks[idx["i"]]
    dev.get_current_transport_info = lambda: {"current_transport_state": idx["state"]}
    dev.play = lambda: idx.update(state="PLAYING")
    dev.pause = lambda: idx.update(state="PAUSED_PLAYBACK")
    dev.next = lambda: idx.update(i=(idx["i"] + 1) % len(tracks))
    dev.previous = lambda: idx.update(i=(idx["i"] - 1) % len(tracks))
    dev.groupRenderingControl.SetGroupVolume = lambda args: idx.update(vol=int(dict(args)["DesiredVolume"]))
    dev.groupRenderingControl.GetGroupVolume = lambda args: {"CurrentVolume": str(idx["vol"])}

    ctl = _controller_with(dev)
    rt = ctl.get_runtime("g1")

    ctl._refresh_states()
    assert rt.info.current_track == "Daft Punk – Get Lucky"
    assert rt.info.album_art_url == "https://i.scdn.co/image/cover1.jpg"

    ctl._do_next_track(rt)
    assert rt.info.current_track == "Justice – D.A.N.C.E."
    assert rt.info.album_art_url == "http://10.0.0.1:1400/getaa?s=1&u=spotify"

    ctl._do_prev_track(rt)
    assert rt.info.current_track == "Daft Punk – Get Lucky"

    ctl._do_toggle_play(rt)
    assert rt.info.transport_state == "PLAYING"
    ctl._do_toggle_play(rt)
    assert rt.info.transport_state == "PAUSED_PLAYBACK"

    ctl._do_group_vol(rt, 28)
    assert idx["vol"] == 28
    assert rt.info.volume == 28
