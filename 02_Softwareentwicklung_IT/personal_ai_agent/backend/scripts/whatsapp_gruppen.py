"""Wer ist in welcher WhatsApp-Gruppe? (Issue #636)

Ergebnis je Archivgespraech, ohne Telefonnummern::

    {"liste": True, "unbekannt": 2,
     "personen": [{"name": "…", "dabei": True, "chat": "whatsapp-…"}]}

``liste``: WhatsApp fuehrt eine Mitgliederliste zu dieser Gruppe. ``dabei``: steht
darin; sonst kommt die Person nur im Verlauf vor. ``chat`` ist ihr Einzelchat im
Archiv, belegt durch dieselbe WhatsApp-Kennung und nie durch gleiche Namen.
"""

from __future__ import annotations

import importlib.util
import os
import sqlite3
from typing import Any, Dict, Iterable, List, Set, Tuple

_WERKZEUG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                         "tools", "whatsapp", "zuordnung_bauen.py")


def _werkzeug() -> Any:
    spez = importlib.util.spec_from_file_location("whatsapp_zuordnung_bauen", _WERKZEUG)
    modul = importlib.util.module_from_spec(spez)       # type: ignore[arg-type]
    spez.loader.exec_module(modul)                      # type: ignore[union-attr]
    return modul


def mitglieder_je_gruppe(con: sqlite3.Connection, chats: Dict[int, Dict[str, Any]],
                         kennungen: Dict[int, Tuple[str, str]], formen: Dict[int, List[str]],
                         namen: Dict[int, str]) -> Dict[str, Dict[str, Any]]:
    """{Gruppenkennung: Mitglieder}; ``formen`` und ``namen`` je Zeile der Tabelle ``jid``."""
    werkzeug = _werkzeug()
    roh = werkzeug.lade_gruppenmitglieder(con)
    zeile_je_chat = dict(con.execute("SELECT _id, jid_row_id FROM chat").fetchall())
    einzel = {form: kennungen[cid][0] for cid, chat in chats.items()
              if cid in kennungen and chat["server"] in ("s.whatsapp.net", "lid") for form in chat.get("jids") or []}
    selbst = {f.split("@")[0] for eigene in formen.values() for f in eigene if f.endswith("@lid_me")}

    ergebnis: Dict[str, Dict[str, Any]] = {}
    for cid, chat in chats.items():
        if chat["server"] != "g.us" or cid not in kennungen:
            continue
        quellen = roh.get(zeile_je_chat.get(cid), {})
        gesehen: Set[str] = set()
        personen: List[Dict[str, Any]] = []
        unbekannt = 0
        # Mitgliederliste zuerst: Sie geht dem Verlauf vor, wenn jemand unter Nummer und LID vorkommt.
        for zeile, quelle in sorted(quellen.items(), key=lambda q: (q[1] != werkzeug.QUELLE_GRUPPE, q[0])):
            eigene = formen.get(zeile, [])
            if (not eigene or gesehen & set(eigene) or _ist_selbst(eigene, selbst)
                    or not eigene[0].endswith(("@s.whatsapp.net", "@lid"))):
                continue
            gesehen.update(eigene)
            person: Dict[str, Any] = {"name": namen.get(zeile, ""), "dabei": quelle == werkzeug.QUELLE_GRUPPE}
            if not person["name"]:
                unbekannt += person["dabei"]
                continue
            kennung = next((einzel[f] for f in eigene if f in einzel), None)
            if kennung:
                person["chat"] = kennung
            personen.append(person)
        ergebnis[kennungen[cid][0]] = {
            "liste": werkzeug.QUELLE_GRUPPE in quellen.values(), "unbekannt": unbekannt,
            "personen": sorted(personen, key=lambda p: p["name"].casefold()),
        }
    return ergebnis


def _ist_selbst(formen: Iterable[str], selbst: Set[str]) -> bool:
    return any(f.split("@")[0] in selbst for f in formen)
