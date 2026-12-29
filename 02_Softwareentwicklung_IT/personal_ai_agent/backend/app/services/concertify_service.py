"""Konzerte und Setlists aus Concertify, nur lesend (Issue #774, erster Schritt von #68).

Die Datei baut ``tools/handy/concertify_aufs_handy.py`` am PC. Sie liegt im Datenordner, nie im Repo.
"""
from __future__ import annotations

import json
import os
from datetime import date
from typing import Any, Dict, List, Optional

FEHLT = "Noch keine Konzerte am Handy. Am PC einmal concertify_aufs_handy.py mit --senden ausführen."


def _pfad() -> str:
    return os.environ.get("CONCERTIFY_JSON") or os.path.join(os.path.expanduser("~"), "foto_sortierung", "concertify.json")


def konzerte(heute: Optional[date] = None) -> Dict[str, Any]:
    """Kommende Termine zuerst, vergangene rückwärts. Jeder Act trägt seine Setlist, falls bekannt."""
    leer = {"ok": False, "stand": "", "kommende": [], "vergangene": [], "playlists": []}
    try:
        with open(_pfad(), encoding="utf-8") as datei:
            daten = json.load(datei)
        setlists = {act.casefold(): s for act, s in daten["setlists"].items()}
        alle: List[Dict[str, Any]] = [
            {**{f: str(k.get(f) or "") for f in ("datum", "ort", "stadt", "festival", "buehne", "von", "bis")},
             "acts": [{"name": n, "setlist": setlists.get(n.casefold())} for n in [k["act"], *k["vorprogramm"]]]}
            for k in daten["konzerte"]
        ]
        stand = str(daten.get("stand") or "")
        playlists = [{"id": str(p["id"]), "name": str(p["name"]), "erstellt": str(p["erstellt"]),
                      "bands": [{"name": str(b["name"]), "lieder": [str(t) for t in b["lieder"]]} for b in p["bands"]]}
                     for p in daten.get("playlists") or []]
    except FileNotFoundError:
        return {**leer, "hinweis": FEHLT}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {**leer, "hinweis": "Die Konzertdatei ist nicht lesbar. Bitte am PC neu senden."}
    grenze = (heute or date.today()).isoformat()
    return {"ok": True, "stand": stand, "hinweis": "", "playlists": playlists,
            "kommende": [k for k in alle if k["datum"] >= grenze],
            "vergangene": [k for k in reversed(alle) if k["datum"] < grenze]}


_TAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def _datum(iso: str) -> str:
    try:
        tag = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{_TAGE[tag.weekday()]} {tag:%d.%m.%Y}"


def _zusammenfassen(termine: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ein Festivaltag wird ein Eintrag mit allen Bands, wie in der Ansicht."""
    ergebnis: List[Dict[str, Any]] = []
    tage: Dict[Any, Dict[str, Any]] = {}
    for k in termine:
        da = tage.get((k["datum"], k["festival"])) if k["festival"] else None
        if da:
            da["acts"].extend(k["acts"])
            continue
        eintrag = {**k, "acts": list(k["acts"])}
        ergebnis.append(eintrag)
        if k["festival"]:
            tage[(k["datum"], k["festival"])] = eintrag
    return ergebnis


def _zeile(k: Dict[str, Any], suche: str) -> str:
    namen = [a["name"] for a in k["acts"]]
    ort = ", ".join(dict.fromkeys(t for t in (k["ort"], k["stadt"]) if t))
    if k["festival"]:
        treffer = [n for n in namen if suche and suche in n.casefold()]
        wer = f"{k['festival']} mit {', '.join(treffer or namen)}"
        if treffer and len(treffer) < len(namen):
            wer += f" (von {len(namen)} Bands an dem Tag)"
    else:
        wer = namen[0] + (f" (mit {', '.join(namen[1:])})" if namen[1:] else "")
    return f"- {_datum(k['datum'])}: {wer}" + (f", {ort}" if ort else "")


def _setlist_text(name: str, setlist: Dict[str, Any]) -> str:
    lieder = [f"{i}. {l['titel']}" + (" (Zugabe)" if l.get("zugabe") else "")
              + ("" if l.get("aus_setlist", True) else " (beliebt, nicht aus einer Setlist)")
              for i, l in enumerate(setlist["lieder"], 1)]
    zahl = setlist.get("ausgewertet")
    grund = f", ausgewertete Konzerte: {zahl}" if zahl else ""
    return f"Erwartete Setlist von {name}{grund}\n" + "\n".join(lieder)


def antwort(suche: str = "", zeitraum: str = "kommende", mit_setlist: bool = False, anzahl: int = 10,
            heute: Optional[date] = None) -> Dict[str, Any]:
    """Text fuers Sprachmodell (Issue #785). Nennt immer den Stand der Daten."""
    daten = konzerte(heute)
    if not daten["ok"]:
        return {"ok": False, "text": daten["hinweis"]}
    s = " ".join(suche.casefold().split())
    zeitraum, andere = ("vergangene", "kommende") if zeitraum == "vergangene" else ("kommende", "vergangene")

    def passend(liste: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [k for k in _zusammenfassen(liste) if not s or any(
            s in t.casefold() for t in (k["festival"], k["ort"], k["stadt"], *(a["name"] for a in k["acts"])))]

    treffer, sonst = passend(daten[zeitraum]), passend(daten[andere])
    fuer = f" zu „{suche.strip()}“" if s else ""
    teile = [f"Gespeicherte Konzerte aus Concertify, Stand {_datum(daten['stand'])}."]
    if treffer:
        teile.append(f"{zeitraum.capitalize()} Termine{fuer}: {len(treffer)}")
        teile += [_zeile(k, s) for k in treffer[:anzahl]]
        if len(treffer) > anzahl:
            teile.append(f"Weitere, hier nicht gezeigt: {len(treffer) - anzahl}")
    else:
        teile.append(f"Keine {zeitraum}n Termine{fuer} gespeichert.")
        if sonst:
            teile.append(f"Es gibt aber {andere}, zum Beispiel {_zeile(sonst[0], s)[2:]}")
    if mit_setlist:
        acts = [a for k in treffer + sonst for a in k["acts"] if s and s in a["name"].casefold()]
        # Ohne Band im Suchwort gilt der naechste Termin.
        acts = acts or (treffer[0]["acts"] if treffer else [])
        gezeigt = list({a["name"].casefold(): a for a in acts}.values())
        for a in gezeigt[:3]:
            teile.append(_setlist_text(a["name"], a["setlist"]) if a["setlist"]
                         else f"Zu {a['name']} ist keine Setlist gespeichert.")
        if len(gezeigt) > 3:
            teile.append("Weitere Setlists bitte mit dem Namen der Band erfragen.")
    return {"ok": True, "text": "\n".join(teile)}
