"""Kalorienschätzer für Mahlzeiten (13.11.2026, Sebastians Wunsch).

Ein Modellaufruf schätzt grob die Kalorien (kcal) für eine Liste von
Mahlzeit-Texten. Die Antwort wird streng geprüft: genau ein Posten je
geliefertem Text (Reihenfolge), kcal als ganze Zahl 0–5000, sonst fällt der
Posten weg. Es ist eine **grobe Schätzung** — die Antwort sagt das ausdrücklich.

* Nur über OpenRouter mit ``data_collection: deny``; die Texte gehen unmaskiert
  raus (es sind Mahlzeiten, keine Personennamen — die Namen maskiert der
  Aufrufer, wenn nötig).
* Ins Log kommen nur Modell, Dauer, Zeichenzahl und Kosten — nie die Texte.
* Speichert nichts.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.services.modell_router import MODELL_FLASH
from app.services.openrouter_client import OpenRouterZDRClient

logger = logging.getLogger(__name__)

MODELL_KALORIEN = MODELL_FLASH
ZEITGRENZE_S = 30
MAX_TOKENS = 900
MAX_POSTEN = 60
MAX_TEXT = 200

SYSTEM_PROMPT = (
    "Du schätzt grob die Kalorien (kcal) typischer Portionen für Mahlzeiten aus einem "
    "Ernährungsprotokoll. Antworte ausschließlich mit einem JSON-Objekt der Form "
    '{"posten": [{"kcal": 250}]} — GENAU ein Eintrag je geliefertem Text, in derselben '
    "Reihenfolge, nur mit dem Feld kcal (ganze Zahl). Erfinde keine Posten, lasse keinen "
    "weg, gib keine Erklärungen. Schätze typische Portionen (Teller, Tasse, Stück)."
)


def _schluessel() -> str:
    return (getattr(settings, "openrouter_api_key", "") or "").strip()


def standard_client() -> OpenRouterZDRClient:
    return OpenRouterZDRClient(api_key=_schluessel(), timeout=float(ZEITGRENZE_S))


def _fehler(grund: str) -> Dict[str, Any]:
    return {"ok": False, "grund": grund}


def _texte_saeubern(texte: List[str]) -> List[str]:
    sauber: List[str] = []
    for t in (texte or [])[:MAX_POSTEN]:
        wert = " ".join(str(t or "").split())[:MAX_TEXT]
        if wert:
            sauber.append(wert)
    return sauber


def _json_lesen(inhalt: str) -> Any:
    rein = inhalt.strip()
    if rein.startswith("```"):
        rein = rein.strip("`").strip()
        if rein.lower().startswith("json"):
            rein = rein[4:]
    try:
        return json.loads(rein)
    except ValueError:
        return None


def _kcal(wert: Any) -> Optional[int]:
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return None
    zahl = int(round(wert))
    return zahl if 0 <= zahl <= 5000 else None


def schaetzen(texte: List[str], *, client: Any = None,
              modell: str = MODELL_KALORIEN) -> Dict[str, Any]:
    """Mahlzeit-Texte → ``{"ok": True, "schaetzungen": [{"text", "kcal"}], ...}``.

    ``client`` ist einspielbar (``chat_completion(messages, model, temperature,
    max_tokens, extra_payload)``). **Speichert nichts, wirft nie.**
    """
    sauber = _texte_saeubern(texte)
    if not sauber:
        return _fehler("Es gibt keine Mahlzeiten zum Schätzen.")
    if client is None:
        if not _schluessel():
            return _fehler("Kein OpenRouter-Schlüssel eingerichtet — es wurde nichts angefragt.")
        client = standard_client()

    liste = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(sauber))
    nachrichten = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Mahlzeiten:\n" + liste},
    ]
    start = time.monotonic()
    try:
        antwort = client.chat_completion(
            nachrichten, model=modell, temperature=0.0, max_tokens=MAX_TOKENS,
            extra_payload={"provider": {"data_collection": "deny"}, "usage": {"include": True},
                           "reasoning": {"enabled": False}},
        )
    except httpx.TimeoutException:
        logger.warning("Kalorien: Zeitgrenze (%s s), Modell %s", ZEITGRENZE_S, modell)
        return _fehler("Das Modell hat zu lange gebraucht — bitte noch einmal versuchen.")
    except httpx.HTTPStatusError as e:
        status = e.response.status_code if e.response is not None else "?"
        logger.warning("Kalorien: HTTP %s, Modell %s", status, modell)
        return _fehler(f"Der Modelldienst hat die Anfrage abgelehnt (HTTP {status}).")
    except httpx.HTTPError as e:
        logger.warning("Kalorien: Verbindungsfehler (%s), Modell %s", type(e).__name__, modell)
        return _fehler("Der Modelldienst ist nicht erreichbar.")
    except Exception as e:  # noqa: BLE001 – ehrlich, aber ohne den Text der Ausnahme
        logger.warning("Kalorien: Fehler (%s), Modell %s", type(e).__name__, modell)
        return _fehler("Die Kalorien konnten nicht geschätzt werden.")
    dauer = time.monotonic() - start

    try:
        inhalt = antwort["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        inhalt = None
    roh = _json_lesen(inhalt) if isinstance(inhalt, str) else None
    posten = roh.get("posten") if isinstance(roh, dict) else None
    if not isinstance(posten, list):
        logger.info("Kalorien: Modell %s, %.1f s — Antwort nicht lesbar", modell, dauer)
        return _fehler("Die Antwort des Modells war nicht lesbar.")

    schaetzungen: List[Dict[str, Any]] = []
    for i, text in enumerate(sauber):
        kcal = _kcal(posten[i].get("kcal")) if i < len(posten) and isinstance(posten[i], dict) else None
        schaetzungen.append({"text": text, "kcal": kcal})

    usage = antwort.get("usage") if isinstance(antwort, dict) else None
    kosten = usage.get("cost") if isinstance(usage, dict) else None
    kosten = float(kosten) if isinstance(kosten, (int, float)) and not isinstance(kosten, bool) else None
    logger.info("Kalorien: Modell %s, %.1f s, %d Mahlzeiten, %d geschätzt, Kosten %s", modell, dauer,
                len(sauber), sum(1 for s in schaetzungen if s["kcal"] is not None),
                "unbekannt" if kosten is None else f"{kosten:.6f} USD")
    return {
        "ok": True,
        "schaetzungen": schaetzungen,
        "modell": modell,
        "kosten_usd": kosten,
        "hinweis": "Grobe Schätzung — keine medizinische Angabe.",
    }


def fehlende_schaetzen(tage: int = 14) -> Dict[str, Any]:
    """Fehlende Kalorien der angezeigten Mahlzeiten schätzen und speichern
    (15.11.2026, Sebastians Wunsch: automatisch ergaenzen).

    Nimmt die Auswertung (Doppelte zusammengefuehrt) und schaetzt NUR, was noch
    keine Kalorien hat — EIN Modellaufruf fuer alle. Jede Schaetzung wird als
    NEUE Fassung gespeichert (append-only, ``alltag_speicher.korrigieren``);
    nichts wird ueberschrieben, nichts geloescht. Ohne Mahlzeiten oder ohne
    Schluessel kommt eine ehrliche Meldung.
    """
    from app.services import alltag_mahlzeiten, alltag_speicher

    ausw = alltag_mahlzeiten.auswertung(tage)
    if ausw.get("ok") is not True:
        return ausw
    offen: List[Dict[str, Any]] = []
    for tag in ausw.get("tage") or []:
        for m in tag.get("mahlzeiten") or []:
            if m.get("kalorien") is None and m.get("id"):
                offen.append(m)
    if not offen:
        return {"ok": True, "geschaetzt": 0, "offen": 0,
                "hinweis": "Alle Mahlzeiten haben schon Kalorien."}
    ergebnis = schaetzen([str(m.get("text") or "") for m in offen])
    if ergebnis.get("ok") is not True:
        return ergebnis
    treffer = ergebnis.get("schaetzungen") or []
    gespeichert = 0
    for i, m in enumerate(offen):
        kcal = treffer[i].get("kcal") if i < len(treffer) else None
        if kcal is None:
            continue
        r = alltag_speicher.korrigieren(str(m["id"]), {"kalorien": kcal})
        if r.get("ok"):
            gespeichert += 1
    return {"ok": True, "geschaetzt": gespeichert, "offen": len(offen) - gespeichert,
            "modell": ergebnis.get("modell"), "kosten_usd": ergebnis.get("kosten_usd"),
            "hinweis": "Grobe Schätzung — keine medizinische Angabe."}
