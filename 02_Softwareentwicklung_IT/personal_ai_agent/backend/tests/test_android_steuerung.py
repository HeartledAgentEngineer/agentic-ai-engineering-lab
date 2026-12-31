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
