"""Alltagsprotokoll S1: Speicher (03.11.2026).

Append-only JSONL wie ``erzaehl_service``: Jede Änderung ist eine neue Zeile.
Korrektur = neue Zeile mit ``ersetzt`` (Kennung des Vorgängers); Löschen = Zeile
``{"loeschen": id}``, die den Eintrag samt Vorgängern ausblendet. Kaputte Zeilen
werden übersprungen.

Arten:
  * ``stunde``      — ein Stundenbereich (Stimmung, Anspannung, Aktivität …; Slice 1)
  * ``schlaf``      — Schlaf-Ereignis per Knopf (schlafen / aufwachen / wach_liegen / wieder_schlafen)
  * ``schlafnacht`` — eine Schlafsitzung von der Uhr (Health Connect), idempotent je
                      ``quelle_kennung``; die Uhr darf eine Nacht nachträglich ändern.

Echte Einträge liegen nur auf dem Gerät (``~/alltagsprotokoll/eintraege.jsonl``,
übersteuerbar mit ``ALLTAGSPROTOKOLL_PFAD``). **Wirft nie** — Fehler als ``{"ok": False, "fehler"}``.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

ORDNER = "alltagsprotokoll"
DATEINAME = "eintraege.jsonl"

ARTEN = ("stunde", "schlaf", "schlafnacht")
SCHLAF_EREIGNISSE = ("schlafen", "aufwachen", "wach_liegen", "wieder_schlafen")
# Health-Connect-Stufen, auf deutsche Namen gebracht (Kotlin schickt schon diese Namen).
SCHLAF_STUFEN = ("wach", "leicht", "tief", "rem", "schlafend", "aus_dem_bett", "unbekannt")
MAX_NACHT = timedelta(hours=24)
NICKERCHEN_MAX_MIN = 180
NICKERCHEN_STUNDEN = range(9, 20)


def ist_nickerchen(beginn: datetime, ende: datetime) -> bool:
    """Nickerchen: beginnt tagsüber (9–19 Uhr) und ist kürzer als 3 Stunden (180 min)."""
    dauer_min = int(round((ende - beginn).total_seconds() / 60)) if ende > beginn else 0
    return beginn.hour in NICKERCHEN_STUNDEN and dauer_min < NICKERCHEN_MAX_MIN

# Felder, die ein Eintrag tragen darf (alles andere fällt weg).
FELDER_STUNDE = ("von", "bis", "stimmung", "anspannung", "gefuehle", "vorherrschend",
                 "aktivitaet", "essen", "essen_zeit", "kalorien", "originalworte", "quelle", "explizite_zeit")
FELDER_SCHLAF = ("zeit", "ereignis", "quelle", "originalworte")

_SPERRE = threading.RLock()


def speicher_pfad() -> str:
    ueber = os.environ.get("ALLTAGSPROTOKOLL_PFAD")
    if ueber and ueber.strip():
        return ueber.strip()
    return os.path.join(os.path.expanduser("~"), ORDNER, DATEINAME)


def _jetzt() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def zeit_lesen(wert: Any) -> Optional[datetime]:
    """ISO-Zeit mit Zeitzone lesen (``Z`` erlaubt); ohne Zone gilt die lokale. Sonst ``None``."""
    if not isinstance(wert, str) or not wert.strip():
        return None
    roh = wert.strip()
    if roh.endswith("Z"):
        roh = roh[:-1] + "+00:00"
    try:
        zeit = datetime.fromisoformat(roh)
    except ValueError:
        return None
    if zeit.tzinfo is None:
        zeit = zeit.astimezone()
    return zeit


# ── Datei ────────────────────────────────────────────────────────────────

def _zeilen_lesen() -> List[Dict[str, Any]]:
    pfad = speicher_pfad()
    if not os.path.isfile(pfad):
        return []
    zeilen: List[Dict[str, Any]] = []
    try:
        with open(pfad, "r", encoding="utf-8", errors="ignore") as datei:
            for zeile in datei:
                try:
                    obj = json.loads(zeile)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    zeilen.append(obj)
    except OSError as e:
        logger.warning("Alltagsprotokoll nicht lesbar: %s", type(e).__name__)
    return zeilen


def _anhaengen(zeilen: List[Dict[str, Any]]) -> None:
    pfad = speicher_pfad()
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    with open(pfad, "a", encoding="utf-8") as datei:
        for z in zeilen:
            datei.write(json.dumps(z, ensure_ascii=False) + "\n")
        datei.flush()
        os.fsync(datei.fileno())


def _aktuelle(zeilen: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Nur die gültigen, neuesten Fassungen (ohne ersetzte und gelöschte)."""
    nach_id: Dict[str, Dict[str, Any]] = {}
    ersetzt_von: Dict[str, str] = {}
    geloescht: set = set()
    for z in zeilen:
        if "loeschen" in z:
            geloescht.add(str(z.get("loeschen")))
            continue
        kennung = z.get("id")
        if not isinstance(kennung, str) or z.get("art") not in ARTEN:
            continue
        nach_id[kennung] = z
        if isinstance(z.get("ersetzt"), str):
            ersetzt_von[z["ersetzt"]] = kennung

    # Löschen trifft den Eintrag samt seiner Vorgänger und Nachfolger (ganze Kette).
    def kette(kennung: str) -> List[str]:
        glieder, k = [kennung], kennung
        while k in nach_id and isinstance(nach_id[k].get("ersetzt"), str):
            k = nach_id[k]["ersetzt"]
            glieder.append(k)
        k = kennung
        while k in ersetzt_von:
            k = ersetzt_von[k]
            glieder.append(k)
        return glieder

    tot: set = set()
    for k in geloescht:
        tot.update(kette(k))
    return [z for k, z in nach_id.items() if k not in ersetzt_von and k not in tot]


def _sortzeit(e: Dict[str, Any]) -> str:
    return str(e.get("ende") or e.get("bis") or e.get("zeit") or e.get("erfasst_um") or "")


def eintraege(art: Optional[str] = None, von: Optional[str] = None,
              bis: Optional[str] = None) -> List[Dict[str, Any]]:
    """Aktuelle Einträge, zeitlich sortiert. ``von``/``bis`` (JJJJ-MM-TT, inklusiv) gegen das Ende."""
    with _SPERRE:
        aktuell = _aktuelle(_zeilen_lesen())
    if art:
        aktuell = [e for e in aktuell if e.get("art") == art]
    if von or bis:
        gefiltert = []
        for e in aktuell:
            zeit = zeit_lesen(_sortzeit(e))
            tag = zeit.date().isoformat() if zeit else ""
            if not tag or (von and tag < von) or (bis and tag > bis):
                continue
            gefiltert.append(e)
        aktuell = gefiltert
    return sorted(aktuell, key=_sortzeit)


# ── Schreiben ────────────────────────────────────────────────────────────

def _neue_zeile(art: str, felder: Dict[str, Any], ersetzt: Optional[str] = None) -> Dict[str, Any]:
    zeile = {"id": uuid.uuid4().hex, "art": art, "erfasst_um": _jetzt(), **felder}
    if ersetzt:
        zeile["ersetzt"] = ersetzt
    return zeile


def _felder_fuer(art: str, roh: Dict[str, Any]) -> Dict[str, Any]:
    erlaubt = FELDER_STUNDE if art == "stunde" else FELDER_SCHLAF
    return {k: roh[k] for k in erlaubt if k in roh}


def aufwachzeit_fuer_tag(datum: str, vor_zeitpunkt: Optional[datetime] = None,
                         aktuell: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    """Ermittelt den chronologisch spätesten Aufwachzeitpunkt eines Kalendertags (JJJJ-MM-TT).

    Berücksichtigt Schlafnächte (ohne Nickerchen) und Schlaf-Ereignisse mit 'aufwachen'.
    Liefert den Zeitpunkt als ISO-String (timespec='seconds') oder None.
    """
    if aktuell is None:
        with _SPERRE:
            aktuell = _aktuelle(_zeilen_lesen())

    vor_dt = None
    if vor_zeitpunkt is not None:
        vor_dt = vor_zeitpunkt.astimezone() if vor_zeitpunkt.tzinfo is not None else vor_zeitpunkt.astimezone()

    kandidaten: List[datetime] = []
    for e in aktuell:
        art = e.get("art")
        if art == "schlafnacht":
            beginn = zeit_lesen(e.get("beginn"))
            ende = zeit_lesen(e.get("ende"))
            if beginn and ende and ende > beginn and not ist_nickerchen(beginn, ende):
                ende_lokal = ende.astimezone()
                ende_tag = ende_lokal.date().isoformat()
                if (ende_tag == datum or ende.date().isoformat() == datum) and (
                    vor_dt is None or ende_lokal <= vor_dt
                ):
                    kandidaten.append(ende_lokal)
        elif art == "schlaf" and e.get("ereignis") == "aufwachen":
            zeit = zeit_lesen(e.get("zeit"))
            if zeit:
                zeit_lokal = zeit.astimezone()
                zeit_tag = zeit_lokal.date().isoformat()
                if (zeit_tag == datum or zeit.date().isoformat() == datum) and (
                    vor_dt is None or zeit_lokal <= vor_dt
                ):
                    kandidaten.append(zeit_lokal)

    if not kandidaten:
        return None
    spaetester = max(kandidaten)
    return spaetester.isoformat(timespec="seconds")


def startzeit_anschluss_fuer_zeitpunkt(jetzt: datetime) -> Optional[str]:
    """Ermittelt für einen neuen Eintrag zu `jetzt` die Anschluss-Startzeit als ISO-String via `anschluss_vor`."""
    from app.services.alltag_rechnen import anschluss_vor
    with _SPERRE:
        aktuell = _aktuelle(_zeilen_lesen())

    ziel = anschluss_vor(aktuell, jetzt)
    if ziel is None:
        return None
    jetzt_dt = jetzt.astimezone() if jetzt.tzinfo is not None else jetzt.astimezone()
    if ziel < jetzt_dt:
        return ziel.isoformat(timespec="seconds")
    return None


def startzeiten_rueckwirkend_anschliessen() -> Dict[str, Any]:
    """Schließt Startzeiten aller aktiven stunde-Einträge rückwirkend an (append-only via 'ersetzt').

    Nutzt `anschluss_vor` ohne Kalendertagsbegrenzung. Idempotent.
    Legt vor jeder Änderung ein Backup mit Zeitstempel und Manifest an.
    """
    from app.services.alltag_rechnen import anschluss_vor
    with _SPERRE:
        zeilen = _zeilen_lesen()
        aktuell = _aktuelle(zeilen)

        stunden_eintraege: List[Dict[str, Any]] = []
        for e in aktuell:
            if e.get("art") != "stunde":
                continue
            von_dt = zeit_lesen(e.get("von"))
            bis_dt = zeit_lesen(e.get("bis"))
            if not von_dt or not bis_dt or von_dt >= bis_dt:
                continue
            stunden_eintraege.append(e)

        def _sort_key(e_item: Dict[str, Any]):
            b = zeit_lesen(e_item.get("bis"))
            v = zeit_lesen(e_item.get("von"))
            b_lok = b.astimezone() if b else datetime.min.astimezone()
            v_lok = v.astimezone() if v else datetime.min.astimezone()
            return (b_lok, v_lok, str(e_item.get("erfasst_um") or ""), str(e_item.get("id") or ""))

        sortiert = sorted(stunden_eintraege, key=_sort_key)

        neue_zeilen: List[Dict[str, Any]] = []
        geaendert_manifest: List[Dict[str, Any]] = []
        aktuelle_map: Dict[str, Dict[str, Any]] = {e["id"]: e for e in aktuell if "id" in e}

        for e in sortiert:
            if e.get("explizite_zeit") is True:
                continue
            bis_dt = zeit_lesen(e.get("bis"))
            von_dt = zeit_lesen(e.get("von"))
            if not bis_dt or not von_dt:
                continue
            bis_lokal = bis_dt.astimezone()
            von_lokal = von_dt.astimezone()

            alle_fuer_anschluss = list(aktuelle_map.values())
            ziel_dt = anschluss_vor(alle_fuer_anschluss, bis_lokal, ohne_id=e["id"])

            if ziel_dt is not None and ziel_dt < bis_lokal and ziel_dt != von_lokal:
                neu_von_iso = ziel_dt.isoformat(timespec="seconds")
                felder = {**_felder_fuer("stunde", e), "von": neu_von_iso}
                ersatz_zeile = _neue_zeile("stunde", felder, ersetzt=e["id"])
                neue_zeilen.append(ersatz_zeile)
                aktuelle_map[e["id"]] = ersatz_zeile
                geaendert_manifest.append({
                    "alt_id": e["id"],
                    "neu_id": ersatz_zeile["id"],
                    "alt_von": e.get("von"),
                    "neu_von": neu_von_iso,
                    "bis": e.get("bis"),
                })

        if neue_zeilen:
            pfad = speicher_pfad()
            ordner = os.path.dirname(pfad) or "."
            os.makedirs(ordner, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup_dateiname = f"eintraege.vor_startzeiten_anschluss.{ts}.jsonl"
            backup_pfad = os.path.join(ordner, backup_dateiname)
            if os.path.isfile(pfad):
                shutil.copy2(pfad, backup_pfad)

            manifest_pfad = os.path.join(ordner, "manifest_startzeiten.json")
            laeufe: List[Dict[str, Any]] = []
            if os.path.isfile(manifest_pfad):
                try:
                    with open(manifest_pfad, "r", encoding="utf-8") as mf:
                        gelesen = json.load(mf)
                        if isinstance(gelesen, list):
                            laeufe = gelesen
                except Exception as ex:
                    logger.warning("Manifest konnte nicht gelesen werden: %s", type(ex).__name__)
            laeufe.append({
                "zeitpunkt": _jetzt(),
                "backup": backup_pfad,
                "geaendert": geaendert_manifest,
            })
            try:
                with open(manifest_pfad, "w", encoding="utf-8") as mf:
                    json.dump(laeufe, mf, ensure_ascii=False, indent=2)
            except Exception as ex:
                logger.warning("Manifest konnte nicht geschrieben werden: %s", type(ex).__name__)

            _anhaengen(neue_zeilen)

    return {"ok": True, "angepasst": len(neue_zeilen), "ids": [z["id"] for z in neue_zeilen]}


def letzte_nickerchen_sitzung(von: Any, bis: Any) -> Optional[Dict[str, Any]]:
    """Jüngste Nickerchen-Uhrsitzung ganz im Fenster — für die Nachrichten-Zerlegung (12.11.2026)."""
    von_dt, bis_dt = zeit_lesen(von), zeit_lesen(bis)
    if not von_dt or not bis_dt:
        return None
    with _SPERRE:
        aktuell = _aktuelle(_zeilen_lesen())
    treffer = []
    for e in aktuell:
        if not isinstance(e, dict) or e.get("art") != "schlafnacht":
            continue
        beginn, ende = zeit_lesen(e.get("beginn")), zeit_lesen(e.get("ende"))
        if not beginn or not ende or not ist_nickerchen(beginn, ende):
            continue
        if beginn >= von_dt and ende <= bis_dt:
            treffer.append((beginn, ende))
    if not treffer:
        return None
    beginn, ende = max(treffer)
    return {"beginn": beginn.isoformat(timespec="seconds"), "ende": ende.isoformat(timespec="seconds")}


def eintrag_anhaengen(eintrag: Dict[str, Any]) -> Dict[str, Any]:
    """Einen ``stunde``- oder ``schlaf``-Eintrag speichern (Schlafnächte: :func:`schlafnaechte_uebernehmen`)."""
    if not isinstance(eintrag, dict) or eintrag.get("art") not in ("stunde", "schlaf"):
        return {"ok": False, "fehler": "Unbekannte Art des Eintrags."}
    art = eintrag["art"]
    if art == "schlaf" and eintrag.get("ereignis") not in SCHLAF_EREIGNISSE:
        return {"ok": False, "fehler": "Unbekanntes Schlaf-Ereignis."}
    zeile = _neue_zeile(art, _felder_fuer(art, eintrag))
    try:
        with _SPERRE:
            _anhaengen([zeile])
    except OSError as e:
        return {"ok": False, "fehler": f"Speichern fehlgeschlagen ({type(e).__name__})."}

    startzeiten_rueckwirkend_anschliessen()
    with _SPERRE:
        alle = _zeilen_lesen()
        ersetzungskette: Dict[str, str] = {}
        alle_nach_id: Dict[str, Dict[str, Any]] = {}
        for z in alle:
            kid = z.get("id")
            if isinstance(kid, str):
                alle_nach_id[kid] = z
                if isinstance(z.get("ersetzt"), str):
                    ersetzungskette[z["ersetzt"]] = kid
        aktuelle_id = zeile["id"]
        while aktuelle_id in ersetzungskette:
            aktuelle_id = ersetzungskette[aktuelle_id]
        if aktuelle_id in alle_nach_id:
            zeile = alle_nach_id[aktuelle_id]

    return {"ok": True, "eintrag": zeile}


def korrigieren(kennung: str, felder: Dict[str, Any]) -> Dict[str, Any]:
    """Neue Fassung eines ``stunde``/``schlaf``-Eintrags mit geänderten Feldern."""
    with _SPERRE:
        aktuell = {e["id"]: e for e in _aktuelle(_zeilen_lesen())}
        alt = aktuell.get(str(kennung))
        if alt is None or alt.get("art") not in ("stunde", "schlaf"):
            return {"ok": False, "fehler": "Eintrag nicht gefunden."}
        art = alt["art"]
        neu_felder = {**_felder_fuer(art, alt), **_felder_fuer(art, felder or {})}
        if art == "stunde" and neu_felder.get("essen_zeit") in (None, ""):
            neu_felder.pop("essen_zeit", None)
        if art == "stunde" and ("von" in (felder or {}) or "bis" in (felder or {})):
            neu_felder["explizite_zeit"] = True
        zeile = _neue_zeile(art, neu_felder, ersetzt=alt["id"])
        try:
            _anhaengen([zeile])
        except OSError as e:
            return {"ok": False, "fehler": f"Speichern fehlgeschlagen ({type(e).__name__})."}
    return {"ok": True, "eintrag": zeile}


def loeschen(kennung: str) -> Dict[str, Any]:
    with _SPERRE:
        aktuell = {e["id"]: e for e in _aktuelle(_zeilen_lesen())}
        alt = aktuell.get(str(kennung))
        if alt is None:
            return {"ok": False, "fehler": "Eintrag nicht gefunden."}
        try:
            _anhaengen([{"loeschen": str(kennung), "erfasst_um": _jetzt()}])
        except OSError as e:
            return {"ok": False, "fehler": f"Löschen fehlgeschlagen ({type(e).__name__})."}
    if alt.get("art") == "schlafnacht":
        startzeiten_rueckwirkend_anschliessen()
    return {"ok": True}


def schlafnacht_manuell_speichern(beginn_iso: str, ende_iso: str,
                                  notiz: Optional[str] = None) -> Dict[str, Any]:
    """Manuelle Schlafnacht (ohne Uhr/Phasen) anfügen und Startzeiten anschließen."""
    beginn, ende = zeit_lesen(beginn_iso), zeit_lesen(ende_iso)
    if not beginn or not ende:
        return {"ok": False, "fehler": "Bitte Einschlaf- und Aufwachzeit angeben."}
    if ende <= beginn:
        return {"ok": False, "fehler": "Aufwachzeit muss nach der Einschlafzeit liegen."}
    if ende - beginn > MAX_NACHT:
        return {"ok": False, "fehler": "Schlafdauer darf maximal 24 Stunden betragen."}
    felder: Dict[str, Any] = {
        "quelle_kennung": f"manuell-{uuid.uuid4().hex}",
        "beginn": beginn.isoformat(timespec="seconds"),
        "ende": ende.isoformat(timespec="seconds"),
        "phasen": [],
        "quelle": "manuell",
    }
    if isinstance(notiz, str) and notiz.strip():
        felder["notiz"] = notiz.strip()[:300]
    zeile = _neue_zeile("schlafnacht", felder)
    with _SPERRE:
        try:
            _anhaengen([zeile])
        except OSError as e:
            return {"ok": False, "fehler": f"Speichern fehlgeschlagen ({type(e).__name__})."}
    startzeiten_rueckwirkend_anschliessen()
    return {"ok": True, "eintrag": zeile}


def schlafnacht_korrigieren(kennung: str, beginn_iso: Optional[str] = None,
                            ende_iso: Optional[str] = None,
                            notiz: Optional[str] = None) -> Dict[str, Any]:
    """Schlafnacht per Ersatz-Zeile korrigieren (append-only, ohne Uhr/Phasen-Zwang)."""
    with _SPERRE:
        aktuell = {e["id"]: e for e in _aktuelle(_zeilen_lesen())}
        alt = aktuell.get(str(kennung))
        if alt is None or alt.get("art") != "schlafnacht":
            return {"ok": False, "fehler": "Schlafeintrag nicht gefunden."}
        roh_beginn = beginn_iso if beginn_iso is not None else alt.get("beginn")
        roh_ende = ende_iso if ende_iso is not None else alt.get("ende")
        b, e = zeit_lesen(roh_beginn), zeit_lesen(roh_ende)
        if not b or not e:
            return {"ok": False, "fehler": "Bitte Einschlaf- und Aufwachzeit angeben."}
        if e <= b:
            return {"ok": False, "fehler": "Aufwachzeit muss nach der Einschlafzeit liegen."}
        if e - b > MAX_NACHT:
            return {"ok": False, "fehler": "Schlafdauer darf maximal 24 Stunden betragen."}
        alt_b, alt_e = zeit_lesen(alt.get("beginn")), zeit_lesen(alt.get("ende"))
        zeiten_gleich = (
            alt_b is not None and alt_e is not None
            and alt_b.isoformat(timespec="seconds") == b.isoformat(timespec="seconds")
            and alt_e.isoformat(timespec="seconds") == e.isoformat(timespec="seconds")
        )
        alt_phasen = [p for p in (alt.get("phasen") or []) if isinstance(p, dict)]
        if (alt.get("quelle") or "uhr") == "manuell":
            phasen: List[Dict[str, Any]] = []
            quelle = "manuell"
        elif zeiten_gleich:
            phasen = alt_phasen
            quelle = alt.get("quelle") or "uhr"
        else:
            phasen = [
                p for p in alt_phasen
                if (pb := zeit_lesen(p.get("beginn"))) is not None
                and (pe := zeit_lesen(p.get("ende"))) is not None
                and pb >= b and pe <= e
            ]
            quelle = "korrigiert"
        felder: Dict[str, Any] = {
            "quelle_kennung": alt.get("quelle_kennung") or f"manuell-{alt['id']}",
            "beginn": b.isoformat(timespec="seconds"),
            "ende": e.isoformat(timespec="seconds"),
            "phasen": phasen,
            "quelle": quelle,
        }
        if isinstance(alt.get("app"), str) and alt["app"].strip():
            felder["app"] = alt["app"].strip()
        if notiz is not None:
            if isinstance(notiz, str) and notiz.strip():
                felder["notiz"] = notiz.strip()[:300]
        elif isinstance(alt.get("notiz"), str) and alt["notiz"].strip():
            felder["notiz"] = alt["notiz"].strip()[:300]
        zeile = _neue_zeile("schlafnacht", felder, ersetzt=alt["id"])
        try:
            _anhaengen([zeile])
        except OSError as exc:
            return {"ok": False, "fehler": f"Speichern fehlgeschlagen ({type(exc).__name__})."}
    startzeiten_rueckwirkend_anschliessen()
    return {"ok": True, "eintrag": zeile}


# ── Schlafnächte von der Uhr ─────────────────────────────────────────────

def _phase_saeubern(roh: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(roh, dict):
        return None
    beginn, ende = zeit_lesen(roh.get("beginn")), zeit_lesen(roh.get("ende"))
    if not beginn or not ende or ende <= beginn:
        return None
    stufe = roh.get("stufe") if roh.get("stufe") in SCHLAF_STUFEN else "unbekannt"
    return {"stufe": stufe, "beginn": roh["beginn"], "ende": roh["ende"]}


def nacht_saeubern(roh: Any) -> Optional[Dict[str, Any]]:
    """Eine gelieferte Schlafsitzung prüfen und auf erlaubte Felder bringen — sonst ``None``."""
    if not isinstance(roh, dict):
        return None
    kennung = str(roh.get("quelle_kennung") or "").strip()
    beginn, ende = zeit_lesen(roh.get("beginn")), zeit_lesen(roh.get("ende"))
    if not kennung or not beginn or not ende or ende <= beginn or ende - beginn > MAX_NACHT:
        return None
    phasen = [p for p in (_phase_saeubern(x) for x in roh.get("phasen") or []) if p]
    nacht = {"quelle_kennung": kennung[:200], "beginn": roh["beginn"], "ende": roh["ende"],
             "phasen": phasen, "quelle": "uhr"}
    app = roh.get("app")
    if isinstance(app, str) and app.strip():
        nacht["app"] = app.strip()[:120]
    return nacht


def _vergleich(n: Dict[str, Any]) -> str:
    return json.dumps({k: n.get(k) for k in ("beginn", "ende", "phasen", "app")}, sort_keys=True)


def schlafnaechte_uebernehmen(naechte: Any) -> Dict[str, Any]:
    """Schlafsitzungen der Uhr übernehmen — idempotent je ``quelle_kennung``.

    Rückgabe ``{"ok", "neu", "aktualisiert", "unveraendert", "abgelehnt"}``.
    """
    if not isinstance(naechte, list):
        return {"ok": False, "fehler": "Erwartet wird eine Liste von Nächten."}
    zaehler = {"neu": 0, "aktualisiert": 0, "unveraendert": 0, "abgelehnt": 0}
    with _SPERRE:
        vorhanden = {e.get("quelle_kennung"): e for e in _aktuelle(_zeilen_lesen())
                     if e.get("art") == "schlafnacht"}
        neue_zeilen: List[Dict[str, Any]] = []
        for roh in naechte:
            nacht = nacht_saeubern(roh)
            if nacht is None:
                zaehler["abgelehnt"] += 1
                continue
            alt = vorhanden.get(nacht["quelle_kennung"])
            if alt is None:
                zeile = _neue_zeile("schlafnacht", nacht)
                zaehler["neu"] += 1
            elif _vergleich(alt) == _vergleich(nacht):
                zaehler["unveraendert"] += 1
                continue
            else:
                zeile = _neue_zeile("schlafnacht", nacht, ersetzt=alt["id"])
                zaehler["aktualisiert"] += 1
            vorhanden[nacht["quelle_kennung"]] = zeile
            neue_zeilen.append(zeile)
        if neue_zeilen:
            try:
                _anhaengen(neue_zeilen)
            except OSError as e:
                return {"ok": False, "fehler": f"Speichern fehlgeschlagen ({type(e).__name__})."}
    logger.info("Schlafnächte übernommen: %s", zaehler)
    if zaehler["neu"] > 0 or zaehler["aktualisiert"] > 0:
        startzeiten_rueckwirkend_anschliessen()
    return {"ok": True, **zaehler}
