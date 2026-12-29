"""Zugang für Tablet (#488) und Handy (#765) als Teil von OrbitDesk: startet mit dem Webserver und lässt sich in den Einstellungen schalten.

Je Gerät ein eigener Dienst mit eigenem Port, Schlüssel und Umfang; jedes lässt sich einzeln sperren. Gerät und Umfang stehen in
`einstellungen.json` (Felder `tablet` und `handy`). Ein Dienst läuft im selben Prozess wie der Webserver; nach einem
Update gilt deshalb für beide derselbe Stand. Gerät und Umfang liest er bei jeder Anfrage neu: „Aus“ sperrt sofort, auch bei offener Seite.
Schalten kann nur der PC (`tablet_zugang` lässt die Aktionen `tablet*` und `handy*` nicht durch).
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from . import anzeige, tablet_zugang

UMFANG = {"aus": "aus", "ansehen": "nur ansehen", "bedienen": "ansehen und bedienen"}
NAMEN = ("tablet", "handy")
ARTEN = tuple(n + zusatz for n in NAMEN for zusatz in ("", "_geraet", "_schluessel"))
_TAKT_S = 2.0


def schluesseldatei(name: str) -> Path:
    return tablet_zugang.handy_datei() if name == "handy" else tablet_zugang.datei()


def lesen(name: str = "tablet") -> dict[str, str]:
    """Gespeichertes Gerät und Umfang; alles Unlesbare heißt „aus“."""
    roh = anzeige._einstellungen_lesen().get(name)
    roh = roh if isinstance(roh, dict) else {}
    try:
        geraet = tablet_zugang.geraet_pruefen(str(roh.get("geraet") or ""))
    except ValueError:
        geraet = ""
    umfang = roh.get("umfang")
    return {"geraet": geraet, "umfang": umfang if geraet and isinstance(umfang, str) and umfang in UMFANG else "aus"}


def setzen(*, geraet: str | None = None, umfang: str | None = None, name: str = "tablet") -> dict[str, str]:
    neu = lesen(name)
    if geraet is not None:
        neu["geraet"] = tablet_zugang.geraet_pruefen(geraet)
    if umfang is not None:
        if umfang not in UMFANG:
            raise ValueError(f"{name.capitalize()}: aus, ansehen oder bedienen.")
        neu["umfang"] = umfang
    if neu["umfang"] != "aus" and not neu["geraet"]:
        raise ValueError("Trag zuerst die Tailscale-Adresse des Geräts ein.")
    anzeige._einstellung_setzen(name, neu)
    return neu


def stand(name: str = "tablet") -> dict[str, Any]:
    return {**lesen(name), "wahl": [{"wert": w, "text": t} for w, t in UMFANG.items()], "schluessel": tablet_zugang.schluessel_vorhanden(schluesseldatei(name))}


def beobachten(stop: threading.Event, port: int | None = None, *, ziel_port: int | None = None, name: str = "tablet") -> None:
    """Hält den Dienst passend zur Einstellung am Laufen, bis `stop` gesetzt ist. Ein belegter Port wird erneut versucht."""
    dienst: tablet_zugang.TabletZugang | None = None
    mehr: dict[str, Any] = {} if ziel_port is None else {"ziel_port": ziel_port}
    if port is None:
        port = tablet_zugang.HANDY_PORT if name == "handy" else tablet_zugang.STANDARD_PORT

    def beenden() -> None:
        if dienst is not None:
            dienst.shutdown()
            dienst.server_close()
    while True:
        try:
            soll = lesen(name)
            if dienst is not None and soll["umfang"] == "aus":
                beenden()
                dienst = None
            if dienst is None and soll["umfang"] != "aus":
                dienst = tablet_zugang.TabletZugang(soll["geraet"], port, umfang_fn=lambda: lesen(name)["umfang"],
                                                    geraet_fn=lambda: lesen(name)["geraet"], pfad=schluesseldatei(name),
                                                    agent=name == "handy", **mehr)
                threading.Thread(target=dienst.serve_forever, daemon=True, name=f"{name.capitalize()}-Zugang").start()
        except (OSError, ValueError):
            pass
        if stop.wait(_TAKT_S):
            beenden()
            return
