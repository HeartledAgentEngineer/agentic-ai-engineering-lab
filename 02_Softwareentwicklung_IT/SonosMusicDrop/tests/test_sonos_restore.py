"""Offline-Tests: Spreizung der Box-Lautstärken bleibt beim Ducking erhalten und
der Worker verwirft keine Paar-Befehle mehr (Live-Befund 10.11.2026: 12/10 -> 11/11)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.sonos_controller import (  # noqa: E402
    GroupInfo, SonosController, _collapse_commands, _GroupRuntime,
)


class FakeRC:
    def __init__(self, box):
        self.box = box

    def GetVolume(self, args):
        if not self.box.ok:
            raise TimeoutError("Box schläft")
        return {"CurrentVolume": str(self.box.master)}

    def SetVolume(self, args):
        self.box.master = int(dict(args)["DesiredVolume"])


class Box:
    def __init__(self, uid, master, ok=True):
        self.uid, self.ip_address, self.master, self.ok = uid, f"10.0.0.{len(uid)}", master, ok
        self.renderingControl = FakeRC(self)


class FakeGRC:
    """Wie live beobachtet: SetGroupVolume gleicht die Boxen an (Spreizung geht verloren)."""

    def __init__(self, group):
        self.group = group

    def SnapshotGroupVolume(self, args):
        pass

    def GetGroupVolume(self, args):
        ms = [b.master for b in self.group.members]
        return {"CurrentVolume": str(round(sum(ms) / len(ms)))}

    def SetGroupVolume(self, args):
        for b in self.group.members:
            b.master = int(dict(args)["DesiredVolume"])


class Coordinator(Box):
    def get_current_transport_info(self):
        return {"current_transport_state": "PLAYING"}


class FakeGroup:
    def __init__(self, members):
        self.members, self.uid = members, "g1"
        self.coordinator = members[0]
        self.coordinator.groupRenderingControl = FakeGRC(self)


def _setup(masters=(12, 12, 10), ok=(True, True, True)):
    boxen = [Coordinator("uA", masters[0], ok[0])]
    boxen += [Box("u" + "B" * (i + 1), m, k) for i, (m, k) in enumerate(zip(masters[1:], ok[1:]))]
    ctl = SonosController(duck_volume_percent=0, restore_ramp_seconds=0.15)
    ctl.ignore_transport_state = True
    info = GroupInfo(uid="g1", name="Wohnen", label="Wohnen", member_names=["Wohnen"],
                     coordinator_ip=boxen[0].ip_address)
    rt = _GroupRuntime(group=FakeGroup(boxen), info=info)
    ctl._groups["g1"] = rt
    return ctl, rt, boxen


def test_spreizung_bleibt_nach_duck_und_restore_erhalten():
    ctl, rt, boxen = _setup()
    ctl._refresh_states()                     # Poller: Snapshot + Box-Werte vorab
    assert rt.snapshot_masters == {"uA": 12, "uB": 12, "uBB": 10}
    ctl._do_duck(rt)
    assert [b.master for b in boxen] == [0, 0, 0]
    ctl._do_restore(rt)
    assert [b.master for b in boxen] == [12, 12, 10]
    assert not rt.ducked and rt.saved_masters is None


def test_ohne_box_werte_rueckfall_auf_gruppen_rampe():
    ctl, rt, boxen = _setup(ok=(True, True, False))   # eine Box liefert keinen Master-Wert
    ctl._refresh_states()
    assert rt.snapshot_masters is None
    boxen[2].ok = True
    ctl._do_duck(rt)
    ctl._do_restore(rt)
    assert [b.master for b in boxen] == [11, 11, 11]  # altes Verhalten, aber kein Box bleibt auf 0
    assert not rt.ducked


def test_manuelle_aenderung_waehrend_ducking_wird_respektiert():
    ctl, rt, boxen = _setup()
    ctl._refresh_states()
    ctl._do_duck(rt)
    for b in boxen:
        b.master = 7                           # Nutzer dreht in der Sonos-App
    ctl._do_restore(rt)
    assert [b.master for b in boxen] == [7, 7, 7]
    assert not rt.ducked


def test_restore_bricht_nur_bei_neuem_zustandsbefehl_ab():
    ctl, rt, boxen = _setup()
    ctl._refresh_states()
    ctl._do_duck(rt)
    rt.cmd_queue.put(("pair_vol", "a|b", 20))  # Paar-Befehl: Rampe läuft trotzdem durch
    ctl._do_restore(rt)
    assert [b.master for b in boxen] == [12, 12, 10]

    ctl._refresh_states()
    rt.cmd_queue.get_nowait()
    ctl._do_duck(rt)
    rt.cmd_queue.put(("duck",))               # erneutes Sprechen -> Rampe abbrechen
    ctl._do_restore(rt)
    assert rt.ducked and rt.saved_masters == {"uA": 12, "uB": 12, "uBB": 10}


def test_queue_verwirft_keine_paar_befehle():
    batch = [("pair_vol", "moves", 12), ("duck",), ("pair_vol", "roams", 10),
             ("seiten_probe", "moves", "L", 1.0), ("restore",), ("balance", "moves", 100, 90)]
    assert _collapse_commands(batch) == [
        ("pair_vol", ("moves", 12)), ("pair_vol", ("roams", 10)),
        ("seiten_probe", ("moves", "L", 1.0)), ("restore", ()), ("balance", ("moves", 100, 90)),
    ]


def test_von_zustandsbefehlen_zaehlt_nur_der_letzte():
    assert _collapse_commands([("duck",), ("restore",), ("pause",)]) == [("pause", ())]
    assert _collapse_commands([("pair_vol", "x", 5)]) == [("pair_vol", ("x", 5))]
