"""Datenklassen des Bewerbungstrackers.

`MailKopf` lebt nur im Speicher: Betreff und Textanfang werden zum Einstufen
gebraucht, aber nie gespeichert (siehe tracker_db).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Protocol, Tuple


@dataclass
class MailKopf:
    mail_schluessel: str
    konto: str
    ordner: str
    datum: datetime  # zeitzonenbewusst
    message_id: str = ""
    in_reply_to: str = ""
    references: List[str] = field(default_factory=list)
    absender: str = ""          # Anzeigename und Adresse, nur im Speicher
    betreff: str = ""           # nur im Speicher
    textanfang: str = ""        # bis 4.000 Zeichen, nur im Speicher
    weitergeleitet_kopf: bool = False  # Resent-* oder X-Forwarded-* vorhanden


@dataclass(frozen=True)
class Ordner:
    name: str
    ist_bewerbungsordner: bool = False


@dataclass
class AdapterErgebnis:
    """Antwort eines Adapters für genau einen Ordner.

    Fehler sind nie leere Listen: `ok=False` mit `grund`, die Marke bleibt.
    `pruefliste` nimmt Kennungen auf, die der Adapter nicht mehr erreicht
    (z. B. Graph `@removed` mit 404), als Paar (mail_schluessel, grund).
    """
    ok: bool
    nachrichten: List[MailKopf] = field(default_factory=list)
    neue_marke: Optional[str] = None
    grund: str = ""
    pruefliste: List[Tuple[str, str]] = field(default_factory=list)


class Adapter(Protocol):
    konto: str
    anzeigename: str

    def ordner(self) -> List[Ordner]: ...

    def abholen(self, ordner: Ordner, marke: Optional[str]) -> AdapterErgebnis: ...
