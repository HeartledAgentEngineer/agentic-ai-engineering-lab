"""Anlassgruppen (12.11.2026): mehrere Anlässe bündeln, nach Tagen ordnen.

Sebastians Wunsch: ‚die sollen alle in eine Anlassgruppe und darin nach Tagen
sortiert, sodass ich zum ganzen Anlass und zu jedem Tag Erinnerungen speichern
kann." (Plan .hermes/plans/2026-11-11-anlassgruppen-mit-tagen.md)

Gespeichert wird Handy-eigen als ``anlassgruppen.jsonl`` NEBEN den Geschichten
(gleicher Ordner wie ``anlass_umbenennung.jsonl``). **Append-only**: jede
Änderung ist eine neue Zeile, die neueste Fassung je ``gruppe_id`` gewinnt —
die vorige bleibt in der Datei (Rückweg zum PC, nichts wird überschrieben).
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services import erzaehl_service

logger = logging.getLogger(__name__)

DATEINAME = "anlassgruppen.jsonl"
TITEL_MAX_LAENGE = 120
TAG_TITEL_MAX_LAENGE = 80
TAG_NOTIZ_MAX_LAENGE = 500
GESCHICHTE_MAX_LAENGE = 12000
MAX_KENNUNGEN = 400
MAX_TAGE = 400


class GruppenFehler(ValueError):
    """Ungültige Eingabe — der Router macht daraus HTTP 400 mit deutschem Text."""


def gruppen_pfad() -> str:
    """``anlassgruppen.jsonl`` im Ordner der Geschichten (Tests leiten ihn mit um)."""
    return os.path.join(os.path.dirname(erzaehl_service.geschichten_pfad()), DATEINAME)


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _neue_gruppe_id() -> str:
    return "G-" + secrets.token_hex(6)


def _sauber(text: Any, max_laenge: int, feld: str) -> str:
    wert = " ".join(text.split()) if isinstance(text, str) else ""
    if len(wert) > max_laenge:
        raise GruppenFehler(
            f"{feld} ist zu lang ({len(wert)} Zeichen, erlaubt sind höchstens {max_laenge})."
        )
    return wert


def _sauber_mehrzeilig(text: Any, max_laenge: int, feld: str) -> str:
    """Bereinigt Freitext, erhält aber bewusste Absätze (z. B. Notizen/Geschichten)."""
    if not isinstance(text, str):
        return ""
    zeilen = [" ".join(z.split()) for z in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    wert = "\n".join(zeilen).strip()
    if len(wert) > max_laenge:
        raise GruppenFehler(
            f"{feld} ist zu lang ({len(wert)} Zeichen, erlaubt sind höchstens {max_laenge})."
        )
    return wert


def _titel_normalisieren(titel: str) -> str:
    """Normalisiert einen Titel für den Vergleich (z. B. 'Mallorca-Urlaub 2003' -> 'mallorcaurlaub2003')."""
    if not isinstance(titel, str):
        return ""
    return re.sub(r"[^a-z0-9]", "", titel.lower())


def _zeilen_lesen() -> List[Dict[str, Any]]:
    pfad = gruppen_pfad()
    if not os.path.isfile(pfad):
        return []
    zeilen: List[Dict[str, Any]] = []
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            for roh in datei:
                roh = roh.strip()
                if not roh:
                    continue
                try:
                    wert = json.loads(roh)
                except json.JSONDecodeError:
                    continue  # defekte Zeile überspringen, nie abstürzen
                if isinstance(wert, dict) and isinstance(wert.get("gruppe_id"), str):
                    zeilen.append(wert)
    except OSError as e:
        logger.warning("Anlassgruppen nicht lesbar (%s): %s", pfad, e)
    return zeilen


def _alias_karte() -> Dict[str, str]:
    """Mappt sekundäre aktive IDs namensgleicher Gruppen auf die kanonische ID.
    Aufgelöste Zeilen werden nicht aliasiert (kein Überschreiben lebender Gruppen).
    """
    neueste: Dict[str, Dict[str, Any]] = {}
    for zeile in _zeilen_lesen():
        neueste[zeile["gruppe_id"]] = zeile
    aktive = [g for g in neueste.values() if g.get("aufgeloest") is not True]

    titel_map: Dict[str, List[Dict[str, Any]]] = {}
    for g in aktive:
        norm = _titel_normalisieren(g.get("titel", ""))
        if norm:
            titel_map.setdefault(norm, []).append(g)

    alias: Dict[str, str] = {}
    for norm, elemente in titel_map.items():
        if len(elemente) > 1:
            kanonisch = max(elemente, key=lambda x: str(x.get("zeit", "")))
            k_id = kanonisch["gruppe_id"]
            for el in elemente:
                if el["gruppe_id"] != k_id:
                    alias[el["gruppe_id"]] = k_id
    return alias


def _kanonische_id(gruppe_id: str) -> str:
    """Gibt die kanonische ID zurück, falls ein Alias existiert, sonst die ID selbst."""
    return _alias_karte().get(gruppe_id, gruppe_id)


def gruppen_laden() -> List[Dict[str, Any]]:
    """Alle Gruppen — je ``gruppe_id`` die neueste Fassung (Reihenfolge: wie angelegt).
    Aktive Gruppen mit gleichem normalisierten Titel werden dedupliziert und
    unter der kanonischen ID zusammengeführt.

    Aufgelöste Oberanlässe (``aufgeloest: true``) bleiben in der Datei, tauchen
    aber nicht mehr in der Liste auf (15.11.2026).
    """
    neueste: Dict[str, Dict[str, Any]] = {}
    reihenfolge: List[str] = []
    for zeile in _zeilen_lesen():
        gid = zeile["gruppe_id"]
        if gid not in neueste:
            reihenfolge.append(gid)
        neueste[gid] = zeile
    aktive = [neueste[gid] for gid in reihenfolge if neueste[gid].get("aufgeloest") is not True]

    titel_map: Dict[str, List[Dict[str, Any]]] = {}
    titel_reihenfolge: List[str] = []
    for g in aktive:
        norm = _titel_normalisieren(g.get("titel", ""))
        if not norm:
            norm = g["gruppe_id"]
        if norm not in titel_map:
            titel_reihenfolge.append(norm)
            titel_map[norm] = []
        titel_map[norm].append(g)

    ergebnis: List[Dict[str, Any]] = []
    for norm in titel_reihenfolge:
        elemente = titel_map[norm]
        if len(elemente) == 1:
            ergebnis.append(elemente[0])
            continue
        # Kanonische Gruppe = neueste nach zeit/Dateiposition
        kanonisch = max(elemente, key=lambda x: str(x.get("zeit", "")))
        alle_kennungen: List[str] = []
        for el in elemente:
            for k in el.get("kennungen", []):
                if k not in alle_kennungen:
                    alle_kennungen.append(k)
        alle_tage: List[Dict[str, str]] = []
        gesehene_tage = set()
        for el in elemente:
            for t in el.get("tage", []):
                schluessel = (t.get("datum", ""), t.get("titel", ""))
                if schluessel not in gesehene_tage:
                    gesehene_tage.add(schluessel)
                    alle_tage.append(t)
        notiz = kanonisch.get("notiz", "")
        if not notiz:
            for el in reversed(elemente):
                if el.get("notiz"):
                    notiz = el["notiz"]
                    break
        geschichte = kanonisch.get("geschichte", "")
        geschichte_persp = kanonisch.get("geschichte_perspektive", "")
        geschichte_zeit = kanonisch.get("geschichte_zeit", "")
        if not geschichte:
            for el in reversed(elemente):
                if el.get("geschichte"):
                    geschichte = el["geschichte"]
                    geschichte_persp = el.get("geschichte_perspektive", "")
                    geschichte_zeit = el.get("geschichte_zeit", "")
                    break
        zusammen: Dict[str, Any] = {
            "gruppe_id": kanonisch["gruppe_id"],
            "titel": kanonisch.get("titel", ""),
            "kennungen": alle_kennungen,
            "tage": _tage_saeubern(alle_tage),
            "notiz": notiz,
            "geschichte": geschichte,
            "geschichte_perspektive": geschichte_persp,
            "geschichte_zeit": geschichte_zeit,
            "zeit": kanonisch.get("zeit", ""),
        }
        ergebnis.append(zusammen)
    return ergebnis


def gruppe_holen(gruppe_id: str) -> Optional[Dict[str, Any]]:
    """Liefert die aktuelle Fassung eines aktiven Oberanlasses (Alias-aufgelöst) oder ``None``."""
    raw_gid = str(gruppe_id or "").strip()
    if not raw_gid:
        return None
    kanonisch = _kanonische_id(raw_gid)
    for g in gruppen_laden():
        if g.get("gruppe_id") == kanonisch:
            return dict(g)
    return None


def _aktive_gruppe_fuer_titel(titel: str) -> Optional[Dict[str, Any]]:
    """Findet eine bereits aktive Gruppe anhand des normalisierten Titels."""
    norm = _titel_normalisieren(titel)
    if not norm:
        return None
    for g in gruppen_laden():
        if _titel_normalisieren(g.get("titel", "")) == norm:
            return g
    return None


def gruppe_aufloesen(gruppe_id: str) -> Dict[str, Any]:
    """Oberanlass auflösen (15.11.2026): neue Fassung mit ``aufgeloest: true`` —
    die Anlässe bleiben eigenständig erhalten, die vorige Fassung bleibt in der
    Datei (append-only). Auch sekundäre Zeilen namensgleicher Gruppen werden
    neutralisiert. Fehler sind deutsche Klartexte."""
    raw_gid = str(gruppe_id or "").strip()
    kanonische_id = _kanonische_id(raw_gid)
    bekannt = {g["gruppe_id"]: g for g in gruppen_laden()}
    if kanonische_id not in bekannt:
        return {"ok": False, "fehler": f"Gruppe '{raw_gid}' existiert nicht."}
    alt = bekannt[kanonische_id]
    alias_map = _alias_karte()
    sekundaere = [alt_id for alt_id, k in alias_map.items() if k == kanonische_id]

    zeile: Dict[str, Any] = {
        "gruppe_id": kanonische_id,
        "titel": alt.get("titel", ""),
        "kennungen": list(alt.get("kennungen", [])),
        "tage": list(alt.get("tage", [])),
        "notiz": alt.get("notiz", ""),
        "geschichte": alt.get("geschichte", ""),
        "geschichte_perspektive": alt.get("geschichte_perspektive", ""),
        "geschichte_zeit": alt.get("geschichte_zeit", ""),
        "zeit": _jetzt_iso(),
        "aufgeloest": True,
    }
    pfad = gruppen_pfad()
    ordner = os.path.dirname(pfad)
    if ordner:
        os.makedirs(ordner, exist_ok=True)
    with open(pfad, "a", encoding="utf-8") as datei:
        datei.write(json.dumps(zeile, ensure_ascii=False) + "\n")
        for alt_id in sekundaere:
            sek_zeile = {
                "gruppe_id": alt_id,
                "titel": alt.get("titel", ""),
                "kennungen": [],
                "tage": [],
                "notiz": "",
                "geschichte": "",
                "geschichte_perspektive": "",
                "geschichte_zeit": "",
                "zeit": _jetzt_iso(),
                "aufgeloest": True,
            }
            datei.write(json.dumps(sek_zeile, ensure_ascii=False) + "\n")
        datei.flush()
        os.fsync(datei.fileno())
    return {"ok": True, "gruppe": zeile}


def _tage_saeubern(tage: Any) -> List[Dict[str, str]]:
    if tage is None:
        return []
    if not isinstance(tage, list):
        raise GruppenFehler("Tage müssen eine Liste sein.")
    if len(tage) > MAX_TAGE:
        raise GruppenFehler(f"Zu viele Tage ({len(tage)}, erlaubt sind höchstens {MAX_TAGE}).")
    sauber: List[Dict[str, str]] = []
    for eintrag in tage:
        if not isinstance(eintrag, dict):
            raise GruppenFehler("Jeder Tag braucht ein Objekt mit ‚datum' und ‚titel'.")
        datum = eintrag.get("datum")
        datum = datum.strip() if isinstance(datum, str) else ""
        if datum and not (len(datum) == 10 and datum[4] == "-" and datum[7] == "-"):
            raise GruppenFehler("Tag-Datum bitte als JJJJ-MM-TT angeben (bekam " + str(datum)[:20] + ").")
        titel = _sauber(eintrag.get("titel"), TAG_TITEL_MAX_LAENGE, "Tag-Titel")
        # Erinnerung je Tag (15.11.2026, Sebastians Wunsch: „zu jedem Tag
        # Erinnerungen speichern") — eigene Notiz pro Tag, leer erlaubt.
        notiz = _sauber(eintrag.get("notiz"), TAG_NOTIZ_MAX_LAENGE, "Tag-Notiz")
        sauber.append({"datum": datum, "titel": titel, "notiz": notiz})
    sauber.sort(key=lambda t: (t["datum"] == "", t["datum"]))  # ohne Datum ans Ende
    return sauber


def _kennungen_saeubern(kennungen: Any) -> List[str]:
    if not isinstance(kennungen, list):
        raise GruppenFehler("Kennungen müssen eine Liste sein.")
    if len(kennungen) > MAX_KENNUNGEN:
        raise GruppenFehler(f"Zu viele Kennungen ({len(kennungen)}).")
    sauber: List[str] = []
    for wert in kennungen:
        text = wert.strip() if isinstance(wert, str) else ""
        if not text:
            continue
        if len(text) > 60:
            raise GruppenFehler("Eine Kennung ist zu lang.")
        if text not in sauber:
            sauber.append(text)
    return sauber


def gruppe_speichern(
    titel: Any,
    kennungen: Any,
    tage: Any = None,
    gruppe_id: Optional[str] = None,
    notiz: Any = None,
    geschichte: Any = None,
    geschichte_perspektive: Optional[str] = None,
    geschichte_zeit: Optional[str] = None,
) -> Dict[str, Any]:
    """Eine Gruppe anlegen (ohne ``gruppe_id``) oder ändern (mit). Append-only.

    Bei Aktualisierung bleiben ``notiz`` und ``geschichte`` erhalten, sofern der
    jeweilige Parameter ``None`` ist (explizites ``""`` leert bewusst).
    """
    titel_sauber = _sauber(titel, TITEL_MAX_LAENGE, "Titel")
    if not titel_sauber:
        raise GruppenFehler("Bitte einen Titel angeben (z. B. Urlaub 2003).")
    kinder = _kennungen_saeubern(kennungen)
    if not kinder:
        raise GruppenFehler("Bitte mindestens einen Anlass auswählen.")
    tage_sauber = _tage_saeubern(tage)

    raw_gid = gruppe_id.strip() if isinstance(gruppe_id, str) and gruppe_id.strip() else ""
    sekundaere_neutralisieren: List[str] = []

    if raw_gid:
        gid = _kanonische_id(raw_gid)
        if not gid.startswith("G-") or len(gid) > 40:
            raise GruppenFehler("Gruppen-Kennung ist ungültig.")
        bekannt = {g["gruppe_id"]: g for g in gruppen_laden()}
        if gid not in bekannt:
            raise GruppenFehler(f"Gruppe '{raw_gid}' existiert nicht.")
        alt = bekannt[gid]
        if notiz is None:
            notiz = alt.get("notiz", "")
        if geschichte is None:
            geschichte = alt.get("geschichte", "")
            if geschichte_perspektive is None:
                geschichte_perspektive = alt.get("geschichte_perspektive", "")
            if geschichte_zeit is None:
                geschichte_zeit = alt.get("geschichte_zeit", "")
        alias_map = _alias_karte()
        sekundaere_neutralisieren = [alt_id for alt_id, k in alias_map.items() if k == gid]
    else:
        bestehende = _aktive_gruppe_fuer_titel(titel_sauber)
        if bestehende:
            gid = bestehende["gruppe_id"]
            kinder = _kennungen_saeubern(list(bestehende.get("kennungen", [])) + kinder)
            if tage is None:
                tage_sauber = list(bestehende.get("tage", []))
            else:
                kombiniert = list(bestehende.get("tage", [])) + tage_sauber
                eindeutige_tage: List[Dict[str, str]] = []
                gesehene = set()
                for t in kombiniert:
                    schluessel = (t.get("datum", ""), t.get("titel", ""))
                    if schluessel not in gesehene:
                        gesehene.add(schluessel)
                        eindeutige_tage.append(t)
                tage_sauber = _tage_saeubern(eindeutige_tage)
            if notiz is None:
                notiz = bestehende.get("notiz", "")
            if geschichte is None:
                geschichte = bestehende.get("geschichte", "")
                if geschichte_perspektive is None:
                    geschichte_perspektive = bestehende.get("geschichte_perspektive", "")
                if geschichte_zeit is None:
                    geschichte_zeit = bestehende.get("geschichte_zeit", "")
            alias_map = _alias_karte()
            sekundaere_neutralisieren = [alt for alt, k in alias_map.items() if k == gid]
        else:
            gid = _neue_gruppe_id()

    geschichte_sauber = _sauber_mehrzeilig(geschichte, GESCHICHTE_MAX_LAENGE, "Anlassbeschreibung")
    perspektive_sauber = (
        "erzaehler"
        if str(geschichte_perspektive or "").lower().startswith("erz")
        else ("ich" if geschichte_sauber else "")
    )
    geschichte_zeit_sauber = (
        str(geschichte_zeit).strip()
        if isinstance(geschichte_zeit, str) and geschichte_zeit.strip()
        else (_jetzt_iso() if geschichte_sauber else "")
    )
    if not geschichte_sauber:
        perspektive_sauber = ""
        geschichte_zeit_sauber = ""

    zeile: Dict[str, Any] = {
        "gruppe_id": gid,
        "titel": titel_sauber,
        "kennungen": kinder,
        "tage": tage_sauber,
        "notiz": _sauber_mehrzeilig(notiz, 2000, "Notiz"),
        "geschichte": geschichte_sauber,
        "geschichte_perspektive": perspektive_sauber,
        "geschichte_zeit": geschichte_zeit_sauber,
        "zeit": _jetzt_iso(),
    }
    pfad = gruppen_pfad()
    ordner = os.path.dirname(pfad)
    if ordner:
        os.makedirs(ordner, exist_ok=True)
    with open(pfad, "a", encoding="utf-8") as datei:
        datei.write(json.dumps(zeile, ensure_ascii=False) + "\n")
        for alt_gid in sekundaere_neutralisieren:
            alt_zeile = {
                "gruppe_id": alt_gid,
                "titel": titel_sauber,
                "kennungen": [],
                "tage": [],
                "notiz": "",
                "geschichte": "",
                "geschichte_perspektive": "",
                "geschichte_zeit": "",
                "zeit": _jetzt_iso(),
                "aufgeloest": True,
            }
            datei.write(json.dumps(alt_zeile, ensure_ascii=False) + "\n")
        datei.flush()
        os.fsync(datei.fileno())
    return dict(zeile)


def gruppe_geschichte_speichern(
    gruppe_id: str,
    geschichte: str,
    perspektive: str = "ich",
) -> Dict[str, Any]:
    """Speichert die generierte Anlassbeschreibung eines Oberanlasses append-only."""
    g = gruppe_holen(gruppe_id)
    if g is None:
        raise GruppenFehler(f"Gruppe '{gruppe_id}' existiert nicht.")
    text_sauber = _sauber_mehrzeilig(geschichte, GESCHICHTE_MAX_LAENGE, "Anlassbeschreibung")
    if not text_sauber:
        raise GruppenFehler("Anlassbeschreibung darf nicht leer sein.")
    persp = "erzaehler" if str(perspektive or "").lower().startswith("erz") else "ich"
    return gruppe_speichern(
        titel=g.get("titel", ""),
        kennungen=list(g.get("kennungen", [])),
        tage=list(g.get("tage", [])),
        gruppe_id=g["gruppe_id"],
        notiz=g.get("notiz", ""),
        geschichte=text_sauber,
        geschichte_perspektive=persp,
        geschichte_zeit=_jetzt_iso(),
    )


def gruppen_liste() -> List[Dict[str, Any]]:
    """Die Gruppen für die App — mit Kind-Anzahl, Tage-Liste und Anlassbeschreibung."""
    return [
        {
            "gruppe_id": g["gruppe_id"],
            "titel": g.get("titel", ""),
            "kennungen": list(g.get("kennungen", [])),
            "anzahl": len(g.get("kennungen", [])),
            "tage": list(g.get("tage", [])),
            "notiz": g.get("notiz", ""),
            "geschichte": g.get("geschichte", ""),
            "geschichte_perspektive": g.get("geschichte_perspektive", ""),
            "geschichte_zeit": g.get("geschichte_zeit", ""),
            "zeit": g.get("zeit", ""),
        }
        for g in gruppen_laden()
    ]
