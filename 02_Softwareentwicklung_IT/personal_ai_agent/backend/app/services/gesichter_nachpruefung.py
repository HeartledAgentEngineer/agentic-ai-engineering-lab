"""Nachprüfung auffälliger Gesichter (12.11.2026).

Sebastians Befund (11.11.): Unter den rund 50.000 erkannten Gesichtern sind
viele Mini-Gesichter und schwache Treffer — „einige dieser komischen Gesichter
… safe keine Gesichter". Dieses Werkzeug listet Kandidaten ZUR SICHTUNG:
klein (unter ``max_px``) UND unsicher (Score unter ``score_unter``).

Es **liest nur** — nichts wird geändert. Aussortiert wird später ausschließlich
auf Sebastians Wort und über den bestehenden, rückholbaren Ausschluss-Weg
(``gruppen_quiz.ausschliessen`` / ``rueckgaengig``); gelöscht wird nie etwas.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.services import gruppen_quiz

logger = logging.getLogger(__name__)

MAX_PX_STANDARD = 80       # „klein": längere Kante unter so vielen Pixeln
SCORE_STANDARD = 0.7       # „unsicher": Erkennungs-Score darunter
GRENZE_STANDARD = 400      # so viele Beispiele kommen mit
BEISPIELE_MAX = 2000


def _px(bbox: Any) -> Optional[float]:
    """Längere Kante des Rahmens in Originalpixeln; None = unlesbar."""
    try:
        if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
            return max(float(bbox[2]), float(bbox[3]))
    except (TypeError, ValueError):
        pass
    return None


def _zahl(wert: Any) -> Optional[float]:
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return None
    return float(wert)


def vorschau(max_px: int = MAX_PX_STANDARD, score_unter: float = SCORE_STANDARD,
             grenze: int = GRENZE_STANDARD) -> Dict[str, Any]:
    """Kandidaten (klein UND unsicher) zählen und zeigen. Nur lesen, nie werfen."""
    max_px = max(1, min(int(max_px), 5000))
    score_unter = max(0.0, min(float(score_unter), 1.0))
    grenze = max(1, min(int(grenze), BEISPIELE_MAX))
    pfad = gruppen_quiz._lesepfad(gruppen_quiz.ZUORDNUNG_DATEINAME)
    if not pfad:
        return {"ok": False, "fehler": gruppen_quiz.FEHLT_HINWEIS}
    gesamt = klein = unsicher = 0
    kandidaten = 0
    foto_kandidaten = 0
    video_kandidaten = 0
    je_kennung: Dict[str, int] = {}
    beispiele: List[Dict[str, Any]] = []
    try:
        with open(pfad, encoding="utf-8") as datei:
            for zeile in datei:
                try:
                    z = json.loads(zeile)
                except ValueError:
                    continue
                if not isinstance(z, dict) or not z.get("kennung"):
                    continue
                gesamt += 1
                px = _px(z.get("bbox"))
                score = _zahl(z.get("score"))
                if px is None or score is None:
                    continue
                ist_klein = px < max_px
                ist_unsicher = score < score_unter
                klein += 1 if ist_klein else 0
                unsicher += 1 if ist_unsicher else 0
                if not (ist_klein and ist_unsicher):
                    continue
                kandidaten += 1
                quelle = "video" if z.get("video_id") else "foto"
                if quelle == "video":
                    video_kandidaten += 1
                else:
                    foto_kandidaten += 1
                kennung = str(z.get("kennung"))
                je_kennung[kennung] = je_kennung.get(kennung, 0) + 1
                if len(beispiele) < grenze:
                    beispiele.append({"gid": f"{z.get('bild_id')}:{int(z.get('index') or 0)}",
                                      "kennung": kennung, "px": round(px),
                                      "score": round(score, 3), "quelle": quelle})
    except OSError as fehler:
        return {"ok": False, "fehler": f"Bestand nicht lesbar ({type(fehler).__name__})."}
    top = sorted(je_kennung.items(), key=lambda p: (-p[1], p[0]))[:20]
    return {"ok": True, "gesamt": gesamt, "klein": klein, "unsicher": unsicher,
            "kandidaten": kandidaten, "foto_kandidaten": foto_kandidaten,
            "video_kandidaten": video_kandidaten,
            "schwellen": {"max_px": max_px, "score_unter": score_unter},
            "je_kennung": [{"kennung": k, "anzahl": n} for k, n in top],
            "beispiele": beispiele, "grenze": grenze,
            "hinweis": "Nur gelesen — nichts geändert. Aussortieren nur auf Wort, über "
                       "den rückholbaren Ausschluss (nie löschen)."}


def _sicherungspfad(pfad: str) -> str:
    """Freier Name für eine Sicherungskopie — bei Kollision ``_2``, ``_3``, … .

    Wichtig (Testfund 12.11.2026): Minuten-Stempel können sich wiederholen
    (Aussortieren + Zurückholen in derselben Minute) — ohne Kollisionsschutz
    würde eine Sicherung die andere überschreiben und der Rückweg wäre weg.
    """
    stempel = datetime.now().strftime("%Y-%m-%d-%H%M")
    kandidat = f"{pfad}.vor_{stempel}"
    nummer = 2
    while os.path.exists(kandidat):
        kandidat = f"{pfad}.vor_{stempel}_{nummer}"
        nummer += 1
    return kandidat


def kandidaten_aussortieren(max_px: int = MAX_PX_STANDARD, score_unter: float = SCORE_STANDARD,
                            schreiben: bool = False) -> Dict[str, Any]:
    """Mini-Gesichter (klein UND unsicher) aus dem Bestand nehmen.

    Sebastians ausdrückliches Wort (12.11.2026): diese Treffer sollen gelöscht
    werden (späterer Suchlauf bleibt möglich). Entfernt werden ausschließlich
    Zeilen, die BEIDES sind — klein (unter ``max_px``) und unsicher (unter
    ``score_unter``). Zeilen mit unlesbaren Werten, ohne bbox/score oder
    kaputte Zeilen werden **nie** angefasst.

    Vor dem Schreiben entsteht eine **Sicherungskopie** (``.vor_<Zeit>``) —
    das ist der Rückweg (``zurueckholen``). Geschrieben wird atomar
    (``.teil`` + Ersetzen), nie eine halbe Datei. Standard ist der
    **Trockenlauf** (``schreiben=False``) — er zählt nur.
    """
    max_px = max(1, min(int(max_px), 5000))
    score_unter = max(0.0, min(float(score_unter), 1.0))
    pfad = gruppen_quiz._lesepfad(gruppen_quiz.ZUORDNUNG_DATEINAME)
    if not pfad:
        return {"ok": False, "fehler": gruppen_quiz.FEHLT_HINWEIS}
    behalten: List[str] = []
    gesamt = entfernt = 0
    try:
        with open(pfad, encoding="utf-8") as datei:
            for zeile in datei:
                roh = zeile.rstrip("\r\n")
                if not roh:
                    continue
                try:
                    z = json.loads(roh)
                except ValueError:
                    behalten.append(roh)          # kaputte Zeile: unangetastet
                    continue
                if not isinstance(z, dict) or not z.get("kennung"):
                    behalten.append(roh)
                    continue
                gesamt += 1
                px = _px(z.get("bbox"))
                score = _zahl(z.get("score"))
                if (px is not None and score is not None
                        and px < max_px and score < score_unter):
                    entfernt += 1
                    continue
                behalten.append(roh)
    except OSError as fehler:
        return {"ok": False, "fehler": f"Bestand nicht lesbar ({type(fehler).__name__})."}
    ergebnis: Dict[str, Any] = {"ok": True, "pfad": pfad, "gesamt": gesamt,
                "entfernt": entfernt, "verbleibend": gesamt - entfernt,
                "schwellen": {"max_px": max_px, "score_unter": score_unter},
                "schreiben": bool(schreiben), "geschrieben": False, "sicherung": None}
    if not schreiben:
        return ergebnis
    if entfernt == 0:
        ergebnis["hinweis"] = "Nichts zu entfernen — Bestand unverändert."
        return ergebnis
    sicherung = _sicherungspfad(pfad)
    teil = f"{pfad}.teil"
    try:
        shutil.copy2(pfad, sicherung)
        with open(teil, "w", encoding="utf-8", newline="\n") as datei:
            for roh in behalten:
                datei.write(roh + "\n")
        os.replace(teil, pfad)
    except OSError as fehler:
        return {**ergebnis, "ok": False,
                "fehler": (f"Schreiben fehlgeschlagen ({type(fehler).__name__}) — "
                           f"Bestand unverändert. Sicherung: {sicherung}")}
    ergebnis["geschrieben"] = True
    ergebnis["sicherung"] = sicherung
    logger.info("Nachprüfung: %d Mini-Gesichter aussortiert (%d -> %d), Sicherung %s",
                entfernt, gesamt, gesamt - entfernt, os.path.basename(sicherung))
    return ergebnis


def zurueckholen(sicherung: str) -> Dict[str, Any]:
    """Eine Sicherung (``.vor_…``) wieder zum aktiven Bestand machen.

    Der jetzige Stand wird dabei selbst gesichert (``.vor_<Zeit>``) — nichts
    geht verloren, der Schritt ist umkehrbar.
    """
    pfad = gruppen_quiz._lesepfad(gruppen_quiz.ZUORDNUNG_DATEINAME)
    if not pfad:
        return {"ok": False, "fehler": gruppen_quiz.FEHLT_HINWEIS}
    if not sicherung or not os.path.isfile(sicherung):
        return {"ok": False, "fehler": "Sicherung nicht gefunden."}
    jetzige = _sicherungspfad(pfad)
    teil = f"{pfad}.teil"
    try:
        shutil.copy2(pfad, jetzige)
        shutil.copy2(sicherung, teil)
        os.replace(teil, pfad)
    except OSError as fehler:
        return {"ok": False, "fehler": f"Zurückholen fehlgeschlagen ({type(fehler).__name__})."}
    return {"ok": True, "pfad": pfad, "wiederhergestellt_aus": sicherung,
            "sicherung_des_zwischenstands": jetzige}
