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
from typing import Dict, Iterable, Optional, Set, Tuple

DATEINAME = "whatsapp_kennungen.json"


class KennungenKaputt(RuntimeError):
    """Die Datei ist da, aber nicht lesbar. Neu beginnen wuerde Gespraeche verdoppeln."""


def standard_pfad(archivdatei: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(archivdatei)), DATEINAME)


class Kennungsbuch:
    def __init__(self, pfad: Optional[str] = None, schluessel: Optional[str] = None,
                 chats: Optional[Dict[str, Dict[str, str]]] = None) -> None:
        self.pfad = pfad
        self._schluessel = schluessel or secrets.token_hex(32)
        self._chats = chats or {}

    @classmethod
    def laden(cls, pfad: str) -> "Kennungsbuch":
        if not os.path.exists(pfad):
            return cls(pfad)
        try:
            with open(pfad, encoding="utf-8") as f:
                daten = json.load(f)
            schluessel, chats = daten["schluessel"], daten["chats"]
            bytes.fromhex(schluessel)
            if len(schluessel) != 64 or not all(
                    isinstance(e["kennung"], str) and isinstance(e["titel"], str) for e in chats.values()):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise KennungenKaputt(f"{DATEINAME} ist nicht lesbar ({type(e).__name__})") from None
        return cls(pfad, schluessel, chats)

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

    def alle_kennungen(self) -> Set[str]:
        return {e["kennung"] for e in self._chats.values()}

    def speichern(self) -> None:
        if not self.pfad:
            return
        neu = f"{self.pfad}.neu"
        with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "schluessel": self._schluessel, "chats": self._chats}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(neu, self.pfad)
