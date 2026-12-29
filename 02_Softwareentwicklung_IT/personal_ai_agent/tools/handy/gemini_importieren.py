"""Gemini-Chats aus dem Google-Export ins Archiv am Handy haengen (Issue #697).

Export: takeout.google.com -> „Meine Aktivitaeten“ -> „Gemini-Apps“, Format JSON statt HTML. Die ZIP-Datei bleibt
gepackt im Download-Ordner. Ohne ``--schreiben`` ein Probelauf. Rein lokal, keine Vektoren; Ausgabe nur Zahlen,
Tage und Googles Feldnamen. Der Export und der alte Bestand bleiben unveraendert.

Exit: 0 = fertig, 1 = Export oder Index nicht lesbar, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/gemini_importieren.py                # Probelauf
    python -B tools/handy/gemini_importieren.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import collections
import logging
import os
import re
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
M_EXPORT_FEHLT = "Kein Google-Export im Download-Ordner - nichts geschrieben"
M_EXPORT_KAPUTT = "Im Export stehen keine lesbaren Gemini-Aktivitaeten. Beim Export muss JSON gewaehlt sein"
M_BELEGT = "Suchindex ist gerade belegt oder nicht lesbar - nichts geschrieben, spaeter erneut versuchen"


def _felder(roh: List[Any]) -> str:
    """Nur die Feldnamen von Google mit Anzahl, nie ein Inhalt."""
    zaehler = collections.Counter(k for e in roh if isinstance(e, dict) for k in e if re.fullmatch(r"[A-Za-z]{1,30}", k))
    return ", ".join(f"{k} {n}" for k, n in sorted(zaehler.items()))


def _lauf(args: Any) -> int:
    pfad = os.path.expanduser(args.index) if args.index else whatsapp_bestand._genutzter_index()
    if not pfad or not os.path.isfile(pfad):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_INDEX)
    dateien = args.export or export.finden(("takeout-*.zip",))
    if not dateien:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_EXPORT_FEHLT)
    logging.disable(logging.CRITICAL)            # App-Module protokollieren sonst Pfade
    try:
        from scripts import gemini_import as ziel
        if ziel.pflege.ist_im_repo(pfad):
            raise Abbruch(sicherung.EXIT_AUFRUF, M_INDEX_REPO)
        roh: List[Any] = []
        for datei in dateien:
            try:
                roh += ziel.export_lesen(datei)
            except ziel.ExportKaputt:            # z. B. ein Teil des Exports ohne Gemini
                continue
        if not roh:
            raise Abbruch(sicherung.EXIT_FEHLER, M_EXPORT_KAPUTT)
        eintraege, weg = ziel.eintraege_bauen(roh)
        try:
            zahlen = ziel.importieren(eintraege, pfad, schreiben=args.schreiben)
        except sqlite3.Error:
            raise Abbruch(sicherung.EXIT_FEHLER, M_BELEGT) from None
    finally:
        logging.disable(logging.NOTSET)
    print(f"Export: {len(roh)} Einträge, Felder: {_felder(roh)}")
    print(f"Fragen: {zahlen['gelesen']}, davon ohne Antworttext: {weg['ohne_antwort']}, weggelassen: {weg['weggelassen']}")
    print(f"Archiv bisher bis: {zahlen['bisher_bis'] or 'leer'}, schon da oder älter: {zahlen['schon_da']}")
    print(f"neu: {zahlen['neu']} Fragen" + (f" vom {zahlen['von']} bis {zahlen['bis']}" if zahlen["neu"] else ""))
    print("gespeichert" if args.schreiben else "Probelauf, nichts gespeichert. Speichern mit --schreiben")
    return sicherung.EXIT_OK


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Gemini-Chats aus dem Google-Export ins Archiv holen.")
    p.add_argument("--schreiben", action="store_true", help="wirklich speichern (sonst Probelauf)")
    p.add_argument("--index", default=None, help="Suchindex (Standard: der vom Agenten genutzte)")
    p.add_argument("--export", nargs="+", default=None, help="ZIP- oder JSON-Datei statt der Suche im Download-Ordner")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return lesen.geschuetzt(_argumente, _lauf, argv)


if __name__ == "__main__":
    raise SystemExit(main())
