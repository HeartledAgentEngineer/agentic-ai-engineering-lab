"""YouTube-Verlauf aus dem Google-Export uebernehmen (Issue #645, Schritt 1).

Export: takeout.google.com -> nur „YouTube und YouTube Music“ -> nur Verlauf, Format JSON statt HTML. Die ZIP-Datei
muss nicht entpackt werden. Ohne ``--schreiben`` ein Probelauf. Rein lokal, Ausgabe nur Zahlen, der Export bleibt.

Exit: 0 = fertig, 1 = Export oder Datenbank nicht lesbar, 2 = Aufruffehler, 3 = kein Export gefunden.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/youtube_verlauf_importieren.py                # Probelauf
    python -B tools/handy/youtube_verlauf_importieren.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import argparse
import glob
import os
import sqlite3
from typing import List, Optional, Sequence

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from app.services import youtube_verlauf as yt  # noqa: E402

DOWNLOADS = ("/sdcard/Download", "~/storage/downloads", "~/Downloads")
MUSTER = ("takeout-*.zip", "watch-history.json", "Wiedergabeverlauf.json")


def finden(muster: Sequence[str] = MUSTER) -> List[str]:
    """Exporte im ersten Download-Ordner, der welche enthaelt; grosse Exporte haben mehrere Teile."""
    for ordner in DOWNLOADS:
        gefunden = sorted(d for m in muster for d in glob.glob(os.path.join(os.path.expanduser(ordner), m)))
        if gefunden:
            return gefunden
    return []


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="YouTube-Verlauf aus dem Google-Export uebernehmen.")
    p.add_argument("--schreiben", action="store_true", help="wirklich speichern (sonst Probelauf)")
    p.add_argument("--export", nargs="+", default=None, help="ZIP- oder JSON-Datei statt der Suche im Download-Ordner")
    args = p.parse_args(argv)
    dateien = args.export or finden()
    if not dateien:
        print("Kein Export im Download-Ordner gefunden, nichts gespeichert.", file=sys.stderr)
        return 3
    eintraege, unlesbar = [], 0
    for datei in dateien:
        try:
            eintraege += yt.export_lesen(datei)
        except yt.ExportKaputt:                  # z. B. ein Teil ohne Verlauf oder ein Export als HTML
            unlesbar += 1
    if unlesbar:
        print(f"Dateien ohne lesbaren Verlauf: {unlesbar}. Beim Export muss JSON gewählt sein.", file=sys.stderr)
    if not eintraege:
        return 1
    liste, weg = yt.videos(eintraege)
    try:
        zahlen = yt.speichern(liste, yt.pfad(), schreiben=args.schreiben)
    except (OSError, sqlite3.Error) as fehler:   # nur der Klassenname, nie Pfad oder Inhalt
        print(f"Datenbank nicht nutzbar ({fehler.__class__.__name__}), nichts gespeichert.", file=sys.stderr)
        return 1
    print(f"Videos: {zahlen['gelesen']}, davon neu: {zahlen['neu']}")
    print(f"Weggelassen: Werbung {weg['werbung']}, ohne Titel {weg['ohne_titel']}, unlesbar {weg['unlesbar']}")
    print("gespeichert" if args.schreiben else "Probelauf, nichts gespeichert. Speichern mit --schreiben")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
