"""E-Mail-Zugriff (15.11.2026, Sebastians Wunsch): ungelesene Mails + Überblick.

Sebastian: „Ich möchte, dass mein Agent Zugriff bekommt auf meine drei
wichtigsten E-Mail-Postfächer: Google, Outlook und Freenet. … 'Hab ich neue
E-Mails?' … und kannst du mir mal E-Mails zusammenfassen morgens?"

**Nur lesend.** IMAP über SSL, ausschließlich Kopfdaten und ein kurzer
Textanfang — und immer mit ``BODY.PEEK``, damit nichts als gelesen markiert
wird. Es wird **nichts gespeichert** und **nichts gesendet**.

Zugangsdaten kommen aus einer rein lokalen Datei auf dem Gerät
(``~/.config/heyagent/mail.json``, Rechte 600) — nie aus dem Repository, nie
ins Log. Für den Kopfzeilen-Text gibt es keine Ausgabe außer Zahlen.

Der Aufbau folgt den übrigen Diensten: reine Funktionen, einspielbare
Verbindungen (``verbinder``), Tests mit Attrappen und synthetischen Mails.
Fehler sind ehrliche deutsche Sätze, geworfen wird nie.
"""
from __future__ import annotations

import email
import email.header
import html as html_modul
import imaplib
import json
import logging
import os
import re
import time
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from app.config import settings
from app.services.modell_router import MODELL_FLASH
from app.services.openrouter_client import OpenRouterZDRClient

logger = logging.getLogger(__name__)

MAX_UNGELESEN_JE_KONTO = 15
MAX_ZUSAMMEN_JE_KONTO = 25
MAX_LESEN_JE_KONTO = 15
MAX_VOLL_ZEICHEN = 8000
TEXT_ANFANG_ZEICHEN = 600
VERBINDUNG_TIMEOUT_S = 15
ZEITGRENZE_S = 40
MODELL_MAIL = MODELL_FLASH

SYSTEM_PROMPT = (
    "Du fasst E-Mails für Sebastian auf Deutsch zusammen — kurz, sachlich, ohne "
    "Erfindungen. Gliedere in höchstens fünf Zeilen: zuerst Dringendes/Wichtiges "
    "(Behörden, Termine, Geld, Fristen), dann normales, dann Werbung/Nebenbei. "
    "Nenne je Punkt Absender und den Kern in einem Halbsatz. Wenn nichts Wichtiges "
    "dabei ist, sage das klar. Keine Anhänge erwähnen, die du nicht gesehen hast."
)


def konten_pfad() -> str:
    """Pfad der lokalen Zugangsdatei (Tests leiten ihn über die Umgebung um)."""
    ueber = os.environ.get("HEYAGENT_MAIL_JSON")
    if ueber and ueber.strip():
        return ueber.strip()
    return os.path.join(os.path.expanduser("~"), ".config", "heyagent", "mail.json")


def konten_laden() -> List[Dict[str, Any]]:
    """Konten aus der lokalen Datei — gesäubert, ohne je das Passwort zu zeigen.

    Fehlt die Datei oder ist sie kaputt, kommt eine leere Liste; der Aufrufer
    meldet das ehrlich („noch nicht eingerichtet").
    """
    pfad = konten_pfad()
    if not os.path.isfile(pfad):
        return []
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            rohdaten = json.load(datei)
    except (OSError, ValueError) as e:
        logger.warning("Mail-Konten nicht lesbar (%s): %s", pfad, type(e).__name__)
        return []
    liste = rohdaten.get("konten") if isinstance(rohdaten, dict) else rohdaten
    if not isinstance(liste, list):
        return []
    konten: List[Dict[str, Any]] = []
    for eintrag in liste:
        if not isinstance(eintrag, dict):
            continue
        name = str(eintrag.get("name") or "").strip()
        adresse = str(eintrag.get("adresse") or "").strip()
        host = str(eintrag.get("host") or "").strip()
        passwort = str(eintrag.get("passwort") or "")
        if not (name and adresse and host and passwort):
            continue
        try:
            port = int(eintrag.get("port") or 993)
        except (TypeError, ValueError):
            port = 993
        konten.append({"name": name, "adresse": adresse, "host": host,
                       "port": port, "passwort": passwort})
    return konten


def _kopf_entschluesseln(wert: Any) -> str:
    """Kodierte Kopfzeilen (z. B. ``=?UTF-8?B?…``) lesbar machen."""
    if not wert:
        return ""
    try:
        teile = email.header.decode_header(str(wert))
    except Exception:  # noqa: BLE001 – kaputte Kopfzeile kostet nie den Aufruf
        return str(wert)
    text = ""
    for stueck, kodierung in teile:
        if isinstance(stueck, bytes):
            try:
                text += stueck.decode(kodierung or "utf-8", errors="replace")
            except (LookupError, ValueError):
                text += stueck.decode("utf-8", errors="replace")
        else:
            text += stueck
    return " ".join(text.split())


def _kopf_lesen(rohdaten: bytes) -> Dict[str, str]:
    nachricht = email.message_from_bytes(rohdaten or b"")
    absender_name, absender_adresse = parseaddr(nachricht.get("From") or "")
    absender = absender_name.strip() or absender_adresse.strip()
    return {
        "absender": _kopf_entschluesseln(absender)[:120],
        "adresse": str(absender_adresse).strip()[:120],
        "betreff": _kopf_entschluesseln(nachricht.get("Subject") or "")[:160],
        "datum": str(nachricht.get("Date") or "").strip()[:80],
    }


def _verbinden_mit_grund(konto: Dict[str, Any], verbinder: Optional[Callable[..., Any]] = None,
                         ) -> Tuple[Any, Optional[str]]:
    """Verbindung + Login. Wirft nie — (verbindung, grund).

    ``grund`` ist ``None`` bei Erfolg, sonst ``"anmeldung"`` (der Server hat den
    Login abgelehnt — z. B. falsches App-Passwort) oder ``"verbindung"``
    (Host/Port/Netz nicht erreichbar). Ausnahmetexte werden NIE ausgegeben
    (dort koennten Zugangsdaten stehen) — nur die Kategorie.
    """
    bauer = verbinder or (lambda host, port, timeout: imaplib.IMAP4_SSL(host, port, timeout=timeout))
    try:
        verbindung = bauer(konto["host"], int(konto["port"]), VERBINDUNG_TIMEOUT_S)
    except Exception as e:  # noqa: BLE001 – nur die Kategorie geht nach aussen
        logger.warning("Mail: Verbindung zu %s nicht moeglich (%s)", konto["name"], type(e).__name__)
        return None, "verbindung"
    try:
        verbindung.login(konto["adresse"], konto["passwort"])
        return verbindung, None
    except Exception as e:  # noqa: BLE001 – nur die Kategorie geht nach aussen
        logger.warning("Mail: Anmeldung bei %s abgelehnt (%s)", konto["name"], type(e).__name__)
        try:
            verbindung.logout()
        except Exception:  # noqa: BLE001 – Aufraeumen darf nie stoeren
            pass
        return None, "anmeldung"


def _verbinden(konto: Dict[str, Any], verbinder: Optional[Callable[..., Any]] = None) -> Any:
    """Verbindung + Login. Wirft nie — None heißt „nicht erreichbar"."""
    verbindung, _grund = _verbinden_mit_grund(konto, verbinder)
    return verbindung


def diagnose(konten: Optional[List[Dict[str, Any]]] = None,
             verbinder: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """Prueft je Konto NUR die Anmeldung (verbinden, login, logout) — liest keine Mails.

    Liefert je Konto ``ok``, ``grund`` (``"ok"``/``"anmeldung"``/``"verbindung"``)
    und einen Klartext-Hinweis (deutsch, mit den typischen Ursachen). Passwoerter
    erscheinen nie in der Ausgabe. Ohne Konten kommt eine ehrliche Meldung.
    """
    konten = konten if konten is not None else konten_laden()
    if not konten:
        return {"ok": True, "konten": [], "alle_ok": False,
                "hinweis": ("E-Mail ist noch nicht eingerichtet — die Zugangsdatei "
                            f"fehlt ({konten_pfad()}).")}
    ergebnisse: List[Dict[str, Any]] = []
    for konto in konten:
        verbindung, grund = _verbinden_mit_grund(konto, verbinder)
        eintrag: Dict[str, Any] = {"name": konto["name"], "adresse": konto["adresse"],
                                   "host": konto["host"], "port": konto["port"]}
        if grund is None:
            eintrag["ok"] = True
            eintrag["grund"] = "ok"
            eintrag["hinweis"] = "Anmeldung ok."
            _schliessen(verbindung)
        else:
            eintrag["ok"] = False
            eintrag["grund"] = grund
            if grund == "anmeldung":
                eintrag["hinweis"] = (
                    "Die Anmeldung wurde abgelehnt. Bei Gmail und Outlook ist das fast immer "
                    "das App-Passwort: ein frisch erzeugtes 16-Zeichen-Passwort OHNE Leerzeichen "
                    "verwenden (Google-Konto → Sicherheit → App-Passwörter; Microsoft-Konto → "
                    "Sicherheit → erweiterte Optionen). Bei Outlook zusätzlich prüfen, dass IMAP "
                    "im Postfach eingeschaltet ist (outlook.com → Einstellungen → Mail → "
                    "„Weiterleitung und IMAP“)."
                )
            else:
                eintrag["hinweis"] = (
                    "Der Server war nicht erreichbar (Netz, Host oder Port). Erwartet: Gmail "
                    "imap.gmail.com:993, Outlook outlook.office365.com:993, Freenet mx.freenet.de:993."
                )
        ergebnisse.append(eintrag)
    return {"ok": True, "konten": ergebnisse,
            "alle_ok": all(e.get("ok") is True for e in ergebnisse)}


def _schliessen(verbindung: Any) -> None:
    try:
        verbindung.logout()
    except Exception:  # noqa: BLE001
        pass


def _kennungen(roh: Any) -> List[bytes]:
    """Die UID-Liste aus einer SEARCH-Antwort (``b'1 2 3'``) robust lesen."""
    if not roh or roh[0] != "OK":
        return []
    daten = roh[1][0] if isinstance(roh[1], list) and roh[1] else b""
    if isinstance(daten, bytes):
        daten = daten.decode("ascii", "replace")
    return [teil.encode() for teil in str(daten).split() if teil]


def _kopf_holen(verbindung: Any, kennung: bytes) -> Optional[Dict[str, str]]:
    """Kopfzeilen EINER Mail — ausdrücklich als PEEK (bleibt ungelesen)."""
    roh = verbindung.fetch(kennung, "(BODY.PEEK[HEADER])")
    if not roh or roh[0] != "OK" or not roh[1]:
        return None
    stueck = roh[1][0]
    if not isinstance(stueck, tuple) or len(stueck) < 2:
        return None
    return _kopf_lesen(stueck[1])


def _textanfang_holen(verbindung: Any, kennung: bytes) -> str:
    """Kurzer Textanfang EINER Mail — ebenfalls nur PEEK."""
    roh = verbindung.fetch(kennung, f"(BODY.PEEK[TEXT]<0.{TEXT_ANFANG_ZEICHEN}>)")
    if not roh or roh[0] != "OK" or not roh[1]:
        return ""
    stueck = roh[1][0]
    if not isinstance(stueck, tuple) or len(stueck) < 2 or not isinstance(stueck[1], bytes):
        return ""
    text = stueck[1].decode("utf-8", errors="replace")
    kopf_ende = text.find("\n\n")
    if kopf_ende >= 0:
        text = text[kopf_ende + 2:]
    return " ".join(text.split())[:TEXT_ANFANG_ZEICHEN]


def ungelesen(konten: Optional[List[Dict[str, Any]]] = None,
              verbinder: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """Ungelesene Mails je Konto: Absender, Betreff, Datum — nur Kopfzeilen."""
    konten = konten if konten is not None else konten_laden()
    if not konten:
        return {"ok": True, "konten": [], "gesamt": 0,
                "hinweis": ("E-Mail ist noch nicht eingerichtet — die Zugangsdatei "
                            f"fehlt ({konten_pfad()}).")}
    ergebnisse: List[Dict[str, Any]] = []
    gesamt = 0
    for konto in konten:
        eintrag: Dict[str, Any] = {"name": konto["name"], "anzahl": 0, "mails": []}
        verbindung = _verbinden(konto, verbinder)
        if verbindung is None:
            eintrag["ok"] = False
            eintrag["fehler"] = "nicht erreichbar (Verbindung oder Anmeldung fehlgeschlagen)"
            ergebnisse.append(eintrag)
            continue
        try:
            verbindung.select("INBOX")
            alle = _kennungen(verbindung.search(None, "UNSEEN"))
            eintrag["anzahl"] = len(alle)
            for kennung in alle[-MAX_UNGELESEN_JE_KONTO:]:
                kopf = _kopf_holen(verbindung, kennung)
                if kopf:
                    eintrag["mails"].append(kopf)
            eintrag["ok"] = True
            gesamt += len(alle)
        except Exception as e:  # noqa: BLE001
            logger.warning("Mail: Lesefehler bei %s (%s)", konto["name"], type(e).__name__)
            eintrag["ok"] = False
            eintrag["fehler"] = "beim Lesen des Postfachs ist etwas schiefgegangen"
        finally:
            _schliessen(verbindung)
        ergebnisse.append(eintrag)
    antwort: Dict[str, Any] = {"ok": True, "konten": ergebnisse, "gesamt": gesamt}
    if gesamt == 0 and all(e.get("ok") for e in ergebnisse):
        antwort["hinweis"] = "Keine ungelesenen Mails."
    return antwort


def _text_fuer_modell(konten: List[Dict[str, Any]]) -> str:
    zeilen: List[str] = []
    for konto in konten:
        if konto.get("ok") is not True:
            continue
        for mail in konto.get("mails", []):
            zeilen.append(f"[{konto['name']}] Von: {mail.get('absender') or mail.get('adresse')} | "
                          f"Betreff: {mail.get('betreff') or '(ohne Betreff)'} | "
                          f"Anfang: {mail.get('anfang') or '(kein Text)'}")
    return "\n".join(zeilen[:40])[:12000]


def zusammenfassung(stunden: int = 24, konten: Optional[List[Dict[str, Any]]] = None,
                    verbinder: Optional[Callable[..., Any]] = None,
                    client: Any = None, modell: str = MODELL_MAIL) -> Dict[str, Any]:
    """Morgenüberblick: die Mails der letzten Stunden, in einem Modellaufruf
    zu einer kurzen deutschen Übersicht verdichtet. Speichert nichts."""
    konten = konten if konten is not None else konten_laden()
    if not konten:
        return {"ok": True, "text": "", "konten": [],
                "hinweis": ("E-Mail ist noch nicht eingerichtet — die Zugangsdatei "
                            f"fehlt ({konten_pfad()}).")}
    gesammelt: List[Dict[str, Any]] = []
    for konto in konten:
        eintrag: Dict[str, Any] = {"name": konto["name"], "mails": []}
        verbindung = _verbinden(konto, verbinder)
        if verbindung is None:
            eintrag["ok"] = False
            eintrag["fehler"] = "nicht erreichbar (Verbindung oder Anmeldung fehlgeschlagen)"
            gesammelt.append(eintrag)
            continue
        try:
            verbindung.select("INBOX")
            seit = time.strftime("%d-%b-%Y", time.localtime(time.time() - max(1, stunden) * 3600))
            alle = _kennungen(verbindung.search(None, "SINCE", seit))
            for kennung in alle[-MAX_ZUSAMMEN_JE_KONTO:]:
                kopf = _kopf_holen(verbindung, kennung)
                if not kopf:
                    continue
                kopf["anfang"] = _textanfang_holen(verbindung, kennung)
                eintrag["mails"].append(kopf)
            eintrag["ok"] = True
        except Exception as e:  # noqa: BLE001
            logger.warning("Mail: Lesefehler bei %s (%s)", konto["name"], type(e).__name__)
            eintrag["ok"] = False
            eintrag["fehler"] = "beim Lesen des Postfachs ist etwas schiefgegangen"
        finally:
            _schliessen(verbindung)
        gesammelt.append(eintrag)

    anzahl = sum(len(k.get("mails", [])) for k in gesammelt)
    if anzahl == 0:
        erreichbar = all(k.get("ok") for k in gesammelt)
        return {"ok": True, "text": "", "konten": gesammelt,
                "hinweis": ("Keine Mails in den letzten "
                            f"{stunden} Stunden." if erreichbar
                            else "Keines der Postfächer war erreichbar.")}
    text = _text_fuer_modell(gesammelt)
    if client is None:
        schluessel = (getattr(settings, "openrouter_api_key", "") or "").strip()
        if not schluessel:
            return {"ok": False, "grund": "Kein OpenRouter-Schlüssel eingerichtet — es wurde nichts angefragt.",
                    "konten": gesammelt}
        client = OpenRouterZDRClient(api_key=schluessel, timeout=float(ZEITGRENZE_S))
    nachrichten = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"E-Mails der letzten {stunden} Stunden:\n{text}"},
    ]
    start = time.monotonic()
    try:
        antwort = client.chat_completion(
            nachrichten, model=modell, temperature=0.2, max_tokens=700,
            extra_payload={"provider": {"data_collection": "deny"}, "usage": {"include": True},
                           "reasoning": {"enabled": False}},
        )
    except httpx.TimeoutException:
        logger.warning("Mail: Zeitgrenze (%s s), Modell %s", ZEITGRENZE_S, modell)
        return {"ok": False, "grund": "Das Modell hat zu lange gebraucht — bitte noch einmal versuchen.",
                "konten": gesammelt}
    except httpx.HTTPStatusError as e:
        status = e.response.status_code if e.response is not None else "?"
        logger.warning("Mail: HTTP %s, Modell %s", status, modell)
        return {"ok": False, "grund": f"Der Modelldienst hat die Anfrage abgelehnt (HTTP {status}).",
                "konten": gesammelt}
    except Exception as e:  # noqa: BLE001
        logger.warning("Mail: Fehler (%s), Modell %s", type(e).__name__, modell)
        return {"ok": False, "grund": "Die Zusammenfassung konnte nicht erstellt werden.",
                "konten": gesammelt}
    dauer = time.monotonic() - start
    try:
        inhalt = antwort["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        inhalt = None
    if not isinstance(inhalt, str) or not inhalt.strip():
        logger.info("Mail: Modell %s, %.1f s — Antwort leer", modell, dauer)
        return {"ok": False, "grund": "Die Antwort des Modells war leer.", "konten": gesammelt}
    usage = antwort.get("usage") if isinstance(antwort, dict) else None
    kosten = usage.get("cost") if isinstance(usage, dict) else None
    kosten = float(kosten) if isinstance(kosten, (int, float)) and not isinstance(kosten, bool) else None
    logger.info("Mail: Modell %s, %.1f s, %d Mails, Kosten %s", modell, dauer, anzahl,
                "unbekannt" if kosten is None else f"{kosten:.6f} USD")
    return {"ok": True, "text": inhalt.strip(), "konten": gesammelt, "anzahl": anzahl,
            "modell": modell, "kosten_usd": kosten}


# ── Eine Mail vollständig lesen (11.12.2026, Befund Sebastian) ──────────────

def _html_zu_text(roh: str) -> str:
    """Grobe HTML->Text-Umwandlung (ohne Fremdpaket): Blöcke zu Umbrüchen."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", roh)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|table)\s*>", "\n", text)
    text = re.sub(r"(?i)<li\b[^>]*>", "- ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return html_modul.unescape(text)


def _text_saeubern(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(zeile.rstrip() for zeile in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _teil_text(teil: Any) -> str:
    """Textinhalt eines MIME-Teils (dekodiert, Charset des Teils)."""
    try:
        roh = teil.get_payload(decode=True)
    except Exception:  # noqa: BLE001 – kaputter Teil kostet nie den Aufruf
        roh = None
    if not isinstance(roh, bytes):
        payload = teil.get_payload()
        return payload if isinstance(payload, str) else ""
    kodierung = teil.get_content_charset() or "utf-8"
    try:
        return roh.decode(kodierung, errors="replace")
    except LookupError:
        return roh.decode("utf-8", errors="replace")


def _volltext_aus_rohdaten(roh: bytes) -> Dict[str, Any]:
    """Volltext + Anhangsnamen aus den kompletten Rohdaten einer Mail."""
    nachricht = email.message_from_bytes(roh or b"")
    text_teile: List[str] = []
    html_teile: List[str] = []
    anhaenge: List[str] = []
    for teil in nachricht.walk():
        if teil.is_multipart():
            continue
        disposition = str(teil.get("Content-Disposition") or "").lower()
        dateiname = teil.get_filename()
        if dateiname or "attachment" in disposition:
            if dateiname:
                anhaenge.append(_kopf_entschluesseln(dateiname)[:120])
            continue
        art = (teil.get_content_type() or "").lower()
        if art == "text/plain":
            text_teile.append(_teil_text(teil))
        elif art == "text/html":
            html_teile.append(_teil_text(teil))
    inhalt = "\n\n".join(t for t in text_teile if t.strip())
    if not inhalt and html_teile:
        inhalt = _html_zu_text("\n".join(html_teile))
    return {"text": _text_saeubern(inhalt), "anhaenge": anhaenge}


def _volltext_holen(verbindung: Any, kennung: bytes) -> Optional[Dict[str, Any]]:
    """Die KOMPLETTE Mail einer Kennung — ausdrücklich BODY.PEEK (bleibt ungelesen)."""
    roh = verbindung.fetch(kennung, "(BODY.PEEK[])")
    if not roh or roh[0] != "OK" or not roh[1]:
        return None
    stueck = roh[1][0]
    if not isinstance(stueck, tuple) or len(stueck) < 2 or not isinstance(stueck[1], bytes):
        return None
    return _volltext_aus_rohdaten(stueck[1])


def _zeitwert(kopf: Dict[str, str]) -> float:
    """Sortierzeit aus dem Datums-Kopf — 0 bei Unlesbarkeit."""
    try:
        zeit = parsedate_to_datetime(str(kopf.get("datum") or ""))
        return zeit.timestamp()
    except (TypeError, ValueError):
        return 0.0


def mail_lesen(*, konto_name: Optional[str] = None, stichwort: Optional[str] = None,
               nr: int = 1, max_zeichen: int = MAX_VOLL_ZEICHEN,
               konten: Optional[List[Dict[str, Any]]] = None,
               verbinder: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """EINE Mail vollständig lesen (jüngste zuerst, optional gefiltert).

    Auswahl: ``stichwort`` filtert über Betreff/Absender/Adresse (ohne
    Groß/Klein), ``nr`` wählt die n-te der jüngsten Treffer (Standard 1 =
    jüngste). Es wird nur gelesen: ``BODY.PEEK``, nichts wird als gelesen
    markiert, nichts gespeichert.
    """
    konten = konten if konten is not None else konten_laden()
    if not konten:
        return {"ok": False, "fehler": ("E-Mail ist noch nicht eingerichtet — die "
                                        f"Zugangsdatei fehlt ({konten_pfad()}).")}
    if konto_name:
        gewuenscht = str(konto_name).strip().casefold()
        konten = [k for k in konten if str(k.get("name", "")).casefold() == gewuenscht]
        if not konten:
            return {"ok": False, "fehler": f"Kein E-Mail-Konto namens ‚{konto_name}' eingerichtet."}
    suchbegriff = (stichwort or "").strip().casefold()
    gesucht = max(1, int(nr or 1))
    grenze = max(500, min(int(max_zeichen or MAX_VOLL_ZEICHEN), 20000))

    kandidaten: List[Dict[str, Any]] = []
    fehler: List[str] = []
    for konto in konten:
        verbindung = _verbinden(konto, verbinder)
        if verbindung is None:
            fehler.append(f"{konto['name']}: nicht erreichbar")
            continue
        try:
            verbindung.select("INBOX")
            alle = _kennungen(verbindung.search(None, "ALL"))
            for kennung in alle[-MAX_LESEN_JE_KONTO:]:
                kopf = _kopf_holen(verbindung, kennung)
                if not kopf:
                    continue
                if suchbegriff:
                    heu = " ".join((kopf.get("betreff") or "", kopf.get("absender") or "",
                                    kopf.get("adresse") or "")).casefold()
                    if suchbegriff not in heu:
                        continue
                kandidaten.append({"konto": konto["name"], "kennung": kennung, "kopf": kopf})
        except Exception as e:  # noqa: BLE001 – ehrlich, ohne Klartext der Ausnahme
            logger.warning("Mail-Lesen: Lesefehler bei %s (%s)", konto["name"], type(e).__name__)
            fehler.append(f"{konto['name']}: beim Lesen ist etwas schiefgegangen")
        finally:
            _schliessen(verbindung)

    if not kandidaten:
        grund = "Keine passende Mail gefunden" if suchbegriff else "Keine Mail im Postfach gefunden"
        if fehler:
            grund += " (" + "; ".join(fehler) + ")"
        return {"ok": False, "fehler": grund + "."}
    kandidaten.sort(key=lambda k: _zeitwert(k["kopf"]), reverse=True)  # jüngste zuerst
    if gesucht > len(kandidaten):
        return {"ok": False, "fehler": (f"Nur {len(kandidaten)} passende Mails gefunden — "
                                        f"Nummer {gesucht} gibt es nicht.")}
    ziel = kandidaten[gesucht - 1]

    ziel_konto = next((k for k in konten if k["name"] == ziel["konto"]), None)
    if ziel_konto is None:
        return {"ok": False, "fehler": "Das Konto zur gefundenen Mail ist nicht mehr eingerichtet."}
    verbindung = _verbinden(ziel_konto, verbinder)
    if verbindung is None:
        return {"ok": False, "fehler": f"{ziel_konto['name']}: nicht erreichbar (zweiter Zugriff)."}
    try:
        verbindung.select("INBOX")
        voll = _volltext_holen(verbindung, ziel["kennung"])
    finally:
        _schliessen(verbindung)
    if voll is None:
        return {"ok": False, "fehler": "Die Mail ließ sich nicht vollständig laden."}

    text = str(voll["text"] or "")
    gekuerzt = len(text) > grenze
    return {
        "ok": True,
        "mail": {
            "konto": ziel["konto"],
            "absender": ziel["kopf"].get("absender", ""),
            "adresse": ziel["kopf"].get("adresse", ""),
            "betreff": ziel["kopf"].get("betreff", ""),
            "datum": ziel["kopf"].get("datum", ""),
            "text": text[:grenze],
            "gekuerzt": gekuerzt,
            "anhaenge": list(voll["anhaenge"]),
            "anzahl_treffer": len(kandidaten),
            "position": gesucht,
        },
    }


def mail_lesen_text(daten: Dict[str, Any]) -> str:
    """Deutscher Chat-Text zu einem ``mail_lesen``-Ergebnis."""
    if not daten.get("ok"):
        return f"E-Mail lesen: {daten.get('fehler') or 'unbekannter Fehler'}"
    m = daten.get("mail") or {}
    kopf = [f"📧 {m.get('betreff') or '(ohne Betreff)'}",
            f"Von: {m.get('absender') or m.get('adresse') or '?'} am {m.get('datum') or '?'} "
            f"({m.get('konto')})"]
    if m.get("anhaenge"):
        kopf.append("Anhänge: " + ", ".join(m["anhaenge"]))
    if m.get("anzahl_treffer", 1) > 1:
        kopf.append(f"(Treffer {m.get('position')} von {m.get('anzahl_treffer')}, jüngste zuerst)")
    inhalt = str(m.get("text") or "").strip() or "(Die Mail hat keinen lesbaren Textinhalt.)"
    if m.get("gekuerzt"):
        inhalt += "\n\n… (Text gekürzt — Mail ist länger.)"
    return "\n".join(kopf) + "\n\n" + inhalt
