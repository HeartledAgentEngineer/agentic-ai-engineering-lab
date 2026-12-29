"""Tests: Router /api/mail — alles OHNE Netz.

Der Router wird ueber die ECHTE App mit dem TestClient geprueft; der Dienst
laeuft echt durch, nur die IMAP-Verbindung ist eine Attrappe (ausgetauscht am
`_verbinden_mit_grund`). So ist die Verdrahtung selbst bewiesen — und es wird
nie ein echtes Postfach angefasst.

Aufruf: cd backend && .venv/Scripts/python -m pytest tests/test_mail_router.py -q
"""

import json
import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from app.config import settings  # noqa: E402
from app.services import mail_service as service_mod  # noqa: E402
from app.routen import alle_routen

MAIL_JSON = {
    "konten": [
        {"name": "gmail", "adresse": "probe@example.com", "host": "imap.gmail.com",
         "port": 993, "passwort": "streng-geheim"},
        {"name": "outlook", "adresse": "probe2@example.com", "host": "outlook.office365.com",
         "port": 993, "passwort": "noch-geheimer"},
    ]
}


@pytest.fixture()
def client(monkeypatch):
    """TestClient gegen die echte App, ohne API-Key-Schutz der .env."""
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setattr(settings, "api_key", None)
    return TestClient(app)


@pytest.fixture()
def konten_datei(tmp_path, monkeypatch):
    """Synthetische Konten-Datei an der Stelle der echten mail.json."""
    datei = tmp_path / "mail.json"
    datei.write_text(json.dumps(MAIL_JSON), encoding="utf-8")
    monkeypatch.setenv("HEYAGENT_MAIL_JSON", str(datei))
    return datei


def test_route_ist_eingehaengt(client):
    """GET /api/mail/diagnose existiert in der App."""
    from app.main import app

    pfade = {getattr(route, "path", None) for route in alle_routen(app)}
    assert "/api/mail/diagnose" in pfade


def test_diagnose_meldet_anmeldung_pro_konto(client, konten_datei, monkeypatch):
    """Echter Dienst + Attrappe: Login abgelehnt → 200 mit Kategorie und ohne Passwort."""
    monkeypatch.setattr(service_mod, "_verbinden_mit_grund",
                        lambda konto, verbinder=None: (None, "anmeldung"))
    antwort = client.get("/api/mail/diagnose")
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["ok"] is True and daten["alle_ok"] is False
    assert [k["name"] for k in daten["konten"]] == ["gmail", "outlook"]
    assert all(k["grund"] == "anmeldung" for k in daten["konten"])
    assert "streng-geheim" not in antwort.text and "noch-geheimer" not in antwort.text


def test_diagnose_verbindungsfehler_wird_gemeldet(client, konten_datei, monkeypatch):
    monkeypatch.setattr(service_mod, "_verbinden_mit_grund",
                        lambda konto, verbinder=None: (None, "verbindung"))
    daten = client.get("/api/mail/diagnose").json()
    assert all(k["grund"] == "verbindung" for k in daten["konten"])
    assert "nicht erreichbar" in daten["konten"][0]["hinweis"]


def test_diagnose_ohne_datei_ist_ehrlich(client, tmp_path, monkeypatch):
    monkeypatch.setenv("HEYAGENT_MAIL_JSON", str(tmp_path / "gibt-es-nicht.json"))
    daten = client.get("/api/mail/diagnose").json()
    assert daten["konten"] == [] and daten["alle_ok"] is False
    assert "noch nicht eingerichtet" in daten["hinweis"]
