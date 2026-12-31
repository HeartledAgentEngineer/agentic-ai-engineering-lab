"""Nur synthetische PDF-Daten."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.router import readfree as rf
from app.services.pcloud_service import PCloudZuGross


def demo(fuellung=0):
    text = b"BT /F1 14 Tf 50 700 Td (Testseite Alpha) Tj ET"
    objekte = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream"]
    pdf = b"%PDF-1.4\n"
    xref = b"xref\n0 6\n0000000000 65535 f \n"
    if fuellung:
        objekte.append(b"<< /Length %d >>\nstream\n" % fuellung + b"x" * fuellung + b"\nendstream")
        xref = xref.replace(b"0 6", b"0 7")
    for nr, obj in enumerate(objekte, 1):
        xref += b"%010d 00000 n \n" % len(pdf)
        pdf += b"%d 0 obj\n" % nr + obj + b"\nendobj\n"
    return pdf + xref + (b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % len(pdf)).replace(b"/Size 6", b"/Size 7" if fuellung else b"/Size 6")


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


def test_passwort_und_scan_haben_eigene_meldungen(monkeypatch):
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    def gesperrt(*_a, **_k):
        raise PDFPasswordIncorrect
    for ersatz, wort in ((gesperrt, "Passwort"), (lambda *_a, **_k: "", "Scan")):
        monkeypatch.setattr("pdfminer.high_level.extract_text", ersatz)
        with pytest.raises(HTTPException) as e:
            rf.lesen(b"%PDF-1.4")
        assert e.value.status_code == 422 and wort in e.value.detail


def test_zu_grosse_cloud_datei_meldet_die_groesse(monkeypatch):
    def download(_nr, max_bytes):
        raise PCloudZuGross("Datei ist zu gross")
    monkeypatch.setattr(rf, "_dienst", lambda: SimpleNamespace(datei_bytes=download))
    with pytest.raises(HTTPException) as e:
        rf.cloud(rf.Auswahl(fileid=7))
    assert e.value.status_code == 413


def test_suche(monkeypatch):
    stand = {"treffer": [], "laeuft": True, "fertig": 1, "gesamt": 9}
    monkeypatch.setattr(rf, "_dienst", lambda: None)
    monkeypatch.setattr(rf, "cloud_pdfs", SimpleNamespace(suche=lambda q, n: stand if (q, n) == ("A", True) else None))
    antwort = rf.suche(rf.Suche(begriff="A", nachfrage=True))
    assert json.loads(antwort.body) == stand and antwort.headers["cache-control"] == "no-store"


def test_grosse_anleitung_lokal_und_cloud(monkeypatch):
    daten = demo(12 * 1024 * 1024)
    assert rf.AENDERN_LIMIT < len(daten) < rf.LIMIT
    teile = iter([daten[:3], daten[3:]])
    async def empfang():
        block = next(teile)
        return {"type": "http.request", "body": block, "more_body": len(block) == 3}
    lokal = asyncio.run(rf.lokal(Request({"type": "http"}, empfang)))
    monkeypatch.setattr(rf, "_dienst", lambda: SimpleNamespace(datei_bytes=lambda nr, max_bytes: daten))
    assert lokal.body == rf.cloud(rf.Auswahl(fileid=7)).body
    assert json.loads(lokal.body)["abschnitte"][0]["text"] == "Testseite Alpha"

def test_vorlesen_nur_mit_separatem_schluessel(monkeypatch):
    aufrufe = []
    def erstellen(**kwargs):
        aufrufe.append(kwargs)
        return SimpleNamespace(read=lambda: b"mp3")
    client = SimpleNamespace(audio=SimpleNamespace(speech=SimpleNamespace(create=erstellen)))
    monkeypatch.setattr(rf.llm_service, "_vorlese_client", lambda: (client, "eigener"))
    block = rf.Vorleseblock(text="Originaltext Test")
    monkeypatch.setattr(rf.settings, "openrouter_tts_key", " ")
    with pytest.raises(HTTPException) as exc:
        rf.vorlesen(block)
    assert exc.value.status_code == 503 and not aufrufe
    monkeypatch.setattr(rf.settings, "openrouter_tts_key", "test")
    audio = rf.vorlesen(block)
    assert [a["input"] for a in aufrufe] == [block.text]
    provider = aufrufe[0]["extra_body"]["provider"]
    assert provider["zdr"] and provider["data_collection"] == "deny"
    monkeypatch.setattr(rf.llm_service, "_vorlese_client", lambda: (client, "haupt"))
    with pytest.raises(HTTPException):
        rf.vorlesen(block)
    assert len(aufrufe) == 1
    assert audio.body == b"mp3" and audio.headers["cache-control"] == "no-store"
