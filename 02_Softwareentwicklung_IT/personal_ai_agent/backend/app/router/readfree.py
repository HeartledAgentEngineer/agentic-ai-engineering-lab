"""readFREE: PDF nur im Speicher des Agenten lesen."""
import hashlib
import io
import re
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.services.llm_service import llm_service
from app.services.openrouter_client import haerte_payload
from app.router.cloud import _dienst, _ergebnis
from app.services import pdf_aendern, pdf_ergaenzen
from app.services.cloud_pdfs import cloud_pdfs

router = APIRouter(prefix="/api/readfree")
LIMIT = 64 * 1024 * 1024
AENDERN_LIMIT = 8 * 1024 * 1024
ZU_GROSS = "PDF zu groß: höchstens 64 MB."


def privat(daten):
    return JSONResponse(daten, headers={"Cache-Control": "no-store"})


def lesen(daten: bytes):
    if len(daten) > LIMIT:
        raise HTTPException(413, ZU_GROSS)
    if not daten.startswith(b"%PDF-"):
        raise HTTPException(422, "Die Datei ist kein PDF.")
    return _auslesen(io.BytesIO(daten))


def _auslesen(puffer: io.BytesIO):
    from pdfminer.high_level import extract_text
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    try:
        text = extract_text(puffer, maxpages=101, caching=False)
    except PDFPasswordIncorrect:
        raise HTTPException(422, "Das PDF ist mit einem Passwort geschützt.") from None
    except Exception:
        raise HTTPException(422, "Das PDF ist beschädigt und nicht lesbar.") from None
    if text.count("\f") > 100 or len(text) > 500000:
        raise HTTPException(413, "PDF zu umfangreich: höchstens 100 Seiten.")
    teile = []
    for seite, roh in enumerate(text.split("\f"), 1):
        for absatz in re.split(r"\n\s*\n", roh.replace("\u00ad", "")):
            s = " ".join(absatz.split())
            while s:
                ende = len(s) if len(s) <= 500 else (s.rfind(" ", 0, 500) + 1 or 500)
                block, s = s[:ende].strip(), s[ende:].strip()
                ident = hashlib.sha256(f"{seite}:{len(teile)}:{block}".encode()).hexdigest()[:20]
                teile.append({"id": ident, "seite": seite, "text": block})
    if not teile:
        raise HTTPException(422, "Kein lesbarer Text im PDF, vermutlich ein Scan.")
    return privat({"abschnitte": teile})


@router.post("/lokal")
async def lokal(request: Request):
    daten = io.BytesIO()
    async for chunk in request.stream():
        if daten.tell() + len(chunk) > LIMIT:
            raise HTTPException(413, ZU_GROSS)
        daten.write(chunk)
    daten.seek(0)
    if daten.read(5) != b"%PDF-":
        raise HTTPException(422, "Die Datei ist kein PDF.")
    daten.seek(0)
    return await run_in_threadpool(_auslesen, daten)


class Vorleseblock(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/vorlesen")
def vorlesen(block: Vorleseblock):
    if not settings.openrouter_tts_key.strip():
        raise HTTPException(503, "Separater OpenRouter-Vorleseschlüssel fehlt.")
    try:
        client, art = llm_service._vorlese_client()
        if art != "eigener" or client is None:
            raise RuntimeError("Kein Vorlesezugang")
        audio = client.audio.speech.create(
            model=settings.tts_model, voice=settings.tts_voice, input=block.text,
            response_format="mp3", extra_body=haerte_payload({}),
        ).read()
    except Exception:
        # Dienstfehler können Teile der Eingabe enthalten.
        raise HTTPException(502, "Vorlesen über OpenRouter fehlgeschlagen.") from None
    if not audio:
        raise HTTPException(502, "OpenRouter konnte den Abschnitt nicht vorlesen.")
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


class Suche(BaseModel):
    begriff: str = Field(min_length=1, max_length=120)
    nachfrage: bool = False      # wartet auf das laufende Einlesen, stößt keines an


class Auswahl(BaseModel):
    fileid: int = Field(gt=0)


@router.post("/suche")
def suche(anfrage: Suche):
    """PDFs in der ganzen Cloud; beim ersten Mal liest der Agent die Ordner ein und meldet den Fortschritt (Issue #849)."""
    _dienst()
    return privat(_ergebnis(lambda: cloud_pdfs.suche(anfrage.begriff, anfrage.nachfrage)))


@router.post("/cloud")
def cloud(auswahl: Auswahl):
    dienst = _dienst()
    return lesen(_ergebnis(lambda: dienst.datei_bytes(auswahl.fileid, max_bytes=LIMIT)))


class Aenderung(BaseModel):
    fileid: int = Field(gt=0)
    satz: str = Field(min_length=1, max_length=500)


class Speichern(Aenderung):
    pruefsumme: str = Field(pattern=r"^[0-9a-f]{64}$")      # aus der Vorschau: Nur was gezeigt wurde, wird gespeichert


def _pdf(dienst, fileid: int) -> bytes:
    daten = _ergebnis(lambda: dienst.datei_bytes(fileid, max_bytes=AENDERN_LIMIT))
    if not daten.startswith(b"%PDF-"):
        raise HTTPException(422, "Die Datei ist kein PDF.")
    return daten


def _bauen(auftrag: "Aenderung"):
    """(Dienst, Vorschau, neue Fassung). Die Summe gilt für Auftrag und alle beteiligten PDFs: Alles andere braucht eine eigene Vorschau."""
    dienst = _dienst()
    daten, satz = _pdf(dienst, auftrag.fileid), auftrag.satz
    summe = hashlib.sha256(satz.encode() + b"\0" + daten)
    try:
        teile = pdf_ergaenzen.zerlegen(satz)
        if teile is None:
            zeigen, neu = pdf_aendern.vorschau(daten, satz), pdf_aendern.aendern(daten, satz)
        else:
            zweites = None
            if teile["art"] == "anhang":
                treffer = pdf_ergaenzen.zweites_pdf(teile["begriff"], auftrag.fileid,
                                                    _ergebnis(lambda: cloud_pdfs.suche(teile["begriff"])))
                zweites = (treffer, _pdf(dienst, treffer["fileid"]))
                summe.update(b"\0" + str(treffer["fileid"]).encode() + b"\0" + zweites[1])
            zeigen, neu = pdf_ergaenzen.ergaenzen(daten, teile, zweites)
    except pdf_aendern.PdfAenderungFehler as e:
        raise HTTPException(422, str(e)) from None
    return dienst, {**zeigen, "pruefsumme": summe.hexdigest()}, neu


@router.post("/aendern/vorschau")
def aendern_vorschau(auftrag: Aenderung):
    """Zeigt, was sich ändern würde. Speichert nichts (Issue #851)."""
    return privat(_bauen(auftrag)[1])


@router.post("/aendern/speichern")
def aendern_speichern(auftrag: Speichern):
    """Legt die neue Fassung neben das Original. Das Original bleibt immer unberührt."""
    dienst, zeigen, neu = _bauen(auftrag)
    if zeigen["pruefsumme"] != auftrag.pruefsumme:
        raise HTTPException(409, "Das PDF oder der Auftrag hat sich inzwischen geändert. Bitte die Vorschau neu ansehen.")
    if len(neu) > AENDERN_LIMIT:
        raise HTTPException(413, "Die neue Fassung wäre größer als 8 MB und wurde nicht gespeichert.")
    ort = _ergebnis(lambda: dienst.datei_ort(auftrag.fileid))
    tag = date.today()
    stamm = re.sub(r"( \(geändert [\d.]+\))?( \(\d+\))?\.pdf$", "", ort["name"], flags=re.IGNORECASE)
    name = f"{stamm[:150]} (geändert {tag:%d.%m.%Y}).pdf"
    fertig = _ergebnis(lambda: dienst.daneben_speichern(ort["folderid"], name, neu))
    cloud_pdfs.ergaenzen(auftrag.fileid, fertig["name"], fertig["fileid"], tag.isoformat())
    return privat(fertig)
