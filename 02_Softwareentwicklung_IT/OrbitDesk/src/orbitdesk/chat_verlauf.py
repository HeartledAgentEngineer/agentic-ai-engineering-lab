"""Ein Projektverlauf über alle Programme (#600), nur gelesen.

Alle Chats eines Projekts stehen in einer Zeitfolge, jeder Beitrag mit seinem Programm. Gelesen wird vom Dateiende her, je Aufruf ein
Stück. Die Lesestelle (`ab`) merkt sich je Chat, bis wohin gelesen ist; so lädt auch ein sehr langer Verlauf Stück für Stück nach, ohne
die Protokolle von vorn zu lesen. Welche Chats dazugehören und was ein Beitrag ist, bestimmt allein `chat_mitlesen`. Nichts wird
gespeichert oder an ein Programm gegeben.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import re
import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from . import besitz, chat_discovery, chat_mitlesen as cm, leitwarte_daten, paare

SEITE = 60                   # Beiträge je Stück, Werkzeugschritte in Folge zählen als einer
FENSTER_MAX = 400            # so viele neue Beiträge hält eine offene Ansicht, danach beginnt sie neu am Ende
ZEILEN_MAX = 6000            # je Chat und Stück
ZEILEN_FENSTER = 60_000      # beim Auffrischen der offenen Ansicht, dort begrenzt schon die Lesestelle
RUNDEN = 5                   # so oft liest ein Aufruf weiter, solange nur Zeilen ohne Beitrag kommen
_STELLE = re.compile(r"([0-9a-f]{10}):(\d{1,15})")


class Schritt(NamedTuple):
    """Eine Protokollzeile mit ihren Beiträgen. `stelle` ist ihr Anfang, dort liest das nächste ältere Stück weiter."""
    zeit: float
    stelle: int
    beitraege: list[tuple[str, str]]
    text_zeit: str
    voll: bool = False       # Zeilengrenze erreicht: hier endet das Stück


def _schluessel(harness: str, sitzung: str) -> str:
    return hashlib.sha256(f"{harness}:{sitzung}".encode()).hexdigest()[:10]


def stellen_lesen(text: str) -> dict[str, int]:
    return {k: int(n) for k, n in _STELLE.findall(text or "")}


def _stellen_text(stellen: dict[str, int]) -> str:
    return ",".join(f"{k}:{n}" for k, n in sorted(stellen.items()))


def _zeilen_vor(datei: Path, ende: int, block: int = 1 << 18) -> Iterator[tuple[int, bytes]]:
    """`(Anfang, Zeile)` rückwärts ab `ende`, das selbst auf einem Zeilenanfang oder dem Dateiende liegt."""
    with datei.open("rb") as f:
        pos = ende
        teile_rest: list[bytes] = []
        while pos > 0:
            laenge = min(block, pos)
            pos -= laenge
            f.seek(pos)
            stueck = f.read(laenge)
            if b"\n" not in stueck:
                teile_rest.append(stueck)      # Teil einer sehr langen Zeile: sammeln statt ständig neu zusammensetzen
                continue
            rest = stueck + b"".join(reversed(teile_rest))
            schnitt = len(rest)
            while (i := rest.rfind(b"\n", 0, schnitt)) >= 0:
                if i + 1 < schnitt:
                    yield pos + i + 1, rest[i + 1:schnitt]
                schnitt = i
            teile_rest = [rest[:schnitt]] if schnitt else []
        if teile_rest:
            yield 0, b"".join(reversed(teile_rest))


def _ende(datei: Path, groesse: int) -> int:
    """Lesestelle am Dateiende. Eine gerade erst angefangene Zeile bleibt draußen, sonst läge ihr Anfang für immer davor."""
    letzte = next(_zeilen_vor(datei, groesse), None)
    if letzte is None or letzte[0] + len(letzte[1]) < groesse:      # endet mit einem Zeilenumbruch
        return groesse
    try:
        json.loads(letzte[1])
        return groesse
    except ValueError:
        return letzte[0]


def _sekunden(text: str) -> float | None:
    try:
        wann = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return wann.timestamp()
    except (ValueError, OSError, OverflowError):
        return None


def _aus_datei(harness: str, datei: Path, ende: int, bis: int, hoechstens: int) -> Iterator[Schritt]:
    letzte, davor, gesehen = float("inf"), ende, 0.0
    for nr, (stelle, roh) in enumerate(_zeilen_vor(datei, ende)):
        if stelle < bis:
            return
        if nr >= hoechstens:
            yield Schritt(min(letzte, gesehen), davor, [], "", True)      # diese Zeile liest erst das nächste Stück
            return
        davor = stelle
        try:
            obj = json.loads(roh)
        except ValueError:
            continue      # auch die letzte Zeile, solange das Programm sie noch schreibt
        if not isinstance(obj, dict):
            continue
        text_zeit = str(obj.get("timestamp") or obj.get("created_at") or "")
        gesehen = z if (z := _sekunden(text_zeit)) is not None else gesehen
        beitraege = [(r, cm._kurz(t)) for r, t in cm._LESER[harness](obj) if t]
        if not beitraege:
            continue
        # Innerhalb eines Chats bleibt die Reihenfolge der Datei, auch ohne oder mit springender Uhrzeit.
        letzte = min(letzte, z) if z is not None else letzte
        yield Schritt(letzte, stelle, beitraege, text_zeit)


def _aus_hermes(sitzung: str, ende: int, bis: int) -> Iterator[Schritt]:
    pfad = chat_discovery.hermes_db_pfad()
    if not pfad.exists():
        return
    con = None
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        letzte = float("inf")
        for nr, rolle, inhalt, zeit in con.execute(
                "SELECT id, role, content, timestamp FROM messages WHERE session_id = ? AND role IN ('user', 'assistant') AND id < ? AND id >= ? "
                "AND content IS NOT NULL AND content <> '' ORDER BY id DESC", (sitzung, ende, bis)):
            if text := cm._text(inhalt):
                text_zeit = cm._zeit(zeit)
                letzte = min(letzte, z) if (z := _sekunden(text_zeit)) is not None else letzte
                yield Schritt(letzte, nr, [("agent" if rolle == "assistant" else "nutzer", cm._kurz(text))], text_zeit)
    except sqlite3.Error:
        return      # gesperrt: Die anderen Programme bleiben lesbar
    finally:
        if con:
            con.close()


def _hermes_ende(sitzung: str) -> tuple[int, str] | None:
    """Lesestelle hinter der letzten Nachricht und deren Zeit, `None` ohne lesbare Datenbank."""
    pfad = chat_discovery.hermes_db_pfad()
    if not pfad.exists():
        return None
    con = None
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        nr, zeit = con.execute("SELECT COALESCE(MAX(id), 0) + 1, MAX(timestamp) FROM messages WHERE session_id = ?", (sitzung,)).fetchone()
        return int(nr), cm._zeit(zeit) if zeit else ""
    except sqlite3.Error:
        return None
    finally:
        if con:
            con.close()


def _zustaendig(thema: str) -> str:
    """Wer das Projekt laut Besitzdatei führt, leer ohne Datei."""
    try:
        marke = besitz.lesen(besitz.pfad(leitwarte_daten.repo_wurzel(), paare.laufend_bilden(thema)))
        return (besitz.besitzer(marke) or "") if marke else ""
    except (OSError, ValueError, paare.PaarFehler):
        return ""


def _empfaenger(chats: list[tuple], thema: str, filter_: str, bevorzugt: str) -> tuple:
    """Der Chat, an den das Schreibfeld sendet: bei einem Filter dessen Programm, sonst wer das Projekt führt, sonst der zuletzt benutzte."""
    eigene = [c for c in chats if c[4] == thema]
    name = thema if eigene else chats[0][4]      # der Chat darf anders heißen als das Projekt (#594)
    if not filter_:
        chats = eigene or chats      # ein Nebenthema bekommt nur dann etwas, wenn man sein Programm ausdrücklich filtert
    for wunsch in [filter_] if filter_ else [_zustaendig(name), bevorzugt]:
        if wunsch and (passend := [c for c in chats if c[1] == wunsch]):
            return cm.ziel_waehlen(passend, thema)
    return cm.ziel_waehlen(chats, thema)


def _mischen(quellen: dict[str, tuple[str, Iterator[Schritt]]], stellen: dict[str, int], hoechstens: int) -> tuple[list[dict[str, str]], bool]:
    """Neueste zuerst über alle Chats. `stellen` rückt je Chat bis zum letzten gelesenen Schritt vor. Zweiter Wert: Es gibt noch Älteres."""
    def folge(schluessel: str, harness: str, schritte: Iterator[Schritt]):
        for s in schritte:
            yield -s.zeit, schluessel, harness, s

    aus: list[dict[str, str]] = []
    for _z, schluessel, harness, s in heapq.merge(*(folge(k, h, g) for k, (h, g) in quellen.items()), key=lambda e: (e[0], e[1])):
        neu_werkzeug = len(s.beitraege) == 1 and s.beitraege[0][0] == "werkzeug" and aus and aus[-1]["rolle"] == "werkzeug" \
            and aus[-1]["chat"] == schluessel
        if len(aus) >= hoechstens and not neu_werkzeug:
            return aus, True
        stellen[schluessel] = s.stelle
        if s.voll:
            return aus, True
        for nr, (rolle, text) in reversed(list(enumerate(s.beitraege))):
            if rolle == "werkzeug" and aus and aus[-1]["rolle"] == "werkzeug" and aus[-1]["chat"] == schluessel:
                aus[-1].update(text=cm._kurz(text + ", " + aus[-1]["text"]), id=f"{schluessel}:{s.stelle}:{nr}", zeit=s.text_zeit)
            else:
                aus.append({"id": f"{schluessel}:{s.stelle}:{nr}", "chat": schluessel, "harness": harness, "rolle": rolle, "text": text,
                            "zeit": s.text_zeit})
    return aus, False


def stand(thema: str, filter_: str = "", *, bevorzugt: str = "", vor: str = "", seit: str = "", marke: str = "") -> dict[str, Any]:
    """Ohne Lesestelle das neueste Stück, mit `vor` das nächste ältere, mit `seit` alles ab dieser Stelle (für die offene Ansicht)."""
    leer = {"thema": thema, "filter": filter_, "harness": "", "sitzung": "", "status": "", "zeit": "", "marke": "", "beitraege": [],
            "programme": [], "ab": "", "aelter": False}
    alle = cm._chats_finden(thema, "")
    if isinstance(alle, str):
        return {**leer, "grund": alle}
    programme = sorted({c[1] for c in alle}, key=lambda h: list(cm.PROGRAMME).index(h) if h in cm.PROGRAMME else 9)
    if filter_ and filter_ not in programme:      # gemerkte Wahl aus einem anderen Projekt
        filter_ = ""
    chats = [c for c in alle if not filter_ or c[1] == filter_]
    hermes = {c[2]: _hermes_ende(c[2]) for c in alle if c[1] == "hermes"}
    chats = [c for c in chats if c[1] != "hermes" or hermes[c[2]]]
    enden = {_schluessel(c[1], c[2]): hermes[c[2]][0] if c[1] == "hermes" else _ende(c[3], c[5]) for c in chats}
    alt = stellen_lesen(vor)
    kopf = {**leer, "filter": filter_, "programme": programme, "grund": ""}
    if not vor:
        ziel = _empfaenger(alle, thema, filter_, bevorzugt)
        kopf["marke"] = _stellen_text(enden) + f"|{ziel[2]}"
        kopf.update(cm.kopf(ziel))
        if ziel[1] == "hermes" and hermes[ziel[2]]:
            kopf["zeit"] = hermes[ziel[2]][1]
        if marke and marke == kopf["marke"]:
            return {**{k: v for k, v in kopf.items() if k not in ("beitraege", "ab", "aelter")}, "unveraendert": True}

    def lesen(von: dict[str, int], bis: dict[str, int], hoechstens: int, zeilen: int) -> tuple[list[dict[str, str]], bool, dict[str, int]]:
        stellen, quellen = dict(von), {}
        for _m, h, sid, datei, _n, _g in chats:
            k = _schluessel(h, sid)
            quellen[k] = (h, _aus_hermes(sid, von[k], bis.get(k, 0)) if h == "hermes" else _aus_datei(h, datei, von[k], bis.get(k, 0), zeilen))
        beitraege, mehr = _mischen(quellen, stellen, hoechstens)
        for _h, g in quellen.values():
            g.close()
        return beitraege[::-1], mehr, stellen

    def seite(von: dict[str, int]) -> dict[str, Any]:
        for _ in range(RUNDEN):
            beitraege, mehr, von = lesen(von, {}, SEITE, ZEILEN_MAX)
            if beitraege or not mehr:
                break
        return {**kopf, "beitraege": beitraege, "ab": _stellen_text(von), "aelter": mehr}

    # Eine Stelle hinter dem Ende (Datei gekürzt) zählt wie das Ende; ein beim Nachladen unbekannter Chat beginnt nicht mittendrin.
    if vor:
        return seite({k: min(e, alt.get(k, 0)) for k, e in enden.items()})
    unten = stellen_lesen(seit)
    if unten and set(unten) == set(enden) and all(unten[k] <= e for k, e in enden.items()):
        beitraege, mehr, _s = lesen(enden, unten, FENSTER_MAX, ZEILEN_FENSTER)
        if not mehr:
            return {**kopf, "beitraege": beitraege, "ab": seit, "fort": True}
    return seite(enden)
