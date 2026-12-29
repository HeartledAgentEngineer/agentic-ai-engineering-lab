"""Neue Abschnitte im Archiv auch nach Bedeutung auffindbar machen (Issues #661, #653).

Ohne weitere Angabe geht es um WhatsApp, mit ``--quelle agenten`` um die Gespraeche mit den Programmieragenten.

Der Import traegt neue Texte nur in die Wortsuche ein. Dieses Werkzeug rechnet
die fehlenden Vektoren nach. Dafuer gehen die Texte der betroffenen Abschnitte an das Einbettungsmodell des
Archivs, mit dem Schluessel des Agenten und Speicherausschluss je Anfrage. Ohne ``--schreiben`` ein Probelauf:
zeigt Anzahl und geschaetzte Kosten, kein Netz. Ausgabe ohne Name, Text und Pfad.

Gespeichert wird buendelweise; nach einem Abbruch macht der naechste Lauf dort weiter.

Exit: 0 = fertig, 1 = Dienst ausgefallen oder Index belegt, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/whatsapp_vektoren.py                # Probelauf
    python -B tools/handy/whatsapp_vektoren.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import json
import logging
import os
import sqlite3
from contextlib import closing
from typing import Any, Dict, List, Optional, Sequence, Tuple

HIER = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(os.path.dirname(HIER)), "backend")
for ordner in (BACKEND, HIER):
    if ordner not in sys.path:
        sys.path.insert(0, ordner)

import whatsapp_bestand  # noqa: E402
import whatsapp_sicherung_lesen as lesen  # noqa: E402

sicherung = lesen.sicherung
Abbruch = lesen.Abbruch

# Auswahl -> (Name in der Ausgabe, Quellen im Index, Protokoll des Imports in ``meta``)
AUSWAHL = {
    "whatsapp": ("WhatsApp", ("whatsapp",), "whatsapp_importe"),
    "agenten": ("Agentenverlaeufe", ("claude-code", "codex", "antigravity", "hermes"), "agentenverlaeufe_importe"),
    "gemini": ("Gemini", ("gemini",), "gemini_importe"),
}
STAPEL = 50
MAX_ZEICHEN = 12_000            # laengere Texte lehnt das Modell ab; eingebettet wird dann der Anfang
ZEICHEN_JE_TOKEN = 2.5          # vorsichtig geschaetzt, damit die Kostengrenze eher zu frueh greift
STANDARD_GRENZE_CENT = 25
# Nur Anbieter, die nichts speichern. Gibt es keinen, lehnt OpenRouter die Anfrage ab.
OHNE_SPEICHERN = {"data_collection": "deny", "zdr": True}

M_INDEX = "Suchindex nicht gefunden - nichts geschrieben"
M_INDEX_REPO = "Suchindex liegt im Projektordner - nichts geschrieben"
M_SCHLUESSEL = "OpenRouter-Schluessel fehlt - nichts gesendet"
M_MODELL = "Der Bestand nutzt ein anderes Einbettungsmodell - nichts gesendet, die Suche wuerde sonst unbrauchbar"
M_GRENZE = "Geschaetzte Kosten liegen ueber der Grenze - nichts gesendet. Grenze mit --max-cent anheben"
M_BELEGT = "Suchindex ist gerade belegt oder nicht lesbar - spaeter erneut versuchen"
M_DIENST = "Einbettungsdienst ausgefallen oder abgelehnt - Gerechnetes ist gespeichert, der Rest folgt beim naechsten Lauf"


def offene_abschnitte(con: sqlite3.Connection, alle: bool, auswahl: str = "whatsapp") -> List[Tuple[int, str]]:
    """Abschnitte ohne Vektor: die der Importe am Handy, mit ``alle`` jeder Abschnitt der Auswahl."""
    from scripts import archiv_nachpflege as pflege

    _name, quellen, protokoll = AUSWAHL[auswahl]
    if alle:
        return [(i, t or "") for i, t in con.execute(
            f"SELECT id, text FROM chunks WHERE source IN ({','.join('?' * len(quellen))}) AND hat_vektor = 0 "
            "ORDER BY id", quellen)]
    zeile = con.execute("SELECT wert FROM meta WHERE schluessel = ?", (protokoll,)).fetchone()
    bereiche = [lauf["abschnitte"] for lauf in json.loads(zeile[0])] if zeile else []
    return [(i, t or "") for i, t in pflege._offene_chunks(con, bereiche)]


def kosten_cent(texte: Sequence[str]) -> float:
    from scripts.archiv_index_bauen import PREIS_JE_MIO_TOKEN
    return sum(min(len(t), MAX_ZEICHEN) for t in texte) / ZEICHEN_JE_TOKEN / 1_000_000 * PREIS_JE_MIO_TOKEN * 100


def zaehlen(index_pfad: str, modell: str, alle: bool = False, auswahl: str = "whatsapp") -> Dict[str, Any]:
    """Nur lesen: Was fehlt, was kostet es, passt das Modell zum Bestand?"""
    with closing(sqlite3.connect(f"file:{index_pfad}?mode=ro", uri=True, timeout=5)) as con:
        texte = [t for _, t in offene_abschnitte(con, alle, auswahl)]
        insgesamt = len(offene_abschnitte(con, True, auswahl))
        modelle = {m for (m,) in con.execute("SELECT DISTINCT modell FROM vektoren") if m}
    return {"offen": len(texte), "ohne_vektor": insgesamt, "cent": kosten_cent(texte),
            "zeichen": sum(min(len(t), MAX_ZEICHEN) for t in texte), "modell_passt": modelle <= {modell}}


class Einbetter:
    """Kuerzt ueberlange Texte und reicht sie an den Baustein des Archivs weiter."""

    def __init__(self, dienst: Any):
        self.dienst = dienst
        self.modell = dienst.modell

    def __call__(self, texte: Sequence[str]) -> Tuple[List[List[float]], int]:
        return self.dienst([t[:MAX_ZEICHEN] if t.strip() else "-" for t in texte])


def nachrechnen(index_pfad: str, einbetter: Any, max_cent: float, alle: bool = False,
                auswahl: str = "whatsapp") -> Dict[str, Any]:
    """Fehlende Vektoren rechnen und buendelweise speichern; Texte und vorhandene Vektoren bleiben unveraendert.

    Sendet nur die eigene Auswahl. Die gemeinsame Vormerkliste der Nachpflege bleibt unberuehrt, denn was dort
    steht, zeigt der Probelauf nicht. Die Kostengrenze gilt fuer genau die Texte, die gesendet werden.
    """
    from scripts import archiv_nachpflege as pflege

    gerechnet, fehler = 0, False
    with pflege.index_sperre(index_pfad):
        with closing(sqlite3.connect(index_pfad, timeout=pflege.SPERRE_WARTEN_S, isolation_level=None)) as con:
            offen = offene_abschnitte(con, alle, auswahl)
            if kosten_cent([t for _, t in offen]) > max_cent:
                raise Abbruch(sicherung.EXIT_AUFRUF, M_GRENZE)
            for anfang in range(0, len(offen), STAPEL):
                block = offen[anfang:anfang + STAPEL]
                try:
                    vektoren, _ = einbetter([t for _, t in block])
                    if len(vektoren) != len(block):
                        raise ValueError("Anzahl der Vektoren passt nicht")
                except Exception:                    # Meldung koennte Text enthalten, deshalb nie zeigen
                    fehler = True
                    break
                with pflege._schreibsperre(con):
                    con.executemany(
                        "INSERT OR IGNORE INTO vektoren (chunk_id, dimension, modell, vektor) VALUES (?,?,?,?)",
                        [(i, len(v), einbetter.modell, pflege._vektor_blob(v)) for (i, _), v in zip(block, vektoren)])
                    con.executemany("UPDATE chunks SET hat_vektor = 1 WHERE id = ?", [(i,) for i, _ in block])
                gerechnet += len(block)
    return {"vektoren_gerechnet": gerechnet, "ohne_vektor": len(offen) - gerechnet, "fehler": fehler}


def _dienst() -> Any:
    from app.config import settings
    from scripts.archiv_index_bauen import EinbetterOpenRouter

    schluessel = (settings.openrouter_api_key or "").strip()
    if not schluessel:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_SCHLUESSEL)
    return EinbetterOpenRouter(schluessel, _modell(), settings.openrouter_base_url, anbieter=OHNE_SPEICHERN)


def _modell() -> str:
    from app.config import settings
    from scripts.archiv_index_bauen import STANDARD_MODELL

    return (getattr(settings, "openrouter_embed_model", "") or STANDARD_MODELL).strip()


def _lauf(args: Any) -> int:
    pfad = os.path.expanduser(args.index) if args.index else whatsapp_bestand._genutzter_index()
    if not pfad or not os.path.isfile(pfad):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_INDEX)
    logging.disable(logging.CRITICAL)            # App-Module protokollieren sonst Pfade
    try:
        from scripts import archiv_nachpflege as pflege
        if pflege.ist_im_repo(pfad):
            raise Abbruch(sicherung.EXIT_AUFRUF, M_INDEX_REPO)
        try:
            zahlen = zaehlen(pfad, _modell(), args.alle, args.quelle)
            print(f"Abschnitte ohne Vektor: {zahlen['offen']}, {zahlen['zeichen']} Zeichen")
            print(f"{AUSWAHL[args.quelle][0]} insgesamt ohne Vektor: {zahlen['ohne_vektor']}")
            print(f"Geschaetzte Kosten: hoechstens {zahlen['cent']:.2f} US-Cent", flush=True)
            if not zahlen["modell_passt"]:
                raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_MODELL)
            if not args.schreiben:
                print("Probelauf, nichts gesendet. Rechnen mit --schreiben")
                return sicherung.EXIT_OK
            if not zahlen["offen"]:
                print("nichts zu tun")
                return sicherung.EXIT_OK
            ergebnis = nachrechnen(pfad, Einbetter(_dienst()), args.max_cent, args.alle, args.quelle)
        except sqlite3.Error:
            raise Abbruch(sicherung.EXIT_FEHLER, M_BELEGT) from None
    finally:
        logging.disable(logging.NOTSET)
    print(f"gerechnet: {ergebnis['vektoren_gerechnet']}, noch offen: {ergebnis['ohne_vektor']}")
    if ergebnis["fehler"]:
        raise Abbruch(sicherung.EXIT_FEHLER, M_DIENST)
    print("fertig. Die Suche nutzt sie nach dem naechsten Neustart des Servers")
    return sicherung.EXIT_OK


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Fehlende Vektoren fuer neue Abschnitte nachrechnen.")
    p.add_argument("--quelle", choices=sorted(AUSWAHL), default="whatsapp", help="welche Abschnitte (Standard: whatsapp)")
    p.add_argument("--schreiben", action="store_true", help="wirklich rechnen und speichern (sonst Probelauf)")
    p.add_argument("--alle", action="store_true", help="alle Abschnitte ohne Vektor, nicht nur die importierten")
    p.add_argument("--max-cent", type=sicherung._positiv, default=STANDARD_GRENZE_CENT, help="Kostengrenze in US-Cent")
    p.add_argument("--index", default=None, help="Suchindex (Standard: der vom Agenten genutzte)")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return lesen.geschuetzt(_argumente, _lauf, argv)


if __name__ == "__main__":
    raise SystemExit(main())
