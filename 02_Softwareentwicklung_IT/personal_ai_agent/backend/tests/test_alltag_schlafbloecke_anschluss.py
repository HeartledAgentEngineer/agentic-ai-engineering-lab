"""Alltagsprotokoll: Tests für Schlafblöcke und Anschlussregel (07.11.2026).

Nur erfundene Testdaten, keine Echtdaten.
C1-Anforderungen aus dem freigegebenen Plan:
.hermes/plans/2026-11-07_alltag-schlafbloecke-und-anschluss.md
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import alltag_auswertung as aw
from app.services import alltag_rechnen as rr
from app.services import alltag_speicher as sp
from app.services import alltag_struktur as st
from app.services import werkzeuge

TZ = timezone(timedelta(hours=1))


def _dt(zeit_str: str) -> datetime:
    return datetime.fromisoformat(zeit_str).astimezone(TZ)


def _nacht(kennung: str, beginn: str, ende: str, phasen: List[Dict[str, Any]] = None, app: str = None) -> Dict[str, Any]:
    n = {
        "art": "schlafnacht",
        "quelle_kennung": kennung,
        "beginn": beginn,
        "ende": ende,
        "phasen": phasen or [],
    }
    if app:
        n["app"] = app
    return n


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    monkeypatch.setattr(werkzeuge, "namen_fuer_maskierung", lambda: ["Testperson Lena"])
    fast_app = FastAPI()
    fast_app.include_router(alltag.router)
    return TestClient(fast_app)


# ── Teil B: Schlafblöcke ──────────────────────────────────────────────────

def test_zerstueckelte_nacht_vier_sitzungen():
    """Zerstückelte Nacht aus 4 Sitzungen → 1 Block, 4 Abschnitte, 3 Wachphasen luecke, Summen stimmen."""
    naechte = [
        _nacht("s1", "2026-11-06T23:00:00+01:00", "2026-11-07T01:30:00+01:00", app="test-app"),
        _nacht("s2", "2026-11-07T02:00:00+01:00", "2026-11-07T03:45:00+01:00", app="test-app"),
        _nacht("s3", "2026-11-07T04:00:00+01:00", "2026-11-07T06:00:00+01:00", app="test-app"),
        _nacht("s4", "2026-11-07T06:15:00+01:00", "2026-11-07T07:45:00+01:00", app="test-app"),
    ]
    bloecke = rr.schlafbloecke(naechte)
    assert len(bloecke) == 1
    b = bloecke[0]
    assert len(b["abschnitte"]) == 4
    assert len(b["wachphasen"]) == 3
    for wp in b["wachphasen"]:
        assert wp["art"] == "luecke"
        assert wp["quelle_wechselt"] is False

    # Lücken: 30 + 15 + 15 = 60 Min.
    assert b["wach_min"] == 60
    # Schlaf: 150 + 105 + 120 + 90 = 465 Min.
    assert b["schlaf_min"] == 465
    assert b["einschlafen"] == "23:00"
    assert b["aufwachen"] == "07:45"
    assert b["nacht_zum"] == "2026-11-07"
    assert not b["nickerchen"]


def test_gleiche_nacht_zwei_apps_ueberlappend():
    """Gleiche Nacht aus zwei Apps (überlappend) → nur eine zählt (die mit mehr Phasen-Minuten)."""
    # App A ohne Phasen (480 Min. Dauer)
    n_a = _nacht("app-a", "2026-11-06T23:00:00+01:00", "2026-11-07T07:00:00+01:00", phasen=[], app="AppA")
    # App B mit Phasen (420 Min. Dauer, 420 Min. Phasen)
    phasen_b = [
        {"stufe": "leicht", "beginn": "2026-11-06T23:30:00+01:00", "ende": "2026-11-07T02:30:00+01:00"},
        {"stufe": "tief", "beginn": "2026-11-07T02:30:00+01:00", "ende": "2026-11-07T04:30:00+01:00"},
        {"stufe": "rem", "beginn": "2026-11-07T04:30:00+01:00", "ende": "2026-11-07T06:30:00+01:00"},
    ]
    n_b = _nacht("app-b", "2026-11-06T23:30:00+01:00", "2026-11-07T06:30:00+01:00", phasen=phasen_b, app="AppB")

    bloecke = rr.schlafbloecke([n_a, n_b])
    assert len(bloecke) == 1
    # App B hat 360 Min. Phasen gegenüber 0 bei App A -> App B gewinnt
    assert bloecke[0]["einschlafen"] == "23:30"
    assert bloecke[0]["aufwachen"] == "06:30"
    assert bloecke[0]["phasen_bekannt"] is True


def test_zwei_apps_nahtlos_nicht_ueberlappend():
    """Zwei Apps nicht überlappend, nahtlos (App A 23:00–02:00, App B 02:00–06:00) → 1 Block, keine Wachphase."""
    n_a = _nacht("app-a", "2026-11-06T23:00:00+01:00", "2026-11-07T02:00:00+01:00", app="AppA")
    n_b = _nacht("app-b", "2026-11-07T02:00:00+01:00", "2026-11-07T06:00:00+01:00", app="AppB")
    bloecke = rr.schlafbloecke([n_a, n_b])
    assert len(bloecke) == 1
    b = bloecke[0]
    assert len(b["abschnitte"]) == 2
    assert len(b["wachphasen"]) == 0
    assert b["wach_min"] == 0
    assert b["schlaf_min"] == 180 + 240


def test_zwei_apps_luecke_20_min_quellenwechsel():
    """Zwei Apps mit 20 Min. Lücke (App A bis 02:00, App B ab 02:20) → quelle_wechselt = True, nicht in wach_min, aber in wach_min_lueckenhaft."""
    n_a = _nacht("app-a", "2026-11-06T23:00:00+01:00", "2026-11-07T02:00:00+01:00", app="AppA")
    n_b = _nacht("app-b", "2026-11-07T02:20:00+01:00", "2026-11-07T06:00:00+01:00", app="AppB")
    bloecke = rr.schlafbloecke([n_a, n_b])
    assert len(bloecke) == 1
    b = bloecke[0]
    assert len(b["wachphasen"]) == 1
    wp = b["wachphasen"][0]
    assert wp["art"] == "luecke"
    assert wp["minuten"] == 20
    assert wp["quelle_wechselt"] is True
    assert b["wach_min"] == 0
    assert b["wach_min_lueckenhaft"] == 20


def test_luecke_unter_fuenf_minuten_keine_wachphase():
    """Lücke 3 Min. zwischen zwei Sitzungen derselben App → keine Wachphase."""
    n1 = _nacht("s1", "2026-11-06T23:00:00+01:00", "2026-11-07T02:00:00+01:00", app="App")
    n2 = _nacht("s2", "2026-11-07T02:03:00+01:00", "2026-11-07T06:00:00+01:00", app="App")
    bloecke = rr.schlafbloecke([n1, n2])
    assert len(bloecke) == 1
    b = bloecke[0]
    assert len(b["wachphasen"]) == 0
    assert b["wach_min"] == 0
    assert sum(p["minuten"] for p in b["phasen"]) == 420
    assert len(b["phasen"]) == 3
    assert b["phasen"][1]["art"] == "kleinstluecke"
    assert b["phasen"][1]["stufe"] == "luecke"
    assert b["phasen"][1]["minuten"] == 3


def test_wach_phase_mitten_in_sitzung_und_an_raendern():
    """Wach-Phase mitten in einer Sitzung (≥ 5 Min.) → Wachphase in_sitzung; Wach am Anfang/Ende → keine Wachphase, aber in wach_min."""
    phasen = [
        {"stufe": "wach", "beginn": "2026-11-06T23:00:00+01:00", "ende": "2026-11-06T23:15:00+01:00"},   # Anfang -> 15 min wach
        {"stufe": "leicht", "beginn": "2026-11-06T23:15:00+01:00", "ende": "2026-11-07T02:00:00+01:00"},
        {"stufe": "wach", "beginn": "2026-11-07T02:00:00+01:00", "ende": "2026-11-07T02:25:00+01:00"},   # Mitte -> 25 min wach
        {"stufe": "tief", "beginn": "2026-11-07T02:25:00+01:00", "ende": "2026-11-07T06:30:00+01:00"},
        {"stufe": "wach", "beginn": "2026-11-07T06:30:00+01:00", "ende": "2026-11-07T06:40:00+01:00"},   # Ende -> 10 min wach
    ]
    n = _nacht("s1", "2026-11-06T23:00:00+01:00", "2026-11-07T06:40:00+01:00", phasen=phasen, app="App")
    bloecke = rr.schlafbloecke([n])
    assert len(bloecke) == 1
    b = bloecke[0]
    # Gesamt-Wachzeit: 15 + 25 + 10 = 50 Min.
    assert b["wach_min"] == 50
    # Nur die mittlere Phase zählt als eigenständige Wachphase in b["wachphasen"]
    assert len(b["wachphasen"]) == 1
    wp = b["wachphasen"][0]
    assert wp["art"] == "in_sitzung"
    assert wp["minuten"] == 25
    assert "02:00" in wp["von_uhr"] and "02:25" in wp["bis_uhr"]


def test_nacht_und_nickerchen_zwei_bloecke():
    """Nacht + späterer Schlaf 09:30–11:00 mit > 180 Min. Lücke → 2 Blöcke, der zweite nickerchen."""
    n1 = _nacht("n1", "2026-11-06T23:00:00+01:00", "2026-11-07T06:00:00+01:00", app="App")
    # Lücke 06:00 bis 09:30 = 210 Min. (> 180 Min.)
    n2 = _nacht("n2", "2026-11-07T09:30:00+01:00", "2026-11-07T11:00:00+01:00", app="App")
    bloecke = rr.schlafbloecke([n1, n2])
    assert len(bloecke) == 2
    assert bloecke[0]["nickerchen"] is False
    assert bloecke[1]["nickerchen"] is True


def test_paritaet_woche_und_tag_fuer_schlaf_min():
    """Woche und Tag liefern für dieselbe Nacht dieselbe schlaf_min."""
    naechte = [
        _nacht("s1", "2026-11-06T23:00:00+01:00", "2026-11-07T02:00:00+01:00", app="App"),
        _nacht("s2", "2026-11-07T02:30:00+01:00", "2026-11-07T07:00:00+01:00", app="App"),
    ]
    # Auswertung Tag
    bloecke = rr.schlafbloecke(naechte)
    tag_block = [b for b in bloecke if b["nacht_zum"] == "2026-11-07"][0]

    # Auswertung Woche
    stunden = [{"art": "stunde", "von": "2026-11-07T10:00:00+01:00", "bis": "2026-11-07T11:00:00+01:00", "stimmung": 4}]
    w = aw.woche(stunden, naechte, bis="2026-11-07")
    w_tag = [t for t in w["tage"] if t["datum"] == "2026-11-07"][0]

    assert tag_block["schlaf_min"] == w_tag["schlaf_min"]


# ── Teil A: Anschlussregel & Speicher ─────────────────────────────────────

def test_anschluss_ueber_mitternacht():
    """Anschluss über Mitternacht (Eintrag 22:00–23:00, neuer Eintrag 01:00 ohne Schlaf) → von = 23:00."""
    eintraege = [
        {"id": "e1", "art": "stunde", "von": "2026-11-02T22:00:00+01:00", "bis": "2026-11-02T23:00:00+01:00"}
    ]
    jetzt = _dt("2026-11-03T01:00:00+01:00")
    anschluss = rr.anschluss_vor(eintraege, jetzt)
    assert anschluss is not None
    assert anschluss.strftime("%H:%M") == "23:00"
    assert anschluss.date().isoformat() == "2026-11-02"


def test_anschluss_nach_nickerchen():
    """Nickerchen verschiebt die Startzeit NICHT (Sebastian, 12.11.2026).

    Ohne Eintrag davor gibt es deshalb keinen Anschluss — das Nickerchen allein
    ist kein Startpunkt mehr.
    """
    eintraege = [
        {"id": "n1", "art": "schlafnacht", "beginn": "2026-11-03T13:00:00+01:00", "ende": "2026-11-03T14:30:00+01:00"}
    ]
    jetzt = _dt("2026-11-03T16:00:00+01:00")
    assert rr.anschluss_vor(eintraege, jetzt) is None


def test_anschluss_hinter_dem_nickerchen_bleibt_am_eintrag():
    """Der echte Fall (12.11.2026): Musik endet 11:01, Nickerchen 14:33–15:36 —
    der nächste Eintrag startet trotzdem um 11:01."""
    eintraege = [
        {"id": "e1", "art": "stunde", "von": "2026-11-12T09:03:00+01:00", "bis": "2026-11-12T11:01:00+01:00"},
        {"id": "n1", "art": "schlafnacht", "beginn": "2026-11-12T14:33:00+01:00", "ende": "2026-11-12T15:36:00+01:00"},
    ]
    jetzt = _dt("2026-11-12T17:59:00+01:00")
    anschluss = rr.anschluss_vor(eintraege, jetzt)
    assert anschluss is not None
    assert anschluss.strftime("%H:%M") == "11:01"


def test_anschluss_sechs_stunden_offen():
    """„6 Stunden offen": letzter Eintrag 08:00, neuer Eintrag 14:00 ohne Zeitangabe → von = 08:00, gleich letzter_stand.letzter_eintrag."""
    eintraege = [
        {"id": "e1", "art": "stunde", "von": "2026-11-03T07:00:00+01:00", "bis": "2026-11-03T08:00:00+01:00"}
    ]
    jetzt = _dt("2026-11-03T14:00:00+01:00")
    anschluss = rr.anschluss_vor(eintraege, jetzt)
    stand = rr.letzter_stand(eintraege, jetzt=jetzt)

    assert anschluss is not None
    assert anschluss.isoformat(timespec="seconds") == sp.zeit_lesen(stand["letzter_eintrag"]).isoformat(timespec="seconds")
    assert anschluss.strftime("%H:%M") == "08:00"
    assert rr.offene_stunden(stand["letzter_eintrag"], jetzt, stand["schlaeft"]) == 6


def test_differenzen_anschluss_vor_vs_letzter_stand():
    """Differenz anschluss_vor vs. letzter_stand."""
    jetzt = _dt("2026-11-06T12:00:00+01:00")

    # 1. Abstand > 24 h (letzter Eintrag vor 3 Tagen): anschluss_vor ist None, offene_stunden meldet 72
    e_alt = [{"id": "alt", "art": "stunde", "von": "2026-11-03T11:00:00+01:00", "bis": "2026-11-03T12:00:00+01:00"}]
    assert rr.anschluss_vor(e_alt, jetzt) is None
    stand_alt = rr.letzter_stand(e_alt, jetzt=jetzt)
    assert rr.offene_stunden(stand_alt["letzter_eintrag"], jetzt, stand_alt["schlaeft"]) == 72

    # 2. stunde ohne bis fällt auf von zurück
    e_ohne_bis = [{"id": "ob", "art": "stunde", "von": "2026-11-06T09:00:00+01:00"}]
    anschluss_ob = rr.anschluss_vor(e_ohne_bis, jetzt)
    assert anschluss_ob is not None and anschluss_ob.strftime("%H:%M") == "09:00"

    # 3. wach_liegen wird als Wach-Beginn genutzt
    e_wl = [{"id": "s1", "art": "schlaf", "ereignis": "wach_liegen", "zeit": "2026-11-06T03:30:00+01:00"}]
    anschluss_wl = rr.anschluss_vor(e_wl, _dt("2026-11-06T04:00:00+01:00"))
    assert anschluss_wl is not None and anschluss_wl.strftime("%H:%M") == "03:30"

    # 4. schlafen / wieder_schlafen wird NICHT als Startzeit für Wacheintrag genutzt
    e_schlaf = [{"id": "s2", "art": "schlaf", "ereignis": "schlafen", "zeit": "2026-11-06T23:00:00+01:00"}]
    anschluss_s = rr.anschluss_vor(e_schlaf, _dt("2026-11-07T01:00:00+01:00"))
    assert anschluss_s is None


def test_handkorrektur_setzt_explizite_zeit_und_bleibt_stehen(tmp_path, monkeypatch):
    """Handkorrektur PATCH von → explizite_zeit gesetzt, Rückwirkung lässt sie stehen."""
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    sp.schlafnaechte_uebernehmen([_nacht("hc1", "2026-11-02T23:00:00+01:00", "2026-11-03T06:30:00+01:00")])
    res = sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-03T09:00:00+01:00", "bis": "2026-11-03T10:00:00+01:00", "aktivitaet": "Kaffee"})
    eid = res["eintrag"]["id"]

    # Rückwirkung hat zunächst an 06:30 angeschlossen
    e = [x for x in sp.eintraege(art="stunde") if x["id"] == eid or x.get("ersetzt") == eid][-1]
    assert "06:30:00" in e["von"]

    # Jetzt manuelle Korrektur von 'von'
    korr = sp.korrigieren(e["id"], {"von": "2026-11-03T08:15:00+01:00"})
    assert korr["ok"] is True
    assert korr["eintrag"]["explizite_zeit"] is True

    # Erneute Rückwirkung darf diesen Eintrag nicht mehr überschreiben
    sp.startzeiten_rueckwirkend_anschliessen()
    e_final = [x for x in sp.eintraege(art="stunde") if x["id"] == korr["eintrag"]["id"]][0]
    assert "08:15:00" in e_final["von"]


# ── Teil B: Router-Validierung für von/bis (Wachphase erfassen) ───────────

def test_router_mahlzeiten_liste_und_nachtragen(client):
    """Mahlzeiten (12.11.2026): Liste aus den essen-Feldern + manuelles Nachtragen."""
    jetzt = datetime.now().astimezone()
    gestern = jetzt - timedelta(days=1)
    von = gestern.replace(hour=12, minute=30, second=0, microsecond=0)
    sp.eintrag_anhaengen({"art": "stunde", "von": von.isoformat(timespec="seconds"),
                          "bis": (von + timedelta(minutes=30)).isoformat(timespec="seconds"),
                          "aktivitaet": "Mittag", "essen": "Nudeln"})

    r = client.get("/api/alltag/mahlzeiten?tage=3")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert any(m["essen"] == "Nudeln" for m in d["mahlzeiten"])

    gestern_iso = gestern.date().isoformat()
    r2 = client.post("/api/alltag/mahlzeit", json={"zeit": "08:15", "was": "Müsli mit Banane",
                                                   "datum": gestern_iso})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["ok"] is True
    assert d2["eintrag"]["essen"] == "Müsli mit Banane"
    assert d2["eintrag"]["aktivitaet"] == "Mahlzeit"
    assert d2["eintrag"]["explizite_zeit"] is True

    # Ungültig: leeres was, kaputte Zeit, Zukunft
    assert client.post("/api/alltag/mahlzeit", json={"zeit": "08:15", "was": "   "}).status_code == 400
    assert client.post("/api/alltag/mahlzeit", json={"zeit": "25:99", "was": "X"}).status_code == 400
    morgen = (jetzt + timedelta(days=1)).date().isoformat()
    assert client.post("/api/alltag/mahlzeit", json={"zeit": "08:15", "was": "X",
                                                     "datum": morgen}).status_code == 400


def test_router_zerlegt_am_nickerchen(client, monkeypatch):
    """Zerlegung (12.11.2026): teile-Antwort + echte Nickerchen-Sitzung → zwei Einträge
    mit den Zeiten der Sitzung (vor: bis Nickerchen-Beginn; nach: ab Nickerchen-Ende)."""
    from app.services import alltag_struktur
    jetzt = datetime.now().astimezone()
    # Relativ zu JETZT statt zu festen Uhrzeiten: mit 14:33 lief der Test nur
    # nachmittags (morgens lag die Sitzung in der Zukunft, keine Zerlegung, rot).
    def _vor(minuten):
        return (jetzt - timedelta(minutes=minuten)).replace(second=0, microsecond=0).isoformat(timespec="seconds")
    # Nickerchen zaehlen nur, wenn sie 9-19 Uhr beginnen (NICKERCHEN_STUNDEN) —
    # frueh morgens und spaet abends ist der Fall nicht pruefbar (ehrlicher Skip).
    if (jetzt - timedelta(minutes=90)).hour not in range(9, 20):
        pytest.skip("Nickerchen-Beginn (jetzt-90min) faellt nicht in 9-19 Uhr")
    sp.eintrag_anhaengen({"art": "stunde", "von": _vor(180), "bis": _vor(150), "aktivitaet": "Musik"})
    sp.schlafnaechte_uebernehmen([{"quelle_kennung": "hc-nap-test", "beginn": _vor(90), "ende": _vor(45)}])

    def fake_strukturieren(text, **kwargs):
        return {"ok": True, "eintraege": [
            {"art": "stunde", "von": kwargs.get("anschluss_von"), "bis": jetzt.isoformat(timespec="seconds"),
             "aktivitaet": "Portfolio gemacht", "originalworte": text, "quelle": "sprache"},
            {"art": "stunde", "von": kwargs.get("anschluss_von"), "bis": jetzt.isoformat(timespec="seconds"),
             "aktivitaet": "Sex gehabt", "originalworte": text, "quelle": "sprache"},
        ], "fehlt": [], "modell": "test", "kosten_usd": 0.0}
    monkeypatch.setattr(alltag_struktur, "strukturieren", fake_strukturieren)

    r = client.post("/api/alltag/eintrag", json={"text": "Portfolio, dann Nickerchen, dann Sex", "quelle": "sprache"})
    assert r.status_code == 200
    d = r.json()
    assert d.get("zerlegt") is True
    a, b = d["eintraege"]
    assert a["bis"] == _vor(90)
    assert b["von"] == _vor(45)
    assert a["aktivitaet"] == "Portfolio gemacht" and b["aktivitaet"] == "Sex gehabt"


def test_router_eintrag_mit_gueltigen_und_ungueltigen_zeiten(client, monkeypatch):
    """POST /eintrag mit von/bis (gültig → explizit gespeichert; ungültig → 400)."""
    # 1. Ungültig: von >= bis -> 400
    r1 = client.post("/api/alltag/eintrag", json={
        "text": "Wach gelegen",
        "von": "2026-11-07T03:30:00+01:00",
        "bis": "2026-11-07T03:00:00+01:00",
    })
    assert r1.status_code == 400
    assert "vor bis" in r1.json()["detail"]

    # 2. Ungültig: bis in der Zukunft (> jetzt + 1 min) -> 400
    zukunft = (datetime.now().astimezone() + timedelta(hours=2)).isoformat()
    r2 = client.post("/api/alltag/eintrag", json={
        "text": "Wach gelegen",
        "von": "2026-11-07T03:00:00+01:00",
        "bis": zukunft,
    })
    assert r2.status_code == 400
    assert "Zukunft" in r2.json()["detail"]

    # 3. Ungültig: Dauer > 24h -> 400
    v_alt = (datetime.now().astimezone() - timedelta(hours=26)).isoformat()
    b_alt = (datetime.now().astimezone() - timedelta(hours=1)).isoformat()
    r3 = client.post("/api/alltag/eintrag", json={
        "text": "Wach gelegen",
        "von": v_alt,
        "bis": b_alt,
    })
    assert r3.status_code == 400
    assert "24 Stunden" in r3.json()["detail"]

    # 4. Gültig: Wachphase wird explizit übernommen
    jetzt = datetime.now().astimezone()
    v_gut = (jetzt - timedelta(hours=3)).isoformat(timespec="seconds")
    b_gut = (jetzt - timedelta(hours=2)).isoformat(timespec="seconds")

    class FakeClient:
        def chat_completion(self, *args, **kwargs):
            return {"choices": [{"message": {"content": json.dumps({"art": "stunde", "aktivitaet": "Tee getrunken"})}}]}

    monkeypatch.setattr(st, "standard_client", lambda: FakeClient())
    monkeypatch.setattr(st, "_schluessel", lambda: "key")

    r4 = client.post("/api/alltag/eintrag", json={
        "text": "Tee getrunken",
        "von": v_gut,
        "bis": b_gut,
    })
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["ok"] is True
    e = d4["eintrag"]
    assert e["von"] == v_gut
    assert e["bis"] == b_gut
    assert e["explizite_zeit"] is True


def test_router_tag_und_schlaf_liefern_bloecke(client, monkeypatch):
    """GET /tag liefert 'schlaf' und 'naechte_uhr'; GET /schlaf liefert 'bloecke'."""
    tag = "2026-11-07"
    sp.schlafnaechte_uebernehmen([
        _nacht("n1", "2026-11-06T23:00:00+01:00", "2026-11-07T07:00:00+01:00", app="TestApp")
    ])

    r_tag = client.get(f"/api/alltag/tag?datum={tag}")
    assert r_tag.status_code == 200
    d_tag = r_tag.json()
    assert "schlaf" in d_tag
    assert "naechte_uhr" in d_tag
    assert len(d_tag["schlaf"]) == 1
    assert d_tag["schlaf"][0]["einschlafen"] == "23:00"

    r_schlaf = client.get(f"/api/alltag/schlaf?von={tag}&bis={tag}")
    assert r_schlaf.status_code == 200
    d_schlaf = r_schlaf.json()
    assert "bloecke" in d_schlaf
    assert len(d_schlaf["bloecke"]) == 1
    assert "text" in d_schlaf
    assert "Nacht zum 07.11.2026" in d_schlaf["text"]


# ── Schlaf-Grafik (Hypnogramm & Phasen-Kacheln) ─────────────────────────────

def test_schlaf_grafik_phasen_key_und_summen():
    """Prüft phasen, key und phasen_summe mit granularen Phasen inkl. Stufen-Normalisierung."""
    phasen = [
        {"stufe": "wach", "beginn": "2026-11-06T23:00:00+01:00", "ende": "2026-11-06T23:15:00+01:00"},
        {"stufe": "leicht", "beginn": "2026-11-06T23:15:00+01:00", "ende": "2026-11-07T01:15:00+01:00"},
        {"stufe": "tief", "beginn": "2026-11-07T01:15:00+01:00", "ende": "2026-11-07T03:00:00+01:00"},
        {"stufe": "aus_dem_bett", "beginn": "2026-11-07T03:00:00+01:00", "ende": "2026-11-07T03:20:00+01:00"},
        {"stufe": "rem", "beginn": "2026-11-07T03:20:00+01:00", "ende": "2026-11-07T05:00:00+01:00"},
        {"stufe": "unbekannt", "beginn": "2026-11-07T05:00:00+01:00", "ende": "2026-11-07T05:30:00+01:00"},
        {"stufe": "leicht", "beginn": "2026-11-07T05:30:00+01:00", "ende": "2026-11-07T07:00:00+01:00"},
    ]
    n = _nacht("s1", "2026-11-06T23:00:00+01:00", "2026-11-07T07:00:00+01:00", phasen=phasen, app="App")
    bloecke = rr.schlafbloecke([n])
    assert len(bloecke) == 1
    b = bloecke[0]

    # Key
    assert b["key"] == "2026-11-07_2300_0700"
    assert b["dauer_min"] == 480

    # Phasen-Summe: tief (105) + rem (100) + leicht (120 + 90 = 210) = 415
    assert b["tief_min"] == 105
    assert b["rem_min"] == 100
    assert b["leicht_min"] == 210
    assert b["phasen_summe"] == 415
    assert b["phasen_summe"] == b["tief_min"] + b["rem_min"] + b["leicht_min"]

    # Phasen-Liste
    ph = b["phasen"]
    assert len(ph) == 7
    assert sum(p["minuten"] for p in ph) == b["dauer_min"]

    # Normalisierung: aus_dem_bett -> wach, unbekannt -> schlafend
    assert ph[0]["stufe"] == "wach"
    assert ph[0]["minuten"] == 15
    assert ph[1]["stufe"] == "leicht"
    assert ph[1]["minuten"] == 120
    assert ph[2]["stufe"] == "tief"
    assert ph[2]["minuten"] == 105
    assert ph[3]["stufe"] == "wach"
    assert ph[3]["minuten"] == 20
    assert ph[4]["stufe"] == "rem"
    assert ph[4]["minuten"] == 100
    assert ph[5]["stufe"] == "schlafend"
    assert ph[5]["minuten"] == 30
    assert ph[6]["stufe"] == "leicht"
    assert ph[6]["minuten"] == 90


def test_schlaf_grafik_mehrere_sitzungen_mit_luecken():
    """Prüft Segmentfolge bei mehreren Sitzungen mit regulärer Lücke und Kleinstlücke."""
    n1 = _nacht("s1", "2026-11-06T23:00:00+01:00", "2026-11-07T01:00:00+01:00", phasen=[
        {"stufe": "leicht", "beginn": "2026-11-06T23:00:00+01:00", "ende": "2026-11-07T01:00:00+01:00"}
    ], app="App")
    # Lücke 15 Min. (>= 5 Min.) -> wach / luecke
    n2 = _nacht("s2", "2026-11-07T01:15:00+01:00", "2026-11-07T03:00:00+01:00", phasen=[
        {"stufe": "tief", "beginn": "2026-11-07T01:15:00+01:00", "ende": "2026-11-07T03:00:00+01:00"}
    ], app="App")
    # Kleinstlücke 2 Min. (< 5 Min.) -> luecke / kleinstluecke
    n3 = _nacht("s3", "2026-11-07T03:02:00+01:00", "2026-11-07T05:00:00+01:00", phasen=[
        {"stufe": "rem", "beginn": "2026-11-07T03:02:00+01:00", "ende": "2026-11-07T05:00:00+01:00"}
    ], app="App")

    bloecke = rr.schlafbloecke([n1, n2, n3])
    assert len(bloecke) == 1
    b = bloecke[0]

    assert b["key"] == "2026-11-07_2300_0500"
    assert b["dauer_min"] == 360  # 23:00 bis 05:00 = 6h = 360 min

    # Phasen: 3 Sitzungen + 2 Lücken = 5 Segmente
    assert len(b["phasen"]) == 5
    assert sum(p["minuten"] for p in b["phasen"]) == 360

    assert b["phasen"][0]["stufe"] == "leicht"
    assert b["phasen"][0]["minuten"] == 120

    assert b["phasen"][1]["stufe"] == "wach"
    assert b["phasen"][1]["art"] == "luecke"
    assert b["phasen"][1]["minuten"] == 15

    assert b["phasen"][2]["stufe"] == "tief"
    assert b["phasen"][2]["minuten"] == 105

    assert b["phasen"][3]["stufe"] == "luecke"
    assert b["phasen"][3]["art"] == "kleinstluecke"
    assert b["phasen"][3]["minuten"] == 2

    assert b["phasen"][4]["stufe"] == "rem"
    assert b["phasen"][4]["minuten"] == 118


def test_schlaf_grafik_fallback_ohne_phasen():
    """Prüft Fallback-Segmentierung wenn phasen_bekannt == False."""
    n = _nacht("s1", "2026-11-06T23:30:00+01:00", "2026-11-07T07:15:00+01:00", phasen=[], app="App")
    bloecke = rr.schlafbloecke([n])
    assert len(bloecke) == 1
    b = bloecke[0]

    assert b["phasen_bekannt"] is False
    assert b["phasen_summe"] == 0
    assert b["dauer_min"] == 465
    assert b["key"] == "2026-11-07_2330_0715"

    assert len(b["phasen"]) == 1
    p = b["phasen"][0]
    assert p["stufe"] == "schlafend"
    assert p["art"] == "abschnitt"
    assert p["minuten"] == 465
    assert p["von_uhr"] == "23:30"
    assert p["bis_uhr"] == "07:15"



def test_bericht_pcloud_laedt_den_bericht_hoch(client, monkeypatch):
    """Der ☁️-Knopf (12.11.2026): Der Bericht geht als HTML an die pCloud."""
    import app.router.alltag as alltag_router
    aufruf = {}

    def fake_hochladen(name, daten, typ="text/html"):
        aufruf["name"] = name
        aufruf["html"] = daten.decode("utf-8")
        return {"name": name, "fileid": 4711}

    monkeypatch.setattr(alltag_router.pcloud_dienst, "hochladen", fake_hochladen)
    antwort = client.post("/api/alltag/bericht/pcloud", json={"tage": 3})
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["ok"] is True and daten["name"].startswith("Alltagsprotokoll")
    assert "Auswertung" in aufruf["html"] and "<table" in aufruf["html"]
    assert "Originalworte" not in aufruf["html"]  # „direkte Aufnahmen raus" gilt auch hier


def test_bericht_pcloud_ohne_zugang_sagt_es_ehrlich(client, monkeypatch):
    import app.router.alltag as alltag_router
    from app.services.pcloud_service import PCloudFehler

    def fake_hochladen(name, daten, typ="text/html"):
        raise PCloudFehler("pCloud-Zugang ist nicht eingerichtet (PCLOUD_TOKEN fehlt).")

    monkeypatch.setattr(alltag_router.pcloud_dienst, "hochladen", fake_hochladen)
    antwort = client.post("/api/alltag/bericht/pcloud", json={"tage": 7})
    assert antwort.status_code == 503
    assert "pCloud" in antwort.json()["detail"]


def test_bericht_pcloud_nur_3_oder_7(client):
    antwort = client.post("/api/alltag/bericht/pcloud", json={"tage": 5})
    assert antwort.status_code == 400


def test_bericht_pcloud_ohne_body_nimmt_7(client, monkeypatch):
    import app.router.alltag as alltag_router
    monkeypatch.setattr(alltag_router.pcloud_dienst, "hochladen",
                        lambda name, daten, typ="text/html": {"name": name})
    antwort = client.post("/api/alltag/bericht/pcloud")
    assert antwort.status_code == 200 and antwort.json()["ok"] is True


# ── Anlassgruppen-Routen (12.11.2026, Schritt 1) — Fixture `client` lebt hier. ──

def _erzaehl_client(tmp_path, monkeypatch):
    """Eigene Mini-App mit dem Erzählen-Router (die `client`-Fixture oben kennt nur Alltag)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.router import erzaehlen
    monkeypatch.setenv("ERZAEHL_GESCHICHTEN_PFAD", str(tmp_path / "geschichten.jsonl"))
    mini = FastAPI()
    mini.include_router(erzaehlen.router)
    return TestClient(mini)


def test_endpunkte_anlegen_und_listen(tmp_path, monkeypatch):
    client = _erzaehl_client(tmp_path, monkeypatch)
    antwort = client.post("/api/erzaehlen/anlassgruppen",
                          json={"titel": "Urlaub 2003", "kennungen": ["O-1", "O-2"]})
    assert antwort.status_code == 200 and antwort.json()["ok"] is True
    liste = client.get("/api/erzaehlen/anlassgruppen").json()
    assert len(liste["gruppen"]) == 1 and liste["gruppen"][0]["anzahl"] == 2


def test_endpunkt_meldet_fehler_deutsch(tmp_path, monkeypatch):
    client = _erzaehl_client(tmp_path, monkeypatch)
    antwort = client.post("/api/erzaehlen/anlassgruppen", json={"titel": "", "kennungen": []})
    assert antwort.status_code == 400 and "Titel" in antwort.json()["detail"]


# ── Essen-Auswertung (12.11.2026, Sebastians Wunsch) ──────────────────────
# Die Zeilen werden DIREKT in die Speicherdatei geschrieben: `eintrag_anhaengen`
# verkettet Startzeiten automatisch ("Anschluss") — hier soll aber genau die
# Auswertung geprueft werden, mit klaren Zeiten wie sie aus dem Alltag kommen.

def _mahlzeit_zeile(tmp_path, zeit: str, was: str, tag: str = None):
    heute = tag or date.today().isoformat()
    zeile = {
        "id": f"test-{heute}-{zeit}-{was}",
        "art": "stunde",
        "erfasst_um": f"{heute}T{zeit}:00+01:00",
        "von": f"{heute}T{zeit}:00+01:00",
        "bis": f"{heute}T{zeit}:30+01:00",
        "essen": was,
        "quelle": "test",
    }
    with open(tmp_path / "eintraege.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=False) + "\n")


def test_essen_auswertung_fuehrt_doppelte_zusammen(client, tmp_path):
    """Gleicher Text innerhalb 60 Minuten = EINE Mahlzeit; abends dasselbe = ZWEI."""
    _mahlzeit_zeile(tmp_path, "12:00", "Brötchen")
    _mahlzeit_zeile(tmp_path, "12:20", "Brötchen")   # versehentlich doppelt -> einmal
    _mahlzeit_zeile(tmp_path, "18:30", "Brötchen")   # abends dasselbe -> bleibt zweimal
    daten = client.get("/api/alltag/essen/auswertung?tage=1").json()
    assert daten["ok"] is True
    heute = daten["tage"][-1]
    assert heute["anzahl"] == 2
    assert [m["zeit"] for m in heute["mahlzeiten"]] == ["12:00", "18:30"]


def test_essen_auswertung_zaehlt_wiederholungen(client, tmp_path):
    _mahlzeit_zeile(tmp_path, "08:00", "Kaffee")
    _mahlzeit_zeile(tmp_path, "15:00", "Kaffee")
    _mahlzeit_zeile(tmp_path, "19:00", "Nudeln")
    daten = client.get("/api/alltag/essen/auswertung?tage=1").json()
    wh = {w["text"]: w["anzahl"] for w in daten["wiederholungen"]}
    assert wh.get("Kaffee") == 2 and "Nudeln" not in wh


def test_essen_auswertung_leerer_tag_zaehlt_mit(client):
    daten = client.get("/api/alltag/essen/auswertung?tage=3").json()
    assert daten["ok"] is True and len(daten["tage"]) == 3
    assert all(t["anzahl"] == 0 for t in daten["tage"])


# ── Nachtragen fuer vergangene Tage (15.11.2026, Sebastians Wunsch) ───────

def test_nachtrag_landet_am_zieldatum(client):
    """datum + zeit legen den Eintrag auf den vergangenen Tag (kein Modell noetig)."""
    res = client.post("/api/alltag/eintrag", json={
        "text": "Habe Kaffee getrunken", "quelle": "tastatur", "datum": "2026-11-13", "zeit": "09:30"})
    assert res.status_code == 200
    e = res.json()["eintrag"]
    assert e["von"].startswith("2026-11-13"), e["von"]
    assert e["bis"].startswith("2026-11-13"), e["bis"]
    gesamt = e["von"] + e["bis"]
    assert "09:30" in gesamt or "10:30" in gesamt, gesamt


def _feste_uhr(monkeypatch, iso: str) -> datetime:
    """Setzt die Uhr des Nachtrag-Pfads fest (Issue #167).

    `alltag._jetzt()` ist genau dafür da: Tests laufen so zu jeder Tages- und
    Nachtstunde gleich — insbesondere auch kurz nach Mitternacht (00:19).
    """
    fest = datetime.fromisoformat(iso).astimezone()
    monkeypatch.setattr(alltag, "_jetzt", lambda: fest)
    return fest


@pytest.mark.parametrize("uhr", ["2026-11-29T00:19:00+01:00", "2026-11-29T14:00:00+01:00"])
def test_nachtrag_ohne_zeit_nimmt_die_aktuelle_uhrzeit(client, monkeypatch, uhr):
    """Kein 12:00-Vorgabewert mehr (Sebastian, 15.11.2026): die aktuelle Uhrzeit gilt.

    #167: Uhr festgesetzt (00:19 UND 14:00) — der Eintrag beginnt immer am
    ZIELDATUM; nach Mitternacht greift die 23:59-Regel aus #171, nie der Vortag.
    """
    _feste_uhr(monkeypatch, uhr)
    res = client.post("/api/alltag/eintrag", json={
        "text": "Gestern spazieren", "datum": "2026-11-12"})
    e = res.json()["eintrag"]
    assert e["von"].startswith("2026-11-12"), (uhr, e["von"])
    assert e["bis"].startswith("2026-11-12"), (uhr, e["bis"])


@pytest.mark.parametrize("uhr", ["2026-11-29T00:19:00+01:00", "2026-11-29T14:00:00+01:00"])
def test_nachtrag_endet_am_einschlafen(client, tmp_path, monkeypatch, uhr):
    """„Bis zum wieder Einschlafen": eine Uhr-Nacht, die heute beginnt (vor 2 Std.),
    begrenzt das Ende des Nachtrags — mit fester Uhr (#167)."""
    jetzt = _feste_uhr(monkeypatch, uhr)
    beginn = (jetzt - timedelta(hours=2)).replace(second=0, microsecond=0)
    sp.schlafnaechte_uebernehmen([{
        "quelle_kennung": "hc-nacht-test",
        "beginn": beginn.isoformat(timespec="seconds"),
        "ende": (jetzt + timedelta(hours=6)).isoformat(timespec="seconds")}])
    res = client.post("/api/alltag/eintrag", json={
        "text": "Abends gelesen", "datum": beginn.date().isoformat()})
    e = res.json()["eintrag"]
    assert ("T" + beginn.strftime("%H:%M")) in e["bis"], (uhr, e["bis"], beginn.isoformat())


def test_nachtrag_startet_am_aufwachen_wenn_tag_leer(client, tmp_path, monkeypatch):
    """„Vom Aufstehen": ist der Tag noch leer, setzt der Nachtrag am Aufwachen an.

    Realistische Nacht: gestern 23:00 -> heute 07:00. Mit fester Uhr (14:00, #167)
    liegt das Aufwachen heute bereits in der Vergangenheit — kein Uhrzeit-Skip mehr.
    """
    jetzt = _feste_uhr(monkeypatch, "2026-11-29T14:00:00+01:00")
    heute = jetzt.date()
    beginn = datetime.combine(heute - timedelta(days=1), time(23, 0)).astimezone()
    ende = datetime.combine(heute, time(7, 0)).astimezone()
    sp.schlafnaechte_uebernehmen([{
        "quelle_kennung": "hc-aufwach-test",
        "beginn": beginn.isoformat(timespec="seconds"),
        "ende": ende.isoformat(timespec="seconds")}])
    res = client.post("/api/alltag/eintrag", json={
        "text": "Fruehstueck", "datum": heute.isoformat()})
    e = res.json()["eintrag"]
    assert ("T07:00") in e["von"], (e["von"], ende.isoformat())


def test_nachtrag_kaputtes_datum_ist_400(client):
    res = client.post("/api/alltag/eintrag", json={"text": "x", "datum": "13.11.2026"})
    assert res.status_code == 400


def test_nachtrag_kaputte_zeit_ist_400(client):
    res = client.post("/api/alltag/eintrag", json={"text": "x", "datum": "2026-11-13", "zeit": "9h30"})
    assert res.status_code == 400


def test_nachtrag_schliesst_nicht_an_heute_an(client):
    """Ein Nachtrag darf NICHT an heutige Eintraege anschliessen (Anschluss aus)."""
    sp.eintrag_anhaengen({"art": "stunde", "von": "2026-11-15T08:00:00+01:00",
                          "bis": "2026-11-15T09:00:00+01:00", "aktivitaet": "Fruehstueck"})
    res = client.post("/api/alltag/eintrag", json={"text": "Nachtrag von gestern", "datum": "2026-11-14", "zeit": "12:00"})
    e = res.json()["eintrag"]
    assert e["von"].startswith("2026-11-14")
    assert not e["von"].startswith("2026-11-15")


def test_mahlzeiten_liste_zeigt_kalorien(client, tmp_path):
    """Die Tagesliste liefert das kalorien-Feld mit (15.11.2026)."""
    heute = date.today().isoformat()
    zeile = {"id": "m1", "art": "stunde", "erfasst_um": f"{heute}T08:00:00+01:00",
             "von": f"{heute}T08:00:00+01:00", "bis": f"{heute}T08:30:00+01:00",
             "essen": "Kaffee", "kalorien": 90, "quelle": "test"}
    with open(tmp_path / "eintraege.jsonl", "a", encoding="utf-8") as f:
        f.write(__import__("json").dumps(zeile, ensure_ascii=False) + "\n")
    daten = client.get(f"/api/alltag/mahlzeiten?bis={heute}&tage=1").json()
    assert daten["ok"] is True
    treffer = [m for m in daten["mahlzeiten"] if m["essen"] == "Kaffee"]
    assert treffer and treffer[0]["kalorien"] == 90 and treffer[0]["kennung"] == "m1"
