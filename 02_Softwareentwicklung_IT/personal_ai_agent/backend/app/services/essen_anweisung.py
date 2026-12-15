"""Mahlzeit per Sprache anpassen (15.11.2026, Sebastians Wunsch).

Ein Modellaufruf bekommt EINE Mahlzeit (Text und bisherige Kalorien) plus eine
gesprochene Anweisung und liefert streng geprueft zurueck, was sich aendern
soll: neuer Text, neue Kalorien und/oder loeschen. Es wird NICHTS gespeichert —
das macht der Aufrufer ueber die bestehenden append-only-Wege (``korrigieren``
bzw. ``loeschen``).

* Nur ueber OpenRouter mit ``data_collection: deny``.
* Ins Log kommen nur Modell, Dauer, Zeichenzahl und Kosten — nie die Texte.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional

import httpx

from app.config import settings
from app.services.modell_router import MODELL_FLASH
from app.services.openrouter_client import OpenRouterZDRClient

logger = logging.getLogger(__name__)

MODELL_ANWEISUNG = MODELL_FLASH
ZEITGRENZE_S = 30
MAX_TOKENS = 300
MAX_TEXT = 200

SYSTEM_PROMPT = (
    "Du aenderst EINE Mahlzeit in einem Ernaehrungsprotokoll nach einer kurzen "
    "gesprochenen Anweisung. Antworte ausschliesslich mit einem JSON-Objekt der "
    'Form {"essen": null, "kalorien": null, "loeschen": false}. Regeln: '
    "essen = der neue kurze Text, wenn die Anweisung den Text aendert, sonst null; "
    "kalorien = die neue ganze Zahl 0-5000, wenn die Anweisung Kalorien nennt, sonst null; "
    "loeschen = true NUR wenn ausdruecklich geloescht werden soll. Erfinde nichts, "
    "aendere nur, was die Anweisung verlangt."
)


def _schluessel() -> str:
    return (getattr(settings, "openrouter_api_key", "") or "").strip()


def standard_client() -> OpenRouterZDRClient:
    return OpenRouterZDRClient(api_key=_schluessel(), timeout=float(ZEITGRENZE_S))


def _fehler(grund: str) -> Dict[str, Any]:
    return {"ok": False, "grund": grund}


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


def anwenden(mahlzeit: Dict[str, Any], anweisung: str, *, client: Any = None,
             modell: str = MODELL_ANWEISUNG) -> Dict[str, Any]:
    """Mahlzeit + gesprochene Anweisung -> ``{"ok", "neu": {...}, "loeschen"}``.

    ``client`` ist einspielbar. **Speichert nichts, wirft nie.**
    """
    anw = " ".join(str(anweisung or "").split())[:MAX_TEXT]
    if not anw:
        return _fehler("Es wurde nichts gesagt.")
    text = " ".join(str(mahlzeit.get("text") or "").split())[:MAX_TEXT]
    kcal_alt = _kcal(mahlzeit.get("kalorien"))
    if client is None:
        if not _schluessel():
            return _fehler("Kein OpenRouter-Schlüssel eingerichtet — es wurde nichts angefragt.")
        client = standard_client()

    zeile = f"Mahlzeit: {text}" + (f" ({kcal_alt} kcal)" if kcal_alt is not None else "")
    nachrichten = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": zeile + "\nAnweisung: " + anw},
    ]
    start = time.monotonic()
    try:
        antwort = client.chat_completion(
            nachrichten, model=modell, temperature=0.0, max_tokens=MAX_TOKENS,
            extra_payload={"provider": {"data_collection": "deny"}, "usage": {"include": True},
                           "reasoning": {"enabled": False}},
        )
    except httpx.TimeoutException:
        logger.warning("Essen-Anweisung: Zeitgrenze (%s s), Modell %s", ZEITGRENZE_S, modell)
        return _fehler("Das Modell hat zu lange gebraucht — bitte noch einmal versuchen.")
    except httpx.HTTPStatusError as e:
        status = e.response.status_code if e.response is not None else "?"
        logger.warning("Essen-Anweisung: HTTP %s, Modell %s", status, modell)
        return _fehler(f"Der Modelldienst hat die Anfrage abgelehnt (HTTP {status}).")
    except httpx.HTTPError as e:
        logger.warning("Essen-Anweisung: Verbindungsfehler (%s), Modell %s", type(e).__name__, modell)
        return _fehler("Der Modelldienst ist nicht erreichbar.")
    except Exception as e:  # noqa: BLE001
        logger.warning("Essen-Anweisung: Fehler (%s), Modell %s", type(e).__name__, modell)
        return _fehler("Die Anweisung konnte nicht umgesetzt werden.")
    dauer = time.monotonic() - start

    try:
        inhalt = antwort["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        inhalt = None
    roh = _json_lesen(inhalt) if isinstance(inhalt, str) else None
    if not isinstance(roh, dict):
        logger.info("Essen-Anweisung: Modell %s, %.1f s — Antwort nicht lesbar", modell, dauer)
        return _fehler("Die Antwort des Modells war nicht lesbar.")

    neu: Dict[str, Any] = {}
    essen = roh.get("essen")
    if isinstance(essen, str) and essen.strip():
        neu["essen"] = " ".join(essen.split())[:MAX_TEXT]
    kcal = _kcal(roh.get("kalorien"))
    if kcal is not None:
        neu["kalorien"] = kcal
    loeschen = roh.get("loeschen") is True
    if not neu and not loeschen:
        return _fehler("Die Anweisung war nicht eindeutig — es wurde nichts geändert.")

    usage = antwort.get("usage") if isinstance(antwort, dict) else None
    kosten = usage.get("cost") if isinstance(usage, dict) else None
    kosten = float(kosten) if isinstance(kosten, (int, float)) and not isinstance(kosten, bool) else None
    logger.info("Essen-Anweisung: Modell %s, %.1f s, %d Zeichen, %s, Kosten %s", modell, dauer,
                len(inhalt) if isinstance(inhalt, str) else 0,
                "loeschen" if loeschen else "aendern", "unbekannt" if kosten is None else f"{kosten:.6f} USD")
    return {"ok": True, "neu": neu, "loeschen": loeschen,
            "modell": modell, "kosten_usd": kosten}
