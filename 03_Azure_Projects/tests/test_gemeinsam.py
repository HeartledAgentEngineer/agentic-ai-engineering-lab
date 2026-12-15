"""Gemeinsame Offline-Tests aller drei Server (Health) und der Netzsperre der Testumgebung.

Getestet wird das HTTP-Verhalten (Statuscodes, Antwortformen, Anmeldemodus),
nicht Azure selbst; die echten Aufrufe belegt der Live-Smoke-Test.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ReadFree.server import main as readfree
from shotReader.server import main as shotreader
from TypeFree.server import main as typefree

# Diese Tests prüfen das Fachverhalten; die Anmeldung prüft tests/test_auth.py.
pytestmark = pytest.mark.usefixtures("lokal_offen")


def test_healthz_aller_drei_dienste():
    for app, name in (
        (typefree.app, "typefree-azure"),
        (readfree.app, "readfree-azure"),
        (shotreader.app, "shotreader-azure"),
    ):
        with TestClient(app) as client:
            antwort = client.get("/healthz")
        assert antwort.status_code == 200
        daten = antwort.json()
        assert daten["status"] == "ok"
        assert daten["service"] == name
        assert isinstance(daten["llm_wege_verfuegbar"], list)
        assert daten["client_auth"] == "lokal_offen"


def test_netzsperre_der_testumgebung_greift():
    """Kein Test darf ins Netz: echte Verbindungen scheitern sofort (conftest.netzsperre)."""
    import socket

    with pytest.raises(RuntimeError, match="Netzsperre"):
        socket.create_connection(("login.microsoftonline.com", 443), timeout=1)


def test_healthz_gibt_keine_konfigurationswerte_aus(monkeypatch):
    """R12-2: /healthz ist offen erreichbar und nennt nur Booleans, keine Werte."""
    from fastapi.testclient import TestClient

    from TypeFree.server import main as typefree

    monkeypatch.setenv("AZURE_SPEECH_REGION", "sk-geheim-falsch-eingetragen")  # pii-schranke: erlaubt
    with TestClient(typefree.app) as client:
        antwort = client.get("/healthz")
    assert "sk-geheim" not in antwort.text
    assert antwort.json()["azure"]["speech_region_gesetzt"] is True


def test_readfree_ungueltige_stimme_ist_422():
    """R15-3: eine Stimme, die das SSML-XML aufbrechen würde, ist ein Eingabefehler."""
    from fastapi.testclient import TestClient

    from ReadFree.server import main as readfree

    with TestClient(readfree.app) as client:
        antwort = client.post("/api/v1/speak", json={"text": "Hallo", "stimme": "x'/><evil/>"})
    assert antwort.status_code == 422


def test_smoke_zeigt_fehlertext_nur_mit_details():
    """R15-2: der Live-Test gibt Azure-Abbruchtexte nur mit --details aus."""
    import importlib.util
    from pathlib import Path

    pfad = Path(__file__).resolve().parents[1] / "shared_core" / "test_smoke.py"
    spec = importlib.util.spec_from_file_location("smoke_modul", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    fehler = RuntimeError("CancellationDetails: geheimer Text")
    assert "geheimer" not in modul._fehlertext(fehler, False)
    assert "geheimer" in modul._fehlertext(fehler, True)


def test_shotreader_ungueltige_stimme_ist_422_auch_ohne_ocr_text(monkeypatch):
    """R16-3: die Stimme wird vor der OCR geprüft, auch ein leeres Bild ergibt 422."""
    from fastapi.testclient import TestClient

    from shared_core import azure_free_core as kern

    monkeypatch.setattr(kern, "extract_text_from_image_azure", lambda daten: "")
    with TestClient(shotreader.app) as client:
        antwort = client.post(
            "/api/v1/ocr-und-vorlesen",
            files={"bild": ("b.png", b"\x89PNG", "image/png")},
            data={"stimme": "x'/><evil/>"},
        )
    assert antwort.status_code == 422


def test_smoke_llm_fehler_nur_klasse_ohne_details():
    """R16-2: auch LLM-Fehler zeigen ohne --details nur die Klasse."""
    from pathlib import Path

    quelle = (Path(__file__).resolve().parents[1] / "shared_core" / "test_smoke.py").read_text(encoding="utf-8")
    llm_zweig = quelle[quelle.index("core.smooth_dictation_text(probe)"):quelle.index("fehler_zeilen =")]
    assert "str(fehler)" not in llm_zweig
    assert "_fehlertext(fehler, args.details)" in llm_zweig
