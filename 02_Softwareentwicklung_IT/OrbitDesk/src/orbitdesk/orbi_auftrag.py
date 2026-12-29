"""Orbi legt bestätigte Aufgaben im Hintergrund an, jede genau einmal (#857).

„Ja“ wird sofort beantwortet. Vorher steht der Auftrag in `orbi-auftraege.sqlite` im Datenordner:

    wartet -> sendet -> fertig | unklar          wartet -> gescheitert

Nur wer den Schritt `wartet -> sendet` selbst geschafft hat, darf GitHub um das Issue bitten. Das hält auch bei doppeltem „Ja“, zwei
laufenden OrbitDesk und einem Neustart. Bleibt danach die Antwort aus, wird nie noch einmal gesendet: OrbitDesk sucht das Issue auf GitHub
an der unsichtbaren Kennung in seinem Text und sagt, was es gefunden hat. Das Ergebnis steht mit der Phase in der Datei und gilt erst als
gemeldet, wenn es in der Chronik ist. Fehlt das nach einem Neustart, wird es nachgeholt. Nebenher läuft auch die Suche nach ähnlichen Issues.
"""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import threading
import time
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from typing import Any, Callable

from . import orbi_log, signale

DATEI = "orbi-auftraege.sqlite"
SCHEMA = "CREATE TABLE IF NOT EXISTS auftrag (kennung TEXT PRIMARY KEY, zeit REAL NOT NULL, phase TEXT NOT NULL, daten TEXT NOT NULL, ergebnis TEXT NOT NULL DEFAULT '')"
PAUSEN = (2.0, 8.0, 20.0)      # GitHub zeigt ein neues Issue manchmal erst nach einigen Sekunden
RUHE_S = 45.0                  # so lange kann ein anderes OrbitDesk noch auf GitHub warten
ALT_S = 30 * 60.0              # älter bestätigt: nicht mehr von selbst anlegen
AUFHEBEN_S = 7 * 86400.0
Fertig = Callable[[list[tuple[bool, str]]], None]

_stand: OrderedDict[str, dict[str, Any]] = OrderedDict()      # was die Seite abfragt, nur im Arbeitsspeicher
_sperre = threading.Lock()
_schlafen = time.sleep
_uhr = time.time


class Vergeben(RuntimeError):
    """Ein anderer Lauf legt diese Aufgabe schon an."""


def _im_hintergrund(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="orbi-auftrag", daemon=True).start()


def pfad() -> Path:
    return signale.daten_ordner() / DATEI


def _db() -> sqlite3.Connection:
    pfad().parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(pfad(), timeout=10)


def _wechseln(kennung: str, von: str, nach: str, ergebnis: str = "") -> bool:
    """`ergebnis` ist der Satz, der noch gemeldet werden muss. `_melden` leert ihn wieder."""
    with closing(_db()) as db, db:
        return db.execute("UPDATE auftrag SET phase=?, zeit=?, ergebnis=? WHERE kennung=? AND phase=?", (nach, _uhr(), ergebnis, kennung, von)).rowcount == 1


def _phase(kennung: str) -> tuple[str, float]:
    with closing(_db()) as db:
        return db.execute("SELECT phase, zeit FROM auftrag WHERE kennung=?", (kennung,)).fetchone() or ("", 0.0)


def _merken(schluessel: str, **werte: Any) -> None:
    with _sperre:
        _stand[schluessel] = {**_stand.get(schluessel, {}), **werte}
        while len(_stand) > 50:
            _stand.popitem(last=False)


def stand(schluessel: str) -> dict[str, Any]:
    """Für `/api/orbi/nebenher`. Nach einem Neustart ist die Kennung unbekannt, das Ergebnis steht dann in der Chronik."""
    with _sperre:
        return dict(_stand.get(schluessel) or {"fertig": True, "unbekannt": True})


# --- Ähnliche Issues suchen ------------------------------------------------------------

def suchen(schluessel: str, aufgaben: list[dict[str, Any]], danach: Callable[[str], None] | None = None) -> None:
    """Gibt es das schon, fehlt das Projekt-Label? Ergänzt den Vorschlag, der längst dasteht."""
    _merken(schluessel, fertig=False, art="suche")

    def arbeit() -> None:
        from . import issue_anlegen
        ab, saetze, nummer = time.monotonic(), [], 0
        for a in aufgaben:
            try:
                if issue_anlegen.label_fehlt(a["thema"]):
                    saetze.append(f"Für {a['thema']} gibt es auf GitHub kein Projekt-Label, so kann ich die Aufgabe nicht anlegen. Nenne mir bitte ein anderes Projekt.")
                elif schon := issue_anlegen.aehnliche(a["thema"], a["titel"]):
                    nummer = schon[0] if len(aufgaben) == 1 else 0      # dann bietet die Karte „Bei … ergänzen“ an
                    saetze.append(f"Das klingt wie Aufgabe {schon[0]}, „{schon[1]}“. Mit Ja lege ich trotzdem eine neue an. Sonst sag mir, dass ich es bei {schon[0]} ergänzen soll.")
            except Exception:  # noqa: BLE001 - die Suche ist nur ein Hinweis
                saetze.append("Ob es schon eine ähnliche Aufgabe gibt, konnte ich gerade nicht prüfen.")
        text = " ".join(dict.fromkeys(saetze))
        orbi_log.ereignis("dauer", teil="issue_suche", ms=round((time.monotonic() - ab) * 1000))
        _merken(schluessel, fertig=True, text=text, **({"nummer": nummer} if nummer else {}))
        if text and danach is not None:
            danach(text)
    _im_hintergrund(arbeit)


# --- Anlegen ---------------------------------------------------------------------------

def starten(schluessel: str, aufgaben: list[dict[str, Any]], danach: Fertig | None = None) -> bool:
    """Merkt alle Aufgaben zusammen vor und legt sie im Hintergrund an. `False`: Dieser Vorschlag läuft schon."""
    paare = [(f"{schluessel}-{i}", a) for i, a in enumerate(aufgaben)]
    with closing(_db()) as db, db:
        db.execute(SCHEMA)
        db.execute("DELETE FROM auftrag WHERE zeit<? AND phase NOT IN ('wartet', 'sendet') AND ergebnis=''", (_uhr() - AUFHEBEN_S,))
        try:
            db.executemany("INSERT INTO auftrag (kennung, zeit, phase, daten) VALUES (?, ?, 'wartet', ?)", [(k, _uhr(), json.dumps(a, ensure_ascii=False)) for k, a in paare])
        except sqlite3.IntegrityError:
            return False
    _merken(schluessel, fertig=False, art="anlegen")
    ab = time.monotonic()

    def arbeit() -> None:
        ergebnisse, ereignisse = [], []
        for k, a in paare:
            erg = _anlegen(k, a)
            if erg is not None:
                ergebnisse.append(erg)
                ereignisse += _melden(k, a, *erg)
        ok = all(e[0] for e in ergebnisse)
        orbi_log.ereignis("dauer", teil="issue_angelegt" if ok else "issue_gescheitert", ms=round((time.monotonic() - ab) * 1000))
        _merken(schluessel, fertig=True, ok=ok, text=" ".join(e[1] for e in ergebnisse), ereignisse=ereignisse)
        if danach is not None:
            danach(ergebnisse)
    _im_hintergrund(arbeit)
    return True


def _anlegen(kennung: str, a: dict[str, Any], pausen: tuple[float, ...] = PAUSEN) -> tuple[bool, str] | None:
    """`None`: Ein anderer Lauf hat den Auftrag und meldet ihn auch."""
    from . import orbi_planer
    gesendet = False

    def senden() -> None:
        nonlocal gesendet
        if not _wechseln(kennung, "wartet", "sendet"):
            raise Vergeben(kennung)
        gesendet = True
    try:
        erg = orbi_planer.aufgabe_anlegen(a, marke=kennung, vor_dem_senden=senden)
    except Vergeben:
        return None
    except (subprocess.SubprocessError, OSError, ValueError):      # der Ausnahmetext enthielte den ganzen Befehl
        erg = orbi_planer.Ergebnis(False, "GitHub antwortet gerade nicht.")
    except Exception as fehler:  # noqa: BLE001 - jede Ausnahme wird zu einem lesbaren Grund
        erg = orbi_planer.Ergebnis(False, orbi_planer.bereinigt(fehler))
    grund = f"Die Aufgabe „{a['titel']}“ ist nicht angelegt. {erg.text}"
    try:
        if erg.ok:
            _wechseln(kennung, "sendet", "fertig", erg.text)
        elif not gesendet and not _wechseln(kennung, "wartet", "gescheitert", grund):
            return None
    except sqlite3.Error:      # das Ergebnis steht fest; nach einem Neustart findet es die Kennung wieder
        pass
    if erg.ok:
        return True, erg.text
    return _nachsehen(kennung, a, pausen) if gesendet else (False, grund)


def _nachsehen(kennung: str, a: dict[str, Any], pausen: tuple[float, ...]) -> tuple[bool, str]:
    """GitHub hat das Anlegen nicht bestätigt. Es wird nur gelesen, nie wiederholt."""
    from . import issue_anlegen, orbi_planer
    gelesen = False
    for pause in pausen:
        _schlafen(pause)
        try:
            fund = issue_anlegen.finden(kennung)
            gelesen = True
        except Exception:  # noqa: BLE001 - GitHub nicht erreichbar, gleich noch einmal lesen
            continue
        if fund:
            text = f"Aufgabe {fund[0]} zu {a['thema']} ist angelegt. GitHub hat es erst spät bestätigt. {orbi_planer.nach_vorn(a, fund[0])}"
            _ende(kennung, "fertig", text)
            return True, text
    if not gelesen:      # bleibt auf `sendet`: Der nächste Start sieht noch einmal nach
        return False, f"Ob die Aufgabe „{a['titel']}“ angelegt ist, weiß ich nicht, GitHub antwortet nicht. Ich sende sie nicht noch einmal. Schau bitte nach."
    text = (f"GitHub hat die Aufgabe „{a['titel']}“ nicht bestätigt, und ich finde sie dort nicht. Ich sende sie nicht noch einmal. "
            "Schau bitte kurz nach, bevor du sie neu anlegen lässt.")
    _ende(kennung, "unklar", text)
    return False, text


def _ende(kennung: str, phase: str, ergebnis: str) -> None:
    try:
        _wechseln(kennung, "sendet", phase, ergebnis)
    except sqlite3.Error:
        pass


def _melden(kennung: str, a: dict[str, Any], ok: bool, text: str) -> list[dict[str, Any]]:
    """Eine Zeile im Orbi-Chat, die „Neues ansagen“ vorliest und die einen Neustart übersteht."""
    from . import orbi_chronik
    nummer = re.match(r"Aufgabe (\d+) ", text) if ok else None
    try:      # dieselbe Kennung wie „Neues Issue“ aus der Warteschlange, sonst käme die Meldung doppelt
        ereignis = orbi_chronik.melden("ablauf gut" if ok else "ablauf rot", f"issue{nummer[1]}" if nummer else f"auftrag{kennung}", text, a["thema"])
    except Exception:  # noqa: BLE001 - dann zeigt die Seite den Text ohne Chronik, und der nächste Start meldet ihn nach
        return []
    try:
        with closing(_db()) as db, db:
            db.execute("UPDATE auftrag SET ergebnis='' WHERE kennung=? AND ergebnis=?", (kennung, text))
    except sqlite3.Error:      # beim nächsten Start noch einmal, die Chronik nimmt denselben Satz nur einmal
        pass
    return [ereignis]


def aufholen() -> None:
    """Beim Start: Bestätigtes zu Ende bringen, das ein Neustart unterbrochen hat. Schon Gesendetes wird nur gesucht."""
    try:
        if not pfad().is_file():
            return
        with closing(_db()) as db:
            offen = db.execute("SELECT kennung, zeit, phase, daten, ergebnis FROM auftrag WHERE phase IN ('wartet', 'sendet') OR ergebnis<>'' ORDER BY zeit").fetchall()
    except (OSError, sqlite3.Error):
        return
    if offen:
        _im_hintergrund(lambda: [_aufholen(k, zeit, phase, json.loads(daten), ergebnis) for k, zeit, phase, daten, ergebnis in offen])


def _aufholen(kennung: str, zeit: float, phase: str, a: dict[str, Any], ergebnis: str = "") -> None:
    try:
        if ergebnis:      # steht fest, kam aber vor dem Neustart nicht mehr in den Chat
            erg: tuple[bool, str] | None = (phase == "fertig", ergebnis)
        elif phase == "sendet":
            _schlafen(max(0.0, RUHE_S - (_uhr() - zeit)))
            if _phase(kennung)[0] != "sendet":
                return
            erg = _nachsehen(kennung, a, (0.0, 10.0))
        elif _uhr() - zeit > ALT_S:
            text = f"Die Aufgabe „{a['titel']}“ ist nicht angelegt, OrbitDesk war zwischendurch aus. Sag sie mir bitte noch einmal."
            if not _wechseln(kennung, "wartet", "gescheitert", text):
                return
            erg = False, text
        else:
            erg = _anlegen(kennung, a)
    except sqlite3.Error:
        return
    if erg is not None:
        _melden(kennung, a, *erg)
