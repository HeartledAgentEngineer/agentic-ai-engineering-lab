"""Zeigt für jede Sonos-Gruppe, welche Status-Abfrage klappt und welche scheitert.

    .venv/Scripts/python.exe tools/check_status.py
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

from src.sonos_controller import SonosController  # noqa: E402


def probe(label, fn):
    try:
        print(f"    OK   {label}: {fn()}")
    except Exception as exc:
        print(f"    FEHL {label}: {type(exc).__name__}: {exc}")
        tb = traceback.extract_tb(exc.__traceback__)
        print(f"         an {tb[-1].filename.split('site-packages')[-1]}:{tb[-1].lineno}")


ctl = SonosController()
for g in ctl.discover():
    rt = ctl.get_runtime(g.uid)
    c = rt.coordinator
    print(f"\n{g.label}  (Coordinator {c.ip_address})  Status im Programm: {g.transport_state}")
    print("  Mitglieder:", [(m.name, m.ip, m.side, "sichtbar" if m.visible else "unsichtbar") for m in g.members])
    probe("Transport", lambda: c.get_current_transport_info()["current_transport_state"])
    probe("Gruppen-Lautstärke", lambda: ctl._get_group_volume(rt))
    for pair in g.pairs:
        probe(f"Paar-Gerät {pair.primary_uid}", lambda: ctl._member_device(rt, pair.primary_uid).ip_address)
        for m in pair.members:
            ch = "LF" if m.side == "L" else "RF"
            probe(f"Kanal {ch} ({m.ip})", lambda: ctl._get_channel_volume(ctl._member_device(rt, pair.primary_uid), ch))
            probe(f"Master ({m.ip})", lambda: ctl._get_master_volume(ctl._member_device(rt, m.uid)))
ctl.stop(timeout=1)
