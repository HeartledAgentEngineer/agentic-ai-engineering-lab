"""Synthetische Tests fuer sichere Android-Steuerung mit Allowlist, Bestaetigung & Protokoll (#65)."""

from __future__ import annotations

import json

import pytest

from app.services.android_steuerung import android_aktion_ausfuehren, ist_lokales_ziel
from app.services.sprachbefehl_service import analysiere_sprachbefehl


@pytest.mark.parametrize("ziel, erwartet", [
    ("127.0.0.1:5555", True),
    ("localhost:5555", True),
    ("192.168.178.42:37123", True),
    ("10.0.0.5:5555", True),
    ("100.97.77.126:5555", True),
    ("8.8.8.8:5555", False),
    ("evil.example:5555", False),
    ("127.0.0.1:5555;rm -rf /", False),
    ("127.0.0.1:0", False),
    ("127.0.0.1:70000", False),
    ("", False),
])
def test_nur_lokale_ziele_im_eigenen_netz_erlaubt(ziel, erwartet):
    assert ist_lokales_ziel(ziel) is erwartet


def test_aendernde_aktion_braucht_bestaetigung_und_protokolliert(tmp_path):
    protokoll = tmp_path / "android_steuerung.jsonl"
    aufrufe = []

    def fake_runner(argv, timeout):
        aufrufe.append(list(argv))
        return 0, "ok", ""

    # Ohne Bestaetigung: nur Vorschlag, kein ADB-Aufruf
    res1 = android_aktion_ausfuehren(
        "lautstaerke_setzen",
        {"stream": "medien", "stufe": 8},
        ziel="127.0.0.1:5555",
        bestaetigt=False,
        protokoll_pfad=protokoll,
        ausfuehrer=fake_runner,
    )
    assert res1["ok"] is False
    assert res1["status"] == "bestaetigung_noetig"
    assert res1["bestaetigung_erforderlich"] is True
    assert aufrufe == []

    # Mit ausdruecklicher Bestaetigung: sichere Argv-Liste ausgefuehrt
    res2 = android_aktion_ausfuehren(
        "lautstaerke_setzen",
        {"stream": "medien", "stufe": 8},
        ziel="127.0.0.1:5555",
        bestaetigt=True,
        protokoll_pfad=protokoll,
        ausfuehrer=fake_runner,
    )
    assert res2["ok"] is True
    assert res2["status"] == "ausgefuehrt"
    assert aufrufe == [
        ["adb", "-s", "127.0.0.1:5555", "shell", "cmd", "media_session", "volume", "--stream", "3", "--set", "8"]
    ]

    zeilen = [json.loads(z) for z in protokoll.read_text(encoding="utf-8").splitlines()]
    assert [z["status"] for z in zeilen] == ["bestaetigung_noetig", "ausgefuehrt"]
    assert all(z["aktion"] == "lautstaerke_setzen" for z in zeilen)


def test_allowlist_blockiert_schutzfunktionen_und_fremde_ziele(tmp_path):
    protokoll = tmp_path / "android_steuerung.jsonl"
    aufrufe = []

    def fake_runner(argv, timeout):
        aufrufe.append(list(argv))
        return 0, "ok", ""

    # Unbekannte / gefaehrliche Aktion abgelehnt
    r_verboten = android_aktion_ausfuehren(
        "shell_frei",
        {"cmd": "rm -rf /"},
        bestaetigt=True,
        protokoll_pfad=protokoll,
        ausfuehrer=fake_runner,
    )
    assert r_verboten["status"] == "verboten"

    # Sicherheitsrelevante Einstellung nicht auf Lese-Allowlist
    r_einst = android_aktion_ausfuehren(
        "einstellung_lesen",
        {"schluessel": "adb_enabled"},
        bestaetigt=True,
        protokoll_pfad=protokoll,
        ausfuehrer=fake_runner,
    )
    assert r_einst["status"] == "verboten"

    # Oeffentliche IP strikt abgelehnt
    r_ziel = android_aktion_ausfuehren(
        "lautstaerke_lesen",
        {"stream": "medien"},
        ziel="8.8.8.8:5555",
        protokoll_pfad=protokoll,
        ausfuehrer=fake_runner,
    )
    assert r_ziel["status"] == "ungueltiges_ziel"
    assert aufrufe == []


def test_lese_aktion_und_musik_helligkeit_timeout(tmp_path, monkeypatch):
    standard_log = tmp_path / "standard_android.jsonl"
    monkeypatch.setenv("ANDROID_STEUERUNG_PROTOKOLL", str(standard_log))
    aufrufe = []

    def fake_runner(argv, timeout):
        aufrufe.append(list(argv))
        return 0, "volume=7", ""

    # Ohne explizites protokoll_pfad wird automatisch ins Pflicht-Standardprotokoll geschrieben
    r_les = android_aktion_ausfuehren("lautstaerke_lesen", {"stream": "medien"}, ausfuehrer=fake_runner)
    assert r_les["ok"] is True and r_les["ausgabe"] == "volume=7"

    r_mus = android_aktion_ausfuehren("musik_steuern", {"befehl": "weiter"}, bestaetigt=True, ausfuehrer=fake_runner)
    assert r_mus["ok"] is True

    r_hell = android_aktion_ausfuehren("helligkeit_setzen", {"wert": 180}, bestaetigt=True, ausfuehrer=fake_runner)
    assert r_hell["ok"] is True

    r_time = android_aktion_ausfuehren("bildschirm_timeout_setzen", {"sekunden": 120}, bestaetigt=True, ausfuehrer=fake_runner)
    assert r_time["ok"] is True

    assert aufrufe[1][-3:] == ["input", "keyevent", "87"]
    assert aufrufe[2][-5:] == ["settings", "put", "system", "screen_brightness", "180"]
    assert aufrufe[3][-5:] == ["settings", "put", "system", "screen_off_timeout", "120000"]

    eintraege = [json.loads(z) for z in standard_log.read_text(encoding="utf-8").splitlines()]
    assert len(eintraege) == 4
    assert all(e["status"] == "ausgefuehrt" for e in eintraege)

    # Fail-closed: wenn Protokollpfad ein Verzeichnis (nicht schreibbar) ist, kein ADB-Aufruf
    ordner_als_datei = tmp_path / "kein_file"
    ordner_als_datei.mkdir()
    vorher = len(aufrufe)
    r_fail = android_aktion_ausfuehren(
        "musik_steuern",
        {"befehl": "weiter"},
        bestaetigt=True,
        protokoll_pfad=ordner_als_datei,
        ausfuehrer=fake_runner,
    )
    assert r_fail["ok"] is False and r_fail["status"] == "fehler"
    assert len(aufrufe) == vorher


def test_sprachbefehl_android_steuern_und_unvollstaendiger_vorsatz():
    r1 = analysiere_sprachbefehl("Mach die Handy-Lautstärke auf 8")
    assert r1["ist_befehl"] is True
    assert r1["aktion"] == "android_steuern"
    assert r1["parameter"]["unteraktion"] == "lautstaerke_setzen"
    assert r1["parameter"]["stufe"] == 8
    assert r1["parameter"]["bestaetigung_erforderlich"] is True

    r2 = analysiere_sprachbefehl("Mach die Musik am Handy weiter")
    assert r2["aktion"] == "android_steuern"
    assert r2["parameter"]["befehl"] == "weiter"

    r3 = analysiere_sprachbefehl("Stell die Handy-Helligkeit auf 180")
    assert r3["aktion"] == "android_steuern"
    assert r3["parameter"]["wert"] == 180

    # Unverstandener Vorsatz darf keine Android-Steuerung ausloesen
    r_nein = analysiere_sprachbefehl("Tu nichts und mach die Handy-Lautstärke auf 8")
    assert r_nein["aktion"] != "android_steuern"
    assert all(a["aktion"] != "android_steuern" for a in r_nein["aktionen"])


def test_api_router_und_chat_werkzeug_android_steuern(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import android_steuerung as dienst
    from app.services import werkzeuge as wz

    log_pfad = tmp_path / "api_android.jsonl"
    monkeypatch.setenv("ANDROID_STEUERUNG_PROTOKOLL", str(log_pfad))

    aufrufe = []

    def fake_runner(argv, timeout):
        aufrufe.append(list(argv))
        return 0, "volume=9", ""

    monkeypatch.setattr(dienst, "_standard_ausfuehrer", fake_runner)

    client = TestClient(app)
    r_liste = client.get("/api/android/aktionen")
    assert r_liste.status_code == 200
    assert "lautstaerke_setzen" in r_liste.json()["aktionen"]

    # Unbestaetigte aendernde Aktion -> 200 mit bestaetigung_noetig, kein ADB-Aufruf
    r_unbest = client.post(
        "/api/android/aktion",
        json={"aktion": "lautstaerke_setzen", "parameter": {"stream": "medien", "stufe": 9}, "bestaetigt": False},
    )
    assert r_unbest.status_code == 200
    assert r_unbest.json()["status"] == "bestaetigung_noetig"
    assert aufrufe == []

    # Verbotene Aktion oder oeffentliches Ziel -> HTTP 400
    r_verb = client.post("/api/android/aktion", json={"aktion": "shell_frei", "bestaetigt": True})
    assert r_verb.status_code == 400
    r_ziel = client.post(
        "/api/android/aktion",
        json={"aktion": "lautstaerke_lesen", "ziel": "8.8.8.8:5555"},
    )
    assert r_ziel.status_code == 400

    # Bestaetigte Aktion -> 200 + ausgefuehrt
    r_ok = client.post(
        "/api/android/aktion",
        json={"aktion": "lautstaerke_setzen", "parameter": {"stream": "medien", "stufe": 9}, "bestaetigt": True},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "ausgefuehrt"
    assert len(aufrufe) == 1

    # Chat-Werkzeug android_steuern: erst Bestaetigung, dann Ausfuehrung
    erg1 = wz.ausfuehren("android_steuern", {"aktion": "musik_steuern", "parameter": {"befehl": "weiter"}})
    assert erg1.ok is True and "Bestätigung nötig" in erg1.text
    assert len(aufrufe) == 1

    erg2 = wz.ausfuehren(
        "android_steuern",
        {"aktion": "musik_steuern", "parameter": {"befehl": "weiter"}, "bestaetigt": True},
    )
    assert erg2.ok is True and "ausgeführt" in erg2.text
    assert len(aufrufe) == 2

    # Unbeschreibbarer Protokollpfad auch bei abgelehnter Aktion -> sauberer status="fehler", keine OSError
    ordner = tmp_path / "ordner_statt_datei"
    ordner.mkdir()
    r_err = dienst.android_aktion_ausfuehren("shell_frei", protokoll_pfad=ordner)
    assert r_err["ok"] is False and r_err["status"] == "fehler"


def test_adb_status_pruefen_und_route(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import android_steuerung as dienst

    def fake_devices_ok(argv, timeout):
        assert list(argv) == ["adb", "devices"]
        return 0, "List of devices attached\n192.168.178.42:5555\tdevice\n", ""

    s_ok = dienst.adb_status_pruefen(ziel="192.168.178.42:5555", ausfuehrer=fake_devices_ok)
    assert s_ok["ok"] is True and s_ok["status"] == "verbunden"
    assert s_ok["geraete"] == [{"kennung": "192.168.178.42:5555", "zustand": "device"}]

    s_getr = dienst.adb_status_pruefen(ziel="127.0.0.1:5555", ausfuehrer=fake_devices_ok)
    assert s_getr["ok"] is True and s_getr["status"] == "getrennt"

    def fake_missing(argv, timeout):
        raise FileNotFoundError("adb")

    s_miss = dienst.adb_status_pruefen(ziel="127.0.0.1:5555", ausfuehrer=fake_missing)
    assert s_miss["ok"] is False and s_miss["status"] == "fehler"

    monkeypatch.setattr(dienst, "_standard_ausfuehrer", fake_devices_ok)
    client = TestClient(app)
    r_ok = client.get("/api/android/status?ziel=192.168.178.42:5555")
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "verbunden"

    r_bad = client.get("/api/android/status?ziel=8.8.8.8:5555")
    assert r_bad.status_code == 400


def test_protokoll_lesen_und_route(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import android_steuerung as dienst

    log_pfad = tmp_path / "protokoll.jsonl"
    monkeypatch.setenv("ANDROID_STEUERUNG_PROTOKOLL", str(log_pfad))

    # Ohne Datei -> leere Liste, kein Fehler
    leer = dienst.protokoll_lesen()
    assert leer == {"ok": True, "anzahl": 0, "eintraege": []}

    # Drei Eintraege schreiben (+ eine kaputte Zeile zum Robustheitstest)
    dienst.android_aktion_ausfuehren("lautstaerke_setzen", {"stufe": 5}, bestaetigt=False, protokoll_pfad=log_pfad)
    with open(log_pfad, "a", encoding="utf-8") as f:
        f.write("{kaputtes json\n")
    dienst.android_aktion_ausfuehren("shell_frei", protokoll_pfad=log_pfad)
    dienst.android_aktion_ausfuehren(
        "musik_steuern",
        {"befehl": "weiter"},
        bestaetigt=True,
        protokoll_pfad=log_pfad,
        ausfuehrer=lambda a, t: (0, "ok", ""),
    )

    client = TestClient(app)
    r = client.get("/api/android/protokoll?limit=2")
    assert r.status_code == 200
    daten = r.json()
    assert daten["ok"] is True and daten["anzahl"] == 2
    # Neueste zuerst: musik_steuern vor shell_frei
    assert [e["aktion"] for e in daten["eintraege"]] == ["musik_steuern", "shell_frei"]
