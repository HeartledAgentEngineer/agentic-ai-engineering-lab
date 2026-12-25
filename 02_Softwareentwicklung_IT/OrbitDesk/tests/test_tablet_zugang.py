"""Zugang zum Ansehen für ein Gerät im privaten Netz (#481)."""
from __future__ import annotations

import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from orbitdesk import tablet_zugang as tz

GERAET = "100.64.0.7"


@pytest.fixture
def aufbau(tmp_path):
    gesehen: list[tuple[str, str | None]] = []

    class Ziel(BaseHTTPRequestHandler):
        def log_message(self, *a):
            return

        def do_GET(self):
            gesehen.append((self.path, self.headers.get("Authorization")))
            roh = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

    ziel = ThreadingHTTPServer(("127.0.0.1", 0), Ziel)
    pfad = tmp_path / "tablet.json"
    dienst = tz.TabletZugang(GERAET, 0, ziel_port=ziel.server_address[1], pfad=pfad, ziel_token_fn=lambda: "pc-token")
    for s in (ziel, dienst):
        threading.Thread(target=s.serve_forever, daemon=True).start()

    def ruf(weg, *, methode="GET", schluessel=None, von=GERAET):
        kopf = {}
        if von:
            kopf["X-Forwarded-For"] = von
        if schluessel is not None:
            kopf["Authorization"] = "Bearer " + schluessel
        v = http.client.HTTPConnection("127.0.0.1", dienst.server_address[1], timeout=5)
        v.request(methode, weg, headers=kopf)
        a = v.getresponse()
        text = a.read().decode()
        v.close()
        return a.status, text

    yield ruf, gesehen, pfad
    for s in (dienst, ziel):
        s.shutdown()
        s.server_close()


def test_daten_nur_mit_geraeteschluessel_und_pc_token_bleibt_innen(aufbau):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/api/board")[0] == 401
    assert ruf("/api/board", schluessel="falsch")[0] == 401
    assert ruf("/api/board", schluessel="pc-token")[0] == 401
    assert gesehen == []
    status, text = ruf("/api/board", schluessel=neu)
    assert status == 200 and "pc-token" not in text
    assert gesehen == [("/api/board", "Bearer pc-token")]
    assert neu not in pfad.read_text(encoding="utf-8")


@pytest.mark.parametrize("von", [None, "100.64.0.8", "127.0.0.1", GERAET + ", 100.64.0.8"])
def test_fremdes_geraet_bekommt_nichts(aufbau, von):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/leitwarte", von=von)[0] == 403
    assert ruf("/api/board", schluessel=neu, von=von)[0] == 403
    assert gesehen == []


@pytest.mark.parametrize("weg", ["/api/verwaltung", "/api/chat/mitlesen", "/api/hermes/kosten/alle", "/api/orbi/verlauf",
                                 "/api/steuerung", "/api/entscheidungen", "/api/terminal/0123456789ab", "/api/board/neu",
                                 "/api/board/", "/api/%62oard"])
def test_nicht_freigegebene_adressen_enden_hier(aufbau, weg):
    ruf, gesehen, pfad = aufbau
    assert ruf(weg, schluessel=tz.schluessel_anlegen(pfad))[0] == 403
    assert gesehen == []


@pytest.mark.parametrize("frage, weiter", [("?zeitraum=monat", "monat"), ("", "woche"), ("?zeitraum=x%26y=1&z=2", "woche")])
def test_kosten_je_chat_nur_mit_schluessel_und_bekanntem_zeitraum(aufbau, frage, weiter):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/api/hermes/kosten" + frage)[0] == 401 and gesehen == []
    assert ruf("/api/hermes/kosten" + frage, schluessel=neu)[0] == 200
    assert gesehen == [("/api/hermes/kosten?zeitraum=" + weiter, "Bearer pc-token")]


@pytest.mark.parametrize("methode", ["POST", "PUT", "PATCH", "DELETE"])
def test_bedienen_geht_nicht(aufbau, methode):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    for weg in ("/api/board", "/api/anmelden", "/api/steuerung", "/api/orbi/frage", "/api/mcp"):
        assert ruf(weg, methode=methode, schluessel=neu)[0] == 403
    assert gesehen == []


def test_neuer_schluessel_und_sperre_wirken_sofort(aufbau):
    ruf, _, pfad = aufbau
    alt = tz.schluessel_anlegen(pfad)
    assert ruf("/api/version", schluessel=alt)[0] == 200
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/api/version", schluessel=alt)[0] == 401
    assert ruf("/api/version", schluessel=neu)[0] == 200
    tz.sperren(pfad)
    assert ruf("/api/version", schluessel=neu)[0] == 401


def test_raten_wird_gebremst(aufbau):
    ruf, _, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    for _ in range(tz.MAX_FEHLVERSUCHE):
        assert ruf("/api/version", schluessel="falsch")[0] == 401
    assert ruf("/api/version", schluessel="falsch")[0] == 429
    assert ruf("/api/version", schluessel=neu)[0] == 200      # der richtige bleibt frei


def test_seite_startet_und_nur_tailscale_adressen(aufbau):
    ruf, gesehen, _ = aufbau
    assert ruf("/")[0] == 302
    status, seite = ruf("/leitwarte?x=1")
    assert status == 200 and "<title>OrbitDesk" in seite
    assert gesehen == []                       # eigene Seite, nicht die des Webservers
    assert ruf("/assets/hangar.jpg")[0] == 200
    assert gesehen == [("/assets/hangar.jpg", None)]
    for falsch in ("", "192.168.0.5", "8.8.8.8", "tablet"):
        with pytest.raises(ValueError):
            tz.geraet_pruefen(falsch)


def test_ohne_webserver_klare_meldung(tmp_path):
    dienst = tz.TabletZugang(GERAET, 0, ziel_port=1, pfad=tmp_path / "x.json", ziel_token_fn=lambda: "t")
    threading.Thread(target=dienst.serve_forever, daemon=True).start()
    v = http.client.HTTPConnection("127.0.0.1", dienst.server_address[1], timeout=10)
    v.request("GET", "/three.min.js", headers={"X-Forwarded-For": GERAET})
    a = v.getresponse()
    assert a.status == 502 and "antwortet" in json.loads(a.read())["fehler"]
    dienst.shutdown()
    dienst.server_close()
