"""Issues als „wartet auf Antwort oder Messung“ kennzeichnen (#926).

Folgeaufträge überspringen solche Issues, nennen den Grund und lassen sie erst
wieder in die Reihe rücken, wenn die Markierung aufgehoben oder eine Antwort
eingegangen ist. Gespeichert in derselben SQLite-Datenbank wie `folgestart`.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from . import chat_inspektor, folgestart as fs, leitwarte_bindung as bindung

ARTEN = ("antwort", "messung")
ART_TEXT = {
    "antwort": "Wartet auf Antwort",
    "messung": "Wartet auf Messung",
}
LABEL_ART = {
    "wartet:antwort": "antwort",
    "wartet:messung": "messung",
}
SCHEMA = """CREATE TABLE IF NOT EXISTS issue_wartet (
    projekt TEXT, nr INTEGER, art TEXT, grund TEXT DEFAULT '', zeit TEXT DEFAULT '',
    PRIMARY KEY (projekt, nr))"""
_GRUND_MAX = 200


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _tabelle(db: sqlite3.Connection) -> None:
    db.execute(SCHEMA)


def _anzeigetext(art: str, grund: str = "") -> str:
    basis = ART_TEXT.get(art, "Wartet")
    zusatz = " ".join(str(grund or "").split())[:_GRUND_MAX]
    return f"{basis} · {zusatz}" if zusatz else basis


def _eintrag(z: dict[str, Any], *, quelle: str = "lokal") -> dict[str, Any]:
    art = str(z.get("art") or "")
    grund = str(z.get("grund") or "")
    return {
        "projekt": bindung.projekt(str(z.get("projekt") or "")),
        "nr": int(z["nr"]),
        "art": art,
        "grund": grund,
        "zeit": str(z.get("zeit") or ""),
        "text": _anzeigetext(art, grund),
        "quelle": quelle,
    }


def _zeilen() -> list[dict[str, Any]]:
    if not fs.ir.PFAD.is_file():
        return []
    with fs._db() as db:
        _tabelle(db)
        return [dict(z) for z in db.execute("SELECT projekt, nr, art, grund, zeit FROM issue_wartet ORDER BY zeit, nr")]


def markieren(projekt: str, nr: int, art: str, grund: str = "") -> dict[str, Any]:
    """Kennzeichnet ein Issue als wartend auf Antwort oder Messung."""
    projekt = bindung.projekt(str(projekt or "").strip())
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", projekt):
        raise ValueError("Ungültiges Projekt.")
    if isinstance(nr, bool) or not isinstance(nr, int) or nr <= 0:
        raise ValueError("Ungültige Issue-Nummer.")
    art = str(art or "").strip().lower()
    if art not in ARTEN:
        raise ValueError("Erlaubt sind nur 'antwort' oder 'messung'.")
    sauber = " ".join(str(grund or "").split())[:_GRUND_MAX]
    zeit = _jetzt_iso()
    with fs._db() as db:
        _tabelle(db)
        db.execute(
            "INSERT OR REPLACE INTO issue_wartet (projekt, nr, art, grund, zeit) VALUES (?, ?, ?, ?, ?)",
            (projekt, nr, art, sauber, zeit),
        )
    return _eintrag({"projekt": projekt, "nr": nr, "art": art, "grund": sauber, "zeit": zeit})


def freigeben(projekt: str, nr: int) -> bool:
    """Hebt die Wartemarkierung auf, sodass das Issue wieder in die Reihe rückt."""
    if isinstance(nr, bool) or not isinstance(nr, int) or nr <= 0:
        return False
    if not fs.ir.PFAD.is_file():
        return False
    ziel = bindung.projekt(str(projekt or "").strip()) if projekt else ""
    with fs._db() as db:
        _tabelle(db)
        if ziel:
            return bool(db.execute("DELETE FROM issue_wartet WHERE projekt=? AND nr=?", (ziel, nr)).rowcount)
        return bool(db.execute("DELETE FROM issue_wartet WHERE nr=?", (nr,)).rowcount)


def offene(projekt: str) -> dict[int, dict[str, Any]]:
    ziel = bindung.projekt(projekt)
    return {int(z["nr"]): _eintrag(z) for z in _zeilen() if bindung.projekt(z["projekt"]) == ziel}


def _label_art(issue: dict[str, Any]) -> str:
    for roh in issue.get("labels") or []:
        name = (roh.get("name") if isinstance(roh, dict) else str(roh or "")).strip().lower()
        if name in LABEL_ART:
            return LABEL_ART[name]
    return ""


def ist_wartend(issue: dict[str, Any], eintraege: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    """Prüft zuerst die lokale Markierung, danach die GitHub-Labels `wartet:antwort` / `wartet:messung`."""
    nr = issue.get("number") if "number" in issue else issue.get("nummer")
    if not isinstance(nr, int) or nr <= 0:
        return None
    if nr in eintraege:
        return eintraege[nr]
    if art := _label_art(issue):
        return _eintrag({"projekt": issue.get("projekt") or "", "nr": nr, "art": art, "grund": "", "zeit": ""}, quelle="label")
    return None


def ohne_wartende(projekt: str, issues: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[tuple[int, str]]]:
    """Filtert wartende Issues für Folgeaufträge heraus und liefert `(startbare, [(nr, grund), ...])`."""
    ziel = bindung.projekt(projekt)
    eintraege = offene(ziel)
    nummern = {i["number"] for i in issues if isinstance(i.get("number"), int)}
    # Geschlossene Issues automatisch aus der lokalen Warteliste bereinigen.
    for nr in list(eintraege):
        if nr not in nummern:
            freigeben(ziel, nr)
            del eintraege[nr]
    startbare: list[dict[str, Any]] = []
    uebersprungen: list[tuple[int, str]] = []
    for issue in issues:
        treffer = ist_wartend(issue, eintraege)
        if treffer:
            uebersprungen.append((int(issue["number"]), treffer["text"]))
        else:
            startbare.append(issue)
    return startbare, uebersprungen


def status(issues: list[dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    """Für Hangar und Warteschlange, nach Issue-Nummer (ohne sensible Projekte)."""
    offen = {int(i["nummer"]) for i in (issues or []) if isinstance(i.get("nummer"), int)} if issues is not None else None
    ergebnis: dict[str, dict[str, Any]] = {}
    for z in _zeilen():
        eintrag = _eintrag(z)
        if chat_inspektor.ist_sensibles_thema(eintrag["projekt"]):
            continue
        if offen is not None and eintrag["nr"] not in offen:
            continue
        ergebnis[str(eintrag["nr"])] = eintrag
    for issue in issues or []:
        nr = issue.get("nummer")
        if not isinstance(nr, int) or str(nr) in ergebnis:
            continue
        art = _label_art(issue)
        if not art:
            continue
        projekt = bindung.projekt(str(issue.get("projekt") or ""))
        if not projekt:
            for roh in issue.get("labels") or []:
                name = str(roh or "")
                if name.lower().startswith("projekt:"):
                    projekt = bindung.projekt(name[8:])
                    break
        if projekt and chat_inspektor.ist_sensibles_thema(projekt):
            continue
        ergebnis[str(nr)] = _eintrag({"projekt": projekt, "nr": nr, "art": art, "grund": "", "zeit": ""}, quelle="label")
    return ergebnis
