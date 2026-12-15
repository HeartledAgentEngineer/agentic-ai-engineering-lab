"""Tests: Sonos-Boxen im WLAN suchen (SSDP, 12.11.2026).

Synthetisch: Suchnachricht und Antwort-Auswertung sind reine Funktionen; der
Socket-Teil wird hier nie live ausgeführt (der echte Suchlauf läuft auf
Sebastians Tipp am Handy — nichts wird dabei geschaltet oder gespeichert).
"""
from __future__ import annotations

import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from app.services import sonos_drop as sd  # noqa: E402


def _antwort(release="200", typ="ZonePlayer", server="Linux UPnP/1.0 Sonos/70.3-35220"):
    """Eine synthetische SSDP-Antwort wie sie eine Sonos-Box schickt."""
    st = f"urn:schemas-upnp-org:device:{typ}:1"
    return (
        f"HTTP/1.1 {release} OK\r\n"
        "CACHE-CONTROL: max-age = 1800\r\n"
        "EXT:\r\n"
        "LOCATION: http://192.168.178.105:1400/xml/device_description.xml\r\n"
        f"SERVER: {server}\r\n"
        f"ST: {st}\r\n"
        f"USN: uuid:RINCON_000E58A7B12301400::{st}\r\n\r\n"
    ).encode("ascii")


def test_suchnachricht_ist_ein_m_search():
    roh = sd.m_search_bytes()
    assert isinstance(roh, bytes)
    text = roh.decode("ascii")
    assert text.startswith("M-SEARCH * HTTP/1.1")
    assert "239.255.255.250:1900" in text
    assert 'MAN: "ssdp:discover"' in text
    assert "ZonePlayer" in text


def test_antworten_werden_zu_eindeutigen_box_adressen():
    meldungen = [
        (_antwort(), "192.168.178.105"),
        (_antwort(), "192.168.178.105"),          # zweite Antwort derselben Box
        (_antwort(), "192.168.178.77"),
    ]
    assert sd.boxen_aus_meldungen(meldungen) == ["192.168.178.105", "192.168.178.77"]


def test_fremdgeraete_zaehlen_nicht():
    fremd = _antwort(typ="MediaRenderer", server="SomeTV/1.0 UPnP/1.1")
    ergebnis = sd.boxen_aus_meldungen([(fremd, "192.168.178.50"), (_antwort(), "192.168.178.105")])
    assert ergebnis == ["192.168.178.105"]


def test_kaputte_eintraege_werden_uebersprungen():
    meldungen = [
        None,
        ("x",),                                    # kein Paar
        (b"M-SEARCH? kein 200\r\n\r\n", "192.168.178.9"),
        (_antwort(release="404"), "192.168.178.8"),
    ]
    assert sd.boxen_aus_meldungen(meldungen) == []
    assert sd.boxen_aus_meldungen(None) == []
    assert sd.boxen_aus_meldungen([]) == []


def test_suchen_meldet_fehler_als_klartext(monkeypatch):
    import socket as sockmod

    class Kaputt:
        def __enter__(self):
            raise OSError("kein Netz")

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(sockmod, "socket", lambda *a, **k: Kaputt())
    ergebnis = sd.boxen_suchen(timeout_s=0.5)
    assert ergebnis["ok"] is False
    assert "Suche nicht möglich" in ergebnis["fehler"]
    assert ergebnis["boxen"] == []


def test_suchen_ohne_antworten_ist_ehrlich(monkeypatch):
    import socket as sockmod

    class Taube:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def setsockopt(self, *a):
            return None

        def settimeout(self, *a):
            return None

        def sendto(self, *a):
            return None

        def recvfrom(self, *a):
            raise sockmod.timeout()

    monkeypatch.setattr(sockmod, "socket", lambda *a, **k: Taube())
    ergebnis = sd.boxen_suchen(timeout_s=0.6)
    assert ergebnis["ok"] is True and ergebnis["boxen"] == []
    assert "Keine Sonos-Boxen gefunden" in ergebnis["meldung"]


def test_route_suchen_liefert_die_liste(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    aufrufe = {"n": 0}

    def fake():
        aufrufe["n"] += 1
        return {"ok": True, "boxen": ["192.168.178.105"], "meldung": "1 Box(en) gefunden — jetzt speichern."}

    monkeypatch.setattr(sd, "boxen_suchen", fake)
    client = TestClient(app)
    antwort = client.post("/api/sonos/suchen")
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["boxen"] == ["192.168.178.105"] and aufrufe["n"] == 1
