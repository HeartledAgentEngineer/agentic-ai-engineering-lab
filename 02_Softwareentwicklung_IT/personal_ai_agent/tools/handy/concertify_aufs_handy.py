"""Konzerte aus Concertify -> concertify.json -> Handy (Issue #774, erster Schritt von #68).

Concertify bleibt am PC die Quelle; hier wird nur gelesen. Uebertragen wird, was die Ansicht braucht:
Termine, Orte, Vorprogramm, Setlists und die mit Concertify erstellten Playlists (Name, Lieder, Kennung fuer den
Link). Kontoname, Titel-Kennungen und Zugangsdaten bleiben am PC.

  * ohne Schalter: Trockenlauf, zeigt nur Zahlen
  * ``--schreiben``: schreibt ``~/foto_sortierung/concertify.json``
  * ``--senden``: legt die Datei zusaetzlich nach /sdcard/Download; die App uebernimmt sie beim naechsten Start

Exit: 0 = ok, 1 = Uebertragung fehlgeschlagen, 2 = Aufruffehler, 3 = Concertify-Daten nicht lesbar.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from typing import Any, Callable, Dict, List, Tuple

PROJEKT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STANDARD_QUELLE = os.path.join(os.path.dirname(PROJEKT), "concertify", "concert_data.json")
STANDARD_AUSGABE = os.path.join(os.path.expanduser("~"), "foto_sortierung", "concertify.json")
DATEINAME = "concertify.json"
ZIEL = f"/sdcard/Download/{DATEINAME}"


def _ausfuehren(befehl: List[str]) -> Tuple[int, str]:
    try:
        lauf = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except (OSError, subprocess.TimeoutExpired) as problem:
        return 127, problem.__class__.__name__
    return lauf.returncode, lauf.stdout or ""


def _konzerte(daten: Dict[str, Any]) -> List[Dict[str, Any]]:
    liste = []
    for bereich in ("hamburg_artists", "rip_artists"):
        for act, k in (daten.get(bereich) or {}).items():
            vorprogramm = (daten.get("support_acts") or {}).get(act) or {}
            for tag in k.get("dates") or []:
                try:
                    date.fromisoformat(tag)
                except (TypeError, ValueError):
                    continue
                liste.append({
                    "act": act, "datum": tag,
                    "ort": (k.get("venues") or {}).get(tag) or k.get("venue") or "",
                    "stadt": (k.get("cities") or {}).get(tag) or k.get("city") or "",
                    "festival": k.get("festival") or "", "buehne": k.get("stage") or "",
                    "von": k.get("start") or "", "bis": k.get("end") or "",
                    "vorprogramm": list(vorprogramm.get(tag) or []),
                })
    return sorted(liste, key=lambda k: (k["datum"], k["festival"], k["von"], k["act"].casefold()))


def _setlist(s: Dict[str, Any]) -> Dict[str, Any]:
    zugabe, gespielt = s.get("is_encore") or {}, s.get("play_counts") or {}
    badges = s.get("badges") or {}
    return {
        "ausgewertet": s.get("total_concerts_analyzed") or 0,
        # "spotify" heisst in Concertify: beliebter Titel, nicht aus einer echten Setlist.
        "lieder": [{"titel": t, "zugabe": bool(zugabe.get(t)), "gespielt": gespielt.get(t) or 0,
                    "aus_setlist": badges.get(t) != "spotify"} for t in s.get("setlist_titles") or []],
    }


def _playlists(daten: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Neueste zuerst, wie in der Browser-App."""
    liste = []
    for p in daten.get("concert_history") or []:
        kennung = str(p.get("playlist_id") or "")
        liste.append({
            "id": kennung if re.fullmatch(r"[A-Za-z0-9]{10,40}", kennung) else "",
            "name": str(p.get("playlist_name") or "Ohne Namen"), "erstellt": str(p.get("created_at") or "")[:10],
            "bands": [{"name": band, "lieder": [str(t) for t in (b or {}).get("songs") or []]}
                      for band, b in (p.get("artists") or {}).items()],
        })
    return sorted(liste, key=lambda p: p["erstellt"], reverse=True)


def bauen(daten: Dict[str, Any]) -> Dict[str, Any]:
    konzerte = _konzerte(daten)
    gebraucht = {n.casefold() for k in konzerte for n in [k["act"], *k["vorprogramm"]]}
    setlists = {act: _setlist(s) for act, s in (daten.get("setlist_data") or {}).items() if act.casefold() in gebraucht}
    return {"stand": daten.get("last_updated") or "", "konzerte": konzerte,
            "setlists": {a: s for a, s in setlists.items() if s["lieder"]}, "playlists": _playlists(daten)}


def main(argv=None, ausfuehren: Callable[[List[str]], Tuple[int, str]] = _ausfuehren) -> int:
    p = argparse.ArgumentParser(description="Konzerte aus Concertify aufs Handy bringen (zeigt nur Zahlen).")
    p.add_argument("--quelle", default=STANDARD_QUELLE)
    p.add_argument("--ausgabe", default=STANDARD_AUSGABE)
    p.add_argument("--adb", default="adb", help='adb-Aufruf, z. B. --adb "adb -P 5038 -s GERAET"')
    p.add_argument("--schreiben", action="store_true")
    p.add_argument("--senden", action="store_true")
    a = p.parse_args(argv)
    adb = a.adb.split()
    if os.path.realpath(a.ausgabe).startswith(os.path.realpath(PROJEKT) + os.sep):
        print("Ziel liegt im Repo, abgelehnt.")
        return 2
    try:
        with open(a.quelle, encoding="utf-8") as datei:
            paket = bauen(json.load(datei))
    except (OSError, ValueError, AttributeError) as fehler:
        print(f"Concertify-Daten nicht lesbar ({fehler.__class__.__name__}).")
        return 3
    print(f"Termine: {len(paket['konzerte'])} · Setlists: {len(paket['setlists'])} · "
          f"Playlists: {len(paket['playlists'])} · Stand: {paket['stand']}")
    if not (a.schreiben or a.senden):
        print("Trockenlauf, nichts geschrieben. Mit --senden aufs Handy bringen.")
        return 0
    if not paket["konzerte"]:
        print("Keine Termine gefunden, nichts geschrieben.")
        return 3
    os.makedirs(os.path.dirname(os.path.abspath(a.ausgabe)), exist_ok=True)
    with open(a.ausgabe + ".tmp", "w", encoding="utf-8", newline="\n") as datei:
        json.dump(paket, datei, ensure_ascii=False)
    os.replace(a.ausgabe + ".tmp", a.ausgabe)
    if a.senden:
        code, _ = ausfuehren([*adb, "push", a.ausgabe, ZIEL])
        c2, groesse = ausfuehren([*adb, "shell", "stat", "-c", "%s", ZIEL])
        if code or c2 or groesse.strip() != str(os.path.getsize(a.ausgabe)):
            print("Übertragung fehlgeschlagen. Ist das Handy verbunden?")
            return 1
        print("Liegt am Handy. In der App den Kreispfeil antippen, dann übernimmt sie die Datei.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
