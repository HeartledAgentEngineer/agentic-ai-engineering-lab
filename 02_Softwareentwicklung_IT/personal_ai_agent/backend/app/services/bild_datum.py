"""Aufnahmedatum je Bild: lesen, korrigieren und als Stapel übertragen (Paket 5, 08.11.2026).

Sebastians Problemstellung: Manche Kameras hatten verstellte Datumsangaben
(z. B. alles auf 2002 statt 2012). Damit er das Aufnahmedatum sehen und
korrigieren kann, gilt hier dieselbe ehrliche Ordnung wie bei den Geschichten:

* **Der Bestand bleibt unangetastet.** ``life_archive.db`` (Tabelle ``photos``,
  Spalten ``jahr``/``monat``/``tag``/``aufnahme_zeit``) wird nur lesend gelesen.
* **Korrekturen sind anhängend** in ``bild_datum_korrektur.jsonl`` neben
  ``ereignisse.jsonl`` (je ``fileid`` gewinnt die neueste Zeile; eine leere
  ``datum``-Zeile hebt die Korrektur wieder auf). Jede Zeile trägt ``vorher`` —
  der Rückweg bleibt nachvollziehbar.
* **Priorität:** App-Korrektur > Bestand > kein Datum. Die Uhrzeit kommt, wenn
  ein volles Datum (Tag) vorliegt, aus dem Bestand — die Korrektur ändert nur
  das Datum, nie die Uhrzeit.
* **Stapel-Übertrag auf einen Anlass:** ``basis`` setzt ein gewähltes Datum auf
  alle Bilder; ``jahr`` verschiebt nur das Jahr (Referenzjahr = häufigstes Jahr
  der Bilder), Tag/Monat/Uhrzeit und damit die Abstände bleiben erhalten
  (29.02. wird bei Bedarf zum 28.02.).

Alle Funktionen sind rein lesend bzw. nur anhängend; keine wirft bei fehlenden
Dateien (nur :class:`BildDatumFehler` bei ungültigen Eingaben — deutscher Text).
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from collections import Counter
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

KORREKTUR_DATEINAME = "bild_datum_korrektur.jsonl"

_MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni",
           "Juli", "August", "September", "Oktober", "November", "Dezember")

_DATUM_MUSTER = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
# Kein ``\b``: in ``2011-07-15T14:30:00`` steht zwischen ``T`` und ``1`` keine
# Wortgrenze — das alte Muster fand die Uhrzeit dort nie.
_UHRZEIT_MUSTER = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")


class BildDatumFehler(ValueError):
    """Eine Eingabe verletzt eine Regel — deutscher Klartext im Text."""


# ── Pfade (neben ``ereignisse.jsonl``; Tests leiten sie mit um) ──────────────

def korrektur_pfad() -> str:
    """``bild_datum_korrektur.jsonl`` neben ``ereignisse.jsonl`` (``ERZAEHL_BILD_DATUM_PFAD`` übersteuert)."""
    ueber = os.environ.get("ERZAEHL_BILD_DATUM_PFAD")
    if ueber and ueber.strip():
        return ueber.strip()
    from app.services import erzaehl_service
    return os.path.join(os.path.dirname(erzaehl_service.ereignisse_pfad()), KORREKTUR_DATEINAME)


def _jetzt_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _als_zahl(wert: Any) -> Optional[int]:
    if isinstance(wert, bool):
        return None
    if isinstance(wert, int):
        return wert
    if isinstance(wert, str) and wert.strip().lstrip("-").isdigit():
        return int(wert.strip())
    return None


# ── Bestand lesen (nur lesend, nie ein Wurf) ────────────────────────────────

def _datum_aus(jahr: Any, monat: Any, tag: Any) -> Optional[str]:
    """``JJJJ[-MM[-TT]]`` aus den Bestands-Spalten; ``None`` ohne verwertbares Jahr."""
    j = _als_zahl(jahr)
    if j is None or not (1000 <= j <= 9999):
        return None
    m = _als_zahl(monat)
    if m is None or not (1 <= m <= 12):
        return f"{j:04d}"
    t = _als_zahl(tag)
    if t is None:
        return f"{j:04d}-{m:02d}"
    try:
        date(j, m, t)
    except ValueError:
        return f"{j:04d}-{m:02d}"
    return f"{j:04d}-{m:02d}-{t:02d}"


def _uhrzeit_aus(wert: Any) -> Optional[str]:
    """``HH:MM`` aus einem Zeitfeld (z. B. ``2011-07-15T14:30:00``); sonst ``None``."""
    if not isinstance(wert, str):
        return None
    treffer = _UHRZEIT_MUSTER.search(wert)
    if not treffer:
        return None
    std, minu = int(treffer.group(1)), int(treffer.group(2))
    if 0 <= std <= 23 and 0 <= minu <= 59:
        return f"{std:02d}:{minu:02d}"
    return None


def _bestand_lesen(pfad: str) -> Dict[int, Dict[str, Any]]:
    """``{fileid: {"datum", "uhrzeit"}}`` aus ``life_archive.db``. **Wirft nie.**"""
    ergebnis: Dict[int, Dict[str, Any]] = {}
    try:
        with sqlite3.connect(f"file:{pfad}?mode=ro", uri=True) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT fileid, jahr, monat, tag, aufnahme_zeit FROM photos")
            for fid, jahr, monat, tag, zeit in cursor.fetchall():
                f = _als_zahl(fid)
                if f is None:
                    continue
                datum = _datum_aus(jahr, monat, tag)
                if datum is None and isinstance(zeit, str):
                    treffer = re.match(r"^\s*(\d{4}-\d{2}-\d{2})", zeit)
                    if treffer:
                        datum = treffer.group(1)
                if datum is None:
                    continue
                ergebnis[f] = {"datum": datum, "uhrzeit": _uhrzeit_aus(zeit)}
    except Exception as e:  # noqa: BLE001 – fehlende Datei = leerer Bestand
        logger.warning("Bestand-Aufnahmedaten nicht lesbar (%s): %s", pfad, e)
    return ergebnis


# ── Korrektur-Datei (anhängend; neueste Zeile je fileid gewinnt) ────────────

def _korrekturen_lesen(pfad: str) -> Dict[int, Dict[str, Any]]:
    """``{fileid: {"datum"}}`` — leere ``datum``-Zeile hebt eine Korrektur auf. **Wirft nie.**"""
    if not os.path.isfile(pfad):
        return {}
    ergebnis: Dict[int, Dict[str, Any]] = {}
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            for roh in datei:
                try:
                    eintrag = json.loads(roh)
                except ValueError:
                    continue
                if not isinstance(eintrag, dict):
                    continue
                fid = _als_zahl(eintrag.get("fileid"))
                if fid is None:
                    continue
                datum = eintrag.get("datum")
                if isinstance(datum, str) and datum.strip():
                    ergebnis[fid] = {"datum": datum.strip()}
                else:
                    ergebnis.pop(fid, None)
    except OSError as e:
        logger.warning("Bild-Datum-Korrekturen nicht lesbar (%s): %s", pfad, e)
        return {}
    return ergebnis


# ── Zwischenspeicher (nur neu lesen, wenn die Datei sich geändert hat) ──────

_BESTAND_SPEICHER: Dict[str, Tuple[Tuple[float, int], Dict[int, Dict[str, Any]]]] = {}
_KORREKTUR_SPEICHER: Dict[str, Tuple[Tuple[float, int], Dict[int, Dict[str, Any]]]] = {}


def _mit_speicher(speicher, pfad_getter, lesen):
    try:
        pfad = pfad_getter()
    except Exception:  # noqa: BLE001 – kaputte Umleitung = kein Bestand
        return {}
    try:
        stand = os.stat(pfad)
        schluessel = (stand.st_mtime, stand.st_size)
    except OSError:
        speicher.pop(pfad, None)
        return {}
    treffer = speicher.get(pfad)
    if treffer and treffer[0] == schluessel:
        return treffer[1]
    daten = lesen(pfad)
    speicher[pfad] = (schluessel, daten)
    return daten


def _bestand_alle() -> Dict[int, Dict[str, Any]]:
    from app.services import erzaehl_service
    return _mit_speicher(_BESTAND_SPEICHER, erzaehl_service.life_archive_pfad, _bestand_lesen)


def _korrekturen_alle() -> Dict[int, Dict[str, Any]]:
    return _mit_speicher(_KORREKTUR_SPEICHER, korrektur_pfad, _korrekturen_lesen)


# ── Anzeige ─────────────────────────────────────────────────────────────────

def _lesbar(datum: str, uhrzeit: Optional[str]) -> str:
    """``2012-07-15`` + ``14:30`` → ``15. Juli 2012, 14:30 Uhr``; ohne Tag/Monat entsprechend kürzer."""
    teile = datum.split("-")
    if len(teile) == 3:
        text = f"{int(teile[2])}. {_MONATE[int(teile[1]) - 1]} {teile[0]}"
        if uhrzeit:
            text += f", {uhrzeit} Uhr"
        return text
    if len(teile) == 2:
        return f"{_MONATE[int(teile[1]) - 1]} {teile[0]}"
    return f"im Jahr {datum}"


# ── Lesen (Priorität: App-Korrektur > Bestand) ──────────────────────────────

def datum_fuer(fileid: Any) -> Optional[Dict[str, Any]]:
    """Aufnahmedatum eines Bildes oder ``None``.

    ``{"fileid", "datum", "uhrzeit", "quelle" ("app"|"bestand"), "lesbar"}`` —
    die Uhrzeit kommt bei vollem Datum aus dem Bestand (Korrekturen ändern sie nie).
    """
    fid = _als_zahl(fileid)
    if fid is None:
        return None
    korrektur = _korrekturen_alle().get(fid)
    bestand = _bestand_alle().get(fid)
    if korrektur:
        datum, quelle = korrektur["datum"], "app"
    elif bestand:
        datum, quelle = bestand["datum"], "bestand"
    else:
        return None
    uhrzeit = bestand.get("uhrzeit") if (bestand and len(datum) == 10) else None
    return {"fileid": fid, "datum": datum, "uhrzeit": uhrzeit, "quelle": quelle,
            "lesbar": _lesbar(datum, uhrzeit)}


# ── Eingabe-Prüfung ─────────────────────────────────────────────────────────

def _pruefe_datum(wert: Any) -> str:
    """Prüft ``JJJJ`` / ``JJJJ-MM`` / ``JJJJ-MM-TT``; leerer Text = Korrektur aufheben."""
    if wert is None or isinstance(wert, bool):
        raise BildDatumFehler("Es wurde kein Datum angegeben.")
    text = str(wert).strip()
    if not text:
        return ""
    treffer = _DATUM_MUSTER.match(text)
    if not treffer:
        raise BildDatumFehler("Das Datum muss die Form JJJJ, JJJJ-MM oder JJJJ-MM-TT haben.")
    jahr = int(treffer.group(1))
    if not (1000 <= jahr <= 9999):
        raise BildDatumFehler("Das Jahr muss vierstellig sein.")
    monat_roh, tag_roh = treffer.group(2), treffer.group(3)
    if monat_roh is not None and not (1 <= int(monat_roh) <= 12):
        raise BildDatumFehler("Der Monat muss zwischen 01 und 12 liegen.")
    if tag_roh is not None:
        try:
            date(jahr, int(monat_roh), int(tag_roh))
        except ValueError:
            raise BildDatumFehler(
                f"Diesen Tag gibt es nicht: {tag_roh}.{monat_roh}.{jahr}."
            )
    return text


# ── Schreiben (nur anhängend) ───────────────────────────────────────────────

def _korrektur_schreiben(fid: int, datum_wert: str) -> None:
    """Genau eine Zeile anhängen (``vorher`` = bisher wirksames Datum, für den Rückweg)."""
    stand_vorher = datum_fuer(fid)
    zeile = {"fileid": fid, "datum": datum_wert,
             "vorher": stand_vorher["datum"] if stand_vorher else "",
             "zeit": _jetzt_iso()}
    pfad = korrektur_pfad()
    ordner = os.path.dirname(pfad)
    if ordner:
        os.makedirs(ordner, exist_ok=True)
    with open(pfad, "a", encoding="utf-8") as datei:
        datei.write(json.dumps(zeile, ensure_ascii=False) + "\n")
        datei.flush()
        os.fsync(datei.fileno())
    _KORREKTUR_SPEICHER.pop(pfad, None)


def datum_setzen(fileid: Any, datum: Any) -> Dict[str, Any]:
    """Datum eines Bildes korrigieren (leerer Text hebt die Korrektur auf).

    Wirft :class:`BildDatumFehler` bei ungültiger Eingabe. Antwort:
    ``{"ok": True, "fileid", "stand": <datum_fuer> | None}``.
    """
    fid = _als_zahl(fileid)
    if fid is None:
        raise BildDatumFehler("Bild-Kennung fehlt.")
    wert = _pruefe_datum(datum)
    _korrektur_schreiben(fid, wert)
    return {"ok": True, "fileid": fid, "stand": datum_fuer(fid)}


# ── Stapel-Übertrag auf einen Anlass ────────────────────────────────────────

def _jahr_verschieben(datum: str, delta: int) -> str:
    """Jahr um ``delta`` verschieben; Monat/Tag/Uhrzeit bleiben (29.02. → 28.02. bei Bedarf)."""
    jahr = int(datum[:4]) + delta
    if len(datum) == 4:
        return f"{jahr:04d}"
    monat = int(datum[5:7])
    if len(datum) == 7:
        return f"{jahr:04d}-{monat:02d}"
    tag = int(datum[8:10])
    if monat == 2 and tag == 29:
        try:
            date(jahr, 2, 29)
        except ValueError:
            tag = 28
    return f"{jahr:04d}-{monat:02d}-{tag:02d}"


def anlass_datum_uebertragen(kennung: str, modus: str, datum: Any = None,
                             zieljahr: Any = None) -> Dict[str, Any]:
    """Aufnahmedatum auf alle Bilder eines Anlasses übertragen.

    ``modus="basis"``: alle Bilder erhalten ``datum`` (Uhrzeit bleibt je Bild).
    ``modus="jahr"``: Jahresverschiebung auf ``zieljahr`` — Referenzjahr ist das
    häufigste Jahr der Bilder des Anlasses; Bilder ohne Datum bleiben unverändert
    und werden als ``ohne_datum`` gezählt. Wirft :class:`BildDatumFehler` bei
    ungültiger Eingabe oder unbekanntem Anlass.
    """
    from app.services import erzaehl_service

    ek = kennung.strip() if isinstance(kennung, str) else ""
    if not ek:
        raise BildDatumFehler("Ereignis-Kennung fehlt.")
    detail = erzaehl_service.ereignis_detail(ek)
    if detail is None:
        raise BildDatumFehler(f"Ereignis '{ek}' existiert nicht.")
    fileids = [f for f in (_als_zahl(x) for x in (detail.get("datei_kennungen") or [])) if f is not None]

    modus_wert = str(modus).strip().lower() if modus is not None else ""
    if modus_wert == "basis":
        wert = _pruefe_datum(datum)
        if not wert:
            raise BildDatumFehler("Für den Stapel-Übertrag fehlt das Datum (JJJJ, JJJJ-MM oder JJJJ-MM-TT).")
        for fid in fileids:
            _korrektur_schreiben(fid, wert)
        return {"ok": True, "modus": "basis", "datum": wert, "anzahl": len(fileids),
                "geaendert": len(fileids), "ohne_datum": 0,
                "referenzjahr": None, "delta": None}

    if modus_wert == "jahr":
        ziel = _als_zahl(zieljahr)
        if ziel is None or not (1000 <= ziel <= 9999):
            raise BildDatumFehler("Für die Jahresverschiebung fehlt das Zieljahr.")
        staende: List[Tuple[int, Dict[str, Any]]] = []
        ohne = 0
        for fid in fileids:
            stand = datum_fuer(fid)
            if stand is None:
                ohne += 1
            else:
                staende.append((fid, stand))
        if not staende:
            raise BildDatumFehler(
                "Kein Bild dieses Anlasses hat ein Datum — die Jahresverschiebung ist nicht möglich."
            )
        zaehler = Counter(int(str(stand["datum"])[:4]) for _, stand in staende)
        hoechste = max(zaehler.values())
        referenz = min(jahr for jahr, anzahl in zaehler.items() if anzahl == hoechste)
        delta = ziel - referenz
        geaendert = 0
        for fid, stand in staende:
            neu = _jahr_verschieben(stand["datum"], delta)
            if neu != stand["datum"]:
                _korrektur_schreiben(fid, neu)
                geaendert += 1
        return {"ok": True, "modus": "jahr", "datum": None, "anzahl": len(fileids),
                "geaendert": geaendert, "ohne_datum": ohne,
                "referenzjahr": referenz, "delta": delta}

    raise BildDatumFehler(f"Unbekannter Modus '{modus}' (erlaubt: basis, jahr).")
