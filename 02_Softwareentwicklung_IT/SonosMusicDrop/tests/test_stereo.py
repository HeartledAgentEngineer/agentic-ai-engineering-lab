"""Offline-Tests: Stereopaar-Logik (Seiten, Mikrofon-Flag, Balance, Seiten-Probe)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.sonos_controller import (  # noqa: E402
    GroupInfo,
    PairMember,
    SonosController,
    _GroupRuntime,
    _pair_members,
    _stereo_pairs,
)
from src.gui import balance_to_channels  # noqa: E402


class FakeMember:
    def __init__(self, uid, ip, channel, mic, visible=True, channel_map=""):
        self.uid = uid
        self.ip_address = ip
        self.player_name = "Pair"
        self._channel = channel
        self._mic_enabled = mic
        self._visible = visible
        self._channel_map = channel_map

    @property
    def is_visible(self):
        return self._visible


class FakeGroup:
    def __init__(self, members):
        self.members = members
        self.coordinator = members[0] if members else None


def _paar(uid_r="uR", uid_l="uL"):
    cm = f"{uid_r}:RF,RF;{uid_l}:LF,LF"
    return (FakeMember(uid_r, "10.0.0.1", "RF,RF", "1", True, cm),
            FakeMember(uid_l, "10.0.0.2", "LF,LF", "0", False, cm))


def test_pair_members_sides_and_mic():
    rechts, links = _paar()
    roh = _pair_members(FakeGroup([rechts, links]))
    assert {r["side"] for r in roh} == {"L", "R"}
    assert {r["mic"] for r in roh} == {True, False}


def test_stereo_pairs_einzelnes_paar():
    rechts, links = _paar()
    g = FakeGroup([rechts, links])
    pairs = _stereo_pairs(g, _pair_members(g))
    assert len(pairs) == 1
    assert pairs[0].primary_uid == "uR"
    assert {m.side for m in pairs[0].members} == {"L", "R"}


def test_stereo_pairs_in_multiroom_gruppe():
    r1, l1 = _paar("mR", "mL")
    r2, l2 = _paar("rR", "rL")
    pairs = _stereo_pairs(FakeGroup([r1, l1, r2, l2]),
                          _pair_members(FakeGroup([r1, l1, r2, l2])))
    assert len(pairs) == 2
    assert all({m.side for m in p.members} == {"L", "R"} for p in pairs)


class FakeRC:
    def __init__(self):
        self.calls = []

    def GetVolume(self, args):
        werte = {"LF": 20, "RF": 30}
        return {"CurrentVolume": werte[dict(args)["Channel"]]}

    def SetVolume(self, args):
        self.calls.append(dict(args))


class FakeDevice:
    """soco-Gerät: Kanal-Aussteuerung + volle Mitgliedschaft."""

    def __init__(self, uid, ip, channel, channel_map, rc=None):
        self.uid = uid
        self.ip_address = ip
        self.player_name = "Pair"
        self._channel = channel
        self._mic_enabled = "1"
        self._channel_map = channel_map
        self._visible = True
        self.renderingControl = rc

    @property
    def is_visible(self):
        return self._visible


def _rt_mit_paar():
    cm = "uR:RF,RF;uL:LF,LF"
    rc = FakeRC()
    rechts = FakeDevice("uR", "1.1.1.1", "RF,RF", cm, rc)
    links = FakeDevice("uL", "1.1.1.2", "LF,LF", cm)
    g = FakeGroup([rechts, links])
    g.coordinator = rechts
    infos = _pair_members(g)
    info = GroupInfo(uid="u", name="P", label="P", member_names=[], coordinator_ip="1.1.1.1",
                     members=[PairMember(**r) for r in infos],
                     pairs=_stereo_pairs(g, infos))
    return _GroupRuntime(group=g, info=info), info.pairs[0].key, rc


def test_seiten_probe_mutet_and_restores(monkeypatch):
    monkeypatch.setattr("src.sonos_controller.time.sleep", lambda *_: None)
    rt, key, rc = _rt_mit_paar()
    SonosController()._do_seiten_probe(rt, key, "L", 0.01)
    calls = [(c.get("Channel"), c.get("DesiredVolume")) for c in rc.calls]
    assert calls[0] == ("RF", 0)                    # andere Seite stumm
    assert calls[-2:] == [("LF", 20), ("RF", 30)]   # exakt zurück


def test_do_balance_sets_both_channels():
    rt, key, rc = _rt_mit_paar()
    SonosController()._do_balance(rt, key, 15, 45)
    calls = [(c.get("Channel"), c.get("DesiredVolume")) for c in rc.calls]
    assert calls == [("LF", 15), ("RF", 45)]


def test_balance_to_channels():
    assert balance_to_channels(50, 20, 20) == (20, 20)     # Mitte = unverändert
    assert balance_to_channels(55, 20, 20) == (15, 25)     # nach rechts
    assert balance_to_channels(45, 30, 30) == (35, 25)     # nach links
    assert balance_to_channels(0, 50, 50) == (100, 0)      # Extrem, geklemmt
    assert balance_to_channels(100, 5, 5) == (0, 55)       # rechte Seite angehoben, links geklemmt
