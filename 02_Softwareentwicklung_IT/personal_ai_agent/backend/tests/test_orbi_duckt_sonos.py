"""Orbi spricht oder hört zu → Sonos wird leiser (24.11.2026, Slice S3 „Sprachmodus Orbi“).

Alignment F5: Solange ein Orbi-Gespräch verbunden ist, bleibt die Musik geduckt. Nach dem
Auflegen (oder Verbindungsabbruch) kommt sie mit dem Nachlauf zurück, damit ein kurzes
Neuverbinden die Musik nicht hochspringen lässt.

Alles mit Attrappen: Fake-Steuerung, Fake-Uhr, Fake-Timer. Keine echten Boxen, kein Netz.
"""
from __future__ import annotations

import json

import pytest

from app.services import orbi_sonos, sonos_drop
from app.services.sonos_drop import DropEngine


class FakeSteuerung:
    def __init__(self):
        self.gruppen_daten = [{"koordinator_ip": "10.0.0.1", "name": "Wohnzimmer",
                               "mitglieder": ["10.0.0.1"], "lautstaerke": 40, "transport": "PLAYING"}]
        self.setzen_aufrufe = []

    def gruppen(self, boxen, timeout=None):
        return [dict(g) for g in self.gruppen_daten]

    def lautstaerke_setzen(self, ip, wert, timeout=None):
        self.setzen_aufrufe.append((ip, int(wert)))


class FakeTimer:
    gestellt: list = []

    def __init__(self, sekunden, funktion):
        self.sekunden = sekunden
        self.funktion = funktion
        self.daemon = False
        FakeTimer.gestellt.append(self)

    def start(self):
        pass

    def cancel(self):
        self.funktion = None


def _engine(boxen=("10.0.0.1",), **einstellungen):
    FakeTimer.gestellt = []
    fake = FakeSteuerung()
    uhr = {"t": 100.0}
    e = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=list(boxen),
                   einstellungen=einstellungen or None, wache=False, zeitgeber=FakeTimer)
    return e, fake, uhr


# ---------------------------------------------------------------- Engine

def test_orbi_haelt_und_duckt_sofort():
    e, fake, _ = _engine()
    stand = e.extern_halten("orbi:s1", True)
    assert stand["orbi_haelt"] is True
    assert e.stand()["geduckt"] is True
    assert fake.setzen_aufrufe and fake.setzen_aufrufe[-1][1] < 40


def test_ohne_boxen_passiert_nichts():
    e, fake, _ = _engine(boxen=())
    stand = e.extern_halten("orbi:s1", True)
    assert fake.setzen_aufrufe == []
    assert stand["geduckt"] is False and stand["orbi_haelt"] is False
    assert stand["fehler"] is None        # Orbi meldet keinen Box-Fehler, wenn nichts eingerichtet ist


def test_abschaltbar_ueber_orbi_ducken(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    e, fake, _ = _engine()
    e.schalten(False, orbi_ducken=False)
    assert e.stand()["orbi_ducken"] is False
    assert json.loads((tmp_path / "drop.json").read_text(encoding="utf-8"))["orbi_ducken"] is False
    e.extern_halten("orbi:s1", True)
    assert fake.setzen_aufrufe == []


def test_drop_an_tick_stellt_waehrend_orbi_nicht_zurueck():
    e, fake, uhr = _engine()
    e.schalten(True)
    e.extern_halten("orbi:s1", True)
    uhr["t"] += e.nachlauf_s + 30          # lange Stille am Music-Drop-Mikrofon
    e.tick()
    assert e.stand()["geduckt"] is True


def test_drop_an_freigabe_mit_nachlauf():
    e, fake, uhr = _engine()
    e.schalten(True)
    e.extern_halten("orbi:s1", True)
    e.extern_halten("orbi:s1", False)
    uhr["t"] += e.nachlauf_s / 2
    e.tick()
    assert e.stand()["geduckt"] is True
    uhr["t"] += e.nachlauf_s
    e.tick()
    assert e.stand()["geduckt"] is False
    assert fake.setzen_aufrufe[-1] == ("10.0.0.1", 40)


def test_drop_aus_freigabe_ueber_zeitgeber_und_neuverbinden_haelt():
    e, fake, uhr = _engine()
    e.extern_halten("orbi:s1", True)
    e.extern_halten("orbi:s1", False)
    assert len(FakeTimer.gestellt) == 1 and FakeTimer.gestellt[0].sekunden == e.nachlauf_s
    assert e.stand()["geduckt"] is True        # Nachlauf läuft noch

    # Kurzes Neuverbinden vor Ablauf: Musik bleibt leise, der alte Zeitgeber tut nichts
    e.extern_halten("orbi:s1", True)
    erster = FakeTimer.gestellt[0]
    if erster.funktion:
        erster.funktion()
    assert e.stand()["geduckt"] is True

    # Endgültig aufgelegt: Zeitgeber läuft ab → Musik zurück
    e.extern_halten("orbi:s1", False)
    FakeTimer.gestellt[-1].funktion()
    assert e.stand()["geduckt"] is False
    assert fake.setzen_aufrufe[-1] == ("10.0.0.1", 40)


def test_zwei_halter_erst_der_letzte_gibt_frei():
    e, _, _ = _engine()
    e.extern_halten("orbi:a", True)
    e.extern_halten("orbi:b", True)
    e.extern_halten("orbi:a", False)
    assert e.stand()["orbi_haelt"] is True
    assert FakeTimer.gestellt == []
    e.extern_halten("orbi:b", False)
    assert e.stand()["orbi_haelt"] is False


def test_tick_und_neuverbinden_gleichzeitig_musik_bleibt_leise():
    """Hermes-Einwand 24.11.: tick() las die Halter ohne Sperre. Verbindet Orbi genau zwischen
    tick-Prüfung und Rückstellen neu, duckte extern_halten nicht (schon geduckt), tick stellte
    trotzdem zurück → Musik das ganze Gespräch laut. Hier wird genau dieser Moment erzwungen."""
    import threading

    e, fake, uhr = _engine()
    e.schalten(True)
    uhr["t"] += sonos_drop.EINSCHWINGEN_S + 0.1   # Lernphase nach dem Einschalten überspringen
    for _ in range(3):                            # drei laute Blöcke: Music Drop duckt
        uhr["t"] += 0.05
        e.pegel(0.3)
    assert e.stand()["geduckt"] is True
    uhr["t"] += e.nachlauf_s + 1              # Nachlauf abgelaufen: tick will zurückstellen

    echtes_zurueck = e._zurueck
    neu = threading.Thread(target=lambda: e.extern_halten("orbi:s1", True))

    def zurueck_mit_neuverbinden(*a, **kw):
        if not neu.is_alive() and neu.ident is None:
            neu.start()                       # Orbi verbindet genau jetzt neu …
            neu.join(timeout=0.3)             # … und darf (ohne Sperre) sofort durchlaufen
        return echtes_zurueck(*a, **kw)

    e._zurueck = zurueck_mit_neuverbinden
    e.tick()
    neu.join(timeout=2)
    assert not neu.is_alive()
    stand = e.stand()
    assert stand["orbi_haelt"] is True
    assert stand["geduckt"] is True, "Orbi hält, die Musik muss leise sein"


def test_drop_und_orbi_ducken_gleichzeitig_nur_einmal():
    """Gleiche Ursache, andere Stelle: pegel() und extern_halten() ducken gleichzeitig. Ohne
    gemeinsame Sperre duckten beide; der zweite Schnappschuss merkte sich die schon geduckte
    Lautstärke als Original → die Musik käme danach auf 15 statt auf 40 zurück."""
    import threading

    e, fake, uhr = _engine()
    e.schalten(True)
    uhr["t"] += sonos_drop.EINSCHWINGEN_S + 0.1
    echtes_ducken = e._ducken
    neu = threading.Thread(target=lambda: e.extern_halten("orbi:s1", True))

    def ducken_mit_orbi(*a, **kw):
        if neu.ident is None:
            neu.start()                       # Orbi verbindet, während Music Drop gerade duckt
            neu.join(timeout=0.3)
        return echtes_ducken(*a, **kw)

    e._ducken = ducken_mit_orbi
    for _ in range(3):
        uhr["t"] += 0.05
        e.pegel(0.3)
    neu.join(timeout=2)
    assert not neu.is_alive()
    assert [w for _, w in fake.setzen_aufrufe] == [15], "genau einmal ducken"

    e.extern_halten("orbi:s1", False)         # aufgelegt, danach Stille → Musik zurück aufs Original
    uhr["t"] += e.nachlauf_s + 1
    e.tick()
    assert e.stand()["geduckt"] is False
    assert fake.setzen_aufrufe[-1] == ("10.0.0.1", 40)


def test_pegel_wartet_nie_auf_die_sperre():
    """/api/sonos/pegel ist async: Würde pegel() auf die Sperre warten, während die Wache eine
    Rampe zurückstellt (bis 5 s), stünde die ganze Event-Schleife still, auch Orbis Sprachkanal.
    Belegt → dieser Block wird übersprungen, der nächste laute Block versucht es erneut."""
    import threading
    import time

    e, fake, uhr = _engine()
    e.schalten(True)
    uhr["t"] += sonos_drop.EINSCHWINGEN_S + 0.1
    belegt, frei = threading.Event(), threading.Event()

    def halte_sperre():
        with e._extern_lock:
            belegt.set()
            frei.wait(5)

    fremd = threading.Thread(target=halte_sperre)
    fremd.start()
    belegt.wait(2)
    try:
        start = time.monotonic()
        for _ in range(3):
            uhr["t"] += 0.05
            e.pegel(0.3)
        dauer = time.monotonic() - start
    finally:
        frei.set()
        fremd.join(2)
    assert dauer < 1.0, f"pegel() hat {dauer:.2f} s gewartet"
    assert fake.setzen_aufrufe == []          # übersprungen, nicht blockiert
    uhr["t"] += 0.05
    e.pegel(0.3)                              # Sperre frei: nächster lauter Block duckt
    assert [w for _, w in fake.setzen_aufrufe] == [15]


def test_freigabe_unbekannter_halter_ist_harmlos():
    e, fake, _ = _engine()
    e.extern_halten("orbi:nie", False)
    assert fake.setzen_aufrufe == [] and FakeTimer.gestellt == []


# ---------------------------------------------------------------- Kopplung (Hintergrund, nacheinander)

class FakeEngine:
    def __init__(self, fehler=False):
        self.aufrufe = []
        self.fehler = fehler

    def extern_halten(self, quelle, aktiv):
        self.aufrufe.append((quelle, aktiv))
        if self.fehler:
            raise RuntimeError("Box weg")
        return {}


def test_kopplung_in_tests_standardmaessig_aus(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(orbi_sonos, "_engine_holen", lambda: fake)
    orbi_sonos.halten("orbi:x", True)
    orbi_sonos.warten_bis_leer()
    assert fake.aufrufe == []


def test_kopplung_arbeitet_der_reihe_nach_und_uebersteht_fehler(monkeypatch):
    monkeypatch.delenv("ORBI_SONOS_KOPPLUNG_AUS", raising=False)
    fake = FakeEngine(fehler=True)
    monkeypatch.setattr(orbi_sonos, "_engine_holen", lambda: fake)
    for i in range(5):
        orbi_sonos.halten("orbi:x", True)
        orbi_sonos.halten("orbi:x", False)
    orbi_sonos.warten_bis_leer()
    assert fake.aufrufe == [("orbi:x", True), ("orbi:x", False)] * 5


def test_websocket_haelt_beim_verbinden_und_gibt_beim_trennen_frei(monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app
    from app.router import voice_stream

    monkeypatch.setattr(settings, "api_key", "orbi-sonos-geheim")
    aufrufe = []
    monkeypatch.setattr(voice_stream.orbi_sonos, "halten", lambda q, a: aufrufe.append((q, a)))
    client = TestClient(app)
    r = client.post("/api/voice/session/start", json={"mode": "voice_chat"},
                    headers={"X-API-Key": "orbi-sonos-geheim"})
    sid = r.json()["session_id"]
    with client.websocket_connect(f"/api/voice/stream/{sid}",
                                  headers={"X-API-Key": "orbi-sonos-geheim"}) as ws:
        ws.send_text('{"type": "ping"}')
        assert ws.receive_json() == {"type": "pong"}
        assert aufrufe == [(f"orbi:{sid}", True)]
    assert aufrufe == [(f"orbi:{sid}", True), (f"orbi:{sid}", False)]


def test_tests_fassen_echte_sonos_dateien_nicht_an():
    """conftest lenkt Einstellungen und Recovery in tmp-Ordner (vorher: ~/sonos_drop.json)."""
    import os
    heim = os.path.expanduser("~")
    assert not sonos_drop.pfad().startswith(os.path.join(heim, "sonos_drop"))
    assert not sonos_drop.recovery_pfad().startswith(os.path.join(heim, "sonos_recovery"))
