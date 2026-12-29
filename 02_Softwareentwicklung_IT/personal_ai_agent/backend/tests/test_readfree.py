"""Nur synthetische PDF-Daten."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.router import readfree as rf


def demo():
    text = b"BT /F1 14 Tf 50 700 Td (Testseite Alpha) Tj ET"
    objekte = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream"]
    pdf = b"%PDF-1.4\n"
    xref = b"xref\n0 6\n0000000000 65535 f \n"
    for nr, obj in enumerate(objekte, 1):
        xref += b"%010d 00000 n \n" % len(pdf)
        pdf += b"%d 0 obj\n" % nr + obj + b"\nendobj\n"
    return pdf + xref + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % len(pdf)


def test_lokal_cloud(monkeypatch):
    async def empfang():
        return {"type":"http.request", "body":demo()}
    lokal = asyncio.run(rf.lokal(Request({"type":"http"}, empfang)))
    def download(nr, max_bytes):
        assert nr == 7 and max_bytes == rf.LIMIT
        return demo()
    monkeypatch.setattr(rf, "_dienst", lambda: SimpleNamespace(datei_bytes=download))
    cloud = rf.cloud(rf.Auswahl(fileid=7))
    assert cloud.body == lokal.body and cloud.headers["cache-control"] == "no-store"
    block = json.loads(lokal.body)["abschnitte"][0]
    assert block["id"] and block["seite"] == 1 and block["text"] == "Testseite Alpha"


@pytest.mark.parametrize("daten,code", [(b"falsch",422),(b"%PDF-kaputt",422),(b"x"*(rf.LIMIT+1),413)], ids=["kein-pdf","kaputt","zu-gross"])
def test_fehler(daten, code):
    with pytest.raises(HTTPException) as e:
        rf.lesen(daten)
    assert e.value.status_code == code


def test_suche(monkeypatch):
    def suche(q):
        return [dict(name=name, ist_ordner=ordner, fileid=4)
                for name, ordner in [("A.PDF",False),("B.PDF",True),("C.txt",False)]]
    monkeypatch.setattr(rf, "_dienst", lambda: SimpleNamespace(suche=suche))
    assert json.loads(rf.suche(rf.Suche(begriff="A")).body) == [{"name":"A.PDF","fileid":4}]
