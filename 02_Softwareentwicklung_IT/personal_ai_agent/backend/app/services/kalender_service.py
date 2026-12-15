"""Kalender-Anbindung über ICS-Feeds (11.12.2026, Issue #358).

Rein lesender Abruf der eigenen Kalender-Feeds (Google/Outlook „Geheimer Link
im iCal-Format"). Der ICS-Parser ist bewusst **dependency-frei** (kein
``icalendar``-Paket); Zeitzonen kommen aus ``zoneinfo`` (+ ``tzdata`` auf
Windows).

Quellen (lokal, nie im Repository):
1. ``KALENDER_ICS`` — eine Feed-URL direkt aus der Umgebung,
2. ``~/.config/heyagent/kalender.json`` (Pfad per ``KALENDER_JSON``
   überschreibbar) mit ``{"feeds": [{"name": "Privat", "url": "https://…"}]}``.

Aufbau wie ``statsfm_service.py``: reine Helfer, injizierbarer Transport
``abruf``, wirft nie; Fehler als ``{"ok": False, "fehler": "…"}``.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx

logger = logging.getLogger(__name__)

ZEITZONE = "Europe/Berlin"
TIMEOUT_S = 10.0
STANDARD_TAGE = 7
MAX_TAGE = 31
MAX_TERMINE = 15

# abruf(url) -> {"status": int, "text": str|None, "fehler": str}
AbrufFn = Callable[[str], Dict[str, Any]]


# ── Quellen laden (lokal, nie im Repository) ────────────────────────────────

def _json_pfad() -> Path:
    aus_env = os.environ.get("KALENDER_JSON", "").strip()
    if aus_env:
        return Path(aus_env)
    return Path(os.path.expanduser("~")) / ".config" / "heyagent" / "kalender.json"


def quellen_laden() -> List[Dict[str, str]]:
    """Liste ``[{"name": …, "url": …}]`` aus Umgebung und lokaler JSON."""
    quellen: List[Dict[str, str]] = []
    einzeln = os.environ.get("KALENDER_ICS", "").strip()
    if einzeln:
        quellen.append({"name": "Kalender", "url": einzeln})
    pfad = _json_pfad()
    if pfad.is_file():
        try:
            daten = json.loads(pfad.read_text(encoding="utf-8"))
            for eintrag in (daten or {}).get("feeds", []):
                url = str((eintrag or {}).get("url") or "").strip()
                name = str((eintrag or {}).get("name") or "Kalender").strip()
                if url:
                    quellen.append({"name": name, "url": url})
        except (OSError, ValueError):
            logger.warning("kalender.json nicht lesbar — bitte Format prüfen.")
    return quellen


# ── Transport ────────────────────────────────────────────────────────────────

def _echter_abruf(url: str) -> Dict[str, Any]:
    try:
        antwort = httpx.get(url, timeout=TIMEOUT_S, follow_redirects=True)
    except httpx.TimeoutException:
        return {"status": 0, "text": None, "fehler": "Kalender-Feed antwortet nicht (Zeitüberschreitung)."}
    except httpx.HTTPError as e:  # noqa: BLE001 – jeder Netzfehler ist ein Fehlerwert
        return {"status": 0, "text": None, "fehler": f"Kalender-Feed nicht erreichbar ({type(e).__name__})."}
    text = antwort.text if antwort.status_code == 200 else None
    return {"status": antwort.status_code, "text": text, "fehler": ""}


# ── ICS parsen (dependency-frei) ─────────────────────────────────────────────

def _entfalten(zeilen: List[str]) -> List[str]:
    """Zeilen-Faltung nach RFC 5545: Fortsetzung beginnt mit Leerzeichen/Tab."""
    entfaltet: List[str] = []
    for zeile in zeilen:
        if zeile[:1] in (" ", "\t") and entfaltet:
            entfaltet[-1] += zeile[1:]
        else:
            entfaltet.append(zeile)
    return entfaltet


def _textwert(roh: str) -> str:
    """ICS-Text entpacken: \\, \\; \\n."""
    return (roh.replace("\\n", " ").replace("\\N", " ")
            .replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")).strip()


def _zerlege(zeile: str) -> Tuple[str, Dict[str, str], str]:
    """``DTSTART;TZID=X:WERT`` -> (``DTSTART``, {``TZID``: X}, ``WERT``)."""
    doppelpunkt = zeile.find(":")
    if doppelpunkt == -1:
        return zeile, {}, ""
    kopf, wert = zeile[:doppelpunkt], zeile[doppelpunkt + 1:]
    teile = kopf.split(";")
    name = teile[0].strip().upper()
    params: Dict[str, str] = {}
    for t in teile[1:]:
        if "=" in t:
            k, v = t.split("=", 1)
            params[k.strip().upper()] = v.strip()
    return name, params, wert


def _zeitpunkt(params: Dict[str, str], wert: str, ziel: ZoneInfo) -> Tuple[Optional[datetime], bool]:
    """ICS-Datum/Zeit -> (lokale naive datetime, ganztaegig). ``None`` bei Murks."""
    wert = wert.strip()
    try:
        if params.get("VALUE") == "DATE" or (len(wert) == 8 and wert.isdigit()):
            d = datetime.strptime(wert[:8], "%Y%m%d")
            return d, True
        if wert.endswith("Z"):
            d = datetime.strptime(wert, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return d.astimezone(ziel).replace(tzinfo=None), False
        d = datetime.strptime(wert, "%Y%m%dT%H%M%S")
        tzid = params.get("TZID")
        if tzid:
            try:
                d = d.replace(tzinfo=ZoneInfo(tzid))
            except Exception:  # noqa: BLE001 – unbekannte Zone: als lokal lesen
                pass
            else:
                d = d.astimezone(ziel).replace(tzinfo=None)
        return d, False
    except ValueError:
        return None, False


def ics_termine(ics_text: str, *, quelle: str = "", jetzt: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Alle Einzeltermine eines ICS-Texts als flache Liste (ohne Zeitfilter)."""
    ziel = ZoneInfo(ZEITZONE)
    bloecke: List[Dict[str, str]] = []
    aktuell: Optional[Dict[str, str]] = None
    for roh in _entfalten(str(ics_text or "").splitlines()):
        zeile = roh.strip()
        if zeile == "BEGIN:VEVENT":
            aktuell = {}
            continue
        if zeile == "END:VEVENT":
            if aktuell is not None:
                bloecke.append(aktuell)
            aktuell = None
            continue
        if aktuell is None or not zeile:
            continue
        name, params, wert = _zerlege(zeile)
        aktuell[name] = wert + ("\x00" + json.dumps(params) if params else "")
    termine: List[Dict[str, Any]] = []
    for block in bloecke:
        roh_start = block.get("DTSTART", "")
        if not roh_start:
            continue
        wert_start, _, p_start = roh_start.partition("\x00")
        p_start_d = json.loads(p_start) if p_start else {}
        beginn, ganztaegig = _zeitpunkt(p_start_d, wert_start, ziel)
        if beginn is None:
            continue
        roh_ende = block.get("DTEND", "")
        ende: Optional[datetime] = None
        if roh_ende:
            wert_ende, _, p_ende = roh_ende.partition("\x00")
            ende, _ = _zeitpunkt(json.loads(p_ende) if p_ende else {}, wert_ende, ziel)
        if ende is None:
            ende = beginn + (timedelta(days=1) if ganztaegig else timedelta(hours=1))
        status = _textwert(block.get("STATUS", "")).upper()
        if status == "CANCELLED":
            continue
        kennung = _textwert(block.get("UID", "")) or f"{block.get('SUMMARY','?')}|{wert_start}"
        termine.append({
            "kennung": kennung,
            "titel": _textwert(block.get("SUMMARY", "")) or "(ohne Titel)",
            "beginn": beginn,
            "ende": ende,
            "ganztaegig": ganztaegig,
            "ort": _textwert(block.get("LOCATION", "")),
            "quelle": quelle,
        })
    return termine


# ── Termine im Zeitfenster ──────────────────────────────────────────────────

def termine_holen(*, tage: int = STANDARD_TAGE, abruf: Optional[AbrufFn] = None,
                  jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    """Termine der nächsten ``tage`` Tage über alle Quellen. Wirft nie."""
    grenze = max(1, min(int(tage or STANDARD_TAGE), MAX_TAGE))
    quellen = quellen_laden()
    if not quellen:
        return {"ok": False, "fehler": "Keine Kalender-Quelle eingerichtet "
                "(KALENDER_ICS oder ~/.config/heyagent/kalender.json mit feeds[...]).",
                "termine": []}
    jetzt = jetzt or datetime.now()
    fenster_start = datetime(jetzt.year, jetzt.month, jetzt.day)
    fenster_ende = fenster_start + timedelta(days=grenze)
    holen = abruf or _echter_abruf
    alle: List[Dict[str, Any]] = []
    gesehen: set = set()
    fehler: List[str] = []
    for quelle in quellen:
        try:
            ergebnis = holen(quelle["url"])
        except Exception as e:  # noqa: BLE001 – nie ein Wurf nach außen
            fehler.append(f"{quelle['name']}: Abruf fehlgeschlagen ({type(e).__name__}).")
            continue
        if ergebnis.get("status") != 200 or not ergebnis.get("text"):
            fehler.append(f"{quelle['name']}: "
                          + (str(ergebnis.get("fehler") or "") or f"HTTP {ergebnis.get('status')}."))
            continue
        for t in ics_termine(str(ergebnis["text"]), quelle=quelle["name"]):
            if t["kennung"] in gesehen:
                continue
            if t["ende"] < fenster_start or t["beginn"] >= fenster_ende:
                continue
            gesehen.add(t["kennung"])
            alle.append(t)
    alle.sort(key=lambda t: t["beginn"])
    ok = bool(alle) or not fehler
    return {"ok": ok, "fehler": "; ".join(fehler), "termine": alle[:MAX_TERMINE],
            "gesamt": len(alle), "tage": grenze}


def termine_text(daten: Dict[str, Any]) -> str:
    """Deutscher Chat-Text zu einem ``termine_holen``-Ergebnis."""
    termine = daten.get("termine", [])
    fehler = str(daten.get("fehler") or "")
    if not daten.get("ok") and not termine:
        return f"Kalender: {fehler or 'unbekannter Fehler'}"
    wochentage = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    zeilen = [f"Kalender (nächste {daten.get('tage', STANDARD_TAGE)} Tage):"]
    for t in termine:
        wochentag = wochentage[t["beginn"].weekday()]
        tag = t["beginn"].strftime("%d.%m.")
        if t["ganztaegig"]:
            zeit = "ganztägig"
        else:
            zeit = t["beginn"].strftime("%H:%M") + "–" + t["ende"].strftime("%H:%M")
        ort = f" ({t['ort']})" if t.get("ort") else ""
        zeilen.append(f"- {wochentag} {tag} {zeit}: {t['titel']}{ort}")
    if not termine:
        zeilen.append("Keine Termine in diesem Zeitraum.")
    if fehler:
        zeilen.append("(Nicht erreichbar: " + fehler + ")")
    return "\n".join(zeilen)
