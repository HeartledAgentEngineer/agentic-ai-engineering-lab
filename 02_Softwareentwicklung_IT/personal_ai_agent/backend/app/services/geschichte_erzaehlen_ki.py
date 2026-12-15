"""Frei formulierte KI-Erzählung für Bild- und Anlassgeschichten (02.11.2026).

Warum es dieses Modul gibt
--------------------------
Die Geschichte wurde bisher aus einer festen Vorlage zusammengesetzt
(``erzaehl_service.verschmelze_geschichte``). Das wirkte stakkato-artig und
„zusammengereimt". Wunsch Sebastian: Das KI-Modell soll aus den KI-Bild-
beschreibungen, den Personen und seiner eigenen Erinnerung EINE zusammen-
hängende, warmherzige Geschichte auf Deutsch formulieren. Englische
Bildbeschreibungen schreibt das Modell dabei in deutsche Prosa um.

Eiserne Regeln (wie ``bild_beschreibung_vorschlag.py``)
-------------------------------------------------------
  * Ein Aufruf über den vorhandenen ``OpenRouterZDRClient`` (ZDR erzwungen),
    ``data_collection: deny`` steht zusätzlich im Aufruf selbst.
  * Zeitgrenze, Ausgabe auf ``MAX_TOKENS`` begrenzt.
  * Fehler als ``{"ok": False, "grund": ...}`` mit ehrlichem Klartext — nie mit
    Schlüssel, URL oder dem Text der Ausnahme.
  * Im Log stehen nur Modell, Dauer, Zeichenzahl und Kosten — nie der Text,
    nie Namen, nie die Erinnerung.
  * Namen gehen nur maskiert raus (``PIIShield``, 03.11.2026); die Antwort wird
    lokal zurückübersetzt. Der Ort (Stadt, Sehenswürdigkeit, Restaurant aus dem
    Kartenabgleich, ohne Adresse/Koordinaten) geht seit 22.11.2026 im Klartext
    raus — Freigabe Sebastian, damit das Modell Ortswissen ergänzen kann.
  * Der Client ist einspielbar (Tests arbeiten mit Attrappen, kein Netz).
  * Es wird NICHTS gespeichert — nur der Text geht an den Aufrufer zurück;
    gespeichert wird (wie bisher) erst über ``erzaehl_service.geschichte_speichern``.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.services.modell_router import MODELL_FLASH
from app.services.openrouter_client import OpenRouterZDRClient
from app.services.personen import name as personen_name
from app.services.pii_shield import PIIShield

logger = logging.getLogger(__name__)

MODELL_ERZAEHLUNG = MODELL_FLASH      # günstig + flink; frei formulierter deutscher Text
ZEITGRENZE_S = 45
MAX_TOKENS = 500

SYSTEM_PROMPT = (
    "Du bist ein sorgfältiger Erzähler für Lebenserinnerungen. Du schreibst auf "
    "Deutsch in fließender Prosa und hältst dich strikt an die gegebenen Angaben: "
    "Du erfindest nichts dazu — keine Namen, Orte, Handlungen, Gefühle, Gerüche, "
    "Geräusche, Wetter oder sonstigen Einzelheiten. Einzige Ausnahme: Erlaubt die Nachricht "
    "Ortswissen, darfst du zum genannten Ort und seinen Sehenswürdigkeiten allgemein bekanntes, "
    "gesichertes Wissen ergänzen. Platzhalter in eckigen Klammern "
    "wie [PERSON_01] stehen für echte Namen: übernimm sie unverändert."
)

# Nur ein Rückfall, falls die Antwort keine Kosten nennt (für MODELL_FLASH sind
# die Preise hier bewusst nicht fest hinterlegt — die Antwort liefert ``usage.cost``).
PREISE_USD_PRO_MIO: Dict[str, tuple] = {}


def _schluessel() -> str:
    return (getattr(settings, "openrouter_api_key", "") or "").strip()


def verfuegbar() -> bool:
    """Gibt es einen OpenRouter-Schlüssel? Nur dann lohnt der Modellaufruf."""
    return bool(_schluessel())


def standard_client() -> OpenRouterZDRClient:
    """Der vorhandene OpenRouter-Client mit erzwungenem ZDR und der Zeitgrenze dieses Moduls."""
    return OpenRouterZDRClient(api_key=_schluessel(), timeout=float(ZEITGRENZE_S))


def _perspektive_zeile(perspektive: str, ist_ich_im_bild: bool = True) -> str:
    if str(perspektive).lower().startswith("erz"):
        return "Perspektive: neutrale Erzählersicht (dritte Person)."
    basis = (
        "Perspektive: Ich-Form (erzähle aus meiner Sicht, als wäre es meine eigene Erinnerung). "
        "WICHTIG: Das 'Ich' ist ausnahmslos der Erzähler selbst. Nimm unter keinen Umständen die Identität einer anderen Person an!"
    )
    if not ist_ich_im_bild:
        return basis + " Der Erzähler ist auf den Bildern nicht abgebildet, sondern blickt als Beobachter und Familienmitglied (z. B. als Bruder oder Sohn) auf die abgebildeten Personen zurück."
    return basis


def _bild_sauber(bild: Dict[str, Any]) -> Dict[str, Any]:
    """Ein Bild-Eintrag mit bereinigten Feldern ``beschreibung``, ``personen``, ``ort``."""
    return {
        "beschreibung": str(bild.get("beschreibung") or "").strip(),
        "personen": [str(p).strip() for p in (bild.get("personen") or []) if p and str(p).strip()],
        "ort": str(bild.get("ort") or "").strip(),
    }


def _bild_zeile(bild: Dict[str, Any]) -> str:
    """``Szene (Ort: …; zu sehen: …)`` — nur die Angaben, die da sind."""
    zusatz = []
    if bild["ort"]:
        zusatz.append(f"Ort: {bild['ort']}")
    if bild["personen"]:
        zusatz.append(f"zu sehen: {', '.join(bild['personen'])}")
    text = bild["beschreibung"] or "Bild ohne Beschreibung"
    return f"{text} ({'; '.join(zusatz)})" if zusatz else text


def baue_nachricht(
    *,
    titel: str = "",
    datum_text: str = "",
    ort: str = "",
    personen: Optional[List[str]] = None,
    beschreibungen: Optional[List[str]] = None,
    notiz: str = "",
    anzahl_dateien: int = 1,
    perspektive: str = "ich",
    bilder: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Baut die Nutzer-Nachricht (reiner Text) aus den Angaben. Rein und testbar.

    Nimmt nur auf, was wirklich da ist — leere Felder werden weggelassen, damit das
    Modell nichts über leere Platzhalter erfindet.

    ``bilder`` (22.11.2026): je Bild ``{"beschreibung", "personen", "ort"}``. Ist es gesetzt,
    ersetzt es ``beschreibungen``: Jede Szene steht dann mit ihrem Ort (Sehenswürdigkeit,
    Restaurant, Ort aus dem Kartenabgleich) und den Personen auf genau diesem Bild da.
    """
    pers = [p.strip() for p in (personen or []) if p and p.strip()]
    beschr = [b.strip() for b in (beschreibungen or []) if b and b.strip()]
    bild_liste = [_bild_sauber(b) for b in (bilder or []) if isinstance(b, dict)]
    bild_liste = [b for b in bild_liste if b["beschreibung"] or b["ort"] or b["personen"]]
    mehrere = (anzahl_dateien or 1) > 1 or len(beschr) > 1 or len(bild_liste) > 1
    hat_ort = bool((ort or "").strip()) or any(b["ort"] for b in bild_liste)

    ist_ich_im_bild = any(p.lower() in ("ich", "sebastian") or "sebastian" in p.lower() for p in pers) if pers else True
    erzaehler = str(perspektive).lower().startswith("erz")

    glaetten = (
        "- Die Erinnerung ist eingesprochen und per Spracherkennung abgetippt: glätte "
        "die Sprache — entferne Füllwörter, korrigiere Grammatik und abgebrochene Sätze "
        "und berichtige Hörfehler (falsch erkannte, ähnlich klingende oder getrennte "
        "Wörter), wenn der Zusammenhang eindeutig zeigt, was gemeint ist. Übernimm "
        "holprige Sätze nicht wörtlich."
    )

    # 03.11.2026: Die Erinnerung ist der Kern (Inhalt 1:1), nur die eingesprochene
    # Sprache wird gereinigt. Keine Mindestlänge mehr — sie zwang zum Ausschmücken.
    # 22.11.2026: Im Erzähler-Modus laufen keine Ich-Vorgaben mehr mit. Die vom Verfasser
    # in Ich-Form eingesprochenen Erinnerungen werden in die dritte Person umgeschrieben,
    # und wer nicht dabei war, kommt nicht vor (Befund Sebastian).
    if erzaehler:
        regeln_liste = [
            "Regeln:",
            "- Die Erinnerungen sind der Kern: übernimm jede inhaltliche Aussage daraus "
            "vollständig und sinngetreu — lass nichts weg und füge nichts hinzu.",
            "- Die Erinnerungen hat ihr Verfasser in Ich-Form eingesprochen. Schreibe sie "
            "konsequent in die dritte Person um: kein „ich“, „mich“, „mir“, „mein“, „wir“, "
            "„uns“ oder „unser“ in der Geschichte.",
            glaetten,
        ]
        if not ist_ich_im_bild:
            regeln_liste.append(
                "- Der Verfasser der Erinnerungen war bei diesem Anlass nicht dabei und ist auf "
                "keinem Bild: erwähne ihn nicht, auch nicht als Erzähler, Beobachter oder "
                "Familienmitglied. Erzähle nur von den genannten Personen."
            )
        regeln_liste.append(
            "- Natürliche Sprache: Nenne Personen natürlich beim Vornamen oder mit ihrer "
            "familiären Rolle, so wie sie angegeben sind. Wiederhole keine steifen Vor- und "
            "Nachnamen und verwende niemals Floskeln wie 'wurde Vorname Nachname genannt'."
        )
    else:
        regeln_liste = [
            "Regeln:",
            "- Meine Erinnerung ist der Kern: übernimm jede inhaltliche Aussage daraus "
            "vollständig und sinngetreu — lass nichts weg und füge nichts hinzu.",
            glaetten,
            "- Rollenklarheit: Das 'Ich' ist immer der Erzähler. Selbst wenn andere Personen (wie Geschwister oder Freunde) auf dem Bild zu sehen sind, formuliert das 'Ich' aus dem Blickwinkel des Erzählers über diese Personen und nimmt nie deren Identität an.",
            "- Natürliche Sprache: Nenne Personen natürlich und vertraut (beim Vornamen oder ihrer familiären Rolle wie 'mein Bruder'). Wiederhole keine steifen Vor- und Nachnamen und verwende niemals Floskeln wie 'wurde Vorname Nachname genannt'.",
        ]
    regeln_liste += [
        "- Verwebe die Erinnerung mit dem, was auf dem Bild zu sehen ist, und ordne die "
        "Handlungen den genannten Personen zu.",
        "- Schreibe englische Bildbeschreibungen in natürliches Deutsch um.",
        "- Fließtext ohne Aufzählung, Zwischenüberschriften oder Anführungszeichen.",
        "- Nur so lang, wie die Angaben es hergeben: lieber wenige treffende Sätze als "
        "ausgeschmückte; höchstens " + ("10" if mehrere else "8") + " Sätze.",
    ]
    # 22.11.2026 (Entscheidung Sebastian „Ortswissen erlaubt“): Ort und Orte je Bild gehen
    # im Klartext an das Modell; es darf gesichertes Allgemeinwissen dazu ergänzen.
    if hat_ort:
        regeln_liste.append(
            "- Ortswissen: Zum Ort und zu den genannten Sehenswürdigkeiten, Restaurants und "
            "Orten darfst du allgemein bekanntes, gesichertes Wissen ergänzen (Lage, Landschaft, "
            "wofür der Ort bekannt ist) — höchstens zwei Sätze und keine erfundenen Erlebnisse."
        )
    if any(b["personen"] for b in bild_liste):
        regeln_liste.append(
            "- Gehe auf die Personen auf den einzelnen Bildern ein: wer wo zu sehen ist und "
            "was er dort tut."
        )

    # Fotografen-Heuristik (< 2013/2014: Erstes eigenes Smartphone erst ab 2013/2014)
    m_jahr = re.search(r"\b(19\d\d|20\d\d)\b", datum_text or "")
    if m_jahr:
        jahr = int(m_jahr.group(1))
        if jahr < 2013:
            hat_mama = any("mama" in p.lower() or "mutter" in p.lower() for p in pers)
            hat_papa = any("papa" in p.lower() or "vater" in p.lower() or personen_name("vater").lower() in p.lower() for p in pers)
            if hat_mama and not hat_papa:
                fotograf_hinweis = "höchstwahrscheinlich von Papa fotografiert"
            elif hat_papa and not hat_mama:
                fotograf_hinweis = "höchstwahrscheinlich von Mama fotografiert"
            else:
                fotograf_hinweis = "von Papa oder Mama fotografiert (Familienkamera)"
            if erzaehler:
                regeln_liste.append(
                    f"- Entstehungskontext ({jahr}): Die Fotos stammen von den Eltern ({fotograf_hinweis})."
                )
            else:
                regeln_liste.append(
                    f"- Entstehungskontext ({jahr}): Der Erzähler hatte damals noch kein eigenes Smartphone (erst ab 2013/2014). Die Fotos stammen von den Eltern ({fotograf_hinweis})."
                )

    regeln = "\n".join(regeln_liste)

    auftrag = (
        "Schreibe aus den folgenden Angaben EINE zusammenhängende, warmherzige "
        + ("Anlass-Geschichte" if mehrere else "Erinnerungs-Geschichte")
        + " auf Deutsch."
    )

    zeilen: List[str] = [auftrag, _perspektive_zeile(perspektive, ist_ich_im_bild=ist_ich_im_bild), regeln, ""]
    if titel:
        zeilen.append(f"Anlass/Titel: {titel}")
    if datum_text:
        zeilen.append(f"Zeit: {datum_text}")
    if ort:
        zeilen.append(f"Ort: {ort}")
    if pers:
        zeilen.append(f"Personen auf dem Bild: {', '.join(pers)}")
    if bild_liste:
        zeilen.append("Was auf den Bildern zu sehen ist:" if len(bild_liste) > 1 else "Was auf dem Bild zu sehen ist:")
        zeilen.extend(f"- {_bild_zeile(b)}" for b in bild_liste)
    elif beschr:
        if len(beschr) == 1:
            zeilen.append(f"Was auf dem Bild zu sehen ist: {beschr[0]}")
        else:
            zeilen.append("Was auf den Bildern zu sehen ist:")
            zeilen.extend(f"- {b}" for b in beschr)
    if notiz and notiz.strip():
        if erzaehler:
            zeilen.append(f"Erinnerungen des Verfassers (Ich-Form, in die dritte Person umschreiben): {notiz.strip()}")
        else:
            zeilen.append(f"Meine Erinnerung dazu: {notiz.strip()}")

    return "\n".join(zeilen)


def baue_schild(personen: Optional[List[str]] = None, ort: str = "") -> PIIShield:
    """PII-Schild für einen Aufruf: Personen (ganzer Name + Namensteile ab 3 Zeichen), optional Ort.

    Namensteile werden mitregistriert, weil die Erinnerung oft nur den Vornamen nennt.
    ``erzaehle_geschichte`` übergibt seit 22.11.2026 keinen Ort mehr (Ort im Klartext);
    der Parameter bleibt für andere Aufrufer.
    """
    schild = PIIShield()
    for name in personen or []:
        name = (name or "").strip()
        if not name:
            continue
        teile = [t for t in name.split() if len(t) >= 3 and t != name]
        schild.register_person(name, aliases=teile)
    if ort and ort.strip():
        schild.register_location(ort.strip())
    return schild


def personen_hinweis(personen: Optional[List[str]], schild: PIIShield) -> str:
    """Welche Kürzel dieselbe Person meinen (03.11.2026). Rein, enthält nur Kürzel.

    Der Schild gibt jedem Namensteil ein eigenes Kürzel; ohne Hinweis hält das Modell
    Vorname und ganzen Namen für zwei Personen. Ein Namensteil, den mehrere Personen
    teilen, wird nicht gleichgesetzt (er bleibt trotzdem maskiert).
    """
    namen = [(n or "").strip() for n in personen or [] if (n or "").strip()]
    zaehler: Dict[str, int] = {}
    for name in namen:
        for teil in set(name.split()):
            zaehler[teil] = zaehler.get(teil, 0) + 1
    zeilen: List[str] = []
    for name in namen:
        haupt = schild.plain_to_token.get(name)
        teile = [schild.plain_to_token[t] for t in name.split()
                 if len(t) >= 3 and t != name and zaehler.get(t) == 1 and t in schild.plain_to_token]
        if haupt and teile:
            zeilen.append(f"{', '.join(teile)} ist dieselbe Person wie {haupt} (Teil des Namens).")
    return "\n".join(zeilen)


def _kosten(antwort: Dict[str, Any], modell: str) -> Optional[float]:
    """Kosten in USD: ``usage.cost`` der Antwort, sonst aus Token und bekannten Preisen, sonst ``None``."""
    usage = antwort.get("usage") if isinstance(antwort, dict) else None
    if not isinstance(usage, dict):
        return None
    kosten = usage.get("cost")
    if isinstance(kosten, (int, float)) and not isinstance(kosten, bool):
        return float(kosten)
    ein, aus = usage.get("prompt_tokens"), usage.get("completion_tokens")
    preise = PREISE_USD_PRO_MIO.get(modell)
    if preise and isinstance(ein, (int, float)) and isinstance(aus, (int, float)):
        return (ein * preise[0] + aus * preise[1]) / 1_000_000
    return None


def _fehler(grund: str) -> Dict[str, Any]:
    return {"ok": False, "grund": grund}


def erzaehle_geschichte(
    *,
    titel: str = "",
    datum_text: str = "",
    ort: str = "",
    personen: Optional[List[str]] = None,
    beschreibungen: Optional[List[str]] = None,
    notiz: str = "",
    anzahl_dateien: int = 1,
    perspektive: str = "ich",
    client: Any = None,
    modell: str = MODELL_ERZAEHLUNG,
    bilder: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Frei formulierte deutsche Geschichte. **Speichert nichts, wirft nie.**

    Erfolg ``{"ok": True, "geschichte", "modell", "kosten_usd"}``, Fehler
    ``{"ok": False, "grund"}``. ``client`` ist einspielbar und braucht
    ``chat_completion(messages, model, temperature, max_tokens, extra_payload)``.
    """
    if client is None:
        if not _schluessel():
            return _fehler("Kein OpenRouter-Schlüssel eingerichtet — es wurde nichts angefragt.")
        client = standard_client()

    user = baue_nachricht(
        titel=titel, datum_text=datum_text, ort=ort, personen=personen,
        beschreibungen=beschreibungen, notiz=notiz, anzahl_dateien=anzahl_dateien,
        perspektive=perspektive, bilder=bilder,
    )
    # 22.11.2026: Nur Personen werden maskiert, der Ort geht im Klartext raus (Entscheidung
    # Sebastian: Ortswissen erlaubt; nur Stadt/Sehenswürdigkeit/Restaurant, keine Adresse, ZDR).
    alle_personen = list(personen or [])
    for b in bilder or []:
        for p in (b.get("personen") if isinstance(b, dict) else None) or []:
            if p and p not in alle_personen:
                alle_personen.append(p)
    schild = baue_schild(alle_personen)
    maskiert = schild.encode(user)
    hinweis = personen_hinweis(alle_personen, schild)
    if hinweis:
        maskiert += "\n" + hinweis
    nachrichten = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": maskiert},
    ]

    start = time.monotonic()
    try:
        antwort = client.chat_completion(
            nachrichten,
            model=modell,
            temperature=0.7,
            max_tokens=MAX_TOKENS,
            # reasoning aus (03.11.2026): das Denk-Modell verbrauchte sonst 385 von 500 Tokens
            # fürs Nachdenken — Text abgeschnitten, bei langen Anlässen leer -> Vorlage.
            extra_payload={"provider": {"data_collection": "deny"}, "usage": {"include": True},
                           "reasoning": {"enabled": False}},
        )
    except httpx.TimeoutException:
        logger.warning("KI-Erzählung: Zeitgrenze (%s s) überschritten, Modell %s", ZEITGRENZE_S, modell)
        return _fehler(f"Die Zeitgrenze von {ZEITGRENZE_S} Sekunden wurde überschritten — bitte später noch einmal versuchen.")
    except httpx.HTTPStatusError as e:
        status = e.response.status_code if e.response is not None else "?"
        logger.warning("KI-Erzählung: HTTP %s, Modell %s", status, modell)
        return _fehler(f"Der Modelldienst hat die Anfrage abgelehnt (HTTP {status}).")
    except httpx.HTTPError as e:
        logger.warning("KI-Erzählung: Verbindungsfehler (%s), Modell %s", type(e).__name__, modell)
        return _fehler("Der Modelldienst ist nicht erreichbar.")
    except Exception as e:  # noqa: BLE001 – ehrlich, aber ohne den Text der Ausnahme
        logger.warning("KI-Erzählung: Fehler (%s), Modell %s", type(e).__name__, modell)
        return _fehler("Die Geschichte konnte nicht erstellt werden.")
    dauer = time.monotonic() - start

    try:
        roh = antwort["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        roh = None
    if not isinstance(roh, str) or not roh.strip():
        logger.warning("KI-Erzählung: leere Antwort, Modell %s, %.1f s", modell, dauer)
        return _fehler("Das Modell hat keine Geschichte geliefert.")

    text = " ".join(schild.decode(roh).split())
    kosten = _kosten(antwort, modell)
    logger.info("KI-Erzählung: Modell %s, %.1f s, %d Zeichen, Kosten %s",
                modell, dauer, len(text), "unbekannt" if kosten is None else f"{kosten:.6f} USD")
    return {"ok": True, "geschichte": text, "modell": modell, "kosten_usd": kosten}
