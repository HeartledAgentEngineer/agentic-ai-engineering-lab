"""readFREE: PDF nur im Speicher des Agenten lesen."""
import hashlib
import io
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.router.cloud import _dienst

router = APIRouter(prefix="/api/readfree")
LIMIT = 8 * 1024 * 1024


def privat(daten):
    return JSONResponse(daten, headers={"Cache-Control": "no-store"})


def lesen(daten: bytes):
    if len(daten) > LIMIT:
        raise HTTPException(413, "PDF zu groß")
    if not daten.startswith(b"%PDF-"):
        raise HTTPException(422, "Keine PDF")
    from pdfminer.high_level import extract_text
    try:
        text = extract_text(io.BytesIO(daten), maxpages=101)
    except Exception:
        raise HTTPException(422, "PDF nicht lesbar") from None
    if text.count("\f") > 100 or len(text) > 500000:
        raise HTTPException(413, "PDF zu umfangreich")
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
        raise HTTPException(422, "Keine Textschicht")
    return privat({"abschnitte": teile})


@router.post("/lokal")
async def lokal(request: Request):
    daten = bytearray()
    async for chunk in request.stream():
        if len(daten) + len(chunk) > LIMIT:
            raise HTTPException(413, "PDF zu groß")
        daten.extend(chunk)
    return await run_in_threadpool(lesen, bytes(daten))


class Suche(BaseModel):
    begriff: str = Field(min_length=1, max_length=120)


class Auswahl(BaseModel):
    fileid: int = Field(gt=0)


@router.post("/suche")
def suche(anfrage: Suche):
    dienst = _dienst()
    try:
        treffer = dienst.suche(anfrage.begriff)
    except Exception:
        raise HTTPException(502, "Cloud nicht erreichbar") from None
    return privat([{"name": e["name"], "fileid": e["fileid"]} for e in treffer
                   if not e["ist_ordner"] and e.get("fileid") and e["name"].lower().endswith(".pdf")][:30])


@router.post("/cloud")
def cloud(auswahl: Auswahl):
    dienst = _dienst()
    try:
        daten = dienst.datei_bytes(auswahl.fileid, max_bytes=LIMIT)
    except Exception:
        raise HTTPException(502, "PDF nicht verfügbar") from None
    return lesen(daten)
