"""Agentenverlaeufe vom PC aus der pCloud holen und ins Archiv am Handy haengen (Issue #653, Schritt 2).

Der PC legt das Paket mit ``tools/archiv/agentenverlaeufe_senden.py`` in den eigenen pCloud-Ordner. Hier wird es
geholt und angehaengt, was im Suchindex noch fehlt. Ohne ``--schreiben`` ein Probelauf. Keine Vektoren, kein
Sprachmodell; Ausgabe nur Zahlen. Vorhandenes wird nie geaendert oder geloescht.

Exit: 0 = fertig, 1 = Paket oder Index nicht lesbar, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/agentenverlaeufe_importieren.py                # Probelauf
    python -B tools/handy/agentenverlaeufe_importieren.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import gzip
import logging
import os
import sqlite3
from typing import Any, List, Optional

HIER = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(os.path.dirname(HIER)), "backend")
for ordner in (BACKEND, HIER):
    if ordner not in sys.path:
        sys.path.insert(0, ordner)

import pcloud_dateien_holen  # noqa: E402
import whatsapp_bestand  # noqa: E402
import whatsapp_sicherung_lesen as lesen  # noqa: E402

sicherung = lesen.sicherung
Abbruch = lesen.Abbruch

PCLOUD_ORDNER = "/Agent/verlaeufe"
PAKET = "agentenverlaeufe.jsonl.gz"
ABLAGE = "~/.cache/agentenverlaeufe"

M_INDEX = "Suchindex nicht gefunden - nichts geschrieben"
M_INDEX_REPO = "Suchindex liegt im Projektordner - nichts geschrieben"
M_PAKET_FEHLT = "Kein Paket vom PC in der pCloud erreichbar - nichts geschrieben"
M_PAKET_KAPUTT = "Paket ist unvollstaendig oder unbekannt - nichts geschrieben"
M_BELEGT = "Suchindex ist gerade belegt oder nicht lesbar - nichts geschrieben, spaeter erneut versuchen"


def _paket(args: Any) -> str:
    if args.paket:
        pfad = os.path.expanduser(args.paket)
        if not os.path.isfile(pfad):
            raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_PAKET_FEHLT)
        return pfad
    ablage = os.path.expanduser(ABLAGE)
    geholt = pcloud_dateien_holen.holen(ordner=PCLOUD_ORDNER, ziel=ablage, protokoll=lambda _zeile: None)["geholt"]
    if PAKET not in geholt:              # ein altes Paket in der Ablage zaehlt nicht als Erfolg
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_PAKET_FEHLT)
    return os.path.join(ablage, PAKET)


def _lauf(args: Any) -> int:
    pfad = os.path.expanduser(args.index) if args.index else whatsapp_bestand._genutzter_index()
    if not pfad or not os.path.isfile(pfad):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_INDEX)
    logging.disable(logging.CRITICAL)            # App-Module protokollieren sonst Pfade
    try:
        from scripts import agentenverlaeufe_import as ziel
        if ziel.pflege.ist_im_repo(pfad):
            raise Abbruch(sicherung.EXIT_AUFRUF, M_INDEX_REPO)
        try:
            with gzip.open(_paket(args), "rt", encoding="utf-8") as zeilen:
                zahlen = ziel.importieren(zeilen, pfad, schreiben=args.schreiben)
        except (ziel.PaketKaputt, EOFError, UnicodeDecodeError, gzip.BadGzipFile):
            raise Abbruch(sicherung.EXIT_FEHLER, M_PAKET_KAPUTT) from None
        except sqlite3.Error:
            raise Abbruch(sicherung.EXIT_FEHLER, M_BELEGT) from None
    finally:
        logging.disable(logging.NOTSET)
    print(f"Paket: {zahlen['paket']} Nachrichten, schon im Archiv: {zahlen['schon_da']}")
    print(f"neu: {zahlen['neu']} Nachrichten in {zahlen['sitzungen']} Sitzungen")
    for quelle, anzahl in sorted(zahlen["je_quelle"].items()):
        print(f"  {quelle}: {anzahl}")
    print("gespeichert" if args.schreiben else "Probelauf, nichts gespeichert. Speichern mit --schreiben")
    return sicherung.EXIT_OK


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Agentenverlaeufe vom PC ins Archiv am Handy holen.")
    p.add_argument("--schreiben", action="store_true", help="wirklich speichern (sonst Probelauf)")
    p.add_argument("--index", default=None, help="Suchindex (Standard: der vom Agenten genutzte)")
    p.add_argument("--paket", default=None, help="Paketdatei statt der pCloud")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return lesen.geschuetzt(_argumente, _lauf, argv)


if __name__ == "__main__":
    raise SystemExit(main())
