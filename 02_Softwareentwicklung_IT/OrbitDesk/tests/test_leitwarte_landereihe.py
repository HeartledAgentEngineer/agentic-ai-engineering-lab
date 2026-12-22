"""#121: Landewarteschlange – CI-grüne PRs landen nacheinander, weil main strikt geschützt ist."""
from __future__ import annotations

import json
import subprocess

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
    assert reihe[0]["hinweis"] == ld.DARF_LANDEN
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
    assert [(r["nummer"], r["platz"], r["hinweis"]) for r in board["landereihe"]] == [(7, 1, ld.DARF_LANDEN)]


def test_ui_zeigt_landereihe():
    js = leitwarte_ui.render_js()
    for teil in ("function landePlatz", "\"LANDEN \" + lp.platz", "🛬 Landereihe ", "MERGE_TEXT",
                 "nacheinander, weil main strikt geschützt ist", "landePlatz(pr.nummer).platz"):
        assert teil in js, teil
    assert ".landereihe {" in leitwarte_ui.render_html()


OID = "a" * 40


def _gh_pr(nummer, oid=OID):
    return {"number": nummer, "title": "a", "headRefName": f"feat/orbitdesk-x-{nummer}", "isDraft": False, "updatedAt": "",
            "url": f"https://github.com/o/r/pull/{nummer}", "mergeStateStatus": "CLEAN", "headRefOid": oid,
            "statusCheckRollup": [{"conclusion": "SUCCESS", "status": "COMPLETED"}]}


def _board(tmp_path, prs, enthalten=()):
    """Board mit gestellter GitHub-Antwort; `prs=None` heißt: GitHub antwortet nicht."""
    def runner(args, cwd):
        if args[:3] == ["gh", "pr", "list"] and "merged" not in args:
            if prs is None:
                raise subprocess.TimeoutExpired(args, 12)
            return json.dumps(prs)
        if args[:2] == ["git", "merge-base"]:
            assert args == ["git", "merge-base", "--is-ancestor", args[3], "refs/remotes/origin/main"]
            if args[3] not in enthalten:
                raise subprocess.CalledProcessError(1, args)
        return "[]" if args[0] == "gh" else ""
    _board.takt = getattr(_board, "takt", 0) + 1000                    # Zwischenspeicher ist jedes Mal abgelaufen
    return ld.board_daten(tmp_path, themen_fn=lambda: [], runner=runner, uhr=lambda: _board.takt)


def test_darf_landen_sagt_wer_zusammenfuehrt():
    assert ld.DARF_LANDEN == "darf landen, der zuständige Chat führt zusammen"


def test_alter_stand_verspricht_keine_landung(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTER_SCHALTER_DATEN", str(tmp_path / "daten"))
    frisch = _board(tmp_path, [_gh_pr(7), _gh_pr(8, "b" * 40)])
    assert frisch["landereihe"][0]["hinweis"] == ld.DARF_LANDEN and not frisch["landereihe"][0]["alt"]
    alt = _board(tmp_path, None)
    assert [(r["nummer"], r["alt"]) for r in alt["landereihe"]] == [(7, True), (8, True)]
    for r in alt["landereihe"]:
        assert "darf landen" not in r["hinweis"]
        assert r["hinweis"].startswith("Stand von ") and "GitHub antwortet nicht" in r["hinweis"]


def test_schon_in_main_enthaltener_pr_verlaesst_die_reihe(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTER_SCHALTER_DATEN", str(tmp_path / "daten"))
    _board(tmp_path, [_gh_pr(7), _gh_pr(8, "b" * 40)])
    alt = _board(tmp_path, None, enthalten={OID})
    assert [r["nummer"] for r in alt["landereihe"]] == [8]
    assert {p["nummer"]: p["merge"] for p in alt["prs"]} == {7: "gelandet", 8: "bereit"}
    assert all("oid" not in p for p in alt["prs"])


@pytest.mark.parametrize("oid", ["", None, "--help", "xyz"])
def test_unbrauchbare_kennung_gilt_nie_als_gelandet(tmp_path, monkeypatch, oid):
    monkeypatch.setenv("MASTER_SCHALTER_DATEN", str(tmp_path / "daten"))
    board = _board(tmp_path, [_gh_pr(7, oid)], enthalten={oid})
    assert [r["nummer"] for r in board["landereihe"]] == [7]


def test_enthalten_pruefung_mit_echtem_git(tmp_path):
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *a], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "--no-verify", "-m", "a")
    drin = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/main", drin)
    git("commit", "-q", "--allow-empty", "--no-verify", "-m", "b")
    offen = git("rev-parse", "HEAD")
    assert ld.in_main_enthalten(tmp_path, drin) and not ld.in_main_enthalten(tmp_path, offen)
    assert not ld.in_main_enthalten(tmp_path, "f" * 40)


def test_ui_nennt_alten_stand_und_gelandete():
    js = leitwarte_ui.render_js()
    assert 'gelandet: "schon in main"' in js and '"STAND ALT"' in js and '"GELANDET"' in js
    assert 'if (pr.merge === "gelandet") { return "Schon in main"; }' in js
