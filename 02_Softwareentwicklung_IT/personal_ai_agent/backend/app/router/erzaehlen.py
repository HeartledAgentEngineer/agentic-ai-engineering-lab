"""Router: Erzähl-Diashow (Auftrag E8a, 28.09.2026).

  GET  /api/erzaehlen/ereignisse            Gefilterte Ereignisliste
  GET  /api/erzaehlen/ereignisse/{kennung}  Ein Ereignis + Datei-Kennungen + Geschichten
  GET  /api/erzaehlen/ereignisse/{kennung}/personen  Wer ist auf den Bildern (06.10.2026)
  GET  /api/erzaehlen/ereignisse/{kennung}/bilder-info  Beschreibung + Ort je Bild (07.10.2026)
  POST /api/erzaehlen/geschichten           Eine Geschichte anhängen
  GET  /api/erzaehlen/geschichten           Geschichten (optional gefiltert)
  POST /api/erzaehlen/ereignisse/{kennung}/titel  Eigener Titel (06.10.2026, leer = automatisch)
  GET  /api/erzaehlen/bild-beschreibung     Beschreibung + gefunden + quelle (G2, 02.11.2026)
  POST /api/erzaehlen/bild-beschreibung     Von Hand speichern (quelle hand)
  POST /api/erzaehlen/bild-beschreibung/vorschlag    Vision-Vorschlag, speichert nichts
  POST /api/erzaehlen/bild-beschreibung/uebernehmen  Vorschlag übernehmen (quelle einzel_ki)
  GET  /api/erzaehlen/bilder/{fileid}/datum          Aufnahmedatum lesen (Paket 5, 08.11.2026)
  POST /api/erzaehlen/bilder/{fileid}/datum          Datum korrigieren (leer = aufheben)
  POST /api/erzaehlen/ereignisse/{kennung}/datum-uebertragen  Stapel: basis|jahr (Paket 5)

Eiserne Regeln
--------------
  * GET-Endpunkte antworten **immer** mit HTTP 200 und denselben Feldern.
    Fehlt ``ereignisse.jsonl`` (Normalfall auf einem frischen Gerät), ist
    ``ok`` falsch und ``error`` trägt einen deutschen Text — kein 500er.
  * POST validiert (Regeln in ``services/erzaehl_service.py``) und antwortet
    bei ungültiger Eingabe mit HTTP 400 und deutschem Text.
  * Nur lesend bei Ereignissen, nur anhängend bei Geschichten — siehe Dienst.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import bild_beschreibung_vorschlag as bild_beschreibung_vorschlag_dienst
from app.services import anlassgruppen
from app.services import bild_datum, erzaehl_service, gruppen_quiz

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/erzaehlen", tags=["erzaehlen"])

EREIGNISDATEI_FEHLT = (
    "Ereignisdatei noch nicht vorhanden — sie liegt auf dem PC "
    "(tools/foto_sortierung/ereignisse_bauen.py)."
)


@router.get("/ereignisse")
def ereignisse(
    jahr: Optional[int] = Query(None, description="Nur Ereignisse dieses Jahres"),
    suche: Optional[str] = Query(None, max_length=200, description="Teilzeichenkette im Titel"),
    min_bilder: int = Query(1, description="Mindestzahl an Dateien je Ereignis"),
    limit: int = Query(200, description="Höchstzahl der Ereignisse (1…500)"),
    offset: int = Query(0, description="Versatz für Seitenblättern"),
    neueste_zuerst: bool = Query(False, description="Neueste Anlässe zuerst"),
) -> Dict[str, Any]:
    """Gefilterte Ereignisliste. Antwortet immer mit HTTP 200."""
    antwort: Dict[str, Any] = {
        "ok": False,
        "eintraege": [],
        "gesamt": 0,
        "defekte_zeilen": 0,
        "error": None,
    }
    try:
        if not erzaehl_service.ereignisse_existiert():
            antwort["error"] = EREIGNISDATEI_FEHLT
            return antwort

        ergebnis = erzaehl_service.ereignisse_liste(
            jahr=jahr, suche=suche, min_bilder=min_bilder, limit=limit, offset=offset,
            neueste_zuerst=neueste_zuerst,
        )
        antwort["ok"] = True
        antwort["eintraege"] = ergebnis["eintraege"]
        antwort["gesamt"] = ergebnis["gesamt"]
        antwort["defekte_zeilen"] = ergebnis["defekte_zeilen"]
    except Exception as e:  # noqa: BLE001 – der Endpunkt darf nie 500en
        logger.error("Ereignisliste fehlgeschlagen: %s", e)
        antwort["ok"] = False
        antwort["error"] = f"Ereignisliste nicht lesbar ({type(e).__name__})"
    return antwort


@router.get("/ereignisse/{kennung}")
def ereignis_detail(kennung: str) -> Dict[str, Any]:
    """Ein Ereignis mit allen Datei-Kennungen und seinen Geschichten."""
    antwort: Dict[str, Any] = {"ok": False, "ereignis": None, "error": None}
    try:
        if not erzaehl_service.ereignisse_existiert():
            antwort["error"] = EREIGNISDATEI_FEHLT
            return antwort

        detail = erzaehl_service.ereignis_detail(kennung)
        if detail is None:
            antwort["error"] = f"Ereignis '{kennung}' nicht gefunden."
            return antwort

        antwort["ok"] = True
        antwort["ereignis"] = detail
    except Exception as e:  # noqa: BLE001 – der Endpunkt darf nie 500en
        logger.error("Ereignis-Detail fehlgeschlagen: %s", e)
        antwort["ok"] = False
        antwort["error"] = f"Ereignis nicht lesbar ({type(e).__name__})"
    return antwort


@router.get("/ereignisse/{kennung}/personen")
def ereignis_personen(kennung: str) -> Dict[str, Any]:
    """Wer ist auf den Bildern dieses Ereignisses? (06.10.2026)

    Eigener Aufruf, damit die Übersicht sofort steht und die Personen
    nachkommen. Quelle: Gesichter-Zuordnung + bestätigte Namen am Handy
    (``services/gruppen_quiz.personen_auf_bildern``) — nur lesend.
    """
    antwort: Dict[str, Any] = {"ok": False, "personen": None, "error": None}
    try:
        if not erzaehl_service.ereignisse_existiert():
            antwort["error"] = EREIGNISDATEI_FEHLT
            return antwort
        detail = erzaehl_service.ereignis_detail(kennung)
        if detail is None:
            antwort["error"] = f"Ereignis '{kennung}' nicht gefunden."
            return antwort
        ergebnis = gruppen_quiz.personen_auf_bildern(detail.get("datei_kennungen") or [])
        if not ergebnis.get("ok"):
            antwort["error"] = ergebnis.get("fehler") or "Personen nicht verfügbar."
            return antwort
        antwort["ok"] = True
        antwort["personen"] = ergebnis
    except Exception as e:  # noqa: BLE001 – der Endpunkt darf nie 500en
        logger.error("Personen zum Ereignis fehlgeschlagen: %s", e)
        antwort["error"] = f"Personen nicht lesbar ({type(e).__name__})"
    return antwort


@router.get("/ereignisse/{kennung}/bilder-info")
def ereignis_bilder_info(kennung: str) -> Dict[str, Any]:
    """Was ist auf den Bildern, wo entstanden sie? (07.10.2026)

    Beschreibung (Kontaktbogen-Lauf) und Ort (OpenStreetMap-Zuordnung) je Bild,
    dazu die häufigsten Orte. Eigener Aufruf wie die Personen — die Übersicht
    steht sofort, die Angaben kommen nach. Nur lesend.
    """
    antwort: Dict[str, Any] = {"ok": False, "info": None, "error": None}
    try:
        if not erzaehl_service.ereignisse_existiert():
            antwort["error"] = EREIGNISDATEI_FEHLT
            return antwort
        info = erzaehl_service.bilder_info(kennung)
        if info is None:
            antwort["error"] = f"Ereignis '{kennung}' nicht gefunden."
            return antwort
        antwort["ok"] = True
        antwort["info"] = info
    except Exception as e:  # noqa: BLE001 – der Endpunkt darf nie 500en
        logger.error("Bild-Info zum Ereignis fehlgeschlagen: %s", e)
        antwort["error"] = f"Bild-Info nicht lesbar ({type(e).__name__})"
    return antwort


@router.get("/geschichten")
def geschichten(
    ereignis_kennung: Optional[str] = Query(None, max_length=200),
    datei_kennung: Optional[int] = Query(None),
) -> Dict[str, Any]:
    """Geschichten (nur neueste Fassung), optional gefiltert."""
    antwort: Dict[str, Any] = {"ok": False, "geschichten": [], "error": None}
    try:
        antwort["geschichten"] = erzaehl_service.geschichten(
            ereignis_kennung=ereignis_kennung, datei_kennung=datei_kennung,
        )
        antwort["ok"] = True
    except Exception as e:  # noqa: BLE001 – der Endpunkt darf nie 500en
        logger.error("Geschichten-Liste fehlgeschlagen: %s", e)
        antwort["ok"] = False
        antwort["geschichten"] = []
        antwort["error"] = f"Geschichten nicht lesbar ({type(e).__name__})"
    return antwort


class GeschichteEingabe(BaseModel):
    """Eingabe für ``POST /api/erzaehlen/geschichten``."""

    # Bewusst KEIN max_length auf `text`: ein zu langer Text soll als HTTP 400
    # mit deutschem Klartext aus dem Dienst kommen (Auftrag), nicht als
    # generisches Pydantic-422.
    ereignis_kennung: str = Field(..., min_length=1, max_length=200)
    text: str = Field(..., min_length=1)
    quelle: str = Field(..., min_length=1, max_length=20)
    datei_kennung: Optional[int] = None
    ersetzt: Optional[str] = Field(default=None, max_length=100)
    abfrage: Optional[str] = Field(default=None, max_length=2000)
    # G1 (02.11.2026): ``art`` nur "bildgeschichte" | "anlassgeschichte" — ob der
    # Wert gültig ist, prüft der Dienst (HTTP 400 mit deutschem Klartext, wie bei
    # den anderen Prüfungen; kein generisches Pydantic-422). Ohne ``art`` ist die
    # Zeile eine Notiz. ``notiz_bestaetigt`` = „Das ist meine Notiz".
    art: Optional[str] = Field(default=None, max_length=40)
    notiz_bestaetigt: bool = False


@router.post("/geschichten")
def geschichte_speichern(eingabe: GeschichteEingabe) -> Dict[str, Any]:
    """Eine Geschichte anhängen. HTTP 400 mit deutschem Text bei Fehler.

    Die Antwort trägt die gespeicherte Zeile samt Einordnung (``ist_notiz``,
    ``ist_altbestand``, ``art``).
    """
    try:
        zeile = erzaehl_service.geschichte_speichern(
            ereignis_kennung=eingabe.ereignis_kennung,
            text=eingabe.text,
            quelle=eingabe.quelle,
            datei_kennung=eingabe.datei_kennung,
            ersetzt=eingabe.ersetzt,
            abfrage=eingabe.abfrage,
            art=eingabe.art,
            notiz_bestaetigt=eingabe.notiz_bestaetigt,
        )
    except erzaehl_service.GeschichteValidierungsfehler as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001 – kein 500er ohne Klartext
        logger.error("Geschichte speichern fehlgeschlagen: %s", e)
        raise HTTPException(
            status_code=400, detail=f"Geschichte konnte nicht gespeichert werden ({type(e).__name__})."
        ) from e
    return {"ok": True, "geschichte": zeile}


@router.delete("/geschichten/{geschichte_id}")
def geschichte_loeschen(geschichte_id: str) -> Dict[str, Any]:
    """Eine Geschichte löschen (Revisionssicher via Löschmarkierung)."""
    try:
        ergebnis = erzaehl_service.geschichte_loeschen(geschichte_id)
        return ergebnis
    except erzaehl_service.GeschichteValidierungsfehler as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Geschichte löschen fehlgeschlagen: %s", e)
        raise HTTPException(status_code=500, detail="Löschen fehlgeschlagen.") from e


class TitelEingabe(BaseModel):
    """Eingabe für ``POST /api/erzaehlen/ereignisse/{kennung}/titel`` (leer = automatischer Titel)."""

    # Länge prüft der Dienst (deutscher Klartext statt Pydantic-422).
    name: str = Field(default="", max_length=2000)


@router.post("/ereignisse/{kennung}/titel")
def titel_setzen(kennung: str, eingabe: TitelEingabe) -> Dict[str, Any]:
    """Eigenen Titel für einen Anlass setzen (06.10.2026). HTTP 400 mit deutschem Text bei Fehler."""
    try:
        ergebnis = erzaehl_service.titel_setzen(kennung, eingabe.name)
    except erzaehl_service.GeschichteValidierungsfehler as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001 – kein 500er ohne Klartext
        logger.error("Titel speichern fehlgeschlagen: %s", e)
        raise HTTPException(
            status_code=400, detail=f"Titel konnte nicht gespeichert werden ({type(e).__name__})."
        ) from e
    return {"ok": True, **ergebnis}


class BildBeschreibungEingabe(BaseModel):
    fileid: str = Field(..., min_length=1, max_length=30)
    beschreibung: str = Field(default="", max_length=2000)


@router.get("/bild-beschreibung")
def bild_beschreibung_holen(fileid: str = Query(..., min_length=1, max_length=30)) -> Dict[str, Any]:
    """Beschreibung eines Bildes samt Herkunft (G2, 02.11.2026).

    ``gefunden`` sagt, ob es für die fileid in irgendeiner Quelle einen Text gibt;
    ``quelle`` ist ``ki`` | ``hand`` | ``einzel_ki`` (sonst ``null``). ``beschreibung``
    bleibt immer ein String.
    """
    text, herkunft = erzaehl_service.beschreibung_mit_herkunft_holen(fileid)
    return {
        "ok": True,
        "fileid": fileid,
        "beschreibung": text or "",
        "gefunden": bool(text),
        "quelle": herkunft if text else None,
    }


@router.post("/bild-beschreibung")
def bild_beschreibung_speichern(eingabe: BildBeschreibungEingabe) -> Dict[str, Any]:
    return erzaehl_service.beschreibung_speichern(eingabe.fileid, eingabe.beschreibung)


class BildVorschlagEingabe(BaseModel):
    fileid: str = Field(..., min_length=1, max_length=30)


@router.post("/bild-beschreibung/vorschlag")
def bild_beschreibung_vorschlag(eingabe: BildVorschlagEingabe) -> Dict[str, Any]:
    """Vision-Vorschlag für ein Bild (G2). Speichert NICHTS; Fehler als ``{ok: false, grund}`` (HTTP 200).

    Bewusst ``def`` (nicht ``async``): der Aufruf ist blockierend und läuft im Threadpool.
    """
    return bild_beschreibung_vorschlag_dienst.vorschlag_fuer_fileid(eingabe.fileid)


@router.post("/bild-beschreibung/uebernehmen")
def bild_beschreibung_uebernehmen(eingabe: BildBeschreibungEingabe) -> Dict[str, Any]:
    """Einen bestätigten Vorschlag übernehmen: genau eine Zeile mit ``quelle`` ``einzel_ki`` (G2)."""
    return erzaehl_service.beschreibung_uebernehmen_ki(eingabe.fileid, eingabe.beschreibung)


class KiGeschichteEingabe(BaseModel):
    fileid: str = Field(..., min_length=1, max_length=50)
    perspektive: str = Field(default="ich", pattern="^(ich|erzaehler)$")
    ereignis_kennung: Optional[str] = Field(default=None, max_length=200)
    # Seit G1 (02.11.2026) wird ``notiz`` angenommen, aber ignoriert: Das Backend
    # sammelt die Notizen selbst (erzaehl_service.eigene_notizen).
    notiz: Optional[str] = Field(default=None, max_length=2000)
    ort: Optional[str] = Field(default=None, max_length=500)
    datum: Optional[str] = Field(default=None, max_length=50)
    personen: Optional[List[str]] = Field(default=None)
    beschreibung: Optional[str] = Field(default=None, max_length=2000)


@router.post("/ki-geschichte")
def ki_geschichte(eingabe: KiGeschichteEingabe) -> Dict[str, Any]:
    """Generiert eine lebendige Bildgeschichte in Ich-Form oder Erzaehlersicht (31.10.2026)."""
    return erzaehl_service.ki_geschichte_generieren(
        fileid=eingabe.fileid,
        perspektive=eingabe.perspektive,
        ereignis_kennung=eingabe.ereignis_kennung,
        ort=eingabe.ort,
        datum=eingabe.datum,
        personen=eingabe.personen,
        beschreibung=eingabe.beschreibung,
    )

class AnlassGeschichteEingabe(BaseModel):
    """Eingabe zur Erzeugung einer zusammenhängenden Anlass-Geschichte (01.11.2026)."""
    ereignis_kennung: str = Field(..., min_length=1, max_length=200)
    perspektive: str = Field(default="ich", pattern="^(ich|erzaehler)$")
    # Wie oben: angenommen, ignoriert (G1).
    notiz: Optional[str] = Field(default=None, max_length=5000)
    titel: Optional[str] = Field(default=None, max_length=200)
    datum: Optional[str] = Field(default=None, max_length=50)
    ort: Optional[str] = Field(default=None, max_length=500)
    personen: Optional[List[str]] = Field(default=None)
    anzahl_dateien: Optional[int] = Field(default=None)
    beschreibungen: Optional[List[str]] = Field(default=None)


@router.post("/anlass-geschichte")
def anlass_geschichte(eingabe: AnlassGeschichteEingabe) -> Dict[str, Any]:
    """Generiert eine lebendige Anlass-Geschichte für ein gesamtes Ereignis (01.11.2026)."""
    ergebnis = erzaehl_service.anlass_geschichte_generieren(
        ereignis_kennung=eingabe.ereignis_kennung,
        perspektive=eingabe.perspektive,
        titel=eingabe.titel,
        datum=eingabe.datum,
        ort=eingabe.ort,
        personen=eingabe.personen,
        anzahl_dateien=eingabe.anzahl_dateien,
        beschreibungen=eingabe.beschreibungen,
    )
    if not ergebnis.get("ok"):
        raise HTTPException(
            status_code=404 if "nicht gefunden" in (ergebnis.get("fehler") or "") else 400,
            detail=ergebnis.get("fehler") or "Konnte Anlass-Geschichte nicht erstellen.",
        )
    return ergebnis


# ── Aufnahmedatum je Bild (Paket 5, 08.11.2026) ──────────────────────────────

@router.get("/bilder/{fileid}/datum")
def bild_datum_lesen(fileid: str) -> Dict[str, Any]:
    """Aufnahmedatum eines Bildes lesen. **Immer HTTP 200** — ``datum`` ist null, wenn keins bekannt."""
    stand = bild_datum.datum_fuer(fileid)
    return {"ok": True, "fileid": fileid, "datum": stand}


class BildDatumEingabe(BaseModel):
    """Eingabe für ``POST /bilder/{fileid}/datum``. Leerer Text hebt die Korrektur auf."""

    # Format prüft der Dienst (deutscher Klartext statt Pydantic-422).
    datum: str = Field(default="", max_length=50)


@router.post("/bilder/{fileid}/datum")
def bild_datum_setzen(fileid: str, eingabe: BildDatumEingabe) -> Dict[str, Any]:
    """Datum eines Bildes korrigieren (``JJJJ``, ``JJJJ-MM`` oder ``JJJJ-MM-TT``)."""
    try:
        return bild_datum.datum_setzen(fileid, eingabe.datum)
    except bild_datum.BildDatumFehler as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


class DatumUebertragenEingabe(BaseModel):
    """Stapel-Übertrag: ``basis`` setzt ein Datum auf alle Bilder, ``jahr`` verschiebt das Jahr."""

    modus: str = Field(..., pattern="^(basis|jahr)$")
    datum: str = Field(default="", max_length=50)
    zieljahr: Optional[int] = Field(default=None, ge=1000, le=9999)


@router.post("/ereignisse/{kennung}/datum-uebertragen")
def ereignis_datum_uebertragen(kennung: str, eingabe: DatumUebertragenEingabe) -> Dict[str, Any]:
    """Aufnahmedatum auf alle Bilder eines Anlasses übertragen — Stapel mit einem Griff."""
    try:
        return bild_datum.anlass_datum_uebertragen(
            kennung, eingabe.modus, datum=eingabe.datum, zieljahr=eingabe.zieljahr
        )
    except bild_datum.BildDatumFehler as e:
        text = str(e)
        raise HTTPException(
            status_code=404 if "existiert nicht" in text else 400, detail=text
        ) from e


class AnlassgruppenEingabe(BaseModel):
    """Eingabe für ``POST /api/erzaehlen/anlassgruppen`` (12.11.2026).

    Die Längen und Pflichtfelder prüft der Dienst (deutscher Klartext statt
    Pydantic-422).
    """

    titel: str = Field(default="", max_length=400)
    kennungen: List[str] = Field(default_factory=list)
    tage: List[Dict[str, Any]] = Field(default_factory=list)
    gruppe_id: Optional[str] = Field(default=None, max_length=60)
    notiz: Optional[str] = Field(default=None, max_length=4000)


@router.get("/bilder/{fileid}/anlaesse")
def bild_anlaesse(fileid: str) -> Dict[str, Any]:
    """Anlässe, in denen dieses Bild vorkommt (12.11.2026, Sebastians Wunsch:
    „vom Bild aus zum Anlass springen")."""
    kennung = fileid.strip() if isinstance(fileid, str) else ""
    if not kennung or len(kennung) > 30:
        raise HTTPException(status_code=400, detail="Bild-Kennung fehlt oder ist zu lang.")
    try:
        treffer = erzaehl_service.anlaesse_zu_kennungen([kennung], limit=10)
    except Exception as e:  # noqa: BLE001 – nie 500
        logger.warning("Bild-Anlässe nicht lesbar: %s", type(e).__name__)
        raise HTTPException(status_code=503, detail="Anlässe gerade nicht lesbar.")
    return {
        "ok": True,
        "anlaesse": [
            {"kennung": t.get("kennung"), "titel": t.get("titel"), "datum": t.get("datum")}
            for t in treffer
        ],
    }


@router.get("/anlassgruppen")
def anlassgruppen_liste() -> Dict[str, Any]:
    """Alle Anlassgruppen (12.11.2026) — je Gruppe die neueste Fassung."""
    return {"ok": True, "gruppen": anlassgruppen.gruppen_liste()}


@router.post("/anlassgruppen/{gruppe_id}/aufloesen")
def anlassgruppe_aufloesen(gruppe_id: str) -> Dict[str, Any]:
    """Oberanlass auflösen (15.11.2026): die enthaltenen Anlässe bleiben erhalten."""
    ergebnis = anlassgruppen.gruppe_aufloesen(gruppe_id)
    if ergebnis.get("ok") is not True:
        raise HTTPException(status_code=404, detail=ergebnis.get("fehler") or "Nicht gefunden.")
    return ergebnis


@router.post("/anlassgruppen")
def anlassgruppe_speichern(eingabe: AnlassgruppenEingabe) -> Dict[str, Any]:
    """Eine Anlassgruppe anlegen (ohne ``gruppe_id``) oder ändern (mit). Append-only."""
    try:
        ergebnis = anlassgruppen.gruppe_speichern(
            titel=eingabe.titel,
            kennungen=eingabe.kennungen,
            tage=eingabe.tage,
            gruppe_id=eingabe.gruppe_id,
            notiz=eingabe.notiz,
        )
    except anlassgruppen.GruppenFehler as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001 – kein 500er ohne Klartext
        logger.error("Anlassgruppe speichern fehlgeschlagen: %s", e)
        raise HTTPException(
            status_code=400, detail=f"Gruppe konnte nicht gespeichert werden ({type(e).__name__})."
        ) from e
    return {"ok": True, "gruppe": ergebnis}


class OberanlassGeschichteEingabe(BaseModel):
    """Eingabe zum Erzeugen einer Anlassbeschreibung über einen ganzen Oberanlass."""

    perspektive: str = Field(default="ich", pattern="^(ich|erzaehler)$")


@router.get("/anlassgruppen/{gruppe_id}/vorschau")
def anlassgruppe_vorschau(
    gruppe_id: str,
    max_bilder: int = Query(8, ge=1, le=24),
) -> Dict[str, Any]:
    """Chronologische Unteranlässe eines Oberanlasses mit max. ``max_bilder`` Vorschaubildern."""
    ergebnis = erzaehl_service.oberanlass_vorschau(gruppe_id, max_bilder=max_bilder)
    if ergebnis.get("ok") is not True:
        raise HTTPException(
            status_code=404,
            detail=ergebnis.get("fehler") or "Oberanlass nicht gefunden.",
        )
    return ergebnis


@router.post("/anlassgruppen/{gruppe_id}/geschichte")
def anlassgruppe_geschichte(
    gruppe_id: str,
    eingabe: OberanlassGeschichteEingabe,
) -> Dict[str, Any]:
    """Erstellt und speichert (append-only) eine Anlassbeschreibung für den ganzen Oberanlass."""
    try:
        ergebnis = erzaehl_service.oberanlass_geschichte_generieren(
            gruppe_id=gruppe_id,
            perspektive=eingabe.perspektive,
        )
    except Exception as e:  # noqa: BLE001 – kein 500er ohne Klartext
        logger.error("Oberanlass-Geschichte fehlgeschlagen: %s", e)
        raise HTTPException(
            status_code=400,
            detail=f"Anlassbeschreibung konnte nicht erstellt werden ({type(e).__name__}).",
        ) from e
    if ergebnis.get("ok") is not True:
        fehler = ergebnis.get("fehler") or "Konnte Anlassbeschreibung nicht erstellen."
        raise HTTPException(
            status_code=404 if "nicht gefunden" in fehler else 400,
            detail=fehler,
        )
    return ergebnis
