"""Alltagsprotokoll: Schlafnächte der Uhr und Einträge (03.11.2026).

* ``POST /api/alltag/schlaf``         ``{naechte: [...]}`` von Hey Agent (Health Connect) — idempotent.
* ``POST /api/alltag/schlaf/manuell`` ``{beginn, ende}`` oder ``{datum, einschlafen, aufwachen}`` — manueller Schlaf ohne Uhr/Phasen.
* ``PATCH /api/alltag/schlaf/{id}``   Manuelle oder übernommene Schlafnacht korrigieren (append-only).
* ``DELETE /api/alltag/schlaf/{id}``  Schlafnacht löschen.
* ``GET  /api/alltag/schlaf``         ``?von=JJJJ-MM-TT&bis=JJJJ-MM-TT`` (Standard: letzte 14 Tage).
* ``GET  /api/alltag/schlaf/stand``   Anzahl, letzte Nacht, letzter Abgleich (für das Checks-Fenster).
* ``GET  /api/alltag/offen``         ``{offene_stunden, schlaeft, letzter_eintrag, eintrag_ab}`` für das Pop-up (S5).
* ``GET  /api/alltag/tag``           ``?datum=JJJJ-MM-TT`` — Einträge des Tages mit ``fehlt`` + Uhr-Nächte.
* ``GET    /api/alltag/woche``        ``?bis=JJJJ-MM-TT`` — sieben Tage, Schnitte, Erkenntnisse (S14).
* ``GET    /api/alltag/morgen``       ``?datum=JJJJ-MM-TT`` — Morgen-Erkenntnis (1–3 Sätze zur letzten Nacht).
* ``GET    /api/alltag/bericht``      ``?bis=JJJJ-MM-TT&tage=3|7`` — druckbarer Bericht als HTML (12.11.2026).
* ``POST   /api/alltag/essen-nachlauf`` ``{schreiben?, grenze?}`` — Mahlzeiten rückwirkend (12.11.2026).
* ``POST   /api/alltag/eintrag``      ``{text, quelle}`` → Struktur über ``alltag_struktur`` (S3) → gespeichert.
* ``POST   /api/alltag/ereignis``     ``{ereignis}`` — Schlaf-Schnellknopf, Zeit = jetzt, ohne Modell (S6).
* ``GET    /api/alltag/vorgaben``     Grundgefühle und Stimmungsstufen für die Rückfragen (S6).
* ``PATCH  /api/alltag/eintrag/{id}`` Felder korrigieren (neue Fassung, append-only).
* ``DELETE /api/alltag/eintrag/{id}`` Löschmarker.

Hängt in ``main.py`` am API-Key. Fachlogik: ``alltag_speicher`` (Speicher) und
``alltag_rechnen`` (Auswertung). Daten bleiben auf dem Gerät.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request, Response

from app.services import (alltag_auswertung, alltag_export, alltag_mahlzeiten, alltag_rechnen,
                            essen_anweisung, essen_kalorien,
                       alltag_speicher, alltag_struktur, werkzeuge)
from app.services.pcloud_service import PCloudService

logger = logging.getLogger(__name__)

pcloud_dienst = PCloudService()  # Der Bericht-Upload in die pCloud (12.11.2026)

router = APIRouter(prefix="/api/alltag", tags=["alltag"])

STANDARD_TAGE = 14


@router.post("/schlaf")
async def schlaf_uebernehmen(request: Request) -> Dict[str, Any]:
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    naechte = koerper.get("naechte") if isinstance(koerper, dict) else None
    if not isinstance(naechte, list):
        raise HTTPException(status_code=400, detail="Erwartet wird {naechte: [...]}.")
    erg = alltag_speicher.schlafnaechte_uebernehmen(naechte)
    if not erg.get("ok"):
        raise HTTPException(status_code=400, detail=erg.get("fehler") or "Nicht übernommen.")
    return erg


def _schlaf_zeiten_parsen(koerper: Dict[str, Any], *, pflicht: bool) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Extrahiert ``(beginn_iso, ende_iso, notiz)`` aus ISO-Feldern oder Datum + HH:MM."""
    notiz = koerper.get("notiz")
    if notiz is not None and not isinstance(notiz, str):
        raise HTTPException(status_code=400, detail="notiz muss Text sein.")
    beginn = koerper.get("beginn")
    ende = koerper.get("ende")
    if beginn is not None or ende is not None:
        if not isinstance(beginn, str) or not isinstance(ende, str) or not beginn.strip() or not ende.strip():
            raise HTTPException(status_code=400, detail="Bitte beginn und ende als Zeitstempel angeben.")
        return beginn.strip(), ende.strip(), notiz
    datum = koerper.get("datum")
    einschlafen = koerper.get("einschlafen")
    aufwachen = koerper.get("aufwachen")
    if datum or einschlafen or aufwachen:
        try:
            tag_d = date.fromisoformat(str(datum or ""))
            hh_ein, mm_ein = str(einschlafen or "").split(":")
            hh_auf, mm_auf = str(aufwachen or "").split(":")
            ein_t = (int(hh_ein), int(mm_ein))
            auf_t = (int(hh_auf), int(mm_auf))
            if not (0 <= ein_t[0] <= 23 and 0 <= ein_t[1] <= 59 and 0 <= auf_t[0] <= 23 and 0 <= auf_t[1] <= 59):
                raise ValueError("Zeit außerhalb 00:00-23:59")
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="datum (JJJJ-MM-TT), einschlafen (HH:MM) und aufwachen (HH:MM) gültig angeben.")
        ein_datum = tag_d - timedelta(days=1) if ein_t >= auf_t else tag_d
        return (
            f"{ein_datum.isoformat()}T{ein_t[0]:02d}:{ein_t[1]:02d}:00",
            f"{tag_d.isoformat()}T{auf_t[0]:02d}:{auf_t[1]:02d}:00",
            notiz,
        )
    if pflicht:
        raise HTTPException(status_code=400, detail="Bitte beginn/ende oder datum/einschlafen/aufwachen angeben.")
    return None, None, notiz


@router.post("/schlaf/manuell")
async def schlaf_manuell(request: Request) -> Dict[str, Any]:
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    if not isinstance(koerper, dict):
        raise HTTPException(status_code=400, detail="Erwartet wird ein JSON-Objekt.")
    beginn, ende, notiz = _schlaf_zeiten_parsen(koerper, pflicht=True)
    erg = alltag_speicher.schlafnacht_manuell_speichern(beginn or "", ende or "", notiz=notiz)
    if not erg.get("ok"):
        raise HTTPException(status_code=400, detail=erg.get("fehler") or "Nicht gespeichert.")
    return erg


@router.patch("/schlaf/{kennung}")
async def schlaf_korrigieren(kennung: str, request: Request) -> Dict[str, Any]:
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    if not isinstance(koerper, dict):
        raise HTTPException(status_code=400, detail="Erwartet wird ein JSON-Objekt.")
    beginn, ende, notiz = _schlaf_zeiten_parsen(koerper, pflicht=False)
    if beginn is None and ende is None and notiz is None:
        raise HTTPException(status_code=400, detail="Mindestens ein Feld zum Ändern angeben.")
    erg = alltag_speicher.schlafnacht_korrigieren(kennung, beginn_iso=beginn, ende_iso=ende, notiz=notiz)
    if not erg.get("ok"):
        status = 404 if erg.get("fehler") == "Schlafeintrag nicht gefunden." else 400
        raise HTTPException(status_code=status, detail=erg.get("fehler") or "Nicht geändert.")
    return erg


@router.delete("/schlaf/{kennung}")
def schlaf_loeschen(kennung: str) -> Dict[str, Any]:
    vorhandene = {
        e["id"]: e for e in alltag_speicher.eintraege(art="schlafnacht")
        if isinstance(e.get("id"), str)
    }
    if kennung not in vorhandene:
        raise HTTPException(status_code=404, detail="Schlafeintrag nicht gefunden.")
    erg = alltag_speicher.loeschen(kennung)
    if not erg.get("ok"):
        raise HTTPException(status_code=404, detail=erg.get("fehler") or "Nicht gefunden.")
    return erg


def _zeitraum(von: Optional[str], bis: Optional[str]) -> tuple:
    heute = date.today()
    return (von or (heute - timedelta(days=STANDARD_TAGE)).isoformat(), bis or heute.isoformat())


@router.get("/schlaf")
def schlaf_lesen(von: Optional[str] = None, bis: Optional[str] = None) -> Dict[str, Any]:
    von, bis = _zeitraum(von, bis)
    try:
        naechte = alltag_speicher.eintraege(art="schlafnacht", von=von, bis=bis)
        return {
            "ok": True, "von": von, "bis": bis,
            "bloecke": alltag_rechnen.schlafbloecke(naechte),
            "naechte": alltag_rechnen.auswerten(naechte),
            "zusammenfassung": alltag_rechnen.zusammenfassung(naechte),
            "text": alltag_rechnen.schlaf_text(naechte),
        }
    except Exception as e:  # noqa: BLE001 – nie 500
        logger.warning("Schlaf: nicht lesbar: %s", type(e).__name__)
        return {"ok": False, "fehler": f"Schlafdaten nicht lesbar ({type(e).__name__})."}


@router.get("/schlaf/stand")
def schlaf_stand() -> Dict[str, Any]:
    naechte = alltag_speicher.eintraege(art="schlafnacht")
    if not naechte:
        return {"ok": True, "anzahl": 0, "letzte_nacht_zum": None, "letzter_abgleich": None}
    ausgewertet = alltag_rechnen.auswerten(naechte)
    return {
        "ok": True,
        "anzahl": len(naechte),
        "letzte_nacht_zum": ausgewertet[-1]["nacht_zum"] if ausgewertet else None,
        "letzter_abgleich": max(str(n.get("erfasst_um") or "") for n in naechte) or None,
    }


# ── Einträge (S5, ohne Sprachmodell) ───────────────────────────────────────

@router.get("/offen")
def offen() -> Dict[str, Any]:
    jetzt = datetime.now(timezone.utc)
    stand = alltag_rechnen.letzter_stand(
        alltag_speicher.eintraege(art="stunde") + alltag_speicher.eintraege(art="schlaf")
        + alltag_speicher.eintraege(art="schlafnacht"), jetzt=jetzt)
    return {"ok": True,
            "offene_stunden": alltag_rechnen.offene_stunden(stand["letzter_eintrag"], jetzt,
                                                            stand["schlaeft"]),
            "eintrag_ab": alltag_speicher.startzeit_anschluss_fuer_zeitpunkt(jetzt),
            **stand}


def _tag_daten(datum: str) -> Dict[str, Any]:
    """Tagesantwort (wie ``/tag``) — gemeinsame Quelle für Anzeige und Bericht (12.11.2026)."""
    tag_datum = date.fromisoformat(datum)
    alltag_speicher.startzeiten_rueckwirkend_anschliessen()
    eintraege = [dict(e, fehlt=alltag_rechnen.fehlende_felder(e))
                 for e in alltag_speicher.eintraege(von=datum, bis=datum)
                 if e.get("art") in ("stunde", "schlaf")]
    vortag = (tag_datum - timedelta(days=1)).isoformat()
    naechte_alle = alltag_speicher.eintraege(art="schlafnacht", von=vortag, bis=datum)
    bloecke = [b for b in alltag_rechnen.schlafbloecke(naechte_alle) if b.get("nacht_zum") == datum]
    naechte = alltag_speicher.eintraege(art="schlafnacht", von=datum, bis=datum)
    # Für den Vergleich mit dem eigenen Schnitt: die Nächte der 14 Tage davor (ein Tag Puffer,
    # weil eine Nacht über Mitternacht am Vortag beginnt).
    vergleich_ab = (tag_datum - timedelta(days=alltag_auswertung.NACHT_VERGLEICH_TAGE + 1)).isoformat()
    naechte_vergleich = alltag_speicher.eintraege(art="schlafnacht", von=vergleich_ab, bis=datum)
    return {
        "ok": True,
        "datum": datum,
        "eintraege": eintraege,
        "schlaf": bloecke,
        "naechte_uhr": alltag_rechnen.auswerten(naechte),
        "nacht_vergleich": alltag_auswertung.nacht_vergleich(naechte_vergleich, datum),
    }


@router.get("/tag")
def tag(datum: str) -> Dict[str, Any]:
    try:
        date.fromisoformat(datum)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Datum als JJJJ-MM-TT angeben.")
    return _tag_daten(datum)


@router.get("/woche")
def woche(bis: Optional[str] = None) -> Dict[str, Any]:
    """S14: Die sieben Tage bis ``bis`` (Standard heute) für die Wochenübersicht der Oberfläche."""
    try:
        ende = date.fromisoformat(bis) if bis else date.today()
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Datum als JJJJ-MM-TT angeben.")
    alltag_speicher.startzeiten_rueckwirkend_anschliessen()
    von = (ende - timedelta(days=alltag_auswertung.WOCHE_TAGE - 1)).isoformat()
    # Zwei Wochen laden: die Vorwoche braucht nur der Wochenvergleich (10.11.2026).
    laden_ab = (ende - timedelta(days=2 * alltag_auswertung.WOCHE_TAGE - 1)).isoformat()
    try:
        erg = alltag_auswertung.woche(alltag_speicher.eintraege(art="stunde", von=laden_ab, bis=ende.isoformat()),
                                      alltag_speicher.eintraege(art="schlafnacht", von=laden_ab, bis=ende.isoformat()),
                                      ende.isoformat())
    except Exception as e:  # noqa: BLE001 – nie 500
        logger.warning("Woche: nicht lesbar: %s", type(e).__name__)
        return {"ok": False, "fehler": f"Woche nicht lesbar ({type(e).__name__})."}
    return {"ok": True, "von": von, "bis": ende.isoformat(), **erg}


def _abend_musik_fuer_morgen(naechte: list, ziel_iso: str) -> Optional[Dict[str, Any]]:
    """Optionaler Opt-in-Abruf der Abendmusik zur Nacht ``ziel_iso`` — ohne Songtitel, nie 500."""
    try:
        from app.services import musik_schlaf, statsfm_service
        benutzer = statsfm_service.benutzer_laden()
        if not benutzer:
            return None
        treffer = [b for tag, _, b in musik_schlaf.naechte_mit_beginn(naechte) if tag == ziel_iso]
        if not treffer:
            return None
        beginn_naiv = treffer[0]  # naive Ortszeit der verbundenen Nacht (inkl. geteilter Nächte)
        von_ms = int((beginn_naiv - timedelta(hours=musik_schlaf.ABEND_STD)).astimezone().timestamp() * 1000)
        bis_ms = int((beginn_naiv + timedelta(minutes=musik_schlaf.BEIM_EINSCHLAFEN_MIN)).astimezone().timestamp() * 1000)
        roh = statsfm_service.streams_im_zeitraum(von_ms, bis_ms, benutzer=benutzer)
        if not roh.get("ok"):
            return None
        return musik_schlaf.abend_kennzahlen(beginn_naiv, musik_schlaf.streams_lokal(roh.get("streams") or []))
    except Exception:  # noqa: BLE001 – opt-in darf /morgen nie brechen
        return None


@router.get("/morgen")
def morgen(datum: Optional[str] = None) -> Dict[str, Any]:
    """Morgen-Erkenntnis (1/3, Issue #168): 1–3 Sätze zur letzten Nacht ohne Modell/Namen."""
    try:
        ziel = date.fromisoformat(datum) if datum else date.today()
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Datum als JJJJ-MM-TT angeben.")
    ziel_iso = ziel.isoformat()
    alltag_speicher.startzeiten_rueckwirkend_anschliessen()
    laden_ab = (ziel - timedelta(days=alltag_auswertung.NACHT_VERGLEICH_TAGE + 1)).isoformat()
    naechte = alltag_speicher.eintraege(art="schlafnacht", von=laden_ab, bis=ziel_iso)
    stunden = alltag_speicher.eintraege(art="stunde", von=laden_ab, bis=ziel_iso)
    abend_musik = _abend_musik_fuer_morgen(naechte, ziel_iso)
    erg = alltag_auswertung.morgen_erkenntnis(naechte, stunden, ziel_iso, abend_musik=abend_musik)
    return {"ok": True, **erg}


@router.get("/mahlzeiten")
def mahlzeiten(bis: Optional[str] = None, tage: int = 14) -> Dict[str, Any]:
    """Mahlzeiten der letzten Tage aus den ``essen``-Feldern — Mahlzeiten-Ansicht (12.11.2026)."""
    try:
        ende = date.fromisoformat(bis) if bis else date.today()
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Datum als JJJJ-MM-TT angeben.")
    try:
        tage = max(1, min(int(tage), 60))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="tage muss eine Zahl sein.")
    von = (ende - timedelta(days=tage - 1)).isoformat()
    try:
        zeilen = []
        for e in alltag_speicher.eintraege(art="stunde", von=von, bis=ende.isoformat()):
            essen = e.get("essen")
            if not isinstance(essen, str) or not essen.strip():
                continue
            zeitpunkt = alltag_mahlzeiten.mahlzeit_zeitpunkt(e)
            if zeitpunkt is not None:
                datum_str = zeitpunkt.date().isoformat()
                zeit_str = zeitpunkt.strftime("%H:%M")
            else:
                von_iso = str(e.get("von") or "")
                datum_str = von_iso[:10]
                zeit_str = von_iso[11:16]
            zeilen.append({
                "kennung": e.get("id"),
                "datum": datum_str,
                "zeit": zeit_str,
                "essen": essen.strip(),
                "kalorien": e.get("kalorien"),
                "essen_zeit": e.get("essen_zeit"),
            })
        zeilen.sort(key=lambda z: (z["datum"], z["zeit"]))
    except Exception as e:  # noqa: BLE001 – nie 500
        logger.warning("Mahlzeiten: nicht lesbar: %s", type(e).__name__)
        return {"ok": False, "fehler": f"Mahlzeiten nicht lesbar ({type(e).__name__})."}
    return {"ok": True, "von": von, "bis": ende.isoformat(), "mahlzeiten": zeilen}


@router.post("/mahlzeit")
async def mahlzeit_eintragen(request: Request) -> Dict[str, Any]:
    """Eine Mahlzeit manuell nachtragen (12.11.2026): eigener Eintrag, feste Zeiten (30 Min.)."""
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    if not isinstance(koerper, dict):
        raise HTTPException(status_code=400, detail="Erwartet wird {zeit, was}.")
    was = koerper.get("was")
    if not isinstance(was, str) or not was.strip():
        raise HTTPException(status_code=400, detail="Bitte angeben, was gegessen oder getrunken wurde.")
    was = " ".join(was.split())[:alltag_struktur.MAX_ESSEN]
    zeit_roh = koerper.get("zeit")
    if not isinstance(zeit_roh, str) or not re.match(r"^\d{1,2}:\d{2}$", zeit_roh.strip()):
        raise HTTPException(status_code=400, detail="Zeit als HH:MM angeben.")
    stunde, minute = (int(x) for x in zeit_roh.strip().split(":"))
    if stunde > 23 or minute > 59:
        raise HTTPException(status_code=400, detail="Zeit als HH:MM angeben.")
    datum_roh = koerper.get("datum")
    try:
        tag = date.fromisoformat(datum_roh) if datum_roh else date.today()
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Datum als JJJJ-MM-TT angeben.")
    if tag > date.today():
        raise HTTPException(status_code=400, detail="Datum darf nicht in der Zukunft liegen.")
    jetzt = datetime.now().astimezone()
    beginn = datetime.combine(tag, time(stunde, minute)).astimezone()
    if beginn > jetzt + timedelta(minutes=1):
        raise HTTPException(status_code=400, detail="Zeit darf nicht in der Zukunft liegen.")
    ende = min(beginn + timedelta(minutes=30), jetzt)
    if ende <= beginn:
        ende = beginn + timedelta(minutes=1)
    eintrag = {"art": "stunde", "von": beginn.isoformat(timespec="seconds"),
               "bis": ende.isoformat(timespec="seconds"), "aktivitaet": "Mahlzeit",
               "essen": was, "quelle": "tastatur", "explizite_zeit": True}
    gespeichert = alltag_speicher.eintrag_anhaengen(eintrag)
    if not gespeichert.get("ok"):
        return {"ok": False, "grund": gespeichert.get("fehler") or "Nicht gespeichert."}
    return {"ok": True, "eintrag": gespeichert["eintrag"]}


@router.get("/bericht")
def bericht(bis: Optional[str] = None, tage: int = 7) -> Response:
    """Druckbarer Bericht über 3 oder 7 Tage (Freitags-PDF, 12.11.2026). Liefert fertiges HTML."""
    if tage not in (3, 7):
        raise HTTPException(status_code=400, detail="Tage muss 3 oder 7 sein.")
    try:
        ende = date.fromisoformat(bis) if bis else date.today()
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Datum als JJJJ-MM-TT angeben.")
    tagantworten = [_tag_daten((ende - timedelta(days=i)).isoformat()) for i in range(tage - 1, -1, -1)]
    try:
        html_text = alltag_export.bericht_html(tagantworten)
    except alltag_export.BerichtFehler as fehler:
        raise HTTPException(status_code=400, detail=str(fehler))
    except Exception as fehler:  # noqa: BLE001 – nie 500
        logger.warning("Bericht: nicht lesbar: %s", type(fehler).__name__)
        raise HTTPException(status_code=503, detail="Bericht gerade nicht lesbar.")
    return Response(content=html_text, media_type="text/html; charset=utf-8")


@router.post("/bericht/pcloud")
async def bericht_pcloud(request: Request) -> Dict[str, Any]:
    """Den Bericht (3/7 Tage) direkt in Sebastians pCloud legen (12.11.2026).

    Sebastians „Optimum": der Bericht liegt ohne PC in der pCloud. Geladen
    wird der fertige HTML-Bericht; die Datei landet in der obersten Ebene.
    """
    try:
        daten = await request.json()
    except Exception:  # noqa: BLE001 – leerer/kaputter Body zaehlt als Standard
        daten = {}
    if not isinstance(daten, dict):
        daten = {}
    try:
        tage = int(daten.get("tage") or 7)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Tage muss 3 oder 7 sein.")
    if tage not in (3, 7):
        raise HTTPException(status_code=400, detail="Tage muss 3 oder 7 sein.")
    ende = date.today()
    tagantworten = [_tag_daten((ende - timedelta(days=i)).isoformat()) for i in range(tage - 1, -1, -1)]
    try:
        html_text = alltag_export.bericht_html(tagantworten)
    except alltag_export.BerichtFehler as fehler:
        raise HTTPException(status_code=400, detail=str(fehler))
    except Exception as fehler:  # noqa: BLE001 – nie 500
        logger.warning("Bericht (pCloud): nicht lesbar: %s", type(fehler).__name__)
        raise HTTPException(status_code=503, detail="Bericht gerade nicht lesbar.")
    name = (f"Alltagsprotokoll {(ende - timedelta(days=tage - 1)).strftime('%d.%m.%Y')}"
            f" - {ende.strftime('%d.%m.%Y')}.html")
    try:
        ergebnis = pcloud_dienst.hochladen(name, html_text.encode("utf-8"))
    except Exception as fehler:  # noqa: BLE001 – PCloudFehler u. A. ehrlich als 503
        logger.warning("Bericht (pCloud): Upload fehlgeschlagen: %s", type(fehler).__name__)
        raise HTTPException(status_code=503, detail="pCloud hat nicht angenommen (Zugang oder Netz prüfen).")
    return {"ok": True, "name": ergebnis.get("name", name),
            "hinweis": "Liegt in deiner pCloud (oberste Ebene) - verschieben wie es dir passt."}


@router.get("/essen/auswertung")
def essen_auswertung(tage: int = 14) -> Dict[str, Any]:
    """Mahlzeiten der letzten Tage auswerten (12.11.2026): je Tag die Mahlzeiten,
    Doppelte zusammengefuehrt (gleicher Text < 60 Minuten), Wiederholungen."""
    return alltag_mahlzeiten.auswertung(tage)


@router.post("/essen/kalorien")
def essen_kalorien_schaetzen(tage: int = 7) -> Dict[str, Any]:
    """Kalorien der Mahlzeiten grob schätzen (13.11.2026, Sebastians Wunsch).

    Nutzt die Auswertung (Doppelte zusammengeführt) und EINEN Modellaufruf.
    Es wird nichts gespeichert; die Antwort ist ausdrücklich eine Schätzung.
    """
    tage = max(1, min(14, int(tage)))
    auswertung = alltag_mahlzeiten.auswertung(tage)
    if auswertung.get("ok") is not True:
        return auswertung
    posten_liste = []
    for tag in auswertung.get("tage") or []:
        for m in tag.get("mahlzeiten") or []:
            posten_liste.append({"datum": tag.get("datum"), "text": m.get("text"), "zeit": m.get("zeit")})
    if not posten_liste:
        return {"ok": False, "grund": "Es gibt keine Mahlzeiten zum Schätzen."}
    ergebnis = essen_kalorien.schaetzen([p.get("text") for p in posten_liste])
    if ergebnis.get("ok") is not True:
        return ergebnis
    schaetzungen = ergebnis.get("schaetzungen") or []
    tage_map: Dict[str, Dict[str, Any]] = {}
    for i, posten in enumerate(posten_liste):
        tag = tage_map.setdefault(posten["datum"], {"datum": posten["datum"], "posten": [],
                                                    "gesamt_kcal": 0, "ohne_schaetzung": 0})
        kcal = schaetzungen[i].get("kcal") if i < len(schaetzungen) else None
        tag["posten"].append({"zeit": posten.get("zeit"), "text": posten.get("text"), "kcal": kcal})
        if kcal is None:
            tag["ohne_schaetzung"] += 1
        else:
            tag["gesamt_kcal"] += kcal
    tage_liste = [tage_map[d] for d in sorted(tage_map)]
    return {
        "ok": True,
        "tage": tage_liste,
        "summe_kcal": sum(t["gesamt_kcal"] for t in tage_liste),
        "hinweis": ergebnis.get("hinweis") or "Grobe Schätzung — keine medizinische Angabe.",
        "modell": ergebnis.get("modell"),
        "kosten_usd": ergebnis.get("kosten_usd"),
    }


@router.post("/essen/schaetzen")
def essen_schaetzen(tage: int = 14) -> Dict[str, Any]:
    """Fehlende Kalorien der angezeigten Mahlzeiten automatisch schätzen und
    speichern (15.11.2026, Sebastians Wunsch). EIN Modellaufruf; jede Schätzung
    wird als neue Fassung gespeichert (append-only)."""
    return essen_kalorien.fehlende_schaetzen(max(1, min(60, int(tage))))


@router.post("/essen/anweisung")
async def essen_anweisung_anwenden(request: Request) -> Dict[str, Any]:
    """Eine Mahlzeit per gesprochener Anweisung anpassen (15.11.2026).

    Erwartet ``{id, text}`` — die Kennung der Mahlzeit und das Gesagte. Das
    Modell liefert die Änderung (Text/Kalorien) oder löschen; gespeichert wird
    über die bestehenden append-only-Wege, nichts wird überschrieben.
    """
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    kennung = str((koerper or {}).get("id") or "").strip()
    anweisung = str((koerper or {}).get("text") or "").strip()
    if not kennung or not anweisung:
        raise HTTPException(status_code=400, detail="Erwartet wird {id, text}.")
    eintrag = None
    for e in alltag_speicher.eintraege(art="stunde"):
        if str(e.get("id")) == kennung:
            eintrag = e
            break
    if eintrag is None or not str(eintrag.get("essen") or "").strip():
        raise HTTPException(status_code=404, detail="Mahlzeit nicht gefunden.")
    erg = essen_anweisung.anwenden(
        {"text": eintrag.get("essen"), "kalorien": eintrag.get("kalorien")}, anweisung)
    if erg.get("ok") is not True:
        return erg
    if erg.get("loeschen"):
        geloescht = alltag_speicher.loeschen(kennung)
        if not geloescht.get("ok"):
            return {"ok": False, "grund": geloescht.get("fehler") or "Nicht gelöscht."}
        return {"ok": True, "geloescht": True, "modell": erg.get("modell"),
                "kosten_usd": erg.get("kosten_usd")}
    geaendert = alltag_speicher.korrigieren(kennung, erg.get("neu") or {})
    if not geaendert.get("ok"):
        return {"ok": False, "grund": geaendert.get("fehler") or "Nicht geändert."}
    return {"ok": True, "eintrag": geaendert.get("eintrag"), "neu": erg.get("neu"),
            "modell": erg.get("modell"), "kosten_usd": erg.get("kosten_usd")}


@router.post("/essen-nachlauf")
async def essen_nachlauf(request: Request) -> Dict[str, Any]:
    """Mahlzeiten rückwirkend (12.11.2026): Vorschau ruft das Modell (maskiert, nur lesen);
    übernommen wird NUR mit ``{"schreiben": true}`` und immer als neue Fassung (append-only)."""
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        koerper = {}
    if not isinstance(koerper, dict):
        koerper = {}
    grenze = koerper.get("grenze")
    if grenze is not None:
        try:
            grenze = int(grenze)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="grenze muss eine Zahl sein.")
    else:
        grenze = alltag_mahlzeiten.GRENZE_STANDARD
    mitgegeben = koerper.get("kandidaten")
    if koerper.get("schreiben") is True and isinstance(mitgegeben, list) and mitgegeben:
        # Fertige Kandidaten aus der Vorschau: direkt übernehmen — spart die zweite
        # Modellrunde (die UI schickt genau zurueck, was sie angezeigt hat).
        ergebnis = alltag_mahlzeiten.anwenden(mitgegeben)
        return {"ok": True, "geschrieben": ergebnis["geschrieben"], "schreib_fehler": ergebnis["fehler"]}
    erg = alltag_mahlzeiten.vorschau(grenze=max(1, min(int(grenze), 200)))
    if not erg.get("ok"):
        return erg
    if koerper.get("schreiben") is True:
        ergebnis = alltag_mahlzeiten.anwenden(erg.get("kandidaten"))
        erg["geschrieben"] = ergebnis["geschrieben"]
        erg["schreib_fehler"] = ergebnis["fehler"]
    else:
        erg["vorschau"] = True
    return erg


def _einschlafen_am_tag(tag: "date") -> Optional[datetime]:
    """Fruehestes Einschlafen einer Uhr-Nacht, die AM ``tag`` beginnt.

    Fuer das Nachtragen (Sebastian, 15.11.2026): „vom Aufstehen bis zum wieder
    Einschlafen, die komplette Zeit" — der letzte Nachtrag eines Tages endet am
    Einschlafen, wenn das schon vor der aktuellen Uhrzeit liegt.
    """
    fruehestes = None
    try:
        for n in alltag_speicher.eintraege(art="schlafnacht"):
            beginn = alltag_speicher.zeit_lesen(n.get("beginn"))
            if beginn is None:
                continue
            beginn_lokal = beginn.astimezone()
            if beginn_lokal.date() == tag and (fruehestes is None or beginn_lokal < fruehestes):
                fruehestes = beginn_lokal
    except Exception:  # noqa: BLE001 – nie ein Wurf
        return None
    return fruehestes


def _jetzt() -> datetime:
    """Aktuelle Ortszeit (eigene Funktion für Tests mit fester Uhr)."""
    return datetime.now().astimezone()


@router.post("/eintrag")
async def eintrag_aus_satz(request: Request) -> Dict[str, Any]:
    """Satz → Struktur (S3) → gespeichert. Klappt die Struktur nicht, werden nur die Originalworte gesichert."""
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    text = koerper.get("text") if isinstance(koerper, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=400, detail="Erwartet wird {text, quelle}.")
    quelle = str(koerper.get("quelle") or "tastatur")

    jetzt = _jetzt()
    anschluss_von = alltag_speicher.startzeit_anschluss_fuer_zeitpunkt(jetzt)

    # Nachtragen (15.11.2026, Sebastians Wunsch; vereinfacht nach seinem Befund
    # am selben Abend): fuer einen vergangenen Tag schickt die Oberflaeche nur
    # noch datum (JJJJ-MM-TT) mit. Die Uhrzeit ist die AKTUELLE (kein 12:00-
    # Vorgabewert mehr) und der Eintrag schliesst an den Zieldatum-Tag an
    # (dort, wo er gerade offen ist — so fuellt sich der Tag wie am
    # Aufstehen-/Schlafengehen-Faden). Ein Anschluss vom Vortag wird NICHT
    # uebernommen. Optional bleibt `zeit` (HH:MM) fuer Sonderfaelle.
    datum_in = koerper.get("datum") if isinstance(koerper, dict) else None
    if datum_in is not None:
        try:
            nachtrag_tag = date.fromisoformat(str(datum_in))
        except ValueError:
            raise HTTPException(status_code=400, detail="datum muss JJJJ-MM-TT sein.")
        stunde, minute = jetzt.hour, jetzt.minute
        zeit_in = koerper.get("zeit") if isinstance(koerper, dict) else None
        if zeit_in is not None:
            teile = str(zeit_in).strip().split(":")
            if len(teile) != 2 or not all(t.isdigit() for t in teile):
                raise HTTPException(status_code=400, detail="zeit muss HH:MM sein.")
            stunde, minute = int(teile[0]), int(teile[1])
            if not (0 <= stunde <= 23 and 0 <= minute <= 59):
                raise HTTPException(status_code=400, detail="zeit muss HH:MM sein.")
        elif nachtrag_tag < jetzt.date() and 0 <= jetzt.hour < 4:
            # Mitternachts-Nachtrag (< 04:00) fuer vergangenen Zieltag (Issue #171):
            # Ende auf 23:59 (bzw. anschliessend auf das Einschlafen des Zieltags),
            # damit der Start nicht in den Vortag faellt.
            stunde, minute = 23, 59
        jetzt = datetime(nachtrag_tag.year, nachtrag_tag.month, nachtrag_tag.day,
                         stunde, minute, tzinfo=jetzt.tzinfo)
        # „Vom Aufstehen bis zum wieder Einschlafen": Liegt das Einschlafen des
        # Tages vor der aktuellen Uhrzeit, endet der Nachtrag dort.
        einschlafen = _einschlafen_am_tag(nachtrag_tag)
        if einschlafen is not None and einschlafen < jetzt:
            jetzt = einschlafen
        anschluss_von = alltag_speicher.startzeit_anschluss_fuer_zeitpunkt(jetzt)
        if not anschluss_von or str(anschluss_von)[:10] != nachtrag_tag.isoformat():
            # Tag (noch) leer oder Anschluss vom Vortag: am Aufwachen ansetzen
            # („vom Aufstehen") — sonst nie vom Vortag anschliessen.
            aufwachen = alltag_speicher.aufwachzeit_fuer_tag(
                nachtrag_tag.isoformat(), vor_zeitpunkt=jetzt)
            anschluss_von = (aufwachen if aufwachen
                             and str(aufwachen)[:10] == nachtrag_tag.isoformat() else None)

    von_in = koerper.get("von") if isinstance(koerper, dict) else None
    bis_in = koerper.get("bis") if isinstance(koerper, dict) else None
    explizite_fenster: Optional[Tuple[str, str]] = None
    if von_in is not None or bis_in is not None:
        if not von_in or not bis_in:
            raise HTTPException(status_code=400, detail="Sowohl von als auch bis müssen angegeben werden.")
        v_dt = alltag_speicher.zeit_lesen(von_in)
        b_dt = alltag_speicher.zeit_lesen(bis_in)
        if not v_dt or not b_dt:
            raise HTTPException(status_code=400, detail="von und bis müssen gültige ISO-Zeitstempel mit Zeitzone sein.")
        v_lokal = v_dt.astimezone() if v_dt.tzinfo is not None else v_dt.astimezone()
        b_lokal = b_dt.astimezone() if b_dt.tzinfo is not None else b_dt.astimezone()
        jetzt_lokal = jetzt.astimezone() if jetzt.tzinfo is not None else jetzt.astimezone()
        if not (v_lokal < b_lokal):
            raise HTTPException(status_code=400, detail="von muss vor bis liegen.")
        if b_lokal > jetzt_lokal + timedelta(minutes=1):
            raise HTTPException(status_code=400, detail="bis darf nicht in der Zukunft liegen.")
        if (b_lokal - v_lokal) > timedelta(hours=24):
            raise HTTPException(status_code=400, detail="Dauer darf höchstens 24 Stunden betragen.")
        explizite_fenster = (v_lokal.isoformat(timespec="seconds"), b_lokal.isoformat(timespec="seconds"))

    namen = werkzeuge.namen_fuer_maskierung()
    if namen is None:
        erg = {"ok": False, "grund": "Die Namensliste fehlt oder ist nicht lesbar — der Satz ging nicht ans Modell."}
    else:
        erg = alltag_struktur.strukturieren(text, quelle=quelle, jetzt=jetzt, namen=namen, anschluss_von=anschluss_von)
    if erg.get("ok") and isinstance(erg.get("eintraege"), list) and len(erg["eintraege"]) == 2:
        # Zerlegung (Sebastian, 12.11.2026): „Nickerchen drin → zwei draus machen".
        # Die Zeiten kommen von der ECHTEN Nickerchen-Sitzung (Uhr); ohne Sitzung
        # bleibt es ehrlich bei einem Eintrag (der erste Teil, voller Originaltext).
        fenster_von = anschluss_von or (jetzt - timedelta(hours=24)).isoformat(timespec="seconds")
        sitzung = alltag_speicher.letzte_nickerchen_sitzung(fenster_von, jetzt.isoformat(timespec="seconds"))
        if sitzung:
            teil_a, teil_b = erg["eintraege"]
            teil_a["bis"] = sitzung["beginn"]
            teil_b["von"] = sitzung["ende"]
            teil_b["bis"] = jetzt.isoformat(timespec="seconds")
            # Die Zeiten kommen von der echten Sitzung — fest, damit der
            # Anschluss-Lauf sie nicht wieder auf das Eintrags-Ende zieht.
            teil_a["explizite_zeit"] = True
            teil_b["explizite_zeit"] = True
            gespeichert_a = alltag_speicher.eintrag_anhaengen(teil_a)
            gespeichert_b = alltag_speicher.eintrag_anhaengen(teil_b)
            if gespeichert_a.get("ok") and gespeichert_b.get("ok"):
                antwort = {"ok": True, "eintraege": [gespeichert_a["eintrag"], gespeichert_b["eintrag"]],
                           "eintrag": gespeichert_a["eintrag"],
                           "fehlt": alltag_rechnen.fehlende_felder(gespeichert_a["eintrag"]),
                           "zerlegt": True}
                if erg.get("modell"):
                    antwort["modell"] = erg.get("modell")
                    antwort["kosten_usd"] = erg.get("kosten_usd")
                return antwort
        erg = {"ok": True, "eintrag": erg["eintraege"][0]}
    eintrag = erg["eintrag"] if erg.get("ok") else alltag_struktur.nur_originalworte(text, quelle, jetzt=jetzt, anschluss_von=anschluss_von)

    if explizite_fenster:
        eintrag["von"] = explizite_fenster[0]
        eintrag["bis"] = explizite_fenster[1]
        eintrag["explizite_zeit"] = True

    gespeichert = alltag_speicher.eintrag_anhaengen(eintrag)
    if not gespeichert.get("ok"):
        return {"ok": False, "grund": gespeichert.get("fehler") or "Nicht gespeichert."}
    antwort = {"ok": bool(erg.get("ok")), "eintrag": gespeichert["eintrag"],
               "fehlt": alltag_rechnen.fehlende_felder(gespeichert["eintrag"])}
    if erg.get("ok"):
        antwort.update(modell=erg.get("modell"), kosten_usd=erg.get("kosten_usd"))
    else:
        antwort["grund"] = erg.get("grund")
    return antwort


@router.post("/startzeiten-anschliessen")
def startzeiten_anschliessen() -> Dict[str, Any]:
    """Rückwirkend Startzeiten für bestehende Einträge anschließen (idempotent, append-only)."""
    return alltag_speicher.startzeiten_rueckwirkend_anschliessen()


@router.post("/ereignis")
async def schlaf_knopf(request: Request) -> Dict[str, Any]:
    """Schnellknopf (S6): Schlaf-Ereignis mit der Zeit von jetzt, ohne Modell."""
    try:
        koerper = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    ereignis = koerper.get("ereignis") if isinstance(koerper, dict) else None
    if ereignis not in alltag_speicher.SCHLAF_EREIGNISSE:
        raise HTTPException(status_code=400, detail="Unbekanntes Schlaf-Ereignis.")
    jetzt = datetime.now().astimezone().isoformat(timespec="seconds")
    erg = alltag_speicher.eintrag_anhaengen({"art": "schlaf", "ereignis": ereignis, "zeit": jetzt,
                                            "quelle": "knopf"})
    if not erg.get("ok"):
        return {"ok": False, "grund": erg.get("fehler") or "Nicht gespeichert."}
    return {"ok": True, "eintrag": erg["eintrag"]}


@router.get("/vorgaben")
def vorgaben() -> Dict[str, Any]:
    """Grundgefühle und Stimmungsstufen für die Rückfragen der Oberfläche (S6)."""
    return {"ok": True, "grundgefuehle": list(alltag_struktur.GRUNDGEFUEHLE),
            "stimmung": [{"wert": wert, "wort": wort} for wert, wort in alltag_struktur.STIMMUNG]}


@router.patch("/eintrag/{kennung}")
async def eintrag_korrigieren(kennung: str, request: Request) -> Dict[str, Any]:
    try:
        felder = await request.json()
    except Exception:  # noqa: BLE001 – kein JSON
        raise HTTPException(status_code=400, detail="Die Anfrage ist kein JSON.")
    if not isinstance(felder, dict):
        raise HTTPException(status_code=400, detail="Erwartet wird ein Objekt mit Feldern.")
    felder_sauber = dict(felder)
    if "essen_zeit" in felder_sauber:
        roh_ez = felder_sauber["essen_zeit"]
        if roh_ez is None or roh_ez == "":
            felder_sauber["essen_zeit"] = None
        else:
            norm_ez = alltag_mahlzeiten.essen_zeit_pruefen(roh_ez)
            if norm_ez is None:
                raise HTTPException(status_code=400, detail="essen_zeit bitte als HH:MM angeben.")
            felder_sauber["essen_zeit"] = norm_ez
    erg = alltag_speicher.korrigieren(kennung, alltag_struktur.gefuehle_pruefen(felder_sauber))
    if not erg.get("ok"):
        raise HTTPException(status_code=404 if "nicht gefunden" in (erg.get("fehler") or "") else 400,
                            detail=erg.get("fehler") or "Nicht korrigiert.")
    return erg


@router.delete("/eintrag/{kennung}")
def eintrag_loeschen(kennung: str) -> Dict[str, Any]:
    erg = alltag_speicher.loeschen(kennung)
    if not erg.get("ok"):
        raise HTTPException(status_code=404 if "nicht gefunden" in (erg.get("fehler") or "") else 400,
                            detail=erg.get("fehler") or "Nicht gelöscht.")
    return erg
