"""Mahlzeiten rückwirkend erkennen (12.11.2026, Wunsch Sebastian).

Bestehende Einträge ohne ``essen`` werden über denselben Struktur-Weg wie beim
Diktat nachgeprüft (``alltag_struktur``; der Text geht nur maskiert raus).
Übernommen wird daraus NUR das ``essen``-Feld und nur als NEUE Fassung
(``alltag_speicher.korrigieren``, append-only) — nichts wird überschrieben,
nichts gelöscht. Standard ist die Vorschau; geschrieben wird nur bei
``schreiben=True`` (ruft Sebastian ausdrücklich an).
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from app.services import alltag_speicher, alltag_struktur

logger = logging.getLogger(__name__)

GRENZE_STANDARD = 50     # Einträge je Lauf (Kostenbremse; die Antwort nennt den Rest)
QUELLE = "nachlauf"

_STRUKTURIERER: Optional[Callable[..., Dict[str, Any]]] = None


_ZEIT_MUSTER = re.compile(r"^\d{1,2}:\d{2}$")


def essen_zeit_pruefen(wert: Any) -> Optional[str]:
    """Prüft ``HH:MM`` und normiert auf zweistellige Stunde; sonst ``None``."""
    if not isinstance(wert, str) or not _ZEIT_MUSTER.match(wert.strip()):
        return None
    hh, mm = (int(x) for x in wert.strip().split(":"))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return f"{hh:02d}:{mm:02d}"


def mahlzeit_zeitpunkt(eintrag: Dict[str, Any]) -> Optional[datetime]:
    """Bestimmt die Uhrzeit einer Mahlzeit: ``essen_zeit``, sonst Blockmitte (>60 Min.), sonst ``von``."""
    try:
        von = datetime.fromisoformat(str(eintrag.get("von") or ""))
    except (TypeError, ValueError):
        return None
    eigene_zeit = essen_zeit_pruefen(eintrag.get("essen_zeit"))
    if eigene_zeit is not None:
        hh, mm = (int(x) for x in eigene_zeit.split(":"))
        kandidat = von.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if kandidat < von and eintrag.get("bis"):
            try:
                bis = datetime.fromisoformat(str(eintrag["bis"]))
                naechster = bis.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if von <= naechster <= bis:
                    return naechster
            except (TypeError, ValueError):
                pass
        return kandidat
    if eintrag.get("bis"):
        try:
            bis = datetime.fromisoformat(str(eintrag["bis"]))
            if (bis - von).total_seconds() > 3600:
                return (von + (bis - von) / 2).replace(second=0, microsecond=0)
        except (TypeError, ValueError):
            pass
    return von


def strukturierer_setzen(funktion: Optional[Callable[..., Dict[str, Any]]]) -> None:
    """Für Tests: den Strukturierer austauschen (None = wieder das echte Modell)."""
    global _STRUKTURIERER
    _STRUKTURIERER = funktion


def _strukturieren(text: str, namen: Optional[List[str]]) -> Dict[str, Any]:
    funktion = _STRUKTURIERER or alltag_struktur.strukturieren
    return funktion(text, quelle=QUELLE, namen=namen)


def _text(eintrag: Dict[str, Any]) -> str:
    for feld in ("originalworte", "aktivitaet"):
        wert = str(eintrag.get(feld) or "").strip()
        if wert:
            return wert
    return ""


def _offene(alle: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [e for e in alle
            if e.get("art") in ("stunde", "schlaf")
            and not str(e.get("essen") or "").strip() and _text(e)]


def vorschau(grenze: int = GRENZE_STANDARD, namen: Optional[List[str]] = None) -> Dict[str, Any]:
    """Einträge mit Text ohne ``essen`` prüfen. NUR lesen — es wird nichts geschrieben."""
    if namen is None:
        from app.services import werkzeuge
        namen = werkzeuge.namen_fuer_maskierung()
    try:
        alle = alltag_speicher.eintraege()
    except Exception as fehler:  # noqa: BLE001 – nie ein Wurf
        return {"ok": False, "fehler": f"Speicher nicht lesbar ({type(fehler).__name__})."}
    offen = _offene(alle)
    runde = offen[:max(1, int(grenze))]
    kandidaten: List[Dict[str, Any]] = []
    ohne_mahlzeit = 0
    fehler = 0
    for eintrag in runde:
        try:
            erg = _strukturieren(_text(eintrag), namen)
        except Exception as problem:  # noqa: BLE001 – nie ein Wurf
            logger.warning("Essen-Nachlauf: Struktur (%s)", type(problem).__name__)
            erg = {"ok": False}
        if not isinstance(erg, dict):
            fehler += 1
            continue
        if not erg.get("ok"):
            fehler += 1
            continue
        essen = str((erg.get("eintrag") or {}).get("essen") or "").strip()
        if not essen:
            ohne_mahlzeit += 1
            continue
        kandidaten.append({"kennung": eintrag.get("id"),
                           "datum": str(eintrag.get("von") or "")[:10],
                           "originalworte": _text(eintrag),
                           "essen": essen[:alltag_struktur.MAX_ESSEN]})
    return {"ok": True, "geprueft": len(runde), "offen": len(offen),
            "kandidaten": kandidaten, "ohne_mahlzeit": ohne_mahlzeit, "fehler": fehler,
            "mehr_offen": max(0, len(offen) - len(runde))}


def anwenden(kandidaten: Any) -> Dict[str, Any]:
    """Kandidaten als NEUE Fassung übernehmen (append-only). Nur auf ausdrücklichen Wunsch."""
    geschrieben = 0
    fehler: List[str] = []
    for kandidat in kandidaten or []:
        if not isinstance(kandidat, dict):
            continue
        kennung = str(kandidat.get("kennung") or "").strip()
        essen = str(kandidat.get("essen") or "").strip()[:alltag_struktur.MAX_ESSEN]
        if not kennung or not essen:
            continue
        erg = alltag_speicher.korrigieren(kennung, {"essen": essen})
        if erg.get("ok"):
            geschrieben += 1
        else:
            fehler.append(f"{kennung}: {erg.get('fehler')}")
    return {"ok": True, "geschrieben": geschrieben, "fehler": fehler}


def _normalisiert(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def auswertung(tage: int = 14) -> Dict[str, Any]:
    """Mahlzeiten der letzten Tage auswerten (Sebastians Wunsch 12.11.2026):

    - je Tag die Mahlzeiten (Zeit + Text),
    - **Doppelte zusammengefuehrt**: gleicher Text innerhalb von 60 Minuten
      zaehlt EINMAL (versehentlich doppelt diktiert) — mittags und abends
      dasselbe bleibt ZWEIMAL (mehr als 60 Minuten auseinander),
    - **Wiederholungen**: wie oft dasselbe Essen in den Tagen vorkam,
    - Summen je Tag und gesamt. Nichts wird geloescht — nur gezaehlt.
    """
    tage = max(1, min(60, int(tage)))
    try:
        alle = alltag_speicher.eintraege()
    except Exception as fehler:  # noqa: BLE001 – nie ein Wurf
        return {"ok": False, "fehler": f"Speicher nicht lesbar ({type(fehler).__name__})."}

    roh: List[Dict[str, Any]] = []
    for eintrag in alle:
        essen = str(eintrag.get("essen") or "").strip()
        if not essen:
            continue
        zeitpunkt = mahlzeit_zeitpunkt(eintrag)
        if zeitpunkt is None:
            continue
        roh.append({"datum": zeitpunkt.date().isoformat(), "zeitpunkt": zeitpunkt, "text": essen,
                    "id": eintrag.get("id"), "kalorien": eintrag.get("kalorien")})
    roh.sort(key=lambda r: r["zeitpunkt"])

    ende = date.today()
    beginn = ende - timedelta(days=tage - 1)
    roh = [r for r in roh if beginn.isoformat() <= r["datum"] <= ende.isoformat()]

    # Doppelte zusammenfuehren (gleicher Text, < 60 Minuten auseinander)
    mahlzeiten: List[Dict[str, Any]] = []
    for r in roh:
        norm = _normalisiert(r["text"])
        doppelt = False
        for m in reversed(mahlzeiten):
            if m["datum"] != r["datum"]:
                continue
            if m["_norm"] == norm and abs((r["zeitpunkt"] - m["_zeitpunkt"]).total_seconds()) < 3600:
                doppelt = True
                break
        if not doppelt:
            mahlzeiten.append({
                "datum": r["datum"],
                "zeit": r["zeitpunkt"].strftime("%H:%M"),
                "text": r["text"],
                "id": r.get("id"),
                "kalorien": r.get("kalorien"),
                "_norm": norm,
                "_zeitpunkt": r["zeitpunkt"],
            })

    # Je Tag buendeln (alle Tage im Fenster, auch leere)
    tage_liste: List[Dict[str, Any]] = []
    tag_index: Dict[str, List[Dict[str, Any]]] = {}
    for m in mahlzeiten:
        tag_index.setdefault(m["datum"], []).append(m)
    lauf = beginn
    while lauf <= ende:
        key = lauf.isoformat()
        eintraege = [{"zeit": m["zeit"], "text": m["text"], "id": m.get("id"),
                      "kalorien": m.get("kalorien")} for m in tag_index.get(key, [])]
        tage_liste.append({"datum": key, "anzahl": len(eintraege), "mahlzeiten": eintraege})
        lauf += timedelta(days=1)

    # Wiederholungen: Haeufigkeit je Text (normalisiert) ueber alle Tage
    zaehler: Dict[str, Dict[str, Any]] = {}
    for m in mahlzeiten:
        eintrag = zaehler.setdefault(m["_norm"], {"text": m["text"], "anzahl": 0, "tage": []})
        eintrag["anzahl"] += 1
        if m["datum"] not in eintrag["tage"]:
            eintrag["tage"].append(m["datum"])
    wiederholungen = sorted(
        [w for w in zaehler.values() if w["anzahl"] >= 2],
        key=lambda w: (-w["anzahl"], w["text"]),
    )[:15]

    return {
        "ok": True,
        "von": beginn.isoformat(),
        "bis": ende.isoformat(),
        "tage": tage_liste,
        "wiederholungen": wiederholungen,
        "summe": len(mahlzeiten),
    }
