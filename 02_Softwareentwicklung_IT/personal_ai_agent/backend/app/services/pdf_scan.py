"""Eingescannte PDFs lesen (Issue #224, 01.12.2026, Sebastians Wunsch).

Ein Scan hat keine Textschicht: pdfminer liefert leeren Text. Dann werden die
Seiten zu Bildern und gehen paketweise an das Vision-Modell, das den Text
wörtlich wiedergibt. Gelesen werden **alle** Seiten (Sebastians Entscheidung).

* Seitenbilder: Weg A rendert mit ``pypdfium2`` (optional), Weg B zieht die
  eingebetteten Seitenbilder über pdfminer (keine neue Abhängigkeit, Termux).
* Nur über OpenRouter mit erzwungenem ZDR (``OpenRouterZDRClient``) und
  ``data_collection: deny`` — wie bei Fotos.
* Speichert nichts, wirft nie. Ins Log kommen nur Seitenzahl, Dauer und
  Modell, nie Inhalte.
"""
from __future__ import annotations

import base64
import io
import logging
import time
from typing import Any, Dict, List, Optional

from app.config import settings
from app.services.modell_router import MODELL_VISION
from app.services.openrouter_client import OpenRouterZDRClient

logger = logging.getLogger(__name__)

MODELL_SCAN = MODELL_VISION
SEITEN_JE_AUFRUF = 6
MAX_KANTE = 1600
ZEITGRENZE_S = 120
MAX_TOKENS = 8000

SYSTEM_PROMPT = (
    "Du liest eingescannte Dokumentseiten. Gib den Text jeder Seite wörtlich und "
    "vollständig wieder, in der Reihenfolge der Bilder. Beginne jede Seite mit "
    "'[Seite N]'. Ankreuzfelder schreibst du als [x] (angekreuzt) oder [ ] (leer), "
    "Tabellen zeilenweise mit ' | ' zwischen den Spalten. Unleserliches markierst du "
    "als [unleserlich]. Deute, bewerte und fasse nichts zusammen — nur abschreiben."
)


def _schluessel() -> str:
    return (getattr(settings, "openrouter_api_key", "") or "").strip()


def standard_client() -> OpenRouterZDRClient:
    return OpenRouterZDRClient(api_key=_schluessel(), timeout=float(ZEITGRENZE_S))


# ── Seitenbilder ───────────────────────────────────────────────────────────

def _als_jpeg(img: Any, max_kante: int) -> bytes:
    img = img.convert("RGB")
    img.thumbnail((max_kante, max_kante))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82)
    return buf.getvalue()


def _mit_pdfium(pfad: str, max_kante: int) -> Optional[List[bytes]]:
    """Weg A: Seiten rendern. ``None`` = pypdfium2 fehlt oder versagt."""
    try:
        import pypdfium2 as pdfium
    except Exception:
        return None
    try:
        doc = pdfium.PdfDocument(pfad)
        try:
            bilder = []
            for i in range(len(doc)):
                seite = doc[i]
                breite, hoehe = seite.get_size()
                skala = max_kante / max(breite, hoehe, 1)
                bilder.append(_als_jpeg(seite.render(scale=skala).to_pil(), max_kante))
            return bilder
        finally:
            doc.close()
    except Exception as e:  # noqa: BLE001
        logger.info("PDF-Scan: pypdfium2 konnte nicht rendern (%s)", type(e).__name__)
        return None


def _bild_aus_stream(lt_bild: Any) -> Any:
    """Ein eingebettetes Bild (pdfminer LTImage) als Pillow-Bild, sonst ``None``."""
    from PIL import Image

    stream = lt_bild.stream
    filter_namen = [str(getattr(f, "name", f)) for f, _ in stream.get_filters()]
    if filter_namen and filter_namen[-1] in ("DCTDecode", "DCT", "JPXDecode"):
        return Image.open(io.BytesIO(stream.get_rawdata()))
    if not filter_namen or filter_namen[-1] in ("FlateDecode", "Fl"):
        breite, hoehe = lt_bild.srcsize
        bits = lt_bild.bits
        farbraum = str(getattr(lt_bild.colorspace[0], "name", lt_bild.colorspace[0])) \
            if lt_bild.colorspace else ""
        daten = stream.get_data()
        if bits == 1:
            return Image.frombytes("1", (breite, hoehe), daten)
        if bits == 8 and "RGB" in farbraum:
            return Image.frombytes("RGB", (breite, hoehe), daten)
        if bits == 8 and "Gray" in farbraum:
            return Image.frombytes("L", (breite, hoehe), daten)
    return None  # z. B. CCITT/JBIG2: Pillow kann es nicht öffnen


def _eingebettete_bilder(pfad: str, max_kante: int) -> List[bytes]:
    """Weg B: je Seite das größte eingebettete Bild (typisch: der Scan selbst)."""
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTFigure, LTImage
    except Exception:
        return []

    def bilder_in(element: Any) -> List[Any]:
        if isinstance(element, LTImage):
            return [element]
        if isinstance(element, LTFigure):
            return [b for kind in element for b in bilder_in(kind)]
        return []

    ergebnis: List[bytes] = []
    try:
        for seite in extract_pages(pfad):
            kandidaten = [b for element in seite for b in bilder_in(element)]
            kandidaten.sort(key=lambda b: b.srcsize[0] * b.srcsize[1], reverse=True)
            for kandidat in kandidaten:
                try:
                    img = _bild_aus_stream(kandidat)
                except Exception:  # noqa: BLE001
                    img = None
                if img is not None:
                    ergebnis.append(_als_jpeg(img, max_kante))
                    break
    except Exception as e:  # noqa: BLE001
        logger.info("PDF-Scan: eingebettete Bilder nicht lesbar (%s)", type(e).__name__)
        return []
    return ergebnis


def seitenbilder(pfad: str, max_kante: int = MAX_KANTE) -> List[bytes]:
    """JPEG-Bytes je Seite. Leere Liste, wenn nichts geht. Wirft nie."""
    bilder = _mit_pdfium(pfad, max_kante)
    if bilder:
        return bilder
    return _eingebettete_bilder(pfad, max_kante)


# ── Transkribieren ─────────────────────────────────────────────────────────

def _fehler(grund: str, seiten: int = 0) -> Dict[str, Any]:
    return {"ok": False, "text": "", "seiten": seiten, "grund": grund}


def _kopf(von: int, bis: int) -> str:
    return f"--- Seite {von} ---" if von == bis else f"--- Seiten {von}–{bis} ---"


def transkribieren(pfad: str, *, client: Any = None, modell: str = MODELL_SCAN) -> Dict[str, Any]:
    """Scan-PDF -> ``{"ok", "text", "seiten", "grund"}``. Speichert nichts, wirft nie."""
    try:
        bilder = seitenbilder(pfad)
    except Exception:  # noqa: BLE001 — Sicherheitsnetz, seitenbilder wirft eigentlich nie
        bilder = []
    if not bilder:
        return _fehler("Aus der PDF ließen sich keine Seitenbilder gewinnen.")
    if client is None:
        if not _schluessel():
            return _fehler("Kein OpenRouter-Schlüssel eingerichtet — die Seiten wurden nicht "
                           "gelesen.", len(bilder))
        client = standard_client()

    teile_text: List[str] = []
    start = time.monotonic()
    for ab in range(0, len(bilder), SEITEN_JE_AUFRUF):
        paket = bilder[ab:ab + SEITEN_JE_AUFRUF]
        von, bis = ab + 1, ab + len(paket)
        inhalt: List[Dict[str, Any]] = [{
            "type": "text",
            "text": f"Das sind die Seiten {von} bis {bis} des Dokuments." if von != bis
            else f"Das ist Seite {von} des Dokuments.",
        }]
        inhalt += [{"type": "image_url", "image_url": {
            "url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in paket]
        try:
            antwort = client.chat_completion(
                [{"role": "system", "content": SYSTEM_PROMPT},
                 {"role": "user", "content": inhalt}],
                model=modell, temperature=0.0, max_tokens=MAX_TOKENS,
                extra_payload={"provider": {"data_collection": "deny"},
                               "usage": {"include": True}},
            )
            text = antwort["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            logger.warning("PDF-Scan: Seiten %d-%d nicht gelesen (%s), Modell %s",
                           von, bis, type(e).__name__, modell)
            if not teile_text:
                return _fehler("Die Bilderkennung hat die Seiten nicht gelesen "
                               f"({type(e).__name__}).", len(bilder))
            teile_text.append(f"{_kopf(von, len(bilder))}\n[Ab hier nicht gelesen: "
                              "Die Bilderkennung hat abgebrochen.]")
            break
        teile_text.append(f"{_kopf(von, bis)}\n{str(text or '').strip()}")

    logger.info("PDF-Scan: %d Seiten, %.1f s, Modell %s", len(bilder),
                time.monotonic() - start, modell)
    return {"ok": True, "text": "\n\n".join(teile_text), "seiten": len(bilder), "grund": ""}
