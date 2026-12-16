"""Steuerung im Glaspult (#111): dieselben Schaltaktionen wie Tk-Übersicht, Tray und CLI – nur im Web.

Es gibt hier keine eigene Schaltlogik. Jede Aktion kommt aus `uebersicht_modell.*_aktion` (bzw. für die
Wechsel-Schwelle aus `anzeige.schwelle_setzen`) und läuft zweistufig wie im Tk-Fenster:

1. Anfrage ohne `bestaetigt` → die Rückfrage (`Aktion.frage`) kommt zurück, nichts wird geschrieben.
2. Dieselbe Anfrage mit `bestaetigt: true` → der Zustand wird frisch aufgenommen, die Aktion erneut gebaut
   (alle Prüfungen laufen noch einmal) und erst dann ausgeführt.

Themenbezogene Änderungen sind gesperrt, solange das Wechselregister nicht prüfbar ist oder für das Thema eine
Übergabe läuft – dieselbe Sperre wie beim Übernehmen von Entwürfen im Tk-Fenster.
"""
from __future__ import annotations

from typing import Any, Callable

from . import anzeige
from . import uebersicht_modell as um

ARTEN = ("automatik", "rueckweg", "schwelle", "alle", "master", "ausfuehrer", "pruefer", "auto", "arbeitsweise")
THEMEN_ARTEN = ("master", "ausfuehrer", "pruefer", "auto", "arbeitsweise")
ALLE_WERTE = ("kontingent", "zurueck")


class SteuerFehler(Exception):
    """Die Aktion ist nicht erlaubt oder unbekannt; der Text geht unverändert an die Oberfläche."""


def _wahl(werte, texte) -> list[dict[str, str]]:
    return [{"wert": str(w), "text": str(texte.get(w, w))} for w in werte]


def stand(aufnehmen: Callable[[], um.Uebersicht] = um.aufnehmen) -> dict[str, Any]:
    """Schaltzustand für das Glaspult (nur lesen)."""
    snap = aufnehmen()
    return {
        "automatik": snap.automatik,
        "kaskade_rueckweg": snap.kaskade_rueckweg,
        "schwelle": snap.schwelle,
        "schwellen": list(anzeige.SCHWELLEN),
        "lage": snap.lage,
        "lage_text": snap.lage_text,
        "schreiben": snap.schreiben,
        "schreib_hinweis": snap.schreib_hinweis,
        "wechsel_pruefbar": snap.wechsel_pruefbar,
        "wechsel_themen": list(snap.wechsel_themen),
        "wahl": {
            "master": _wahl(um.MASTER_WERTE, um.MASTER_TEXTE),
            "ausfuehrer": _wahl(um.AUSFUEHRER_WERTE, um.AUSFUEHRER_TEXTE),
            "pruefer": _wahl(um.PRUEFER_WERTE, um.PRUEFER_TEXTE),
            "arbeitsweise": _wahl(um.ARBEITSWEISE_WERTE, um.ARBEITSWEISE_TEXTE),
        },
        "themen": [{
            "thema": t.thema, "master": t.master, "master_wert": t.master_wert,
            "ausfuehrer": t.ausfuehrer, "worker_wert": t.worker_wert,
            "pruefer": t.pruefer, "pruefer_wert": t.pruefer_wert, "pruefer_warnung": t.pruefer_warnung,
            "auto": t.auto, "auto_zustand": t.auto_zustand, "paar_aktiv": t.paar_aktiv,
            "arbeitsweise": t.arbeitsweise, "wartet_auf": t.wartet_auf, "aktivitaet": t.aktivitaet,
        } for t in snap.themen],
    }


def _schalter_aktion(snap: um.Uebersicht, art: str, wert: Any) -> um.Aktion:
    if not isinstance(wert, bool):
        raise SteuerFehler(f"{art}: Wert an/aus (true/false) erforderlich.")
    if art == "automatik":
        if snap.automatik == wert:
            raise SteuerFehler(f"Automatik ist schon {'an' if wert else 'aus'}.")
        return um.automatik_aktion(snap)
    if snap.kaskade_rueckweg == wert:
        raise SteuerFehler(f"Kaskaden-Rückweg ist schon {'an' if wert else 'aus'}.")
    return um.kaskade_rueckweg_aktion(snap)


def _schwelle_aktion(snap: um.Uebersicht, wert: Any) -> um.Aktion:
    if isinstance(wert, bool) or not isinstance(wert, int) or wert not in anzeige.SCHWELLEN:
        raise SteuerFehler(f"Wechsel-Schwelle muss einer von {', '.join(map(str, anzeige.SCHWELLEN))} sein.")
    if wert == snap.schwelle:
        raise SteuerFehler(f"Wechsel-Schwelle ist schon {wert} %.")
    frage = (f"Wechsel-Schwelle von {snap.schwelle} % auf {wert} % stellen?\n\nAb diesem Verbrauch gilt ein Abo als "
             "im Limit; die Automatik übergibt dann (wenn sie an ist).")

    def lauf() -> um.Ergebnis:
        try:
            anzeige.schwelle_setzen(wert)
        except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird gemeldet
            return um.Ergebnis(False, f"Schwelle nicht geändert – {str(fehler)[:400]}")
        return um.Ergebnis(True, f"Wechsel-Schwelle {wert} %.")

    return um.Aktion("Wechsel-Schwelle", frage, lauf)


def _aktion(snap: um.Uebersicht, art: Any, thema: Any, wert: Any) -> um.Aktion:
    if art not in ARTEN:
        raise SteuerFehler(f"Unbekannte Aktion: {art!r}")
    if art in THEMEN_ARTEN:
        if not isinstance(thema, str) or not thema:
            raise SteuerFehler("Feld 'thema' erforderlich.")
        if not snap.wechsel_pruefbar:
            raise SteuerFehler("Wechselregister nicht prüfbar – Änderungen an Themen gesperrt.")
        if thema in snap.wechsel_themen:
            raise SteuerFehler(f"{thema}: Übergabe läuft – erst abschließen, dann ändern.")
    try:
        if art in ("automatik", "rueckweg"):
            return _schalter_aktion(snap, art, wert)
        if art == "schwelle":
            return _schwelle_aktion(snap, wert)
        if art == "alle":
            if wert not in ALLE_WERTE:
                raise SteuerFehler("Sammelaktion: 'kontingent' oder 'zurueck'.")
            return um.alle_aktion(snap, wert)
        if art == "auto":
            if not isinstance(wert, bool):
                raise SteuerFehler("Auto-Freigabe: Wert an/aus (true/false) erforderlich.")
            return um.auto_aktion(snap, thema, wert)
        if not isinstance(wert, str):
            raise SteuerFehler(f"{art}: Feld 'wert' (Text) erforderlich.")
        baue = {"master": um.master_aktion, "ausfuehrer": um.ausfuehrer_aktion,
                "pruefer": um.pruefer_aktion, "arbeitsweise": um.arbeitsweise_aktion}[art]
        return baue(snap, thema, wert)
    except um.AktionAbgelehnt as fehler:
        raise SteuerFehler(str(fehler)) from fehler


def ausfuehren(anfrage: dict[str, Any], aufnehmen: Callable[[], um.Uebersicht] = um.aufnehmen) -> dict[str, Any]:
    """Zweistufig: ohne `bestaetigt` nur die Rückfrage, mit `bestaetigt: true` die Ausführung."""
    if not isinstance(anfrage, dict):
        raise SteuerFehler("Anfrage muss ein JSON-Objekt sein.")
    art = anfrage.get("art")
    aktion = _aktion(aufnehmen(), art, anfrage.get("thema"), anfrage.get("wert"))
    if anfrage.get("bestaetigt") is not True:
        return {"art": art, "titel": aktion.titel, "frage": aktion.frage, "wartet": True}
    ergebnis = aktion.ausfuehren()
    return {"art": art, "titel": aktion.titel, "ok": bool(ergebnis.ok), "text": ergebnis.text,
            "bericht": ergebnis.bericht, "wartet": False}
