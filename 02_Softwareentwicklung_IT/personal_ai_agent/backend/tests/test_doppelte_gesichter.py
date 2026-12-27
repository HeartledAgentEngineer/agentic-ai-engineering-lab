"""Prüfliste mit rein synthetischen Rahmen."""
import pytest
from app.services import gruppen_quiz as gruppen


@pytest.fixture
def sicht(monkeypatch):
    daten = dict(je_bild={}, namen={"a": "Testperson", "b": "Testperson"},
                 aus={}, zug={}, fremd=set(), korr={})
    for fid, abstand in [("1", 5), ("2", 500)]:
        daten["je_bild"][fid] = [
            dict(gid=f"{fid}:{i}", index=i, kennung=k, breite=1000, hoehe=1000,
                 bbox=[100 + i * abstand, 100, 300 + i * abstand, 300])
            for i, k in enumerate(["a", "b"])]
    monkeypatch.setattr(gruppen, "_sicht_quellen", lambda: daten)
    return daten


def test_getrennte_rahmen_zuerst(sicht):
    ergebnis = gruppen.doppelte_gesichter("testperson")
    assert ergebnis["anzahl"] == 2
    assert [(b["fileid"], b["getrennt"]) for b in ergebnis["bilder"]] == [("2", True), ("1", False)]
    assert ergebnis == gruppen.doppelte_gesichter("Testperson")


def test_einzelkorrektur_und_entfernung(sicht):
    sicht["zug"]["1:0"] = {"name": "Andere"}
    sicht["korr"]["2"] = {"entfernt": {1}, "rahmen": {}}
    assert gruppen.doppelte_gesichter("Testperson")["bilder"] == []


def test_ausgeschlossene_und_unbekannte(sicht):
    sicht["aus"]["a"] = {"1:0", "2:0"}
    assert gruppen.doppelte_gesichter("Testperson")["anzahl"] == 0
    assert not gruppen.doppelte_gesichter("")["ok"]


def test_route_doppelte_gesichter_post_und_fehler(sicht):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.router import gruppen as gruppen_router

    app = FastAPI()
    app.include_router(gruppen_router.router)
    client = TestClient(app)

    res = client.post("/api/gruppen/doppelte-gesichter", json={"name": "Testperson"})
    assert res.status_code == 200
    daten = res.json()
    assert daten["ok"] is True
    assert daten["anzahl"] == 2
    assert [b["fileid"] for b in daten["bilder"]] == ["2", "1"]

    leer = client.post("/api/gruppen/doppelte-gesichter", json={"name": ""})
    assert leer.status_code == 200
    assert leer.json()["ok"] is False
