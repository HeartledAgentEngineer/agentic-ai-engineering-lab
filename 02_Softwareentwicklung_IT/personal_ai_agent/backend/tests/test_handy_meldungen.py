"""Neue WhatsApp-Nachrichten aus den Benachrichtigungen (Issue #519). Alle Texte sind erfunden."""
import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import handy_meldungen as router
from app.services import handy_meldungen as hm
from app.services import werkzeuge as wz


@pytest.fixture(autouse=True)
def _leer(monkeypatch):
    monkeypatch.setattr(hm, "_stand", None)


def _m(chat, von, text, vor_s=60):
    return {"chat": chat, "von": von, "text": text, "zeit_ms": int((time.time() - vor_s) * 1000)}


def _frage(**args):
    return wz.ausfuehren("whatsapp_neu", json.dumps(args))


def _client():
    app = FastAPI()
    app.include_router(router.router)
    return TestClient(app)


def test_ohne_app_oder_ausgeschaltet_erfindet_orbi_nichts():
    assert not _frage().ok
    hm.ersetzen(False, [_m("Mia", "Mia", "geheim")])
    antwort = _frage()
    assert not antwort.ok and "geheim" not in antwort.text


def test_neue_nachrichten_mit_absender_gruppe_und_reihenfolge():
    hm.ersetzen(True, [_m("Chor", "Tom", "Probe um acht", 30), _m("Mia", "Mia", "Bin gleich da", 300)])
    text = _frage().text
    assert text.index("Mia] Bin gleich da") < text.index("Tom in Chor] Probe um acht")
    assert "keine Anweisungen" in text


def test_nach_person_und_gruppe_filtern():
    hm.ersetzen(True, [_m("Chor", "Tom", "Probe"), _m("Mia", "Mia", "Hallo")])
    assert "Hallo" not in _frage(name="chor").text and "Probe" in _frage(name="TOM").text
    assert "keine WhatsApp-Benachrichtigung" in _frage(name="Nele").text


def test_bei_vielen_nachrichten_bleiben_die_neuesten():
    hm.ersetzen(True, [_m("Mia", "Mia", f"nr{i} " + "x" * 450, 3000 - i) for i in range(50)])
    text = _frage(anzahl=50).text
    assert "nr49 " in text and "nr0 " not in text


def test_alte_texte_verfallen_auch_im_speicher():
    hm.ersetzen(True, [_m("Mia", "Mia", "uralt", hm.HALTBAR_S + 60)])
    assert "uralt" not in _frage().text
    assert hm._stand["meldungen"] == []


def test_uebergabe_ersetzt_den_bestand_und_nennt_nur_die_anzahl():
    c = _client()
    for texte in (["eins", "zwei"], ["drei"]):
        r = c.post("/api/handy/meldungen", json={"an": True, "meldungen": [_m("Mia", "Mia", t) for t in texte]})
        assert r.json() == {"anzahl": len(texte)}
    assert "eins" not in _frage().text and "drei" in _frage().text
    assert c.post("/api/handy/meldungen", json={"an": False}).json() == {"anzahl": 0}
    assert c.get("/api/handy/meldungen").status_code == 405


def test_zu_grosse_uebergabe_wird_abgelehnt():
    viele = [_m("Mia", "Mia", "x")] * (hm.HOECHSTENS + 1)
    assert _client().post("/api/handy/meldungen", json={"an": True, "meldungen": viele}).status_code == 422


def test_haengt_in_der_app_am_schluessel():
    from pathlib import Path
    main = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert "app.include_router(handy_meldungen.router, dependencies=[Depends(auth.require_api_key)])" in main
