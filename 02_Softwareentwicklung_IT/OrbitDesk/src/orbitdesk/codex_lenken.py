"""Eine Nachricht mitten in den laufenden Codex-Lauf geben (#843).

`codex queue` reiht immer erst nach dem Lauf ein. Der App-Server kennt dafür `turn/steer`: Die Nachricht gilt nur für den genannten Lauf, sonst
lehnt er ab. Der laufende Dienst spricht über `codex app-server proxy` WebSocket auf Ein- und Ausgabe. Gebraucht werden nur kurze Textrahmen
zum eigenen lokalen Prozess, deshalb steht das hier in wenigen Zeilen statt als neue Abhängigkeit.
"""
from __future__ import annotations

import base64
import json
import os
import struct
import subprocess
import threading
from typing import Any

ANGEKOMMEN, KEIN_LAUF, UNKLAR = "angekommen", "kein_lauf", "unklar"
FRIST_S = 12.0
RAHMEN_MAX = 64_000_000      # der Verlauf eines langen Chats kommt in einem Stück


class _Verbindung:
    def __init__(self, strom_ein: Any, strom_aus: Any) -> None:
        self.ein, self.aus, self.nummer = strom_ein, strom_aus, 0
        schluessel = base64.b64encode(os.urandom(16)).decode()
        self._schreiben(("GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                         f"Sec-WebSocket-Key: {schluessel}\r\n\r\n").encode())
        kopf = b""
        while not kopf.endswith(b"\r\n\r\n"):
            kopf += self._genau(1)
            if len(kopf) > 8192:
                raise ConnectionError("Kopf zu lang")
        if b" 101 " not in kopf.split(b"\r\n")[0]:
            raise ConnectionError("Dienst nicht bereit")
        self.fragen("initialize", {"clientInfo": {"name": "orbitdesk", "version": "1"}, "capabilities": {"experimentalApi": True}})
        self._senden({"method": "initialized"})

    def _schreiben(self, daten: bytes) -> None:
        self.ein.write(daten)
        self.ein.flush()

    def _genau(self, n: int) -> bytes:
        daten = b""
        while len(daten) < n:
            stueck = self.aus.read(n - len(daten))
            if not stueck:
                raise ConnectionError("Verbindung beendet")
            daten += stueck
        return daten

    def _rahmen(self, daten: bytes, art: int = 1) -> None:
        n, maske = len(daten), os.urandom(4)
        laenge = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)
        self._schreiben(bytes([0x80 | art]) + laenge + maske + bytes(b ^ maske[i % 4] for i, b in enumerate(daten)))

    def _senden(self, nachricht: dict[str, Any]) -> None:
        self._rahmen(json.dumps(nachricht).encode())

    def _lesen(self) -> Any:
        puffer = b""
        while True:
            a, b = self._genau(2)
            n = b & 127
            if n > 125:
                n = struct.unpack(">H", self._genau(2))[0] if n == 126 else struct.unpack(">Q", self._genau(8))[0]
            if n + len(puffer) > RAHMEN_MAX:
                raise ConnectionError("Antwort zu groß")
            daten, art = self._genau(n), a & 15
            if art == 8:
                raise ConnectionError("Verbindung beendet")
            if art == 9:
                self._rahmen(daten, 10)
            elif art in (0, 1):
                puffer += daten
                if a & 128:
                    return json.loads(puffer)

    def fragen(self, methode: str, werte: dict[str, Any]) -> dict[str, Any] | None:
        """Ergebnis (leer, wenn es unbrauchbar ist) oder `None`, wenn der Dienst ausdrücklich ablehnt."""
        self.nummer += 1
        self._senden({"id": self.nummer, "method": methode, "params": werte})
        while True:
            antwort = self._lesen()
            if isinstance(antwort, dict) and antwort.get("id") == self.nummer and "method" not in antwort:
                if antwort.get("error"):
                    return None
                ergebnis = antwort.get("result")
                return ergebnis if isinstance(ergebnis, dict) else {}


def _im_gespraech(v: _Verbindung, sitzung: str, text: str, gesendet: list[bool]) -> str:
    chat = ((v.fragen("thread/read", {"threadId": sitzung, "includeTurns": True}) or {}).get("thread") or {})
    lauf = (chat.get("turns") or [{}])[-1]
    if (chat.get("status") or {}).get("type") != "active" or lauf.get("status") != "inProgress" or not lauf.get("id"):
        return KEIN_LAUF
    gesendet.append(True)
    antwort = v.fragen("turn/steer", {"threadId": sitzung, "expectedTurnId": lauf["id"], "input": [{"type": "text", "text": text}]})
    if antwort is None:      # ausdrücklich abgelehnt, also nichts angekommen
        return KEIN_LAUF
    return ANGEKOMMEN if antwort.get("turnId") == lauf["id"] else UNKLAR


def mitten_im_lauf(programm: str, sitzung: str, text: str, frist: float = FRIST_S) -> str:
    """`kein_lauf` heißt sicher nicht angekommen, dann darf normal eingereiht werden. `unklar`: nicht wiederholen."""
    gesendet: list[bool] = []
    try:
        p = subprocess.Popen([programm, "app-server", "proxy"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return KEIN_LAUF
    uhr = threading.Timer(frist, p.kill)      # eigener Zwischenprozess, der Dienst selbst läuft weiter
    uhr.start()
    try:
        return _im_gespraech(_Verbindung(p.stdin, p.stdout), sitzung, text, gesendet)
    except Exception:  # noqa: BLE001 - vor dem Absenden ist sicher nichts angekommen
        return UNKLAR if gesendet else KEIN_LAUF
    finally:
        uhr.cancel()
        p.kill()
        p.wait()
        for strom in (p.stdin, p.stdout):
            try:
                strom.close()
            except OSError:
                pass
