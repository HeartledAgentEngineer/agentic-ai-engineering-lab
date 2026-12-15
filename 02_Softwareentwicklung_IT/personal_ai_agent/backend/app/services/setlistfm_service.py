"""Setlist.fm API v1.0 (10.12.2026): Live-Setlists & Konzerte eines Künstlers.

Rein lesender Abruf über ``https://api.setlist.fm/rest/1.0`` via ``httpx``.
Der Schlüssel liegt **nie** im Repository: er kommt aus ``SETLISTFM_API_KEY``
(Umgebung/``.env``), aus ``~/.config/heyagent/setlistfm.json``
(``{"schluessel": "..."}``, Pfad überschreibbar per ``HEYAGENT_SETLISTFM_JSON``)
oder — auf Sebastians Wunsch (10.12.2026, „nimm die von Concertify") — als
letzter Rückfall aus der lokalen Concertify-``.env`` (Pfad per ``CONCERTIFY_ENV``
überschreibbar; Standard: Geschwisterordner ``concertify/.env``).

Aufbau wie ``statsfm_service.py``: reine Helferfunktionen, injizierbarer
Transport ``abruf`` für vollständige Offline-Tests, wirft **nie** nach außen;
Fehler kommen als ``{"ok": False, "fehler": "..."}``.
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

API_BASIS = "https://api.setlist.fm/rest/1.0"
TIMEOUT_S = 10.0
STANDARD_LIMIT = 5
MAX_LIMIT = 10
MAX_LIEDER_TITEL = 20

# abruf(pfad, params) -> {"status": int, "daten": dict|None, "fehler": str}
AbrufFn = Callable[[str, Dict[str, Any]], Dict[str, Any]]

_SCHLUESSEL_MUSTER = re.compile(r"^[A-Za-z0-9._\-]{8,128}$")


# ── Schlüssel laden (lokal, nie im Repository) ────────────────────────────────

def _json_pfad() -> Path:
    aus_env = os.environ.get("HEYAGENT_SETLISTFM_JSON", "").strip()
    if aus_env:
        return Path(aus_env)
    return Path.home() / ".config" / "heyagent" / "setlistfm.json"


def _concertify_env_pfad() -> Optional[Path]:
    aus_env = os.environ.get("CONCERTIFY_ENV", "").strip()
    if aus_env:
        pfad = Path(aus_env)
        return pfad if pfad.is_file() else None
    # backend/app/services/setlistfm_service.py -> 02_Softwareentwicklung_IT/concertify/.env
    # (11.12.2026 korrigiert: parents[4] — eine Ebene zu tief gefunden per Live-Test)
    pfad = Path(__file__).resolve().parents[4] / "concertify" / ".env"
    return pfad if pfad.is_file() else None


def _feld_aus_env_datei(pfad: Optional[Path], feld: str) -> str:
    if pfad is None or not pfad.is_file():
        return ""
    try:
        for zeile in pfad.read_text(encoding="utf-8", errors="replace").splitlines():
            if zeile.strip().startswith(feld + "="):
                return zeile.strip().split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def schluessel_laden() -> str:
    """Setlist.fm-Schlüssel aus Umgebung, lokaler JSON oder Concertify-.env. Leer = fehlt."""
    aus_umgebung = os.environ.get("SETLISTFM_API_KEY", "").strip()
    if aus_umgebung:
        return aus_umgebung
    pfad = _json_pfad()
    if pfad.is_file():
        try:
            daten = json.loads(pfad.read_text(encoding="utf-8"))
            wert = str((daten or {}).get("schluessel") or "").strip()
            if wert:
                return wert
        except (OSError, ValueError):
            pass
    return _feld_aus_env_datei(_concertify_env_pfad(), "SETLISTFM_API_KEY")


# ── Transport ────────────────────────────────────────────────────────────────

def _echter_abruf(pfad: str, params: Dict[str, Any]) -> Dict[str, Any]:
    schluessel = schluessel_laden()
    if not schluessel:
        return {"status": 0, "daten": None,
                "fehler": "Kein Setlist.fm-Schlüssel gefunden (SETLISTFM_API_KEY, "
                          "~/.config/heyagent/setlistfm.json oder Concertify-.env)."}
    try:
        antwort = httpx.get(
            API_BASIS + pfad,
            params=params,
            headers={"x-api-key": schluessel, "Accept": "application/json"},
            timeout=TIMEOUT_S,
        )
    except httpx.TimeoutException:
        return {"status": 0, "daten": None, "fehler": "Setlist.fm antwortet nicht (Zeitüberschreitung)."}
    except httpx.HTTPError as e:  # noqa: BLE001 – jeder Netzfehler ist ein Fehlerwert
        return {"status": 0, "daten": None, "fehler": f"Setlist.fm nicht erreichbar ({type(e).__name__})."}
    daten = None
    try:
        daten = antwort.json()
    except ValueError:
        daten = None
    return {"status": antwort.status_code, "daten": daten, "fehler": ""}


def _fehlertext(status: int, fehler: str) -> str:
    if fehler:
        return fehler
    if status == 401 or status == 403:
        return "Setlist.fm weist den Schlüssel ab (ungültig oder gesperrt)."
    if status == 429:
        return "Setlist.fm drosselt gerade (zu viele Anfragen) – gleich nochmal."
    if status == 404:
        return "Setlist.fm kennt dazu nichts."
    return f"Setlist.fm antwortet mit Fehlercode {status}."


# ── Auswertung ───────────────────────────────────────────────────────────────

def _datum_deutsch(roh: str) -> Tuple[str, str]:
    """``12-12-2026`` (API-Format) -> (``12.12.2026``, ``2026-12-12``)."""
    teile = str(roh or "").split("-")
    if len(teile) == 3:
        try:
            tag, monat, jahr = int(teile[0]), int(teile[1]), int(teile[2])
            return f"{tag:02d}.{monat:02d}.{jahr:04d}", f"{jahr:04d}-{monat:02d}-{tag:02d}"
        except ValueError:
            pass
    return str(roh or "?"), ""


def _lieder(s: Dict[str, Any]) -> List[str]:
    namen: List[str] = []
    for satz in ((s.get("sets") or {}).get("set") or []):
        for song in (satz.get("song") or []):
            name = str(song.get("name") or "").strip()
            if name:
                namen.append(name)
    return namen


def setlist_kuerzen(s: Dict[str, Any], *, heute: Optional[date] = None) -> Dict[str, Any]:
    """Eine API-Setlist in die schmale Form für Chat und Anzeige bringen."""
    datum_de, datum_iso = _datum_deutsch(str(s.get("eventDate") or ""))
    venue = s.get("venue") or {}
    stadt = (venue.get("city") or {})
    lieder = _lieder(s)
    kommend = False
    if datum_iso:
        try:
            kommend = date.fromisoformat(datum_iso) > (heute or date.today())
        except ValueError:
            kommend = False
    return {
        "datum": datum_de,
        "datum_iso": datum_iso,
        "ort": str(venue.get("name") or "").strip(),
        "stadt": str(stadt.get("name") or "").strip(),
        "land": str((stadt.get("country") or {}).get("name") or "").strip(),
        "kommend": kommend,
        "lieder_anzahl": len(lieder),
        "lieder": lieder[:MAX_LIEDER_TITEL],
        "info": str(s.get("info") or "").strip(),
    }


def setlists_suchen(kuenstler: str, *, limit: int = STANDARD_LIMIT,
                    abruf: Optional[AbrufFn] = None,
                    heute: Optional[date] = None) -> Dict[str, Any]:
    """Neueste Setlists eines Künstlers. Wirft nie; Fehler als ``ok: False``."""
    name = str(kuenstler or "").strip()
    if not name:
        return {"ok": False, "fehler": "Bitte einen Künstlernamen nennen.", "setlists": []}
    grenze = max(1, min(int(limit or STANDARD_LIMIT), MAX_LIMIT))
    holen = abruf or _echter_abruf
    try:
        ergebnis = holen("/search/setlists", {"artistName": name, "p": 1})
    except Exception as e:  # noqa: BLE001 – nie ein Wurf nach außen
        return {"ok": False, "fehler": f"Abruf fehlgeschlagen ({type(e).__name__}).", "setlists": []}
    status = int(ergebnis.get("status") or 0)
    if status != 200:
        return {"ok": False, "fehler": _fehlertext(status, str(ergebnis.get("fehler") or "")),
                "setlists": []}
    daten = ergebnis.get("daten") or {}
    roh_liste = daten.get("setlist") or []
    alle = [setlist_kuerzen(s, heute=heute) for s in roh_liste if isinstance(s, dict)]
    vergangen = [s for s in alle if not s["kommend"]]
    kommend = [s for s in alle if s["kommend"]]
    return {
        "ok": True,
        "fehler": "",
        "kuenstler": name,
        "gesamt": int(daten.get("total") or len(alle)),
        "setlists": vergangen[:grenze],
        "kommende": kommend[:3],
    }


def suchergebnis_text(daten: Dict[str, Any]) -> str:
    """Deutscher Chat-Text zu einem ``setlists_suchen``-Ergebnis. Nie leer."""
    if not daten.get("ok"):
        return f"Das hat nicht geklappt: {daten.get('fehler') or 'unbekannter Fehler'}"
    name = daten.get("kuenstler") or "?"
    zeilen: List[str] = [f"Setlist.fm – {name} ({daten.get('gesamt', 0)} Konzerte in der Datenbank):"]
    for s in daten.get("setlists", []):
        wann = s["datum"]
        wo = ", ".join(t for t in (s["ort"], s["stadt"]) if t) or "unbekannter Ort"
        if s["lieder_anzahl"]:
            erste = ", ".join(s["lieder"][:5])
            rest = s["lieder_anzahl"] - min(5, len(s["lieder"]))
            zugabe = f" … (+{rest} weitere)" if rest > 0 else ""
            zeilen.append(f"- {wann} {wo}: {s['lieder_anzahl']} Songs – {erste}{zugabe}")
        else:
            zeilen.append(f"- {wann} {wo}: Setlist liegt noch nicht vor")
    for k in daten.get("kommende", []):
        wo = ", ".join(t for t in (k["ort"], k["stadt"]) if t) or "unbekannter Ort"
        zeilen.append(f"- KOMMEND: {k['datum']} {wo}")
    if len(zeilen) == 1:
        zeilen.append("Dazu wurde nichts gefunden.")
    return "\n".join(zeilen)
