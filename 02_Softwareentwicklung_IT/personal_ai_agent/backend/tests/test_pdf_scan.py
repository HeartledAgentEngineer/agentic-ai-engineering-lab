"""Tests: eingescannte PDFs lesen (Issue #224, 01.12.2026).

Offline: Die Test-PDFs entstehen hier mit Pillow aus erfundenen Bildern (keine
Textschicht, wie ein Scan). Das Vision-Modell ist ein Fake-Client, es gibt kein Netz.

Aufruf:
    cd backend && .venv/Scripts/python -m pytest tests/test_pdf_scan.py -q
"""
from __future__ import annotations

import io
import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from PIL import Image, ImageDraw  # noqa: E402

from app.services import datei_suche  # noqa: E402
from app.services import pdf_scan  # noqa: E402
from app.services import werkzeuge as wz  # noqa: E402


def _scan_pdf(pfad, seiten: int) -> None:
    """Erfundene „eingescannte" PDF: jede Seite ist nur ein Bild."""
    bilder = []
    for nr in range(1, seiten + 1):
        img = Image.new("RGB", (620, 877), "white")
        ImageDraw.Draw(img).text((40, 40), f"Testbogen Seite {nr}", fill="black")
        bilder.append(img)
    bilder[0].save(str(pfad), "PDF", save_all=True, append_images=bilder[1:], resolution=72)


class FakeClient:
    """Merkt sich jeden Aufruf und antwortet mit einem erfundenen Seitentext."""

    def __init__(self, fehler: Exception | None = None):
        self.aufrufe = []
        self.fehler = fehler

    def chat_completion(self, messages, model, temperature=0.7, max_tokens=None,
                        extra_payload=None):
        self.aufrufe.append({"messages": messages, "model": model,
                             "extra_payload": extra_payload or {}})
        if self.fehler:
            raise self.fehler
        teile = messages[-1]["content"]
        n = sum(1 for t in teile if t.get("type") == "image_url")
        return {"choices": [{"message": {"content": f"erfundener Text fuer {n} Seiten"}}]}


@pytest.fixture
def speicher(tmp_path, monkeypatch):
    wurzel = tmp_path / "shared"
    (wurzel / "Download").mkdir(parents=True)
    monkeypatch.setattr(datei_suche, "_STORAGE_WURZEL", str(wurzel))
    monkeypatch.setattr(datei_suche, "_FALLBACK_WURZELN", [str(wurzel)])
    return wurzel


# ── Seitenbilder ───────────────────────────────────────────────────────────

def _ist_jpeg(roh: bytes) -> bool:
    return Image.open(io.BytesIO(roh)).format == "JPEG"


def test_seitenbilder_ohne_pdfium_ueber_eingebettete_bilder(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_scan, "_mit_pdfium", lambda pfad, max_kante: None)
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 3)
    bilder = pdf_scan.seitenbilder(str(pdf))
    assert len(bilder) == 3
    assert all(_ist_jpeg(b) for b in bilder)


def test_seitenbilder_mit_pdfium(tmp_path):
    pytest.importorskip("pypdfium2")
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 2)
    bilder = pdf_scan.seitenbilder(str(pdf))
    assert len(bilder) == 2
    assert all(_ist_jpeg(b) for b in bilder)


def test_seitenbilder_halten_die_kantenlaenge_ein(tmp_path):
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 1)
    roh = pdf_scan.seitenbilder(str(pdf), max_kante=300)[0]
    assert max(Image.open(io.BytesIO(roh)).size) <= 300


def test_seitenbilder_kaputte_datei_wirft_nicht(tmp_path):
    pdf = tmp_path / "kaputt.pdf"
    pdf.write_bytes(b"%PDF-1.4 kein echtes pdf")
    assert pdf_scan.seitenbilder(str(pdf)) == []


# ── Transkribieren ─────────────────────────────────────────────────────────

def test_transkribieren_alle_seiten_in_paketen(tmp_path):
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 7)
    client = FakeClient()
    erg = pdf_scan.transkribieren(str(pdf), client=client)
    assert erg["ok"] and erg["seiten"] == 7
    assert len(client.aufrufe) == 2  # 6 + 1
    anzahl = [sum(1 for t in a["messages"][-1]["content"] if t.get("type") == "image_url")
              for a in client.aufrufe]
    assert anzahl == [6, 1]
    text = erg["text"]
    assert text.index("--- Seiten 1–6 ---") < text.index("--- Seite 7 ---")


def test_transkribieren_verlangt_datenschutz(tmp_path):
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 1)
    client = FakeClient()
    pdf_scan.transkribieren(str(pdf), client=client)
    aufruf = client.aufrufe[0]
    assert aufruf["extra_payload"]["provider"]["data_collection"] == "deny"
    assert aufruf["model"] == pdf_scan.MODELL_SCAN


def test_transkribieren_ohne_schluessel_ruft_nichts(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_scan, "_schluessel", lambda: "")
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 1)
    erg = pdf_scan.transkribieren(str(pdf))
    assert not erg["ok"] and "Schlüssel" in erg["grund"]


def test_transkribieren_fehler_im_dienst_wirft_nicht(tmp_path):
    pdf = tmp_path / "scan.pdf"
    _scan_pdf(pdf, 2)
    erg = pdf_scan.transkribieren(str(pdf), client=FakeClient(fehler=RuntimeError("weg")))
    assert not erg["ok"] and erg["grund"]


def test_transkribieren_ohne_seitenbilder(tmp_path):
    pdf = tmp_path / "kaputt.pdf"
    pdf.write_bytes(b"%PDF-1.4 kein echtes pdf")
    client = FakeClient()
    erg = pdf_scan.transkribieren(str(pdf), client=client)
    assert not erg["ok"] and client.aufrufe == []


# ── Werkzeug datei_ansehen ─────────────────────────────────────────────────

def test_datei_ansehen_liest_scan_per_bilderkennung(speicher, monkeypatch):
    pdf = speicher / "Download" / "testbogen.pdf"
    _scan_pdf(pdf, 2)
    monkeypatch.setattr(pdf_scan, "transkribieren", lambda pfad, **kw: {
        "ok": True, "text": "--- Seiten 1–2 ---\nTestbogen", "seiten": 2, "grund": ""})
    e = wz.ausfuehren("datei_ansehen", {"pfad": str(pdf)})
    assert e.ok and "Testbogen" in e.text
    assert "eingescannt" in e.text and "2 Seiten" in e.text
    assert e.bilder == []


def test_datei_ansehen_scan_fehler_wird_gemeldet(speicher, monkeypatch):
    pdf = speicher / "Download" / "testbogen.pdf"
    _scan_pdf(pdf, 1)
    monkeypatch.setattr(pdf_scan, "transkribieren", lambda pfad, **kw: {
        "ok": False, "text": "", "seiten": 1, "grund": "Kein OpenRouter-Schlüssel"})
    e = wz.ausfuehren("datei_ansehen", {"pfad": str(pdf)})
    assert not e.ok and "Kein OpenRouter-Schlüssel" in e.text


def test_datei_ansehen_text_pdf_braucht_keine_bilderkennung(speicher, monkeypatch):
    pdf = speicher / "Download" / "brief.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(datei_suche, "_pdf_text", lambda pfad: "Erfundener Brieftext")
    aufgerufen = []
    monkeypatch.setattr(pdf_scan, "transkribieren",
                        lambda pfad, **kw: aufgerufen.append(pfad) or {})
    e = wz.ausfuehren("datei_ansehen", {"pfad": str(pdf)})
    assert e.ok and "Erfundener Brieftext" in e.text
    assert aufgerufen == []


def test_datei_ansehen_langer_scan_wird_mit_hinweis_gekuerzt(speicher, monkeypatch):
    pdf = speicher / "Download" / "dick.pdf"
    _scan_pdf(pdf, 1)
    block = wz.MAX_ZEICHEN_SCAN // 3
    lang = "--- Seiten 1–6 ---\n" + "".join(
        f"[Seite {n}]\n" + "x" * block + "\n" for n in range(1, 6))
    monkeypatch.setattr(pdf_scan, "transkribieren", lambda pfad, **kw: {
        "ok": True, "text": lang, "seiten": 40, "grund": ""})
    e = wz.ausfuehren("datei_ansehen", {"pfad": str(pdf)})
    assert e.ok and "gekürzt" in e.text
    assert "Seite 3 von 40" in e.text  # die Schnittstelle liegt in Seite 3
    assert len(e.text) < wz.MAX_ZEICHEN_SCAN + 400
