"""Hermes-Kosten vollständig aus dem lokalen Aufruf-Protokoll (#375).

Hermes schreibt jeden Modellaufruf mit Chat-Kennung, Modell und Tokens in `kosten/api_calls.jsonl` (siehe
`docs/betrieb/kosten-protokoll.md`). Hier werden daraus Summen je Zeitraum und je Chat, gerechnet wie im vorhandenen
Auswerter: Tokens mal Preisliste, also eine **Schätzung**. Gelesen werden nur Zahlen, Modell, Zeit und der Chattitel,
nie Chatinhalte. Sensible Chats erscheinen nur als gemeinsame Summe. Ist die Sitzungsdatenbank nicht lesbar, wird kein
Chat einzeln gezeigt, weil sich die Einstufung dann nicht prüfen lässt.

Das Protokoll wächst nur am Ende. Deshalb wird ab der letzten Stelle weitergelesen und nur verdichtet im Speicher gehalten.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from . import chat_discovery, chat_inspektor, signale

PREIS_URL = "https://openrouter.ai/api/v1/models"   # öffentliche Preisliste, Abruf ohne Schlüssel
PREISE_ALTER_S = 24 * 3600
ZEITRAEUME = ("heute", "woche", "monat", "gesamt")
CHATS_MAX = 500
_FELDER = (("input_tokens", "prompt"), ("cache_read_tokens", "cache_read"), ("cache_write_tokens", "cache_write"),
           ("output_tokens", "completion"))


def _zahl(wert: Any) -> int:
    return int(wert) if isinstance(wert, (int, float)) and wert > 0 else 0


def _online_holen(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=20) as antwort:
        return json.load(antwort)


class Kosten:
    def __init__(self, log: Path, preise: Path, db: Path, *, eigene_preise: Path,
                 uhr: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self.log, self.preise_datei, self.db, self.eigene_preise, self.uhr = log, preise, db, eigene_preise, uhr
        self._sperre = threading.Lock()
        self._leeren()

    def _leeren(self) -> None:
        self._stelle, self._datei = 0, 0
        # (Tag, Chat, Modell) -> [Tokens je Feld ..., Aufrufe, letzter Zeitstempel, Aufrufe ohne Angabe je Feld ...]
        self._werte: dict[tuple[str, str, str], list[float]] = {}

    def _nachlesen(self) -> bool:
        """Neue vollständige Zeilen verdichten. False, wenn es kein Protokoll gibt."""
        try:
            stand = self.log.stat()
            groesse = stand.st_size
            if groesse < self._stelle or stand.st_ino != self._datei:      # neu begonnen oder ersetzt
                self._leeren()
                self._datei = stand.st_ino
            if groesse == self._stelle:
                return True
            with self.log.open("rb") as f:
                f.seek(self._stelle)
                for roh in f:
                    if not roh.endswith(b"\n"):
                        break                      # wird gerade geschrieben
                    self._stelle += len(roh)
                    self._zeile(roh)
            return True
        except OSError:
            return False

    def _zeile(self, roh: bytes) -> None:
        try:
            z = json.loads(roh)
            if not isinstance(z, dict) or z.get("art") not in ("aufruf", "nebenaufruf"):
                return
            ts = float(z.get("ts") or 0)
            tag = datetime.fromtimestamp(ts).date().isoformat()
        except (ValueError, TypeError, OverflowError, OSError):
            return
        schluessel = (tag, str(z.get("session_id") or ""), str(z.get("model") or z.get("model_gewuenscht") or ""))
        w = self._werte.setdefault(schluessel, [0, 0, 0, 0, 0, 0.0, 0, 0, 0, 0])
        for i, (feld, _preis) in enumerate(_FELDER):
            w[i] += _zahl(z.get(feld))
            w[6 + i] += not isinstance(z.get(feld), (int, float))
        w[4] += 1
        w[5] = max(w[5], ts)

    @staticmethod
    def _preisliste(datei: Path) -> tuple[float, dict[str, dict[str, float]]]:
        try:
            d = json.loads(datei.read_text(encoding="utf-8"))
            return float(d.get("geholt") or 0), dict(d.get("preise") or {})
        except (OSError, ValueError, TypeError, AttributeError):
            return 0.0, {}

    def _preise(self) -> dict[str, dict[str, float]]:
        """Die neuere der beiden Listen: die von Hermes oder die selbst geholte."""
        return max(self._preisliste(self.preise_datei), self._preisliste(self.eigene_preise), key=lambda p: p[0] if p[1] else -1)[1]

    def preise_auffrischen(self, holen: Callable[[str], dict[str, Any]] = _online_holen) -> bool:
        """Preisliste selbst holen, wenn beide Listen älter als ein Tag sind. Fehler lassen die alte stehen."""
        stand = max(self._preisliste(self.preise_datei)[0], self._preisliste(self.eigene_preise)[0])
        if self.uhr().timestamp() - stand < PREISE_ALTER_S:
            return False
        try:
            neu = {}
            for m in holen(PREIS_URL).get("data", []):
                p = m.get("pricing") or {}
                ein = float(p.get("prompt") or 0)
                neu[str(m["id"])] = {"prompt": ein, "completion": float(p.get("completion") or 0),
                                     "cache_read": float(p.get("input_cache_read") or ein),
                                     "cache_write": float(p.get("input_cache_write") or 0)}
            if not neu:
                return False
            signale._atomar_schreiben(self.eigene_preise, json.dumps({"geholt": self.uhr().timestamp(), "preise": neu}))
            return True
        except Exception:  # noqa: BLE001 - offline oder geänderte Antwort: alte Preise gelten weiter
            return False

    def _ab(self, zeitraum: str) -> str:
        heute = self.uhr().date()
        return str({"heute": heute, "woche": heute - timedelta(days=6), "monat": heute.replace(day=1)}.get(zeitraum, ""))

    def _je_chat(self, zeitraum: str, preise: dict[str, dict[str, float]]) -> dict[str, dict[str, Any]]:
        ab, chats = self._ab(zeitraum), {}
        for (tag, sid, modell), w in self._werte.items():
            if tag < ab:
                continue
            c = chats.setdefault(sid, {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0, "zuletzt": 0.0, "modelle": {}})
            preis = preise.get(modell)
            if preis:
                c["usd"] += sum(w[i] * float(preis.get(p) or 0) for i, (_f, p) in enumerate(_FELDER))
            else:
                c["ohne_preis"] += int(w[4])
            c["tokens"] += int(sum(w[:4]))
            c["aufrufe"] += int(w[4])
            c["zuletzt"] = max(c["zuletzt"], w[5])
            m = c["modelle"].setdefault(modell, [0] * 9)
            for ziel, feld in enumerate((0, 1, 2, 3, 4, 6, 7, 8, 9)):
                m[ziel] += w[feld]
        return chats

    @staticmethod
    def _aufschluesselung(modelle: dict[str, list[int]], preise: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
        """Je Modell, teuerstes zuerst (#429). Ein Wert, den das Protokoll bei keinem Aufruf nennt, ist `None`, nie 0."""
        zeilen = []
        for name, m in modelle.items():
            tokens, aufrufe, fehlt = m[:4], m[4], m[5:]
            preis = preise.get(name)

            def wert(*felder: int) -> int | None:
                return None if any(fehlt[f] >= aufrufe for f in felder) else int(sum(tokens[f] for f in felder))
            zeilen.append({"modell": name, "aufrufe": int(aufrufe), "eingabe": wert(0, 1, 2), "zwischenspeicher": wert(1),
                           "ausgabe": wert(3), "lueckenhaft": any(0 < f < aufrufe for f in fehlt),
                           "usd": round(sum(tokens[i] * float(preis.get(p) or 0) for i, (_f, p) in enumerate(_FELDER)), 6) if preis else None})
        return sorted(zeilen, key=lambda z: (-(z["usd"] or 0), -z["aufrufe"]))

    @staticmethod
    def _summe(chats: Any) -> dict[str, Any]:
        s = {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0}
        for c in chats:
            for k in s:
                s[k] += c[k]
        return dict(s, usd=round(s["usd"], 6))

    def summen(self) -> dict[str, dict[str, Any]] | None:
        """Summe je Zeitraum; None, wenn kein Protokoll lesbar ist (kein Messwert statt 0)."""
        with self._sperre:
            if not self._nachlesen():
                return None
            preise = self._preise()
            return {z: self._summe(self._je_chat(z, preise).values()) for z in ZEITRAEUME}

    def _titel(self) -> dict[str, tuple[str, str, str]] | None:
        """Kennung -> (Titel, Herkunft, Elternchat); None, wenn die Datenbank nicht lesbar ist."""
        if not self.db.is_file():
            return None
        try:
            con = sqlite3.connect(f"{self.db.as_uri()}?mode=ro", uri=True, timeout=5)
            try:
                spalten = {r[1] for r in con.execute("pragma table_info(sessions)")}
                if "parent_session_id" not in spalten:      # Unterchats nicht prüfbar: keinen Chat einzeln zeigen
                    return None
                return {str(i): (str(t or ""), str(q or ""), str(e or "")) for i, t, q, e in
                        con.execute("select id, title, source, parent_session_id from sessions")}
            finally:
                con.close()
        except sqlite3.Error:
            return None

    @staticmethod
    def _sensibel(sid: str, titel: dict[str, tuple[str, str, str]]) -> bool:
        gesehen: set[str] = set()
        while sid in titel and sid not in gesehen:      # auch Unterchats eines sensiblen Chats
            gesehen.add(sid)
            if chat_inspektor._ist_sensibler_kontext(titel[sid][0]):
                return True
            eltern = titel[sid][2]
            if eltern and eltern not in titel:      # Elternchat gelöscht: Einstufung nicht mehr prüfbar
                return True
            sid = eltern
        return False

    def chats(self, zeitraum: str) -> dict[str, Any]:
        """Alle Chats eines Zeitraums, teuerste zuerst; sensible nur als Summe."""
        zeitraum = zeitraum if zeitraum in ZEITRAEUME else "woche"
        leer = {"zeitraum": zeitraum, "summe": None, "sensibel": None, "chats": [], "hinweis": "", "grund": ""}
        with self._sperre:
            if not self._nachlesen():
                return dict(leer, grund="Kein Kostenprotokoll von Hermes gefunden.")
            preise = self._preise()
            je_chat = self._je_chat(zeitraum, preise)
        summe, titel = self._summe(je_chat.values()), self._titel()
        if titel is None:
            return dict(leer, summe=summe, hinweis="Chatliste von Hermes gerade nicht lesbar. Es wird nur die Summe gezeigt.")
        verborgen = {sid for sid in je_chat if self._sensibel(sid, titel)}
        offen = sorted(((sid, c) for sid, c in je_chat.items() if sid not in verborgen),
                       key=lambda p: (-round(p[1]["usd"], 6), -p[1]["zuletzt"]))
        liste = [{"titel": (titel[sid][0] or "Ohne Titel")[:120] if sid in titel else "Gelöschter Chat",
                  "herkunft": titel[sid][1] if sid in titel else "", "usd": round(c["usd"], 6), "tokens": c["tokens"],
                  "aufrufe": c["aufrufe"], "ohne_preis": c["ohne_preis"], "modelle": sorted(m for m in c["modelle"] if m)[:4],
                  "je_modell": self._aufschluesselung(c["modelle"], preise),
                  "zuletzt": datetime.fromtimestamp(c["zuletzt"]).astimezone().isoformat(timespec="minutes")}
                 for sid, c in offen[:CHATS_MAX]]
        return dict(leer, summe=summe, chats=liste, weitere=max(0, len(offen) - CHATS_MAX),
                    sensibel=dict(self._summe(je_chat[sid] for sid in verborgen), anzahl=len(verborgen)))


_standard: Kosten | None = None


def standard() -> Kosten:
    """Gemeinsame Instanz, damit das Protokoll nur einmal vollständig gelesen wird."""
    global _standard
    if _standard is None:
        ordner = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "hermes" / "kosten"
        _standard = Kosten(ordner / "api_calls.jsonl", ordner / "preise.json", chat_discovery.hermes_db_pfad(),
                           eigene_preise=signale.daten_ordner() / "hermes_preise.json")
    return _standard


def preise_pflegen(stop: threading.Event) -> None:
    """Dienst des Webservers: hält die Preisliste aktuell, auch ohne laufendes Hermes-Gateway."""
    while not stop.is_set():
        standard().preise_auffrischen()
        stop.wait(3600)
