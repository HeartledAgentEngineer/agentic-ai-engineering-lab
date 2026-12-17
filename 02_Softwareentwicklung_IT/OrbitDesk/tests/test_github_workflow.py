"""Workflow-Tafel mit synthetischen Git- und GitHub-Daten."""
from datetime import datetime, timedelta, timezone
import json

from master_schalter import github_workflow as wf

JETZT = datetime(2026, 11, 26, 13, tzinfo=timezone.utc)


def test_issue_zuordnung_behaelt_nur_den_echten_abfragezeitpunkt(tmp_path):
    pfad = tmp_path / "zuordnungen.json"
    issues = (wf.Issue(12, "Alt", "OPEN", (), "", ""), wf.Issue(13, "Neu", "CLOSED", (), "", ""))
    wf.issue_zuordnen("alt", "team/projekt", 12, issues=issues, repo_aktuell="team/projekt",
                      stand_zeit=JETZT.isoformat(), pfad=pfad)
    zweiter_stand = JETZT + timedelta(minutes=1)
    wf.issue_zuordnen("neu", "team/projekt", 13, issues=issues, repo_aktuell="team/projekt",
                      stand_zeit=zweiter_stand.isoformat(), pfad=pfad)

    bezuege = wf.issue_zuordnungen_lesen(pfad=pfad, jetzt=JETZT + timedelta(minutes=5, seconds=30))
    assert {name: bezug.status for name, bezug in bezuege.items()} == {"alt": None, "neu": "CLOSED"}
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    assert daten["zuordnungen"]["alt"]["status_geprueft"] == JETZT.isoformat()
    assert daten["zuordnungen"]["neu"]["status_geprueft"] == zweiter_stand.isoformat()


def test_issue_ausserhalb_der_abrufliste_behaelt_den_letzten_status_bis_zum_ablauf(tmp_path):
    pfad = tmp_path / "zuordnungen.json"
    issue = wf.Issue(12, "Workflow", "CLOSED", (), "", "")
    wf.issue_zuordnen("thema", "team/projekt", 12, issues=(issue,), repo_aktuell="team/projekt",
                      stand_zeit=JETZT.isoformat(), pfad=pfad)
    danach = JETZT + timedelta(minutes=2)
    wf._issue_status_aktualisieren("team/projekt", (), danach.isoformat(), pfad)

    assert wf.issue_zuordnungen_lesen(pfad=pfad, jetzt=danach)["thema"].status == "CLOSED"
    assert wf.issue_zuordnungen_lesen(pfad=pfad, jetzt=JETZT + timedelta(minutes=6))["thema"].status is None


class Quellen:
    def __init__(self, repo):
        self.repo = repo
        self.worktree = repo / "Zweiter Arbeitsordner"
        self.worktree.mkdir()
        self.branches = {"main", "feat/issue-12", "lokal"}
        self.remote = {"main", "feat/issue-12"}
        self.aktiv = True
        self.offline = False

    def __call__(self, cwd, args):
        if args[:3] == ["git", "remote", "get-url"]:
            return "git@github.com:team/projekt.git\n"
        if args[:3] == ["git", "worktree", "list"]:
            records = [(self.repo, "main")]
            if self.aktiv:
                records.append((self.worktree, "feat/issue-12"))
            return "".join(f"worktree {path.as_posix()}\0HEAD abc\0branch refs/heads/{branch}\0\0"
                           for path, branch in records)
        if args[:2] == ["git", "for-each-ref"]:
            return "\n".join(sorted(self.branches))
        if args[:2] == ["git", "status"]:
            return " M code.py\0" if cwd == self.worktree else ""
        if args[:3] == ["gh", "api", "--paginate"]:
            if self.offline:
                raise wf.QuelleFehler
            return "\n".join(sorted(self.remote))
        if args[:3] == ["gh", "issue", "list"]:
            if self.offline:
                raise wf.QuelleFehler
            status = args[args.index("--state") + 1].upper()
            return json.dumps([{"number": 12, "title": "Workflow", "state": status,
                                "assignees": [{"login": "worker"}], "createdAt": "2026-11-25T10:00:00Z",
                                "updatedAt": "2026-11-26T10:00:00Z",
                                "closedAt": "2026-11-26T11:00:00Z" if status == "CLOSED" else None}]
                              if status == ("OPEN" if self.aktiv else "CLOSED") else [])
        if args[:3] == ["gh", "pr", "list"]:
            if args[args.index("--state") + 1] == "open":
                return "[]"
            return json.dumps([{"number": 32, "title": "Workflow", "state": "MERGED",
                                "baseRefName": "main", "headRefName": "feat/issue-12", "isCrossRepository": False,
                                "author": {"login": "agent"}, "closingIssuesReferences": [{"number": 12, "url": "https://github.com/team/projekt/issues/12"}, {"number": 99, "url": "https://github.com/team/anderes/issues/99"}],
                                "createdAt": "2026-11-25T11:00:00Z", "mergedAt": "2026-11-26T11:00:00Z"}])
        raise AssertionError(args)


def test_issue_pr_branch_und_worktree_sind_verknuepft(tmp_path):
    quelle = Quellen(tmp_path)
    stand = wf.aufnahme(tmp_path, pfad=tmp_path / "stand.json", jetzt=JETZT, befehl=quelle)
    assert stand.repo == "team/projekt"
    assert [(i.nummer, i.status, i.zugewiesen) for i in stand.issues] == [(12, "OPEN", ("worker",))]
    pr, = stand.prs
    assert (pr.status, pr.ziel, pr.issues, pr.zeit) == ("MERGED", "main", (12,), "2026-11-26T11:00:00Z")
    baum = next(w for w in stand.worktrees if w.branch == pr.branch)
    assert baum.lokale_aenderungen is True
    assert set(stand.lokale_branches) == quelle.branches
    assert not stand.abgaenge and not stand.fehler


def test_aufraeumverlauf_beobachtet_abgaenge_einmal_auch_nach_neustart(tmp_path):
    quelle = Quellen(tmp_path)
    pfad = tmp_path / "stand.json"
    wf.aufnahme(tmp_path, pfad=pfad, jetzt=JETZT, befehl=quelle)
    quelle.aktiv = False
    quelle.branches.remove("feat/issue-12")
    quelle.remote.remove("feat/issue-12")
    spaeter = JETZT + timedelta(minutes=3)
    stand = wf.aufnahme(tmp_path, pfad=pfad, jetzt=spaeter, befehl=quelle)
    assert {(e.art, e.name) for e in stand.abgaenge} == {
        ("lokaler Branch", "feat/issue-12"), ("Branch auf GitHub", "feat/issue-12"),
        ("Worktree", quelle.worktree.as_posix()),
    }
    assert all(e.beobachtet == spaeter.isoformat() for e in stand.abgaenge)
    assert next(e.branch for e in stand.abgaenge if e.art == "Worktree") == "feat/issue-12"
    assert stand.issues[0].status == "CLOSED" and stand.issues[0].zeit == "2026-11-26T11:00:00Z"
    assert wf.aufnahme(tmp_path, pfad=pfad, jetzt=spaeter + timedelta(minutes=1),
                       befehl=quelle).abgaenge == stand.abgaenge


def test_fehlgeschlagene_abfrage_meldet_keine_entfernung(tmp_path):
    quelle = Quellen(tmp_path)
    pfad = tmp_path / "stand.json"
    wf.aufnahme(tmp_path, pfad=pfad, jetzt=JETZT, befehl=quelle)
    quelle.offline = True
    quelle.remote.remove("feat/issue-12")
    stand = wf.aufnahme(tmp_path, pfad=pfad, jetzt=JETZT + timedelta(minutes=1), befehl=quelle)
    assert stand.remote_branches is None
    assert not stand.abgaenge
    assert any("GitHub" in text for text in stand.fehler)
    assert stand.worktrees and stand.prs
    quelle.offline = False
    stand = wf.aufnahme(tmp_path, pfad=pfad, jetzt=JETZT + timedelta(minutes=2), befehl=quelle)
    assert [(e.art, e.name) for e in stand.abgaenge] == [("Branch auf GitHub", "feat/issue-12")]


def test_nur_das_tatsaechliche_github_repo_wird_erkannt():
    assert wf.github_repo("git@github.com:team/projekt.git") == "team/projekt"
    assert wf.github_repo("https://github.com/team/projekt.git") == "team/projekt"
    assert wf.github_repo("ssh://git@github.com/team/projekt") == "team/projekt"
    assert wf.github_repo("https://github.com.evil.invalid/team/projekt") is None
    assert wf.github_repo("https://github.com/team/projekt/anderes") is None


def test_issue_zuordnung_wird_lokal_persistiert(tmp_path):
    pfad = tmp_path / "zuordnungen.json"
    issue = wf.Issue(12, "Workflow", "OPEN", (), "", "")

    wf.issue_zuordnen("github-workflow", "team/projekt", 12, issues=(issue,),
                      repo_aktuell="team/projekt", stand_zeit=JETZT.isoformat(), pfad=pfad)

    assert wf.issue_zuordnungen_lesen(pfad=pfad, jetzt=JETZT) == {
        "github-workflow": wf.IssueBezug("team/projekt", 12, "OPEN")
    }


def test_issue_zuordnung_fuer_thema_wird_ersetzt(tmp_path):
    pfad = tmp_path / "zuordnungen.json"
    issue_alt = wf.Issue(12, "Alt", "OPEN", (), "", "")
    issue_neu = wf.Issue(13, "Neu", "CLOSED", (), "", "")
    wf.issue_zuordnen("github-workflow", "team/projekt", 12, issues=(issue_alt,),
                      repo_aktuell="team/projekt", pfad=pfad)

    wf.issue_zuordnen("github-workflow", "team/projekt", 13, issues=(issue_neu,),
                      repo_aktuell="team/projekt", stand_zeit=JETZT.isoformat(), pfad=pfad)

    assert wf.issue_zuordnungen_lesen(pfad=pfad, jetzt=JETZT) == {
        "github-workflow": wf.IssueBezug("team/projekt", 13, "CLOSED")
    }


def test_issue_zuordnung_lehnt_ungueltige_referenzen_ab(tmp_path):
    pfad = tmp_path / "zuordnungen.json"
    issue = wf.Issue(12, "Workflow", "OPEN", (), "", "")

    for thema, repo, nummer, aktuell in (("", "team/projekt", 12, "team/projekt"),
                                         ("topic", "../fremd", 12, "../fremd"),
                                         ("topic", "team/projekt", 99, "team/projekt"),
                                         ("topic", "team/projekt", 0, "team/projekt"),
                                         ("topic", "team/anderes", 12, "team/projekt")):
        try:
            wf.issue_zuordnen(thema, repo, nummer, issues=(issue,), repo_aktuell=aktuell, pfad=pfad)
        except ValueError:
            pass
        else:
            raise AssertionError((thema, repo, nummer))

    assert wf.issue_zuordnungen_lesen(pfad=pfad) == {}


def test_issue_status_wird_nach_erfolgreichem_refresh_aktualisiert(tmp_path):
    quelle = Quellen(tmp_path)
    pfad = tmp_path / "workflow.json"
    zuordnung = tmp_path / "zuordnungen.json"
    wf.issue_zuordnen("github-workflow", "team/projekt", 12,
                      issues=(wf.Issue(12, "Workflow", "OPEN", (), "", ""),),
                      repo_aktuell="team/projekt", pfad=zuordnung)
    wf.aufnahme(tmp_path, pfad=pfad, jetzt=JETZT, befehl=quelle, zuordnungen_pfad=zuordnung)
    assert wf.issue_zuordnungen_lesen(pfad=zuordnung, jetzt=JETZT)["github-workflow"].status == "OPEN"

    quelle.aktiv = False
    wf.aufnahme(tmp_path, pfad=pfad, jetzt=JETZT + timedelta(minutes=1), befehl=quelle,
                zuordnungen_pfad=zuordnung)

    assert wf.issue_zuordnungen_lesen(pfad=zuordnung, jetzt=JETZT + timedelta(minutes=1))[
        "github-workflow"
    ].status == "CLOSED"


def test_alter_issue_status_wird_als_unbekannt_gelesen(tmp_path):
    pfad = tmp_path / "zuordnungen.json"
    daten = {"version": 1, "zuordnungen": {"github-workflow": {
        "repo": "team/projekt", "nummer": 12, "status": "OPEN",
        "status_geprueft": (JETZT - timedelta(minutes=6)).isoformat(),
    }}}
    pfad.write_text(json.dumps(daten), encoding="utf-8")

    bezug = wf.issue_zuordnungen_lesen(pfad=pfad, jetzt=JETZT)["github-workflow"]

    assert bezug == wf.IssueBezug("team/projekt", 12, None)
