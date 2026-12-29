"""readFREE: PDF nur im Speicher des Agenten lesen."""
import hashlib
import io
import re
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.router.cloud import _dienst, _ergebnis
from app.services import pdf_aendern
from app.services.cloud_pdfs import cloud_pdfs

router = APIRouter(prefix="/api/readfree")
LIMIT = 8 * 1024 * 1024
ZU_GROSS = "PDF zu groß: höchstens 8 MB."


def privat(daten):
    return JSONResponse(daten, headers={"Cache-Control": "no-store"})


def lesen(daten: bytes):
    if len(daten) > LIMIT:
        raise HTTPException(413, ZU_GROSS)
    if not daten.startswith(b"%PDF-"):
        raise HTTPException(422, "Die Datei ist kein PDF.")
    from pdfminer.high_level import extract_text
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    try:
        text = extract_text(io.BytesIO(daten), maxpages=101)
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
    daten = bytearray()
    async for chunk in request.stream():
        if len(daten) + len(chunk) > LIMIT:
            raise HTTPException(413, ZU_GROSS)
        daten.extend(chunk)
    return await run_in_threadpool(lesen, bytes(daten))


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
    satz: str = Field(min_length=1, max_length=200)


class Speichern(Aenderung):
    pruefsumme: str = Field(pattern=r"^[0-9a-f]{64}$")      # aus der Vorschau: Nur was gezeigt wurde, wird gespeichert


def _original(fileid: int, satz: str):
    """Die Summe gilt für Original und Auftrag: Eine andere Änderung braucht eine eigene Vorschau."""
    dienst = _dienst()
    daten = _ergebnis(lambda: dienst.datei_bytes(fileid, max_bytes=LIMIT))
    if not daten.startswith(b"%PDF-"):
        raise HTTPException(422, "Die Datei ist kein PDF.")
    return dienst, daten, hashlib.sha256(satz.encode() + b"\0" + daten).hexdigest()


def _aendern(arbeit):
    try:
        return arbeit()
    except pdf_aendern.PdfAenderungFehler as e:
        raise HTTPException(422, str(e)) from None


@router.post("/aendern/vorschau")
def aendern_vorschau(auftrag: Aenderung):
    """Zeigt, was sich ändern würde. Speichert nichts (Issue #851)."""
    _, daten, summe = _original(auftrag.fileid, auftrag.satz)
    return privat({**_aendern(lambda: pdf_aendern.vorschau(daten, auftrag.satz)), "pruefsumme": summe})


@router.post("/aendern/speichern")
def aendern_speichern(auftrag: Speichern):
    """Legt die neue Fassung neben das Original. Das Original bleibt immer unberührt."""
    dienst, daten, summe = _original(auftrag.fileid, auftrag.satz)
    if summe != auftrag.pruefsumme:
        raise HTTPException(409, "Das PDF oder der Auftrag hat sich inzwischen geändert. Bitte die Vorschau neu ansehen.")
    neu = _aendern(lambda: pdf_aendern.aendern(daten, auftrag.satz))
    if len(neu) > LIMIT:
        raise HTTPException(413, "Die neue Fassung wäre größer als 8 MB und wurde nicht gespeichert.")
    ort = _ergebnis(lambda: dienst.datei_ort(auftrag.fileid))
    tag = date.today()
    stamm = re.sub(r"( \(geändert [\d.]+\))?( \(\d+\))?\.pdf$", "", ort["name"], flags=re.IGNORECASE)
    name = f"{stamm[:150]} (geändert {tag:%d.%m.%Y}).pdf"
    fertig = _ergebnis(lambda: dienst.daneben_speichern(ort["folderid"], name, neu))
    cloud_pdfs.ergaenzen(auftrag.fileid, fertig["name"], fertig["fileid"], tag.isoformat())
    return privat(fertig)
