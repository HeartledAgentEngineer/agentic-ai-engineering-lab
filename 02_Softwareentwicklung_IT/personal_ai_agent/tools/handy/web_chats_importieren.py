"""Chats von ChatGPT und Claude im Web ins Archiv am Handy haengen (Issue #732).

Export anfordern, der Link kommt per Mail:
    ChatGPT: Einstellungen -> Datenkontrollen -> Daten exportieren
    Claude:  Einstellungen -> Datenschutz -> Daten exportieren
Die ZIP-Datei bleibt gepackt im Download-Ordner. Ohne ``--schreiben`` ein Probelauf. Rein lokal, keine Vektoren;
Ausgabe nur Zahlen und Tage. Der Export und der alte Bestand bleiben unveraendert.

Exit: 0 = fertig, 1 = Export oder Index nicht lesbar, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/web_chats_importieren.py                # Probelauf
    python -B tools/handy/web_chats_importieren.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import logging
import os
import sqlite3
from typing import Any, List, Optional

HIER = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(os.path.dirname(HIER)), "backend")
for ordner in (BACKEND, HIER):
    if ordner not in sys.path:
        sys.path.insert(0, ordner)

import whatsapp_bestand  # noqa: E402
import whatsapp_sicherung_lesen as lesen  # noqa: E402
import youtube_verlauf_importieren as export  # noqa: E402

sicherung = lesen.sicherung
Abbruch = lesen.Abbruch

M_INDEX = "Suchindex nicht gefunden - nichts geschrieben"
M_INDEX_REPO = "Suchindex liegt im Projektordner - nichts geschrieben"
M_EXPORT = "Kein lesbarer Export von ChatGPT oder Claude gefunden - nichts geschrieben"
M_BELEGT = "Suchindex ist gerade belegt oder nicht lesbar - nichts geschrieben, spaeter erneut versuchen"


def _lauf(args: Any) -> int:
    pfad = os.path.expanduser(args.index) if args.index else whatsapp_bestand._genutzter_index()
    if not pfad or not os.path.isfile(pfad):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_INDEX)
    logging.disable(logging.CRITICAL)            # App-Module protokollieren sonst Pfade
    try:
        from scripts import web_chats_import as ziel
        if ziel.pflege.ist_im_repo(pfad):
            raise Abbruch(sicherung.EXIT_AUFRUF, M_INDEX_REPO)
        gespraeche: List[Any] = []
        for datei in args.export or export.finden(("*.zip", "conversations*.json")):
            try:
                gespraeche += ziel.export_lesen(datei)
            except ziel.ExportKaputt:            # irgendeine andere ZIP-Datei im Download-Ordner
                continue
        if not gespraeche:
            print("kein Chat-Export gefunden")   # daran erkennt der Tageslauf eine fremde ZIP-Datei
            raise Abbruch(sicherung.EXIT_FEHLER if args.export else sicherung.EXIT_VORAUSSETZUNG, M_EXPORT)
        nachrichten, unlesbar = ziel.nachrichten_bauen(gespraeche)
        try:
            zahlen = ziel.importieren(nachrichten, pfad, schreiben=args.schreiben)
        except sqlite3.Error:
            raise Abbruch(sicherung.EXIT_FEHLER, M_BELEGT) from None
    finally:
        logging.disable(logging.NOTSET)
    print(f"Chats im Export: {len(gespraeche)}, unlesbar: {unlesbar}")
    for quelle, z in zahlen.items():
        print(f"{ziel.QUELLEN[quelle]}: {z['gelesen']} Nachrichten, Archiv bisher bis: {z['bisher_bis'] or 'leer'}, "
              f"neu: {z['neu']} in {z['chats']} Chats" + (f" bis {z['bis']}" if z["neu"] else ""))
    print("gespeichert" if args.schreiben else "Probelauf, nichts gespeichert. Speichern mit --schreiben")
    return sicherung.EXIT_OK


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Chats von ChatGPT und Claude aus deren Export ins Archiv holen.")
    p.add_argument("--schreiben", action="store_true", help="wirklich speichern (sonst Probelauf)")
    p.add_argument("--index", default=None, help="Suchindex (Standard: der vom Agenten genutzte)")
    p.add_argument("--export", nargs="+", default=None, help="ZIP- oder JSON-Datei statt der Suche im Download-Ordner")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return lesen.geschuetzt(_argumente, _lauf, argv)


if __name__ == "__main__":
    raise SystemExit(main())
