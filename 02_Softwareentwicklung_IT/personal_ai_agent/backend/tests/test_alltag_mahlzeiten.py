"""Mahlzeiten-Nachlauf (12.11.2026): Vorschau + Übernehmen.

Synthetisch: Ein Fake-Strukturierer ersetzt das Modell, die Datenbasis läuft
über ALLTAGSPROTOKOLL_PFAD in tmp_path. Kein Netz, keine echten Einträge.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.router import alltag
from app.services import alltag_mahlzeiten, alltag_speicher


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLTAGSPROTOKOLL_PFAD", str(tmp_path / "eintraege.jsonl"))
    app = FastAPI()
    app.include_router(alltag.router)
    return TestClient(app)


@pytest.fixture(autouse=True)
def _strukturierer_zuruecksetzen():
    yield
    alltag_mahlzeiten.strukturierer_setzen(None)


def _stunde(tag, von="12:00", bis="13:00", **felder):
    return {"art": "stunde", "von": f"{tag}T{von}:00+01:00", "bis": f"{tag}T{bis}:00+01:00", **felder}


def _fake_struktur(mapping):
    aufrufe = []

    def strukturieren(text, *, quelle="tastatur", namen=None, **rest):
        aufrufe.append({"text": text, "quelle": quelle, "namen": namen})
        return mapping.get(text, {"ok": True, "eintrag": {}})

    return strukturieren, aufrufe


def test_vorschau_prueft_nur_eintraege_ohne_mahlzeit(client):
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", originalworte="Mittag Nudeln mit Pesto gegessen"))
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", von="14:00", bis="15:00",
                                              originalworte="Spaziergang im Park"))
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-04", von="09:00", bis="10:00",
                                              originalworte="Frühstück mit Rührei", essen="Rührei"))
    strukturieren, aufrufe = _fake_struktur({
        "Mittag Nudeln mit Pesto gegessen": {"ok": True, "eintrag": {"essen": "Nudeln mit Pesto"}},
        "Spaziergang im Park": {"ok": True, "eintrag": {}},
    })
    alltag_mahlzeiten.strukturierer_setzen(strukturieren)
    erg = alltag_mahlzeiten.vorschau(namen=[])
    assert erg["ok"] and erg["offen"] == 2 and erg["geprueft"] == 2
    assert [k["essen"] for k in erg["kandidaten"]] == ["Nudeln mit Pesto"]
    assert erg["ohne_mahlzeit"] == 1 and erg["fehler"] == 0
    assert len(aufrufe) == 2 and all(a["quelle"] == "nachlauf" for a in aufrufe)
    assert "Frühstück mit Rührei" not in [a["text"] for a in aufrufe]  # schon erfasst


def test_vorschau_schreibt_nichts(client):
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", originalworte="Suppe gegessen"))
    vorher = alltag_speicher.eintraege()
    strukturieren, _ = _fake_struktur({"Suppe gegessen": {"ok": True, "eintrag": {"essen": "Suppe"}}})
    alltag_mahlzeiten.strukturierer_setzen(strukturieren)
    alltag_mahlzeiten.vorschau(namen=[])
    assert alltag_speicher.eintraege() == vorher


def test_fehler_des_modells_zaehlt_getrennt(client):
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", originalworte="Ausschlag am Arm"))
    strukturieren, _ = _fake_struktur({"Ausschlag am Arm": {"ok": False, "fehler": "kaputt"}})
    alltag_mahlzeiten.strukturierer_setzen(strukturieren)
    erg = alltag_mahlzeiten.vorschau(namen=[])
    assert erg["fehler"] == 1 and erg["ohne_mahlzeit"] == 0 and erg["kandidaten"] == []


def test_uebernehmen_haengt_neue_fassung_an(client):
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", originalworte="Suppe gegessen"))
    strukturieren, _ = _fake_struktur({"Suppe gegessen": {"ok": True, "eintrag": {"essen": "Suppe"}}})
    alltag_mahlzeiten.strukturierer_setzen(strukturieren)
    erg = alltag_mahlzeiten.vorschau(namen=[])
    ergebnis = alltag_mahlzeiten.anwenden(erg["kandidaten"])
    assert ergebnis["geschrieben"] == 1 and ergebnis["fehler"] == []
    assert alltag_speicher.eintraege()[0]["essen"] == "Suppe"
    # beim nächsten Lauf kein Kandidat mehr
    erg2 = alltag_mahlzeiten.vorschau(namen=[])
    assert erg2["offen"] == 0 and erg2["kandidaten"] == []


def test_grenze_begrenzt_und_nennt_den_rest(client):
    for i in range(5):
        alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", von=f"{10 + i:02d}:00",
                                                  bis=f"{11 + i:02d}:00", originalworte=f"Essen Nummer {i}"))
    strukturieren, aufrufe = _fake_struktur({f"Essen Nummer {i}": {"ok": True, "eintrag": {"essen": f"Sache {i}"}}
                                             for i in range(5)})
    alltag_mahlzeiten.strukturierer_setzen(strukturieren)
    erg = alltag_mahlzeiten.vorschau(grenze=2, namen=[])
    assert erg["geprueft"] == 2 and erg["mehr_offen"] == 3 and len(aufrufe) == 2


def test_route_vorschau_und_dann_uebernehmen(client):
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", originalworte="Kuchen gegessen"))
    strukturieren, _ = _fake_struktur({"Kuchen gegessen": {"ok": True, "eintrag": {"essen": "Kuchen"}}})
    alltag_mahlzeiten.strukturierer_setzen(strukturieren)
    r = client.post("/api/alltag/essen-nachlauf", json={})
    daten = r.json()
    assert r.status_code == 200 and daten["ok"] and daten.get("vorschau") is True
    assert "geschrieben" not in daten
    assert not str(alltag_speicher.eintraege()[0].get("essen") or "").strip()
    r2 = client.post("/api/alltag/essen-nachlauf", json={"schreiben": True})
    d2 = r2.json()
    assert d2["geschrieben"] == 1 and d2["schreib_fehler"] == []
    assert alltag_speicher.eintraege()[0]["essen"] == "Kuchen"


def test_route_schreiben_mit_kandidaten_ohne_neue_modellrunde(client):
    alltag_speicher.eintrag_anhaengen(_stunde("2026-11-03", originalworte="Suppe gegessen"))
    eintrag = alltag_speicher.eintraege()[0]
    aufrufe = {"n": 0}

    def nie(text, *, quelle="tastatur", namen=None, **rest):
        aufrufe["n"] += 1
        return {"ok": False}

    alltag_mahlzeiten.strukturierer_setzen(nie)
    r = client.post("/api/alltag/essen-nachlauf", json={
        "schreiben": True,
        "kandidaten": [{"kennung": eintrag["id"], "essen": "Suppe",
                        "datum": "2026-11-03", "originalworte": "Suppe gegessen"}]})
    daten = r.json()
    assert daten["geschrieben"] == 1 and daten["schreib_fehler"] == []
    assert aufrufe["n"] == 0                       # keine zweite Modellrunde
    assert alltag_speicher.eintraege()[0]["essen"] == "Suppe"


def test_route_schlechte_grenze_ist_400(client):
    assert client.post("/api/alltag/essen-nachlauf", json={"grenze": "viel"}).status_code == 400
