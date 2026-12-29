"""Routen des Sonos Music Drops (12.11.2026) — synthetisch, keine echten Boxen."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import sonos
from app.services import sonos_drop
from app.services.sonos_drop import DropEngine
from app.routen import alle_routen


class FakeSteuerung:
    def __init__(self):
        self.setzen_aufrufe = []
        self.gruppen_daten = [{"koordinator_ip": "10.0.0.1", "name": "Wohnzimmer",
                               "mitglieder": ["10.0.0.1"], "lautstaerke": 40,
                               "transport": "PLAYING"}]

    def gruppen(self, boxen, timeout=None):
        return [dict(g) for g in self.gruppen_daten]

    def lautstaerke_setzen(self, ip, wert, timeout=None):
        self.setzen_aufrufe.append((ip, int(wert)))


@pytest.fixture()
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "sonos.json"))
    uhr = {"t": 100.0}
    fake = FakeSteuerung()
    engine = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=["10.0.0.1"], wache=False)
    sonos.engine_setzen(engine)
    app = FastAPI()
    app.include_router(sonos.router)
    yield {"client": TestClient(app), "fake": fake, "uhr": uhr, "engine": engine}
    sonos.engine_setzen(None)


def test_drop_schaltet_an_und_aus(umgebung):
    client = umgebung["client"]
    r = client.post("/api/sonos/drop", json={"an": True})
    assert r.status_code == 200 and r.json()["an"] is True
    r = client.post("/api/sonos/drop", json={"an": False})
    assert r.json()["an"] is False


def test_drop_ohne_an_ist_400(umgebung):
    assert umgebung["client"].post("/api/sonos/drop", json={}).status_code == 400
    assert umgebung["client"].post("/api/sonos/drop", json={"an": "ja"}).status_code == 400


def test_pegel_laute_bloecke_ducken(umgebung):
    client = umgebung["client"]
    client.post("/api/sonos/drop", json={"an": True})
    umgebung["uhr"]["t"] += sonos_drop.EINSCHWINGEN_S + 0.1   # Lernphase überspringen
    for _ in range(3):
        r = client.post("/api/sonos/pegel", json={"wert": 0.3})
        assert r.status_code == 200
    assert umgebung["fake"].setzen_aufrufe == [("10.0.0.1", 15)]
    stand = client.get("/api/sonos/stand").json()
    assert stand["geduckt"] is True and stand["an"] is True


def test_pegel_ohne_wert_ist_400(umgebung):
    assert umgebung["client"].post("/api/sonos/pegel", json={}).status_code == 400
    assert umgebung["client"].post("/api/sonos/pegel", json={"wert": "laut"}).status_code == 400


def test_stand_liefert_gruppen(umgebung):
    stand = umgebung["client"].get("/api/sonos/stand").json()
    assert stand["ok"] is True
    assert stand["gruppen"][0]["name"] == "Wohnzimmer"
    assert stand["gruppen"][0]["lautstaerke"] == 40


def test_boxen_werden_gemerkt_und_gespeichert(umgebung):
    client = umgebung["client"]
    r = client.post("/api/sonos/boxen", json={"boxen": ["10.0.0.9", " 10.0.0.8 "]})
    assert r.status_code == 200
    assert r.json()["boxen"] == ["10.0.0.9", "10.0.0.8"]
    assert sonos_drop.einstellungen_laden()["boxen"] == ["10.0.0.9", "10.0.0.8"]


def test_boxen_falscher_koerper_ist_400(umgebung):
    assert umgebung["client"].post("/api/sonos/boxen", json={"boxen": "x"}).status_code == 400


def test_route_haengt_hinter_der_anmeldung():
    from app import main
    from app.router import auth
    treffer = {}
    for route in alle_routen(main.app):
        if getattr(route, "path", "").startswith("/api/sonos/"):
            treffer[route.path] = [d.call for d in route.dependant.dependencies]
    assert "/api/sonos/stand" in treffer and "/api/sonos/drop" in treffer
    for pfad in ("/api/sonos/transport", "/api/sonos/lautstaerke", "/api/sonos/paar/lautstaerke",
                 "/api/sonos/paar/balance", "/api/sonos/paar/probe", "/api/sonos/blinken"):
        assert pfad in treffer
    assert all(auth.require_api_key in deps for deps in treffer.values())


# ---------------------------------------------------------------- Vollausbau Router-Tests (21.11.2026)

class _VollFake:
    def __init__(self):
        self.master = {"10.0.0.1": 30, "10.0.0.2": 30}
        self.lf = 100
        self.rf = 100
        self.group_vol = 30
        self.transport = "PLAYING"
        self.aktionen = []
        self.leds = []

    def gruppen_detail(self, boxen, timeout=None):
        return [{
            "uid": "RINCON_L",
            "koordinator_ip": "10.0.0.1",
            "name": "Wohnzimmer",
            "label": "Wohnzimmer (Stereopaar)",
            "mitglieder": ["10.0.0.1", "10.0.0.2"],
            "mitglieder_details": [
                {"uid": "RINCON_L", "ip": "10.0.0.1", "name": "Wohnzimmer", "side": "L",
                 "visible": True, "mic": True, "separate": False,
                 "volume": self.lf, "master": self.master["10.0.0.1"]},
                {"uid": "RINCON_R", "ip": "10.0.0.2", "name": "Wohnzimmer", "side": "R",
                 "visible": False, "mic": False, "separate": False,
                 "volume": self.rf, "master": self.master["10.0.0.2"]},
            ],
            "paare": [{
                "key": "RINCON_L|RINCON_R",
                "primary_uid": "RINCON_L",
                "primary_ip": "10.0.0.1",
                "mitglieder": [
                    {"uid": "RINCON_L", "ip": "10.0.0.1", "name": "Wohnzimmer", "side": "L",
                     "volume": self.lf, "master": self.master["10.0.0.1"]},
                    {"uid": "RINCON_R", "ip": "10.0.0.2", "name": "Wohnzimmer", "side": "R",
                     "volume": self.rf, "master": self.master["10.0.0.2"]},
                ],
            }],
            "lautstaerke": self.group_vol,
            "transport": self.transport,
            "current_track": "Daft Punk – Around the World",
        }]

    def gruppen(self, boxen, timeout=None):
        return self.gruppen_detail(boxen, timeout=timeout)

    def lautstaerke_holen(self, ip, kanal="Master"):
        if kanal == "LF":
            return self.lf
        if kanal == "RF":
            return self.rf
        return self.master.get(ip, 30)

    def lautstaerke_setzen(self, ip, wert, kanal="Master"):
        if kanal == "LF":
            self.lf = int(wert)
        elif kanal == "RF":
            self.rf = int(wert)
        else:
            self.master[ip] = int(wert)
        self.aktionen.append(("vol", ip, kanal, int(wert)))

    def snapshot_group_volume(self, ip):
        pass

    def get_group_volume(self, ip):
        return self.group_vol

    def set_group_volume(self, ip, wert):
        self.group_vol = int(wert)
        self.aktionen.append(("gvol", ip, int(wert)))

    def transport_holen(self, ip):
        return self.transport

    def play(self, ip):
        self.transport = "PLAYING"
        self.aktionen.append(("play", ip))

    def pause(self, ip):
        self.transport = "PAUSED_PLAYBACK"
        self.aktionen.append(("pause", ip))

    def stop(self, ip):
        self.transport = "STOPPED"
        self.aktionen.append(("stop", ip))

    def next_track(self, ip):
        self.aktionen.append(("next", ip))

    def previous_track(self, ip):
        self.aktionen.append(("previous", ip))

    def led_setzen(self, ip, an):
        self.leds.append((ip, bool(an)))


class _SyncThread:
    def __init__(self, target=None, name=None, daemon=None):
        self._target = target

    def start(self):
        if self._target:
            self._target()


@pytest.fixture()
def voll_umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "sonos.json"))
    monkeypatch.setenv("SONOS_RECOVERY_PFAD", str(tmp_path / "rec.json"))
    monkeypatch.setattr(sonos_drop.threading, "Thread", _SyncThread)
    uhr = {"t": 100.0}
    fake = _VollFake()
    engine = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=["10.0.0.1"],
                        wache=False, schlafen=lambda _s: None)
    sonos.engine_setzen(engine)
    app = FastAPI()
    app.include_router(sonos.router)
    yield {"client": TestClient(app), "fake": fake, "uhr": uhr, "engine": engine}
    sonos.engine_setzen(None)


def test_drop_modus_rampe_filter_und_validierung(voll_umgebung):
    c = voll_umgebung["client"]
    uhr = voll_umgebung["uhr"]
    r = c.post("/api/sonos/drop", json={
        "an": True, "modus": "pause", "rampe_s": 0.4, "sprache_filter": True
    })
    assert r.status_code == 200
    assert r.json()["modus"] == "pause" and r.json()["rampe_s"] == 0.4

    assert c.post("/api/sonos/drop", json={"an": True, "modus": "unbekannt"}).status_code == 400
    assert c.post("/api/sonos/drop", json={"an": True, "rampe_s": True}).status_code == 400
    assert c.post("/api/sonos/drop", json={"an": True, "sprache_filter": "ja"}).status_code == 400

    # Einschwingphase überspringen und ist_sprache=False testen -> pausiert nicht
    uhr["t"] += sonos_drop.EINSCHWINGEN_S + 0.1
    assert c.post("/api/sonos/pegel", json={"wert": 0.5, "ist_sprache": "ja"}).status_code == 400
    for _ in range(4):
        uhr["t"] += 0.05
        rp = c.post("/api/sonos/pegel", json={"wert": 0.5, "ist_sprache": False})
        assert rp.status_code == 200
    assert voll_umgebung["fake"].transport == "PLAYING"


def test_boxen_ssrf_abgewiesen(voll_umgebung):
    c = voll_umgebung["client"]
    r = c.post("/api/sonos/boxen", json={"boxen": ["8.8.8.8"]})
    assert r.status_code == 400


def test_transport_und_lautstaerke_routen(voll_umgebung):
    c = voll_umgebung["client"]
    fake = voll_umgebung["fake"]

    r = c.post("/api/sonos/transport", json={"aktion": "pause", "ziel": "Wohnzimmer"})
    assert r.status_code == 200 and fake.transport == "PAUSED_PLAYBACK"

    r = c.post("/api/sonos/transport", json={"aktion": "toggle"})
    assert r.status_code == 200 and fake.transport == "PLAYING"

    r = c.post("/api/sonos/transport", json={"aktion": "next"})
    assert r.status_code == 200 and ("next", "10.0.0.1") in fake.aktionen

    r = c.post("/api/sonos/transport", json={"aktion": "stop_now"})
    assert r.status_code == 200 and fake.transport == "STOPPED"

    assert c.post("/api/sonos/transport", json={"aktion": "teleport"}).status_code == 400

    r = c.post("/api/sonos/lautstaerke", json={"ziel": "Wohnzimmer", "wert": 22})
    assert r.status_code == 200 and fake.group_vol == 22
    assert c.post("/api/sonos/lautstaerke", json={"wert": True}).status_code == 400


def test_paar_routen_und_blinken(voll_umgebung):
    c = voll_umgebung["client"]
    fake = voll_umgebung["fake"]

    r = c.post("/api/sonos/paar/lautstaerke", json={"pair_key": "RINCON_L|RINCON_R", "wert": 35})
    assert r.status_code == 200 and fake.master == {"10.0.0.1": 35, "10.0.0.2": 35}

    r = c.post("/api/sonos/paar/balance", json={"pair_key": "RINCON_L|RINCON_R", "links": 70, "rechts": 90})
    assert r.status_code == 200 and fake.lf == 70 and fake.rf == 90

    r = c.post("/api/sonos/paar/probe", json={"pair_key": "RINCON_L|RINCON_R", "seite": "R", "sekunden": 1.5})
    assert r.status_code == 200 and r.json()["seite"] == "R"
    assert ("vol", "10.0.0.1", "LF", 0) in fake.aktionen
    assert fake.lf == 70 and fake.rf == 90

    r = c.post("/api/sonos/blinken", json={"ip": "10.0.0.1", "anzahl": 2})
    assert r.status_code == 200 and len(fake.leds) == 5

    assert c.post("/api/sonos/paar/probe", json={"pair_key": "RINCON_L|RINCON_R", "seite": "X"}).status_code == 400
    assert c.post("/api/sonos/blinken", json={"ip": "8.8.8.8"}).status_code == 400


def test_stand_erfrischen_verbindet_boxen_automatisch(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "sonos.json"))
    uhr = {"t": 200.0}
    fake = FakeSteuerung()
    eng = DropEngine(
        steuerung=fake,
        jetzt=lambda: uhr["t"],
        boxen=[],
        wache=False,
        suche_fn=lambda bekannte_ips=None: {"ok": True, "boxen": ["10.0.0.1"], "quelle": "ssdp"},
    )
    sonos.engine_setzen(eng)
    app = FastAPI()
    app.include_router(sonos.router)
    client = TestClient(app)
    try:
        r = client.get("/api/sonos/stand?erfrischen=true")
        assert r.status_code == 200
        d = r.json()
        assert d["auto_verbunden"] is True
        assert d["boxen"] == ["10.0.0.1"]
        assert d["gruppen"][0]["name"] == "Wohnzimmer"
        assert sonos_drop.einstellungen_laden()["boxen"] == ["10.0.0.1"]
    finally:
        sonos.engine_setzen(None)


def test_suchen_route_speichert_und_verbindet_automatisch(voll_umgebung, monkeypatch):
    c = voll_umgebung["client"]
    monkeypatch.setattr(
        sonos_drop,
        "boxen_suchen",
        lambda bekannte_ips=None: {"ok": True, "boxen": ["10.0.0.1", "10.0.0.2"], "quelle": "lan_scan"},
    )
    r = c.post("/api/sonos/suchen", json={"speichern": True})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["gespeichert"] is True
    assert d["boxen"] == ["10.0.0.1", "10.0.0.2"]
    assert d["stand"]["gruppen"][0]["name"] == "Wohnzimmer"
    assert sonos_drop.einstellungen_laden()["boxen"] == ["10.0.0.1", "10.0.0.2"]

