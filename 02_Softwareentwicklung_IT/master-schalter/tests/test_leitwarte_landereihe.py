"""#121: Landewarteschlange – CI-grüne PRs landen nacheinander, weil main strikt geschützt ist."""
from __future__ import annotations

import json

import pytest

from master_schalter import leitwarte_daten as ld
from master_schalter import leitwarte_ui


@pytest.mark.parametrize("roh, erwartet", [
    ("CLEAN", "bereit"), ("BEHIND", "nachziehen"), ("BLOCKED", "blockiert"), ("DIRTY", "konflikt"),
    ("DRAFT", "entwurf"), ("UNKNOWN", "unbekannt"), (None, "unbekannt"), ("clean", "bereit"),
])
def test_merge_zustand(roh, erwartet):
    assert ld.merge_zustand(roh) == erwartet


def _pr(nummer, ci="gruen", merge="bereit", entwurf=False, projekt="orbitdesk"):
    return {"nummer": nummer, "ci": ci, "merge": merge, "entwurf": entwurf, "projekt": projekt}


def test_reihe_nur_gruene_ohne_entwurf_bereit_zuerst():
    reihe = ld.landereihe([_pr(130, merge="nachziehen"), _pr(125, ci="laeuft"), _pr(127), _pr(126, entwurf=True),
                           _pr(124, ci="rot"), _pr(129)])
    assert [(r["nummer"], r["platz"]) for r in reihe] == [(127, 1), (129, 2), (130, 3)]
    assert reihe[0]["hinweis"] == "darf landen"
    assert reihe[1]["hinweis"] == "wartet auf Platz 1; danach main nachziehen"


@pytest.mark.parametrize("merge, hinweis", [
    ("nachziehen", "erst main nachziehen, dann landen"), ("blockiert", "wartet auf Pflicht-Checks"),
    ("konflikt", "Konflikt lösen, dann wieder einreihen"), ("unbekannt", "Landefreigabe wird geprüft"),
])
def test_hinweis_fuer_platz_eins(merge, hinweis):
    assert ld.landereihe([_pr(1, merge=merge)])[0]["hinweis"] == hinweis


def test_board_liefert_merge_zustand_und_landereihe(tmp_path):
    prs = [{"number": 7, "title": "a", "headRefName": "feat/orbitdesk-x", "isDraft": False, "updatedAt": "",
            "url": "https://github.com/o/r/pull/7", "mergeStateStatus": "CLEAN",
            "statusCheckRollup": [{"conclusion": "SUCCESS", "status": "COMPLETED"}]}]

    def runner(args, cwd):
        if args[:3] == ["gh", "pr", "list"] and "merged" not in args:
            assert "mergeStateStatus" in ",".join(args)
            return json.dumps(prs)
        return "[]" if args[0] == "gh" else ""
    board = ld.board_daten(tmp_path, themen_fn=lambda: [], runner=runner, uhr=iter(range(0, 10**6, 1000)).__next__)
    assert board["prs"][0]["merge"] == "bereit"
    assert [(r["nummer"], r["platz"], r["hinweis"]) for r in board["landereihe"]] == [(7, 1, "darf landen")]


def test_ui_zeigt_landereihe():
    js = leitwarte_ui.render_js()
    for teil in ("function landePlatz", "\"LANDEN \" + lp.platz", "🛬 Landereihe ", "MERGE_TEXT",
                 "nacheinander, weil main strikt geschützt ist", "landePlatz(pr.nummer).platz"):
        assert teil in js, teil
    assert ".landereihe {" in leitwarte_ui.render_html()
