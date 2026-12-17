"""Rohe Sonos-Topologie: jede Box mit Sichtbarkeit, Kanal und Kanal-Zuordnung.

    .venv/Scripts/python.exe tools/check_topology.py
"""
import sys

import soco

sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
zones = soco.discover(timeout=3, include_invisible=True) or set()
if not zones:
    print("Keine Sonos-Geräte gefunden.")
    sys.exit(1)
for g in next(iter(zones)).all_groups:
    print(f"Gruppe {g.uid}  Coordinator {g.coordinator.ip_address}")
    for m in g.members:
        print(f"  {m.ip_address:16s} {m.uid}  sichtbar={m.is_visible}  "
              f"Kanal={getattr(m, '_channel', None)!r}  "
              f"Kanal-Map={getattr(m, '_channel_map', None)!r}")
