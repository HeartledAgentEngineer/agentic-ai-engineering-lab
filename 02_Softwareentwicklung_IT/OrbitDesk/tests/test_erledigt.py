"""#756: „Erledigt“ je Projekt und „Neu seit dem Schaufenster“."""
from __future__ import annotations

import json

import pytest

from orbitdesk import erledigt as er, leitwarte_daten as ld


def commit(zeit, betreff):
    return {"commit": {"message": betreff + "\n\nmehr Text", "committer": {"date": zeit}}}


def pr(nr, branch, gemergt):
    return dict(number=nr, title=f"Titel {nr}", headRefName=branch, mergedAt=gemergt, url="")


@pytest.fixture(autouse=True)
def leer(monkeypatch):
    monkeypatch.setattr(er, "_stand", {"zeit": None, "daten": None})
    monkeypatch.setattr(ld, "_cache", {})


def runner(prs, commits, rufe=None):
    def lauf(befehl, _repo):
        if rufe is not None:
            rufe.append(befehl[1])
        if befehl[1] == "api":
            if isinstance(commits, Exception):
                raise commits
            return json.dumps(commits)
        return json.dumps(prs)
    return lauf


def test_nur_echte_uebernahmen_zaehlen_und_die_neueste_gewinnt():
    assert er.uebernahmen([
        commit("2026-12-29T01:00:00Z", "docs(alpha): correct texts"), commit("2026-12-28T02:00:00Z", "build(deps): sync alpha"),
        commit("2026-12-27T03:00:00Z", "feat(alpha): publish 0.2 (#9)"), commit("2026-12-20T03:00:00Z", "feat(alpha): publish 0.1"),
        commit("2026-12-19T03:00:00Z", "feat(document-automation): add it to the showcase"), commit("2026-12-18T03:00:00Z", "feat(beta): new demo GIF"),
    ]) == {"alpha": "2026-12-27T03:00:00Z", "docauto": "2026-12-19T03:00:00Z"}
    assert er.uebernahmen({"message": "Not Found"}) == {}


def test_je_projekt_mit_neuem_seit_dem_schaufenster(tmp_path):
    prs = [pr(1, "feat/alpha-a-11", "2026-12-26T10:00:00Z"), pr(3, "fix/alpha-c-13", "2026-12-28T10:00:00Z"),
           pr(2, "feat/beta-b-12", "2026-12-27T10:00:00Z")]
    d = er.lesen(tmp_path, runner(prs, [commit("2026-12-27T00:00:00Z", "feat(alpha): sync")]), lambda: 0.0)
    alpha, beta = d["projekte"]      # zuletzt Gemergtes zuerst
    assert [p["nummer"] for p in alpha["aufgaben"]] == [3, 1] and alpha["neu"] == 1 and not alpha["mindestens"]
    assert beta["projekt"] == "beta" and beta["schaufenster"] == "" and beta["neu"] is None      # nichts geraten
    assert d["schaufenster_lesbar"] and d["ab"] == ""


def test_reicht_die_liste_nicht_so_weit_zurueck_steht_mindestens_da(tmp_path, monkeypatch):
    monkeypatch.setattr(er, "GELESEN", 2)
    prs = [pr(1, "feat/alpha-a-11", "2026-12-26T10:00:00Z"), pr(2, "feat/alpha-b-12", "2026-12-27T10:00:00Z")]
    d = er.lesen(tmp_path, runner(prs, [commit("2026-12-01T00:00:00Z", "feat(alpha): publish 1")]), lambda: 0.0)
    assert d["projekte"][0]["neu"] == 2 and d["projekte"][0]["mindestens"] and d["ab"] == "2026-12-26T10:00:00Z"


def test_ohne_schaufenster_bleibt_die_liste_da(tmp_path):
    d = er.lesen(tmp_path, runner([pr(1, "feat/alpha-a-11", "2026-12-26T10:00:00Z")], OSError("weg")), lambda: 0.0)
    assert not d["schaufenster_lesbar"] and d["projekte"][0]["neu"] is None and len(d["projekte"][0]["aufgaben"]) == 1


def test_das_schaufenster_wird_hoechstens_alle_halbe_stunde_gelesen(tmp_path):
    rufe, zeit = [], [0.0]
    lauf = runner([], [], rufe)
    for zeit[0] in (0.0, 100.0, 1700.0, 1900.0):
        er.lesen(tmp_path, lauf, lambda: zeit[0])
    assert rufe.count("api") == 2


def test_gesperrte_projekte_bleiben_draussen(tmp_path, monkeypatch):
    monkeypatch.setattr(ld, "_sensibel", lambda p: p == "geheim")
    prs = [pr(1, "feat/geheim-a-11", "2026-12-26T10:00:00Z"), pr(2, "feat/alpha-b-12", "2026-12-27T10:00:00Z")]
    d = er.lesen(tmp_path, runner(prs, []), lambda: 0.0)
    assert [g["projekt"] for g in d["projekte"]] == ["alpha"] and d["gesperrt"] == 1 and "Titel 1" not in json.dumps(d)


def test_ausfall_nach_erfolg_verwirft_den_stand_und_begrenzt_wiederholungen(tmp_path):
    rufe = []
    prs = [pr(1, "feat/alpha-a-11", "2026-12-26T10:00:00Z")]
    gut = runner(prs, [commit("2026-12-01T10:00:00Z", "feat(alpha): publish 1")], rufe)
    assert er.lesen(tmp_path, gut, lambda: 0)["projekte"][0]["neu"] == 1
    for zeit in (1801, 1802):
        daten = er.lesen(tmp_path, runner(prs, OSError("offline"), rufe), lambda: zeit)
        assert not daten["schaufenster_lesbar"] and daten["projekte"][0]["neu"] is None
    assert rufe.count("api") == 2


def test_tablet_darf_erledigt_lesen():
    from orbitdesk import tablet_zugang
    assert "/api/erledigt" in tablet_zugang.DATEN
    assert "/api/erledigt" not in tablet_zugang.STEUERN_SENDEN
