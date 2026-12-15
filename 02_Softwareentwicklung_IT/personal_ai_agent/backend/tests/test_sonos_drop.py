"""Sonos Music Drop am Handy: Engine + Steuerung (12.11.2026).

Alles synthetisch: Fake-Steuerung zeichnet Lautstärke-Aufrufe auf, Fake-Uhr
macht Nachlauf und Timeout prüfbar. Keine echten Boxen, kein Netz.
"""
from __future__ import annotations

import pytest

from app.services import sonos_drop
from app.services.sonos_drop import DropEngine, SonosFehler


class FakeSteuerung:
    def __init__(self, gruppen=None):
        self.gruppen_daten = gruppen or [
            {"koordinator_ip": "10.0.0.1", "name": "Wohnzimmer",
             "mitglieder": ["10.0.0.1"], "lautstaerke": 40, "transport": "PLAYING"},
        ]
        self.setzen_aufrufe = []
        self.gruppen_aufrufe = 0
        self.fehler = None

    def gruppen(self, boxen, timeout=None):
        self.gruppen_aufrufe += 1
        if self.fehler:
            raise SonosFehler(self.fehler)
        return [dict(g) for g in self.gruppen_daten]

    def lautstaerke_setzen(self, ip, wert, timeout=None):
        self.setzen_aufrufe.append((ip, int(wert)))


def _engine(fake=None, boxen=None):
    uhr = {"t": 100.0}
    e = DropEngine(steuerung=fake or FakeSteuerung(), jetzt=lambda: uhr["t"],
                   boxen=boxen if boxen is not None else ["10.0.0.1"], wache=False)
    return e, uhr


def _einschwingen(e, uhr):
    """Die Lernphase nach dem Anschalten überspringen (da wird noch nicht geduckt)."""
    uhr["t"] += sonos_drop.EINSCHWINGEN_S + 0.1


def _bloecke(e, uhr, wert, n, dt=0.05):
    for _ in range(n):
        uhr["t"] += dt
        e.pegel(wert)


def test_leise_bloecke_ducken_nicht():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.01, 10)
    assert fake.setzen_aufrufe == []
    assert e.stand()["geduckt"] is False


def test_drei_laute_bloecke_ducken_genau_einmal():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    assert fake.setzen_aufrufe == [("10.0.0.1", 15)]  # einmal aufs Ziel
    assert e.stand()["geduckt"] is True
    _bloecke(e, uhr, 0.3, 10)                          # weiter laut
    assert fake.setzen_aufrufe == [("10.0.0.1", 15)]   # kein zweiter Duck


def test_nachlauf_laesst_musik_erst_nach_der_stille_zurueck():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    assert e.stand()["geduckt"] is True
    uhr["t"] += 1.0
    e.pegel(0.01)
    e.tick()                                            # erst 1 s Stille
    assert e.stand()["geduckt"] is True
    uhr["t"] += 2.1
    e.tick()                                            # Nachlauf vorbei
    assert e.stand()["geduckt"] is False
    assert fake.setzen_aufrufe == [("10.0.0.1", 15), ("10.0.0.1", 40)]  # alter Wert


def test_sensor_timeout_holt_die_musik_zurueck():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    uhr["t"] += sonos_drop.SENSOR_TIMEOUT_S + 1
    e.tick()
    assert e.stand()["geduckt"] is False
    assert e.stand()["sensor_weg"] is True
    assert fake.setzen_aufrufe[-1] == ("10.0.0.1", 40)


def test_grundpegel_waechst_und_sprache_darueber_loest_aus():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 40)                            # Musik läuft dauerhaft
    assert fake.setzen_aufrufe != []                     # Musikstart duckt einmal kurz
    e.schalten(False)                                    # sauber zurücksetzen
    e.schalten(True)
    fake.setzen_aufrufe.clear()
    _bloecke(e, uhr, 0.3, 60)                            # Grundpegel pendelt sich ein
    stand = e.stand()
    assert stand["floor"] > 0.2                          # Grundpegel nahe Musik
    assert fake.setzen_aufrufe == []                     # stationäre Musik duckt nicht
    _bloecke(e, uhr, 0.6, 4)                              # Sprache deutlich darüber
    assert fake.setzen_aufrufe == [("10.0.0.1", 15)]


def test_im_einschwingen_wird_nicht_geduckt():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _bloecke(e, uhr, 0.5, 10)               # laut, aber noch Lernphase
    assert fake.setzen_aufrufe == []


def test_pause_wird_uebersprungen():
    fake = FakeSteuerung(gruppen=[
        {"koordinator_ip": "10.0.0.1", "name": "Pause-Box", "mitglieder": ["10.0.0.1"],
         "lautstaerke": 40, "transport": "PAUSED_PLAYBACK"},
    ])
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    assert fake.setzen_aufrufe == []                     # nichts zu ducken
    assert e.stand()["geduckt"] is False


def test_zu_leise_box_wird_uebersprungen():
    fake = FakeSteuerung(gruppen=[
        {"koordinator_ip": "10.0.0.1", "name": "Leise", "mitglieder": ["10.0.0.1"],
         "lautstaerke": 10, "transport": "PLAYING"},
    ])
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    assert fake.setzen_aufrufe == []


def test_mehrere_gruppen_ducken_alle():
    fake = FakeSteuerung(gruppen=[
        {"koordinator_ip": "10.0.0.1", "name": "A", "mitglieder": ["10.0.0.1"], "lautstaerke": 30, "transport": "PLAYING"},
        {"koordinator_ip": "10.0.0.2", "name": "B", "mitglieder": ["10.0.0.2", "10.0.0.3"], "lautstaerke": 50, "transport": "PLAYING"},
    ])
    e, uhr = _engine(fake, boxen=["10.0.0.1", "10.0.0.2"])
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    assert sorted(fake.setzen_aufrufe) == [("10.0.0.1", 15), ("10.0.0.2", 15)]


def test_aus_schalten_holt_sofort_zurueck():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.3, 3)
    stand = e.schalten(False)
    assert stand["an"] is False and stand["geduckt"] is False
    assert fake.setzen_aufrufe[-1] == ("10.0.0.1", 40)


def test_pegel_ohne_modus_ist_wirkungslos():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    _bloecke(e, uhr, 0.9, 5)
    assert fake.setzen_aufrufe == []


def test_wertsicherung_und_grenzen():
    fake = FakeSteuerung()
    e, uhr = _engine(fake)
    stand = e.schalten(True, duck_ziel=999, schwelle=-1, nachlauf_s=0)
    assert stand["duck_ziel"] == 100
    assert stand["schwelle"] == 0.0
    assert stand["nachlauf_s"] >= 0.5
    with pytest.raises(ValueError):
        e.pegel("laut")


def test_einstellungen_bleiben_zwischen_laeufen_erhalten(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "sonos.json"))
    sonos_drop.einstellungen_speichern({"boxen": ["10.0.0.1"], "duck_ziel": 25,
                                        "schwelle": 0.08, "nachlauf_s": 3.0})
    geladen = sonos_drop.einstellungen_laden()
    assert geladen["duck_ziel"] == 25 and geladen["boxen"] == ["10.0.0.1"]


def test_einstellungen_laden_ohne_datei_ist_leer(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "fehlt.json"))
    assert sonos_drop.einstellungen_laden() == {}


def test_zonen_aus_soap_antwort_lesen():
    xml = (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
        '<u:GetZoneGroupStateResponse xmlns:u="urn:schemas-upnp-org:service:ZoneGroupTopology:1">'
        '<ZoneGroupState><ZoneGroupState xmlns="urn:schemas-upnp-org:device-1-0">'
        '<ZoneGroup Coordinator="RINCON_A" ID="RINCON_A:1">'
        '<ZoneGroupMember UUID="RINCON_A" Location="http://10.0.0.1:1400/xml/device_description.xml" ZoneName="Wohnzimmer" />'
        '<ZoneGroupMember UUID="RINCON_B" Location="http://10.0.0.2:1400/xml/device_description.xml" ZoneName="Kueche" />'
        '</ZoneGroup>'
        '</ZoneGroupState></ZoneGroupState>'
        '</u:GetZoneGroupStateResponse></s:Body></s:Envelope>')
    zonen = sonos_drop.zonen_lesen(xml)
    assert zonen == [{"koordinator_ip": "10.0.0.1", "name": "Wohnzimmer",
                      "mitglieder": ["10.0.0.1", "10.0.0.2"]}]


def test_lautstaerke_aus_soap_antwort_lesen():
    xml = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
           '<u:GetVolumeResponse xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1">'
           '<CurrentVolume>37</CurrentVolume>'
           '</u:GetVolumeResponse></s:Body></s:Envelope>')
    assert sonos_drop.lautstaerke_lesen(xml) == 37
    assert sonos_drop.lautstaerke_lesen("<x></x>") is None


def test_set_volume_koerper_ist_wohlgeformt():
    koerper = sonos_drop.set_volume_koerper(42)
    assert "<DesiredVolume>42</DesiredVolume>" in koerper
    assert "SetVolume" in koerper
    with pytest.raises(ValueError):
        sonos_drop.set_volume_koerper(101)


def test_boxen_fehler_wird_ehrlich_gemeldet():
    fake = FakeSteuerung()
    fake.fehler = "Keine Box erreichbar."
    e, uhr = _engine(fake)
    e.schalten(True)
    _einschwingen(e, uhr)
    stand = e.stand()
    assert "Keine Box" in (stand.get("fehler") or "")
    _bloecke(e, uhr, 0.3, 3)                             # Duck scheitert, aber kein Absturz
    assert e.stand()["geduckt"] is False


# ---------------------------------------------------------------- Vollausbau-Tests (21.11.2026)

class VollFakeSteuerung:
    """Vollständige Offline-Steuerung für Stereopaare, Rampen, Pause & Recovery."""

    def __init__(self):
        self.master = {"10.0.0.1": 12, "10.0.0.2": 10}
        self.lf = {"10.0.0.1": 100}
        self.rf = {"10.0.0.1": 100}
        self.group_vol = {"10.0.0.1": 11}
        self.transport = {"10.0.0.1": "PLAYING"}
        self.track = {"10.0.0.1": "Queen – Don't Stop Me Now"}
        self.aufrufe = []
        self.led_verlauf = []
        self.pause_fehler = None
        self.schlafen_dauern = []

    def gruppen_detail(self, boxen, timeout=None):
        self.aufrufe.append(("gruppen_detail", tuple(boxen)))
        return [{
            "uid": "RINCON_L",
            "koordinator_ip": "10.0.0.1",
            "name": "Wohnzimmer",
            "label": "Wohnzimmer (Stereopaar)",
            "mitglieder": ["10.0.0.1", "10.0.0.2"],
            "mitglieder_details": [
                {"uid": "RINCON_L", "ip": "10.0.0.1", "name": "Wohnzimmer", "side": "L",
                 "visible": True, "mic": True, "separate": False,
                 "volume": self.lf["10.0.0.1"], "master": self.master["10.0.0.1"]},
                {"uid": "RINCON_R", "ip": "10.0.0.2", "name": "Wohnzimmer", "side": "R",
                 "visible": False, "mic": False, "separate": False,
                 "volume": self.rf["10.0.0.1"], "master": self.master["10.0.0.2"]},
            ],
            "paare": [{
                "key": "RINCON_L|RINCON_R",
                "primary_uid": "RINCON_L",
                "primary_ip": "10.0.0.1",
                "mitglieder": [
                    {"uid": "RINCON_L", "ip": "10.0.0.1", "name": "Wohnzimmer", "side": "L",
                     "volume": self.lf["10.0.0.1"], "master": self.master["10.0.0.1"]},
                    {"uid": "RINCON_R", "ip": "10.0.0.2", "name": "Wohnzimmer", "side": "R",
                     "volume": self.rf["10.0.0.1"], "master": self.master["10.0.0.2"]},
                ],
            }],
            "lautstaerke": self.group_vol["10.0.0.1"],
            "transport": self.transport["10.0.0.1"],
            "current_track": self.track["10.0.0.1"],
        }]

    def gruppen(self, boxen, timeout=None):
        return self.gruppen_detail(boxen, timeout=timeout)

    def lautstaerke_holen(self, ip, kanal="Master"):
        if kanal == "LF":
            return self.lf.get(ip, 100)
        if kanal == "RF":
            return self.rf.get(ip, 100)
        return self.master.get(ip)

    def lautstaerke_setzen(self, ip, wert, kanal="Master"):
        self.aufrufe.append(("set_vol", ip, kanal, int(wert)))
        if kanal == "LF":
            self.lf[ip] = int(wert)
        elif kanal == "RF":
            self.rf[ip] = int(wert)
        else:
            self.master[ip] = int(wert)

    def snapshot_group_volume(self, ip):
        self.aufrufe.append(("snapshot_gv", ip))

    def get_group_volume(self, ip):
        return self.group_vol.get(ip)

    def set_group_volume(self, ip, wert):
        self.aufrufe.append(("set_gv", ip, int(wert)))
        self.group_vol[ip] = int(wert)
        if ip == "10.0.0.1":
            self.master["10.0.0.1"] = int(wert)
            self.master["10.0.0.2"] = int(wert)

    def transport_holen(self, ip):
        return self.transport.get(ip)

    def pause(self, ip):
        self.aufrufe.append(("pause", ip))
        if self.pause_fehler:
            raise SonosFehler(self.pause_fehler)
        self.transport[ip] = "PAUSED_PLAYBACK"

    def play(self, ip):
        self.aufrufe.append(("play", ip))
        self.transport[ip] = "PLAYING"

    def stop(self, ip):
        self.aufrufe.append(("stop", ip))
        self.transport[ip] = "STOPPED"

    def next_track(self, ip):
        self.aufrufe.append(("next", ip))

    def previous_track(self, ip):
        self.aufrufe.append(("previous", ip))

    def led_setzen(self, ip, an):
        self.led_verlauf.append((ip, bool(an)))


def test_ssrf_nur_private_ips_erlaubt(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    assert sonos_drop._ist_lokale_ip("192.168.178.20") is True
    assert sonos_drop._ist_lokale_ip("10.0.0.1") is True
    assert sonos_drop._ist_lokale_ip("172.16.5.9") is True
    for verboten in ("8.8.8.8", "example.com", "0.0.0.0", "224.0.0.1", "http://10.0.0.1", ""):
        assert sonos_drop._ist_lokale_ip(verboten) is False

    e, _ = _engine(FakeSteuerung())
    with pytest.raises(ValueError):
        e.boxen_setzen(["10.0.0.1", "8.8.8.8"])

    st = sonos_drop.SonosSteuerung(posten=lambda *a: "<s/>")
    with pytest.raises(SonosFehler):
        st.lautstaerke_holen("8.8.8.8")


def test_zonen_detail_stereopaar_orphans_mic_und_doppelte_labels():
    inner = (
        '<ZoneGroupState><ZoneGroups>'
        '<ZoneGroup Coordinator="RINCON_L">'
        '<ZoneGroupMember UUID="RINCON_L" Location="http://192.168.1.10:1400/xml/device_description.xml" '
        'ZoneName="Wohnzimmer" Invisible="0" MicEnabled="1" '
        'ChannelMapSet="RINCON_L:LF,LF;RINCON_R:RF,RF"/>'
        '</ZoneGroup>'
        '<ZoneGroup Coordinator="RINCON_R">'
        '<ZoneGroupMember UUID="RINCON_R" Location="http://192.168.1.11:1400/xml/device_description.xml" '
        'ZoneName="Wohnzimmer" Invisible="1" MicEnabled="0" Channel="RF,RF"/>'
        '</ZoneGroup>'
        '<ZoneGroup Coordinator="RINCON_3">'
        '<ZoneGroupMember UUID="RINCON_3" Location="http://192.168.1.12:1400/xml/device_description.xml" '
        'ZoneName="Wohnzimmer" Invisible="0"/>'
        '</ZoneGroup>'
        '<ZoneGroup Coordinator="RINCON_4">'
        '<ZoneGroupMember UUID="RINCON_4" Location="http://192.168.1.13:1400/xml/device_description.xml" '
        'ZoneName="Wohnzimmer" Invisible="0"/>'
        '</ZoneGroup>'
        '</ZoneGroups></ZoneGroupState>'
    )
    from xml.sax.saxutils import escape
    soap = (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
        '<u:GetZoneGroupStateResponse xmlns:u="urn:schemas-upnp-org:service:ZoneGroupTopology:1">'
        f'<CurrentZoneGroupState>{escape(inner)}</CurrentZoneGroupState>'
        '</u:GetZoneGroupStateResponse></s:Body></s:Envelope>'
    )
    zonen = sonos_drop.zonen_detail_lesen(soap)
    assert len(zonen) == 3
    wz = zonen[0]
    assert wz["mitglieder"] == ["192.168.1.10", "192.168.1.11"]
    assert wz["mitglieder_details"][0]["mic"] is True
    assert wz["mitglieder_details"][1]["separate"] is True
    assert len(wz["paare"]) == 1
    assert [m["side"] for m in wz["paare"][0]["mitglieder"]] == ["L", "R"]
    # Doppelte Einzellabels bekommen die Koordinator-IP angehängt
    assert zonen[1]["label"] == "Wohnzimmer · 192.168.1.12"
    assert zonen[2]["label"] == "Wohnzimmer · 192.168.1.13"


def test_track_lesen_didl_und_ignoriert_streaming_uris():
    from xml.sax.saxutils import escape
    didl = (
        '<DIDL-Lite xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<item><dc:title>Bohemian Rhapsody</dc:title><dc:creator>Queen</dc:creator></item>'
        '</DIDL-Lite>'
    )
    soap = f'<GetPositionInfoResponse><TrackMetaData>{escape(didl)}</TrackMetaData></GetPositionInfoResponse>'
    assert sonos_drop.track_lesen(soap) == "Queen – Bohemian Rhapsody"

    didl_uri = '<DIDL-Lite xmlns:dc="http://purl.org/dc/elements/1.1/"><item><dc:title>x-rincon-mp3radio://stream</dc:title></item></DIDL-Lite>'
    soap_uri = f'<GetPositionInfoResponse><TrackMetaData>{escape(didl_uri)}</TrackMetaData></GetPositionInfoResponse>'
    assert sonos_drop.track_lesen(soap_uri) == ""


def test_sprach_block_analysieren_sprache_vs_klick_und_stille():
    import math
    # Stimmähnliches Signal bei 16 kHz: Grundton 200 Hz mit Obertönen. Bis 24.11.2026 stand hier
    # ein reiner 250-Hz-Sinus als „Stimme“; seitdem verwirft der Filter reine Töne
    # (test_sprachfilter_toene_rauschen.py).
    stimme = [0.0] * 512
    for k, g in ((1, 1.0), (2, 0.8), (3, 0.6), (5, 0.4), (7, 0.3), (8, 0.2)):
        for i in range(512):
            stimme[i] += g * math.sin(2.0 * math.pi * 200.0 * k * i / 16000.0 + 0.7 * k)
    spitze = max(abs(x) for x in stimme)
    stimme = [0.25 * x / spitze for x in stimme]
    res_stimme = sonos_drop.sprach_block_analysieren(stimme, rate=16000)
    assert res_stimme["ist_sprache"] is True
    assert res_stimme["pegel"] > 0.1

    # Einzelner kurzer Impuls (Tastaturklick) -> hoher Crest-Faktor, keine Stimme
    klick = [0.0] * 512
    klick[10] = 0.8
    klick[11] = -0.6
    res_klick = sonos_drop.sprach_block_analysieren(klick)
    assert res_klick["ist_sprache"] is False
    assert res_klick["crest"] > 7.0

    # Stille
    stille = [0.0] * 128
    assert sonos_drop.sprach_block_analysieren(stille)["pegel"] == 0.0
    assert sonos_drop.sprach_block_analysieren(stille)["ist_sprache"] is False

    # Synthetischer Konstant-Block bleibt rückwärtskompatibel
    konst = [0.4] * 32
    res_konst = sonos_drop.sprach_block_analysieren(konst)
    assert res_konst["ist_sprache"] is True and res_konst["pegel"] == 0.4


def test_hysterese_hold_faktor_und_sprache_filter(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    fake = FakeSteuerung()
    uhr = {"t": 100.0}
    e = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=["10.0.0.1"],
                   einstellungen={"schwelle": 0.10, "nachlauf_s": 1.0, "sprache_filter": True},
                   wache=False)
    e.schalten(True)
    _einschwingen(e, uhr)
    uhr["t"] += 0.05
    e.pegel(0.01, ist_sprache=False)

    # Klick mit ist_sprache=False löst bei aktivem Filter kein Ducken aus
    for _ in range(4):
        uhr["t"] += 0.05
        e.pegel(0.20, ist_sprache=False)
    assert e.stand()["geduckt"] is False

    # Echte Sprache duckt
    for _ in range(4):
        uhr["t"] += 0.05
        e.pegel(0.30, ist_sprache=True)
    assert e.stand()["geduckt"] is True

    # Leise Silbe über HOLD_FAKTOR (0.60 * wirkschwelle), aber unter wirkschwelle -> hält Ducken
    uhr["t"] += 0.7
    schwelle_jetzt = e.wirkschwelle
    res = e.pegel(schwelle_jetzt * 0.75, ist_sprache=True)
    assert res["ereignis"] is True
    uhr["t"] += 0.6
    assert e.tick()["geduckt"] is True

    # Unter HOLD_FAKTOR -> läuft nach nachlauf_s aus
    uhr["t"] += 1.2
    assert e.tick()["geduckt"] is False


def test_modus_pause_und_line_in_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    monkeypatch.setenv("SONOS_RECOVERY_PFAD", str(tmp_path / "rec.json"))
    fake = VollFakeSteuerung()
    uhr = {"t": 100.0}
    e = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=["10.0.0.1"],
                   einstellungen={"modus": "pause", "nachlauf_s": 1.0, "rampe_s": 0.0},
                   wache=False, schlafen=fake.schlafen_dauern.append)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.4, 4)

    assert fake.transport["10.0.0.1"] == "PAUSED_PLAYBACK"
    assert e.stand()["pausiert_durch_uns"] == ["10.0.0.1"]

    # Nach Nachlauf: da noch PAUSED_PLAYBACK, wird play() gerufen
    uhr["t"] += 1.5
    e.tick()
    assert fake.transport["10.0.0.1"] == "PLAYING"
    assert ("play", "10.0.0.1") in fake.aufrufe

    # Line-In/TV-Fallback: wenn pause() SonosFehler wirft, duckt die Engine stattdessen
    fake.aufrufe.clear()
    fake.pause_fehler = "Transition not allowed"
    fake.group_vol["10.0.0.1"] = 40
    _bloecke(e, uhr, 0.4, 4)
    assert e.stand()["geduckt"] is True
    assert fake.group_vol["10.0.0.1"] == e.duck_ziel


def test_pause_wird_nicht_fortgesetzt_wenn_manuell_gestartet(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    monkeypatch.setenv("SONOS_RECOVERY_PFAD", str(tmp_path / "rec.json"))
    fake = VollFakeSteuerung()
    uhr = {"t": 100.0}
    e = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=["10.0.0.1"],
                   einstellungen={"modus": "pause", "nachlauf_s": 1.0, "rampe_s": 0.0},
                   wache=False, schlafen=fake.schlafen_dauern.append)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.4, 4)
    assert fake.transport["10.0.0.1"] == "PAUSED_PLAYBACK"

    # Nutzer hat schon manuell auf STOPPED gestellt -> kein play() beim Restore
    fake.aufrufe.clear()
    fake.transport["10.0.0.1"] = "STOPPED"
    uhr["t"] += 1.5
    e.tick()
    assert ("play", "10.0.0.1") not in fake.aufrufe


def test_spreizung_recovery_und_manuelle_aenderung(tmp_path, monkeypatch):
    rec_datei = tmp_path / "rec.json"
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    monkeypatch.setenv("SONOS_RECOVERY_PFAD", str(rec_datei))
    fake = VollFakeSteuerung()
    fake.group_vol["10.0.0.1"] = 25
    fake.master = {"10.0.0.1": 12, "10.0.0.2": 10}
    uhr = {"t": 100.0}
    e = DropEngine(steuerung=fake, jetzt=lambda: uhr["t"], boxen=["10.0.0.1"],
                   einstellungen={"duck_ziel": 5, "nachlauf_s": 1.0, "rampe_s": 0.0},
                   wache=False, schlafen=fake.schlafen_dauern.append)
    e.schalten(True)
    _einschwingen(e, uhr)
    _bloecke(e, uhr, 0.4, 4)

    # Recovery-Datei wurde geschrieben mit individueller Box-Spreizung 12 & 10
    rec_daten = sonos_drop.recovery_laden()
    assert rec_daten["sonos"]["10.0.0.1"]["boxes"] == {"10.0.0.1": 12, "10.0.0.2": 10}

    # Simulierter Neustart: zweite Engine führt recover() aus
    fake2 = VollFakeSteuerung()
    fake2.master = {"10.0.0.1": 5, "10.0.0.2": 5}
    e2 = DropEngine(steuerung=fake2, boxen=["10.0.0.1"], wache=False)
    assert e2.recover() == 1
    assert fake2.master == {"10.0.0.1": 12, "10.0.0.2": 10}
    assert sonos_drop.recovery_laden() == {}

    # Normaler Restore auf e stellt Spreizung 12 / 10 wieder her
    uhr["t"] += 1.5
    e.tick()
    assert fake.master == {"10.0.0.1": 12, "10.0.0.2": 10}

    # Manuelle Änderung während Duck -> Restore wird abgebrochen
    fake.group_vol["10.0.0.1"] = 30
    _bloecke(e, uhr, 0.4, 4)
    fake.group_vol["10.0.0.1"] = 55     # Nutzer dreht manuell auf 55
    fake.aufrufe.clear()
    uhr["t"] += 1.5
    e.tick()
    assert fake.group_vol["10.0.0.1"] == 55


def test_paare_balance_probe_und_led_blinken(tmp_path, monkeypatch):
    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    fake = VollFakeSteuerung()
    e = DropEngine(steuerung=fake, boxen=["10.0.0.1"], wache=False,
                   schlafen=fake.schlafen_dauern.append)

    e.paar_lautstaerke("RINCON_L|RINCON_R", 33)
    assert fake.master == {"10.0.0.1": 33, "10.0.0.2": 33}

    fake.lf["10.0.0.1"] = 80
    fake.rf["10.0.0.1"] = 90
    res_probe = e.seiten_probe("RINCON_L|RINCON_R", "L", sekunden=2.0, synchron=True)
    assert res_probe["ok"] is True and res_probe["seite"] == "L"
    # Während der Probe wurde RF kurz auf 0 gesetzt, danach wieder auf 80/90 restauriert
    assert ("set_vol", "10.0.0.1", "RF", 0) in fake.aufrufe
    assert fake.lf["10.0.0.1"] == 80 and fake.rf["10.0.0.1"] == 90
    assert 2.0 in fake.schlafen_dauern

    e.paar_balance("RINCON_L|RINCON_R", 70, 85)
    assert fake.lf["10.0.0.1"] == 70 and fake.rf["10.0.0.1"] == 85

    e.led_blinken("10.0.0.1", anzahl=2, synchron=True)
    # 2x (False, True) + final True im finally
    assert fake.led_verlauf == [
        ("10.0.0.1", False), ("10.0.0.1", True),
        ("10.0.0.1", False), ("10.0.0.1", True),
        ("10.0.0.1", True),
    ]

    # Sofort-Stopp stellt auch geduckte Lautstärke sofort wieder her
    e.sofort_stopp()
    assert fake.transport["10.0.0.1"] == "STOPPED"


def test_boxen_suchen_tcp_fallback_ohne_netz(monkeypatch):
    class _ToterUdp:
        def setsockopt(self, *a): pass
        def settimeout(self, *a): pass
        def sendto(self, *a): return 0
        def recvfrom(self, *a): raise OSError("timeout")
        def __enter__(self): return self
        def __exit__(self, *a): pass

    erreicht = []

    class _FakeTcp:
        def settimeout(self, *a): pass

        def connect(self, addr):
            erreicht.append(addr)
            if addr[0] != "192.168.1.25":
                raise OSError("unreachable")

        def __enter__(self): return self
        def __exit__(self, *a): pass

    def _fake_socket(family=None, typ=None, *a, **kw):
        if typ == sonos_drop.socket.SOCK_STREAM:
            return _FakeTcp()
        return _ToterUdp()

    monkeypatch.setattr(sonos_drop.socket, "socket", _fake_socket)
    res = sonos_drop.boxen_suchen(timeout_s=0.3, bekannte_ips=["192.168.1.25", "8.8.8.8"])
    assert res["ok"] is True
    assert res["boxen"] == ["192.168.1.25"]
    assert "TCP" in res["meldung"]
    assert all(ip != "8.8.8.8" for ip, _ in erreicht)


def test_sonos_werkzeuge_und_grenzen(tmp_path, monkeypatch):
    from app.router import sonos as sonos_router
    from app.services import auftrags_erkennung, faehigkeiten, werkzeuge as wz

    monkeypatch.setenv("SONOS_DROP_PFAD", str(tmp_path / "drop.json"))
    fake = VollFakeSteuerung()
    eng = DropEngine(steuerung=fake, boxen=["10.0.0.1"], wache=False,
                     schlafen=fake.schlafen_dauern.append)
    sonos_router.engine_setzen(eng)
    try:
        assert "sonos_status" in wz.REGISTER and "sonos_steuern" in wz.REGISTER
        st = wz.REGISTER["sonos_status"].ausfuehren({"erfrischen": True})
        assert st.ok is True and "Queen – Don't Stop Me Now" in st.text

        res = wz.REGISTER["sonos_steuern"].ausfuehren({"aktion": "lautstaerke", "ziel": "Wohnzimmer", "wert": 28})
        assert res.ok is True and fake.group_vol["10.0.0.1"] == 28

        res_bal = wz.REGISTER["sonos_steuern"].ausfuehren({
            "aktion": "balance", "ziel": "RINCON_L|RINCON_R", "links": 65, "rechts": 100
        })
        assert res_bal.ok is True and fake.lf["10.0.0.1"] == 65
    finally:
        sonos_router.engine_setzen(None)

    assert faehigkeiten.stoesst_an_grenze("Mach Sonos auf 20") is False
    assert faehigkeiten.stoesst_an_grenze("Mach leiser") is False
    assert faehigkeiten.stoesst_an_grenze("Musik pausieren") is False
    assert auftrags_erkennung.ist_auftrag("Mach Sonos leiser")[0] is False

