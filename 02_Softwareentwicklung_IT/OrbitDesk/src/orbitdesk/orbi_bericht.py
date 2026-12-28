"""Orbis laufender Kurzbericht über alle Projekte (#582).

Er entsteht bei jedem Abruf neu aus dem vorgehaltenen Board, ohne Sprachmodell und ohne etwas zu speichern. Je Projekt steht dort, was
belegt ist. „Kein frisches Signal“ heißt weder „fertig“ noch „wartet auf dich“. Chattexte, Kennungen und Pfade kommen nicht vor, ein
unbekanntes Werkzeug wird nicht beim Namen genannt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from . import chat_inspektor, orbi_anstoss, orbi_aufgabe, orbi_ueberblick as ou
from .leitwarte_technik import erlaubt

REIHENFOLGE = ("wartet", "hakt", "arbeitet", "still")
GELANDET_H, GELANDET_MAX = 12, 5


def _zeit(wert: Any) -> datetime | None:
    try:
        zeit = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
        return zeit if zeit.tzinfo else None
    except ValueError:
        return None


def _offen(projekt: str) -> bool:
    return bool(projekt) and (not chat_inspektor.ist_sensibles_thema(projekt) or erlaubt(projekt))


def _pr(pr: dict[str, Any] | None) -> str:
    """Stand auf GitHub, getrennt von dem, was der Chat gerade tut."""
    if not pr:
        return ""
    stand = ", ".join((pr.get("landung") or {}).get("stand") or []) or {
        "gruen": "Prüfung bestanden", "rot": "Prüfung fehlgeschlagen", "laeuft": "Prüfung läuft"}.get(pr.get("ci"), "Prüfstand unbekannt")
    return f"Pull Request: {stand}."


def _zeile(a: dict[str, Any], board: dict[str, Any], laufend: set[int | None], fragen: dict[str, str]) -> dict[str, Any]:
    signal, pr = a["signal"], a["pr"] or {}
    if signal.get("art") == "wartet" or not signal and a["projekt"] in fragen:      # eine alte Frage verdrängt keine frische Arbeit
        lage = "wartet"
    elif signal:
        lage = "arbeitet"
    else:
        lage = "hakt" if pr.get("ci") == "rot" or pr.get("merge") == "konflikt" else "still"
    if lage == "wartet":
        satz = ou.klartext.satz(orbi_aufgabe._warten(a)) if signal else fragen[a["projekt"]] or "Eine Frage an dich ist offen."
    elif lage == "hakt":
        satz = ou.klartext.satz(orbi_aufgabe._warten({**a, "pr": dict(pr, ci="" if pr.get("ci") != "rot" else "rot")})) + " Der Projektchat muss weitermachen."
    else:
        satz = ou._taetigkeit(a, board)
    weiter = ou._naechster(a, board, laufend)
    return dict(projekt=a["projekt"], nummer=a["nummer"], thema=ou._aufgabe(a), lage=lage, satz=satz, pr=_pr(a["pr"]),
                weiter=weiter.rstrip(".") if weiter else "")


def gelandete(board: dict[str, Any], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Gelandete Pull Requests der letzten Stunden, neueste zuerst, ohne gesperrte Projekte."""
    ab = (jetzt or datetime.now(timezone.utc)) - timedelta(hours=GELANDET_H)
    fertig = [(z, p) for p in board.get("gelandet") or [] if (z := _zeit(p.get("gemergt"))) and z >= ab and _offen(str(p.get("projekt") or ""))]
    return [p for _, p in sorted(fertig, key=lambda e: e[0], reverse=True)]


def bericht(board: dict[str, Any], jetzt: datetime | None = None) -> dict[str, Any]:
    fragen = {str(f.get("projekt") or ""): s if orbi_anstoss.eigener_satz(s := str(f.get("frage") or "")) else "" for f in board.get("fragen") or []}
    board = ou.mit_technik(board)
    aufgaben = [a for a in ou._laufende(board) if _offen(a["projekt"])]
    laufend = {a["nummer"] for a in aufgaben}
    zeilen = [_zeile(a, board, laufend, fragen) for a in aufgaben]
    da = {z["projekt"] for z in zeilen}
    for projekt, platz in (board.get("belegungen") or {}).items():      # Arbeit ohne eigenen Zweig, etwa zwischen zwei Aufgaben
        if projekt not in da and _offen(projekt) and isinstance(platz, dict) and platz.get("status") == "aktiv":
            a = dict(projekt=projekt, nummer=None, issue={}, pr=None, signal=platz)
            zeilen.append(dict(_zeile(a, board, laufend, fragen), thema="ohne zugeordnete Aufgabe"))
    zeilen.sort(key=lambda z: (REIHENFOLGE.index(z["lage"]), z["projekt"], z["nummer"] or 0))
    fertig = gelandete(board, jetzt)
    zahl = {lage: sum(z["lage"] == lage for z in zeilen) for lage in REIHENFOLGE}
    teile = [f"{zahl['wartet']} wartet auf dich" if zahl["wartet"] == 1 else f"{zahl['wartet']} warten auf dich"] if zahl["wartet"] else []
    teile += [f"{zahl['hakt']} hakt" if zahl["hakt"] == 1 else f"{zahl['hakt']} haken"] if zahl["hakt"] else []
    teile.append(f"{zahl['arbeitet']} in Arbeit" if zahl["arbeitet"] else "gerade keine Arbeit belegt")
    teile += [f"{zahl['still']} ohne frisches Signal"] if zahl["still"] else []
    teile += [f"{len(fertig)} gelandet in {GELANDET_H} Stunden"] if fertig else []
    return dict(kopf=" · ".join(teile), zeilen=zeilen,
                gelandet=[dict(projekt=p.get("projekt"), titel=str(p.get("titel") or ""), zeit=str(p.get("gemergt"))) for p in fertig[:GELANDET_MAX]])
