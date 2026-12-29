"""Neue WhatsApp-Nachrichten aus der Sicherung ins Archiv am Handy holen (Issue #519, Stufe 6).

Entschluesselt die Sicherung im Arbeitsspeicher (``whatsapp_sicherung_lesen.py``) und haengt an den
Suchindex an, was dort noch fehlt. Ohne Schalter ein Probelauf: rechnet und zeigt nur Zahlen. Kein Netz,
keine Vektoren; Ausgabe ohne Name, Nummer, Text und Pfad. Vorhandenes wird nie geaendert oder geloescht.

Exit: 0 = fertig, 1 = Datei nicht lesbar, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/whatsapp_importieren.py                # Probelauf
    python -B tools/handy/whatsapp_importieren.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

HIER = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(os.path.dirname(HIER)), "backend")
for ordner in (BACKEND, HIER):
    if ordner not in sys.path:
        sys.path.insert(0, ordner)

import whatsapp_bestand  # noqa: E402
import whatsapp_sicherung_lesen as lesen  # noqa: E402

sicherung = lesen.sicherung
Abbruch = lesen.Abbruch

M_INDEX = "Suchindex nicht gefunden - nichts geschrieben"
M_INDEX_REPO = "Suchindex liegt im Projektordner - nichts geschrieben"
M_MERKDATEI = "Merkdatei der Chat-Zuordnung ist nicht lesbar - nichts geschrieben, sonst entstuenden Dopplungen"
M_BELEGT = "Suchindex ist gerade belegt oder nicht lesbar - nichts geschrieben, spaeter erneut versuchen"


def _kontakte() -> List[Dict[str, Any]]:
    """Telefonbuch-Auszug des Agenten (``kontakte.json``); leer, wenn er fehlt."""
    from app.services import gruppen_quiz
    return list(gruppen_quiz._kontakte_laden().values())


def _tag(iso: Optional[str]) -> str:
    return f"{datetime.fromisoformat(iso).astimezone():%Y-%m-%d}" if iso else "-"


def _importieren(args: Any) -> int:
    import sqlite3

    pfad = os.path.expanduser(args.index) if args.index else whatsapp_bestand._genutzter_index()
    if not pfad or not os.path.isfile(pfad):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_INDEX)
    logging.disable(logging.CRITICAL)            # App-Module protokollieren sonst Pfade
    try:
        from scripts import whatsapp_index_import as ziel
        from scripts.whatsapp_kennungen import KennungenKaputt
        if ziel.pflege.ist_im_repo(pfad):
            raise Abbruch(sicherung.EXIT_AUFRUF, M_INDEX_REPO)
        kontakte = _kontakte()
        roh, st, _ordner, namen, _wurzel = lesen.hauptsicherung(args)
        with lesen.datenbank(roh) as con:
            del roh
            con.set_progress_handler(None, 0)    # die Zeitgrenze gilt fuer die Pruefung, nicht fuer den Import
            try:
                zahlen = ziel.importieren(con, pfad, kontakte, schreiben=args.schreiben,
                                          bildpfad="~/foto_sortierung/whatsapp_bilder_zuordnung.json")
            except KennungenKaputt:
                raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_MERKDATEI) from None
            except sqlite3.Error:
                raise Abbruch(sicherung.EXIT_FEHLER, M_BELEGT) from None
    finally:
        logging.disable(logging.NOTSET)

    print(f"Sicherung: vor {lesen._stunden(st.st_mtime)}, {zahlen['sicherung']} Eintraege")
    print(f"Telefonbuch: {len(kontakte)} Kontakte" if kontakte else
          "Telefonbuch: fehlt - neue Chats bekommen den WhatsApp-Anzeigenamen")
    print(f"schon im Archiv: {zahlen['schon_da']}")
    print(f"neu: {zahlen['neu']} Nachrichten in {zahlen['chats']} Chats, davon {zahlen['neue_chats']} neue Chats")
    if zahlen["neu"]:
        print(f"Zeitraum der neuen Nachrichten: {_tag(zahlen['von'])} bis {_tag(zahlen['bis'])}")
    if zahlen["offen"]:
        print(f"nicht uebernommen, Chat nicht sicher zuzuordnen: {zahlen['offen']} in {zahlen['offene_chats']} Chats")
    print(f"Gruppen mit Mitgliedern: {zahlen['gruppen']}")
    zusatz = [n for n in namen if n.startswith("msgstore-increment") and n.endswith(".crypt15")]
    if zusatz:
        print(f"Zusatzdateien: {len(zusatz)}, noch nicht gelesen - die neuesten Nachrichten koennen fehlen")
    print("gespeichert" if args.schreiben else "Probelauf, nichts gespeichert. Speichern mit --schreiben")
    return sicherung.EXIT_OK


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Neue WhatsApp-Nachrichten ins Archiv am Handy holen.")
    p.add_argument("--schreiben", action="store_true", help="wirklich speichern (sonst Probelauf)")
    return lesen.gemeinsame_argumente(p).parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return lesen.geschuetzt(_argumente, _importieren, argv)


if __name__ == "__main__":
    raise SystemExit(main())
