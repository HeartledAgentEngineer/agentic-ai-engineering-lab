"""Merkt sich dauerhaft, welcher WhatsApp-Chat zu welchem Archivgespraech gehoert (Issue #623).

Der Anzeigename eines Chats kann sich aendern, seine WhatsApp-Kennung (JID)
nicht. Die Datei ``whatsapp_kennungen.json`` liegt neben dem Archiv, also
ausserhalb des Repos. Sie enthaelt keine Telefonnummern, sondern nur Pruefwerte
(HMAC-SHA256 mit einem lokalen Zufallsschluessel).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
from contextlib import closing
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from app.services.archiv_suche import META_CHAT_NAMEN, META_GRUPPEN  # noqa: E402

DATEINAME = "whatsapp_kennungen.json"


class KennungenKaputt(RuntimeError):
    """Die Datei ist da, aber nicht lesbar. Neu beginnen wuerde Gespraeche verdoppeln."""


def standard_pfad(archivdatei: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(archivdatei)), DATEINAME)


class Kennungsbuch:
    def __init__(self, pfad: Optional[str] = None, schluessel: Optional[str] = None,
                 chats: Optional[Dict[str, Dict[str, Any]]] = None,
                 gruppen: Optional[Dict[str, Dict[str, Any]]] = None) -> None:
        self.pfad = pfad
        self._schluessel = schluessel or secrets.token_hex(32)
        self._chats = chats or {}
        self.gruppen = gruppen or {}      # {Gruppenkennung: Mitglieder}, siehe whatsapp_gruppen

    @classmethod
    def laden(cls, pfad: str) -> "Kennungsbuch":
        if not os.path.exists(pfad):
            return cls(pfad)
        try:
            with open(pfad, encoding="utf-8") as f:
                daten = json.load(f)
            schluessel, chats, gruppen = daten["schluessel"], daten["chats"], daten.get("gruppen", {})
            bytes.fromhex(schluessel)
            if len(schluessel) != 64 or not all(
                    isinstance(e["kennung"], str) and isinstance(e["titel"], str)
                    and isinstance(e.get("namen", []), list) for e in chats.values()) or not isinstance(gruppen, dict):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise KennungenKaputt(f"{DATEINAME} ist nicht lesbar ({type(e).__name__})") from None
        return cls(pfad, schluessel, chats, gruppen)

    def _wert(self, jid: str) -> str:
        return hmac.new(bytes.fromhex(self._schluessel), jid.encode("utf-8"), hashlib.sha256).hexdigest()

    def holen(self, jids: Iterable[str]) -> Optional[Tuple[str, str]]:
        """(Kennung, Titel) zu einer der JIDs eines Chats; die erste bekannte zaehlt."""
        for jid in jids:
            eintrag = self._chats.get(self._wert(jid))
            if eintrag:
                return eintrag["kennung"], eintrag["titel"]
        return None

    def merken(self, jids: Iterable[str], kennung: str, titel: str) -> None:
        """Alle JIDs eines Chats eintragen; Vorhandenes wird nie umgehaengt."""
        for jid in jids:
            self._chats.setdefault(self._wert(jid), {"kennung": kennung, "titel": titel})

    def heutiger_titel(self, jids: Iterable[str], titel: str) -> None:
        """Haelt spaetere Titel fest, den heutigen zuletzt. ``titel`` selbst bleibt der im Archiv."""
        gemerkt = self.holen(jids)
        if not gemerkt:
            return
        kennung, archivtitel = gemerkt
        namen = self.weitere_namen().get(kennung, [])
        if (namen[-1] if namen else archivtitel) == titel:
            return
        namen = [n for n in namen if n != titel] + [titel]
        for eintrag in self._chats.values():       # gilt fuer alle WhatsApp-Kennungen des Gespraechs
            if eintrag["kennung"] == kennung:
                eintrag["namen"] = list(namen)

    def weitere_namen(self) -> Dict[str, List[str]]:
        """{Kennung: spaetere Titel, der heutige zuletzt} fuer alle umbenannten Chats."""
        ergebnis: Dict[str, List[str]] = {}
        for eintrag in self._chats.values():
            for titel in eintrag.get("namen") or []:
                bisher = ergebnis.setdefault(eintrag["kennung"], [])
                if titel in bisher:
                    bisher.remove(titel)
                bisher.append(titel)
        return ergebnis

    def alle_kennungen(self) -> Set[str]:
        return {e["kennung"] for e in self._chats.values()}

    def speichern(self) -> None:
        if not self.pfad:
            return
        neu = f"{self.pfad}.neu"
        with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "schluessel": self._schluessel, "chats": self._chats,
                       "gruppen": self.gruppen}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(neu, self.pfad)


def namen_in_index(archivdatei: str, index_pfad: str) -> Optional[int]:
    """Legt spaetere Chatnamen und Gruppenmitglieder im Index ab; liefert die Zahl umbenannter Chats.

    Ohne lesbare Merkdatei neben dem Archiv (etwa am Handy) bleibt der Index,
    wie er ist, und das Ergebnis ist None.
    """
    pfad = standard_pfad(archivdatei)
    if not os.path.isfile(pfad) or not os.path.isfile(index_pfad):
        return None
    try:
        buch = Kennungsbuch.laden(pfad)
        namen = buch.weitere_namen()
    except KennungenKaputt as e:
        print(f"{e}. Umbenannte Chats bleiben im Index, wie sie sind.")
        return None
    with closing(sqlite3.connect(index_pfad, timeout=30)) as con, con:
        con.executemany("INSERT OR REPLACE INTO meta (schluessel, wert) VALUES (?,?)", [
            (META_CHAT_NAMEN, json.dumps(namen, ensure_ascii=False)),
            (META_GRUPPEN, json.dumps(buch.gruppen, ensure_ascii=False)),
        ])
    return len(namen)
