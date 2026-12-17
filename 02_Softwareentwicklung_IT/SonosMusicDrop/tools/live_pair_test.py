"""Live-Test Paar-Lautstärke + Ducking – SCHREIBT an den Boxen (nur mit Sebastians OK,
am besten bei pausierter Musik). Stellt die Ausgangswerte am Ende immer wieder her.

Prüft:
  A) Setzen pro Stereopaar (bzw. Einzelbox) und Zurücklesen.
  B) Echter Duck-/Restore-Pfad (vorbereiteter Snapshot, Rampe): bleiben ungleiche
     Lautstärken der Paare/Boxen nach dem Restore erhalten?

    .venv/Scripts/python.exe tools/live_pair_test.py
"""
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
logging.basicConfig(level=logging.WARNING)

from src.sonos_controller import SonosController  # noqa: E402

TEST_WERTE = (12, 10)

sc = SonosController(duck_volume_percent=0, restore_ramp_seconds=0.8)
gruppe = next((g for g in sc.discover(timeout=4) if g.pairs), None)
if gruppe is None:
    print("Keine Gruppe mit vollständigem Stereopaar – Abbruch, nichts geändert.")
    sc.stop(timeout=1)
    raise SystemExit(1)
rt = sc.get_runtime(gruppe.uid)

# "Einheiten" = Stereopaare + sichtbare Einzelboxen außerhalb eines Paars
in_paar = {m.uid for p in gruppe.pairs for m in p.members}
einheiten = [("Paar " + " + ".join(f"{m.side}:{m.ip}" for m in p.members), p, p.members[0].uid)
             for p in gruppe.pairs]
einheiten += [(f"Box {m.ip}", None, m.uid) for m in gruppe.members
              if m.uid not in in_paar and m.visible]


def lesen(uid):
    return sc._get_master_volume(sc._member_device(rt, uid))


def setzen(paar, uid, wert):
    if paar is not None:
        sc.set_pair_volume(gruppe.uid, paar.key, wert)
        sc.wait_idle(5)
    else:
        sc._set_master_volume(sc._member_device(rt, uid), wert)


def stand():
    return {name: lesen(uid) for name, _, uid in einheiten}


print(f"Gruppe: {gruppe.label}  ({len(einheiten)} Einheiten)")
ausgang = {name: lesen(uid) for name, _, uid in einheiten}
ausgang_gruppe = sc._get_group_volume(rt)
print("0) Ausgang          :", ausgang, "| Gruppe", ausgang_gruppe)
ok = True
try:
    # A) Setzen + Zurücklesen
    soll = {}
    for (name, paar, uid), wert in zip(einheiten, TEST_WERTE):
        setzen(paar, uid, wert)
        soll[name] = wert
    sc.wait_idle(5)
    time.sleep(1.0)
    ist = stand()
    a_ok = all(ist[n] == w for n, w in soll.items())
    ok &= a_ok
    print("A) gesetzt          :", ist, "->", "OK" if a_ok else f"ABWEICHUNG (soll {soll})")

    # B) Echter Duck-/Restore-Pfad
    sc.ignore_transport_state = True   # Musik ist pausiert – Ducking trotzdem ausführen
    sc._refresh_states()               # wie der Poller: Snapshot vorbereiten
    vor_duck = stand()
    sc.duck()
    sc.wait_idle(5)
    time.sleep(0.5)
    print("B1) gedimmt (Ziel 0):", stand(), "| Gruppe", sc._get_group_volume(rt))
    sc.restore()
    sc.wait_idle(8)
    time.sleep(1.0)
    nach = stand()
    b_ok = nach == vor_duck
    ok &= b_ok
    print("B2) nach Restore    :", nach, "->", "Spreizung erhalten" if b_ok
          else f"VERÄNDERT (vorher {vor_duck})")
finally:
    sc.ignore_transport_state = False
    for name, paar, uid in einheiten:
        setzen(paar, uid, ausgang[name])
    sc.wait_idle(5)
    time.sleep(1.0)
    zurueck = stand()
    r_ok = zurueck == ausgang
    print("R) wiederhergestellt:", zurueck, "| Gruppe", sc._get_group_volume(rt),
          "->", "OK" if r_ok else f"ABWEICHUNG (Ausgang {ausgang})")
    sc.stop(timeout=2)
print("ERGEBNIS:", "alles OK" if ok and r_ok else "siehe Abweichungen oben")
