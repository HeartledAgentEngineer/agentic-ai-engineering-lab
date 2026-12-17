"""pCloud schreiben — ausschliesslich in den Ordner ``/Agent/`` (10.10.2026).

Der Dienst ``backend/app/services/pcloud_service.py`` bleibt bewusst nur
lesend. Dieses Modul ist die einzige Schreibstelle und kann genau drei Dinge:

* einen Ordner unter ``/Agent/`` anlegen, falls er fehlt
  (``createfolderifnotexists``),
* die Dateinamen in diesem Ordner lesen (``listfolder``),
* eine neue Datei hochladen (``uploadfile`` mit ``renameifexists=1``).

Regeln als Code:

* Jeder Pfad muss mit ``/Agent/`` beginnen. ``..``, ``\\`` und doppelte
  Schraegstriche werden abgelehnt (kein Ausbruch aus dem Ordner).
* Nie ueberschreiben: der Aufrufer prueft vorher per :meth:`namen`, ob die
  Datei schon da ist. Kommt es trotzdem zu einem Namensgleichstand, benennt
  pCloud die neue Datei um (``renameifexists=1``). Die alte bleibt also
  unberuehrt.
* Es gibt keine Methode zum Loeschen, Umbenennen oder Verschieben.
  Zuruecknehmen heisst: den Ordner in pCloud von Hand loeschen. Welche
  Dateien entstanden sind, steht im Protokoll des aufrufenden Werkzeugs.
* Der Token steht nur im Request, nie in einer Meldung.
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, Optional

HIER = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(os.path.dirname(HIER)), "backend")

ERLAUBTE_WURZEL = "/Agent/"
TIMEOUT_HOCHLADEN = 120.0


class SchreibFehler(Exception):
    """Fehler beim Schreiben nach pCloud — deutsche Klartextmeldung."""


def pfad_pruefen(pfad: Any) -> str:
    """Einen Zielordner pruefen. Gibt den bereinigten Pfad zurueck oder wirft."""
    if not isinstance(pfad, str):
        raise SchreibFehler("Zielordner fehlt.")
    p = pfad.strip().rstrip("/")
    if (not p.startswith(ERLAUBTE_WURZEL) or len(p) <= len(ERLAUBTE_WURZEL)
            or ".." in p or "\\" in p or "//" in p):
        raise SchreibFehler(f"Schreiben ist nur unter {ERLAUBTE_WURZEL} erlaubt: {pfad!r}")
    return p


def dateiname_pruefen(name: Any) -> str:
    if (not isinstance(name, str) or not name.strip() or "/" in name or "\\" in name
            or name.strip() in (".", "..")):
        raise SchreibFehler(f"Ungueltiger Dateiname: {name!r}")
    return name.strip()


class AgentSchreiber:
    """Schreibt nur in einen Ordner unter ``/Agent/``.

    ``dienst`` ist ein ``PCloudService`` (liefert Token, Host und den
    GET-Helfer ``_api``); ``senden`` ist der POST fuer das Hochladen
    (``httpx.post``-kompatibel) — beides fuer Tests austauschbar.
    """

    def __init__(self, ordner: str, dienst: Any = None, senden: Any = None) -> None:
        self.ordner = pfad_pruefen(ordner)
        self._dienst = dienst
        self._senden = senden
        self._folderid: Optional[int] = None

    def _pcloud(self):
        if self._dienst is None:
            if BACKEND not in sys.path:
                sys.path.insert(0, BACKEND)
            try:
                from app.services.pcloud_service import PCloudService
            except Exception as problem:
                raise SchreibFehler(f"pCloud-Dienst nicht ladbar ({problem.__class__.__name__}).") from None
            self._dienst = PCloudService()
        return self._dienst

    def ordner_sichern(self) -> int:
        """Ordner anlegen, falls er fehlt; seine ``folderid`` zurueckgeben."""
        if self._folderid is None:
            try:
                antwort = self._pcloud()._api("/createfolderifnotexists", path=self.ordner)
            except Exception as problem:
                raise SchreibFehler(f"Ordner nicht anlegbar: {problem}") from None
            meta = antwort.get("metadata") if isinstance(antwort, dict) else None
            folderid = meta.get("folderid") if isinstance(meta, dict) else None
            if not isinstance(folderid, int) or isinstance(folderid, bool):
                raise SchreibFehler("pCloud lieferte keine Ordner-Kennung.")
            self._folderid = folderid
        return self._folderid

    def namen(self) -> Dict[str, int]:
        """{Dateiname: fileid} der Dateien im Ordner (nur diese Ebene)."""
        folderid = self.ordner_sichern()
        try:
            antwort = self._pcloud()._api("/listfolder", folderid=folderid)
        except Exception as problem:
            raise SchreibFehler(f"Ordner nicht lesbar: {problem}") from None
        inhalt = ((antwort.get("metadata") or {}).get("contents") or []) if isinstance(antwort, dict) else []
        return {str(e["name"]): int(e["fileid"]) for e in inhalt
                if isinstance(e, dict) and not e.get("isfolder") and e.get("name")
                and isinstance(e.get("fileid"), int)}

    def hochladen(self, name: str, daten: bytes) -> int:
        """Eine Datei hochladen; gibt die neue ``fileid`` zurueck."""
        name = dateiname_pruefen(name)
        if not isinstance(daten, (bytes, bytearray)) or not daten:
            raise SchreibFehler("Keine Daten zum Hochladen.")
        folderid = self.ordner_sichern()
        dienst = self._pcloud()
        token = dienst.token
        if not token:
            raise SchreibFehler("pCloud ist nicht konfiguriert (PCLOUD_TOKEN fehlt).")
        senden = self._senden
        if senden is None:
            import httpx
            senden = httpx.post
        try:
            antwort = senden(f"https://{dienst.host}/uploadfile",
                             params={"auth": token, "folderid": folderid, "nopartial": 1,
                                     "renameifexists": 1},
                             files={"file": (name, bytes(daten), "image/jpeg")},
                             timeout=TIMEOUT_HOCHLADEN)
        except Exception as problem:
            raise SchreibFehler(f"Hochladen fehlgeschlagen ({problem.__class__.__name__}).") from None
        try:
            ergebnis = antwort.json()
        except Exception:
            raise SchreibFehler(f"Hochladen: keine lesbare Antwort (HTTP {getattr(antwort, 'status_code', '?')}).") from None
        if not isinstance(ergebnis, dict) or ergebnis.get("result") != 0:
            fehler = str((ergebnis or {}).get("error") or "ohne Fehlertext").replace(token, "***")
            raise SchreibFehler(f"pCloud lehnte das Hochladen ab: {fehler}")
        ids = ergebnis.get("fileids") or []
        if ids and isinstance(ids[0], int):
            return ids[0]
        meta = ergebnis.get("metadata") or []
        if meta and isinstance(meta[0], dict) and isinstance(meta[0].get("fileid"), int):
            return meta[0]["fileid"]
        raise SchreibFehler("pCloud lieferte keine Datei-Kennung.")
