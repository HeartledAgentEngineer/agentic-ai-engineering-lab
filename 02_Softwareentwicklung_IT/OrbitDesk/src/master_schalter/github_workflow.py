"""Lesende Workflow-Inventur aus GitHub, Git und der lokalen Beobachtungshistorie."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Lock, RLock
from typing import Callable, Iterable

from . import signale

OFFEN_LIMIT = 200
HISTORIE_LIMIT = 100
ISSUE_STATUS_GUELTIGKEIT = timedelta(minutes=5)
ISSUE_FELDER = "number,title,state,assignees,createdAt,updatedAt,closedAt"
PR_FELDER = (
    "number,title,state,isDraft,baseRefName,headRefName,isCrossRepository,author,"
    "closingIssuesReferences,createdAt,updatedAt,closedAt,mergedAt"
)
GITHUB_REMOTE = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/?", re.IGNORECASE,
)
_VERLAUF_SPERRE = Lock()
_ISSUE_ZUORDNUNG_SPERRE = RLock()


class QuelleFehler(Exception):
    """Eine Datenquelle ist nicht verlässlich lesbar."""


@dataclass(frozen=True)
class Issue:
    nummer: int
    titel: str
    status: str
    zugewiesen: tuple[str, ...]
    erstellt: str
    zeit: str


@dataclass(frozen=True)
class IssueBezug:
    repo: str
    nummer: int
    status: str | None = None


@dataclass(frozen=True)
class PullRequest:
    nummer: int
    titel: str
    status: str
    branch: str
    ziel: str
    issues: tuple[int, ...]
    autor: str
    gabel: bool
    erstellt: str
    zeit: str


@dataclass(frozen=True)
class Worktree:
    pfad: str
    branch: str
    lokale_aenderungen: bool | None
    hinweis: str = ""


@dataclass(frozen=True)
class Abgang:
    art: str
    name: str
    beobachtet: str
    branch: str = ""


@dataclass(frozen=True)
class Stand:
    repo: str | None
    zeit: str
    issues: tuple[Issue, ...] | None
    prs: tuple[PullRequest, ...] | None
    worktrees: tuple[Worktree, ...] | None
    lokale_branches: tuple[str, ...] | None
    remote_branches: tuple[str, ...] | None
    abgaenge: tuple[Abgang, ...]
    fehler: tuple[str, ...]


Befehl = Callable[[Path, list[str]], str]


def _befehl(repo: Path, argumente: list[str]) -> str:
    umgebung = dict(os.environ, GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        lauf = subprocess.run(
            argumente, cwd=repo, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=10, env=umgebung,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as fehler:
        raise QuelleFehler from fehler
    if lauf.returncode != 0:
        raise QuelleFehler
    return lauf.stdout


def github_repo(remote: str) -> str | None:
    treffer = GITHUB_REMOTE.fullmatch(remote.strip())
    if treffer is None:
        return None
    owner, _, projekt = treffer.group(1).removesuffix(".git").partition("/")
    return f"{owner}/{projekt}" if projekt and projekt not in {".", ".."} else None


def _issue_zuordnungs_pfad(pfad: Path | None) -> Path:
    if pfad is not None:
        return pfad
    return signale.daten_ordner() / "github-workflow" / "themen-issues.json"


def _issue_zuordnungen_roh_lesen(datei: Path) -> dict:
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as fehler:
        raise ValueError("Issue-Zuordnungen konnten nicht gelesen werden.") from fehler
    if not isinstance(daten, dict) or daten.get("version") != 1 or not isinstance(daten.get("zuordnungen"), dict):
        raise ValueError("Issue-Zuordnungen haben ein ungültiges Format.")
    for thema, bezug in daten["zuordnungen"].items():
        if (not isinstance(thema, str) or not thema.strip() or not isinstance(bezug, dict)
                or not isinstance(bezug.get("repo"), str)
                or type(bezug.get("nummer")) is not int
                or (bezug.get("status") is not None and not isinstance(bezug.get("status"), str))):
            raise ValueError("Issue-Zuordnungen enthalten einen ungültigen Eintrag.")
    return daten["zuordnungen"]


def issue_zuordnungen_lesen(*, pfad: Path | None = None,
                            jetzt: datetime | None = None) -> dict[str, IssueBezug]:
    """Liest die lokale Zuordnung von Themen zu Repository-Issues."""
    with _ISSUE_ZUORDNUNG_SPERRE:
        zuordnungen = _issue_zuordnungen_roh_lesen(_issue_zuordnungs_pfad(pfad))
    ergebnis: dict[str, IssueBezug] = {}
    aktuell = (jetzt or datetime.now(timezone.utc)).astimezone(timezone.utc)
    for thema, bezug in zuordnungen.items():
        status = bezug.get("status")
        geprueft = bezug.get("status_geprueft")
        if status is not None:
            try:
                zeit = datetime.fromisoformat(geprueft.replace("Z", "+00:00"))
                if zeit.tzinfo is None or aktuell - zeit > ISSUE_STATUS_GUELTIGKEIT or zeit > aktuell:
                    status = None
            except (AttributeError, TypeError, ValueError):
                status = None
        ergebnis[thema] = IssueBezug(bezug["repo"], bezug["nummer"], status)
    return ergebnis


def issue_zuordnen(thema: str, repo: str, nummer: int, *, issues: Iterable[Issue], repo_aktuell: str,
                   stand_zeit: str | None = None, pfad: Path | None = None) -> None:
    """Speichert lokal eine Themenzuordnung zu einem aktuell bekannten Issue."""
    if not isinstance(thema, str) or not thema.strip():
        raise ValueError("Ein Thema muss angegeben werden.")
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", repo):
        raise ValueError("Das Repository muss als owner/name angegeben werden.")
    if repo != repo_aktuell:
        raise ValueError("Das Issue gehört nicht zum aktuell geladenen Repository.")
    if type(nummer) is not int or nummer <= 0:
        raise ValueError("Die Issue-Nummer muss positiv sein.")
    gefunden = next((issue for issue in issues if issue.nummer == nummer), None)
    if gefunden is None:
        raise ValueError("Das Issue ist in den aktuell geladenen Daten nicht vorhanden.")

    datei = _issue_zuordnungs_pfad(pfad)
    with _ISSUE_ZUORDNUNG_SPERRE:
        zuordnungen = _issue_zuordnungen_roh_lesen(datei)
        zuordnungen[thema.strip()] = {"repo": repo, "nummer": nummer,
                                     "status": gefunden.status or None, "status_geprueft": stand_zeit}
        daten = {"version": 1, "zuordnungen": zuordnungen}
        signale._atomar_schreiben(datei, json.dumps(daten, ensure_ascii=False, indent=2))


def _issue_status_aktualisieren(repo: str, issues: Iterable[Issue], jetzt: str,
                                pfad: Path | None = None) -> None:
    """Aktualisiert Status nur anhand eines erfolgreichen Issues-Schnappschusses."""
    datei = _issue_zuordnungs_pfad(pfad)
    bekannte = {issue.nummer: issue.status or None for issue in issues}
    with _ISSUE_ZUORDNUNG_SPERRE:
        zuordnungen = _issue_zuordnungen_roh_lesen(datei)
        geaendert = False
        for bezug in zuordnungen.values():
            if bezug["repo"].casefold() == repo.casefold() and bezug["nummer"] in bekannte:
                status = bekannte[bezug["nummer"]]
                bezug.update(status=status, status_geprueft=jetzt if status else None)
                geaendert = True
        if geaendert:
            daten = {"version": 1, "zuordnungen": zuordnungen}
            signale._atomar_schreiben(datei, json.dumps(daten, ensure_ascii=False, indent=2))


def _text(wert: object) -> str:
    return wert if isinstance(wert, str) else ""


def _login(wert: object) -> str:
    return _text(wert.get("login")) if isinstance(wert, dict) else ""


def _eintraege(raw: str) -> list[dict]:
    obj = json.loads(raw)
    if not isinstance(obj, list) or any(not isinstance(x, dict) or type(x.get("number")) is not int for x in obj):
        raise QuelleFehler
    return obj


def _gh(repo: Path, slug: str, art: str, status: str, limit: int, felder: str, befehl: Befehl) -> list[dict]:
    argumente = ["gh", art, "list", "--repo", slug, "--state", status, "--limit", str(limit), "--json", felder]
    if status != "open":
        argumente.extend(("--search", "sort:updated-desc"))
    return _eintraege(befehl(repo, argumente))


def _issues(repo: Path, slug: str, befehl: Befehl) -> tuple[Issue, ...]:
    daten = _gh(repo, slug, "issue", "open", OFFEN_LIMIT, ISSUE_FELDER, befehl)
    daten += _gh(repo, slug, "issue", "closed", HISTORIE_LIMIT, ISSUE_FELDER, befehl)
    eindeutig = {row["number"]: row for row in daten}
    return tuple(
        Issue(row["number"], _text(row.get("title")), _text(row.get("state")),
              tuple(filter(None, map(_login, row.get("assignees") or []))),
              _text(row.get("createdAt")), _text(row.get("closedAt") or row.get("updatedAt")))
        for row in eindeutig.values()
    )


def _link_issues(wert: object, slug: str) -> tuple[int, ...]:
    if not isinstance(wert, list):
        return ()
    basis = f"https://github.com/{slug}/issues/".casefold()
    nummern = []
    for row in wert:
        if not isinstance(row, dict) or type(row.get("number")) is not int:
            continue
        nr = row["number"]
        if _text(row.get("url")).casefold() == f"{basis}{nr}":
            nummern.append(nr)
    return tuple(sorted(set(nummern)))


def _prs(repo: Path, slug: str, befehl: Befehl) -> tuple[PullRequest, ...]:
    daten = _gh(repo, slug, "pr", "open", OFFEN_LIMIT, PR_FELDER, befehl)
    daten += _gh(repo, slug, "pr", "all", HISTORIE_LIMIT, PR_FELDER, befehl)
    eindeutig = {row["number"]: row for row in daten}
    return tuple(
        PullRequest(
            row["number"], _text(row.get("title")),
            "DRAFT" if row.get("isDraft") and row.get("state") == "OPEN" else _text(row.get("state")),
            _text(row.get("headRefName")), _text(row.get("baseRefName")),
            _link_issues(row.get("closingIssuesReferences"), slug), _login(row.get("author")),
            row.get("isCrossRepository") is not False, _text(row.get("createdAt")),
            _text(row.get("mergedAt") or row.get("closedAt") or row.get("updatedAt")),
        )
        for row in eindeutig.values()
    )


def _worktree_status(eintrag: tuple[str, str, str], befehl: Befehl) -> Worktree:
    pfad, branch, hinweis = eintrag
    if hinweis in ("Verwaist", "Bare"):
        return Worktree(pfad, branch, None, hinweis)
    try:
        geaendert = bool(befehl(Path(pfad), ["git", "status", "--porcelain", "-z", "--untracked-files=normal"]))
    except QuelleFehler:
        return Worktree(pfad, branch, None, hinweis or "Status nicht verfügbar")
    return Worktree(pfad, branch, geaendert, hinweis)


def _worktrees(repo: Path, befehl: Befehl) -> tuple[Worktree, ...]:
    roh = befehl(repo, ["git", "worktree", "list", "--porcelain", "-z"])
    eintraege = []
    for abschnitt in roh.split("\0\0"):
        if not abschnitt:
            continue
        zeilen = abschnitt.split("\0")
        if not zeilen[0].startswith("worktree "):
            raise QuelleFehler
        pfad = zeilen[0].removeprefix("worktree ")
        if not pfad:
            raise QuelleFehler
        branch = next((x.removeprefix("branch refs/heads/") for x in zeilen
                       if x.startswith("branch refs/heads/")), "")
        hinweis = next((name for merkmal, name in (
            ("prunable", "Verwaist"), ("bare", "Bare"), ("locked", "Gesperrt"), ("detached", "Detached HEAD"),
        ) if any(x == merkmal or x.startswith(merkmal + " ") for x in zeilen)), "")
        eintraege.append((pfad, branch, hinweis))
    if not eintraege:
        raise QuelleFehler
    with ThreadPoolExecutor(max_workers=6) as pool:
        return tuple(pool.map(lambda eintrag: _worktree_status(eintrag, befehl), eintraege))


def _remote_branches(repo: Path, slug: str, befehl: Befehl) -> tuple[str, ...]:
    namen = befehl(repo, [
        "gh", "api", "--paginate", f"repos/{slug}/branches?per_page=100", "--jq", ".[].name",
    ])
    return tuple(sorted(set(namen.splitlines())))


def _verlauf(adresse: Path, repo: str | None, jetzt: str, quellen: dict) -> tuple[Abgang, ...]:
    """Führt vollständige Quellschnappschüsse zusammen; fehlende Abfragen bleiben unverändert."""
    with _VERLAUF_SPERRE:
        try:
            daten = json.loads(adresse.read_text(encoding="utf-8"))
            version = daten["version"]
            if (version != 1 or not isinstance(daten["quellen"], dict)
                    or not isinstance(daten["abgaenge"], list) or not isinstance(daten["zeit"], str)):
                raise ValueError
            ereignisse = [Abgang(**x) for x in daten["abgaenge"]]
        except FileNotFoundError:
            daten = {"version": 1, "quellen": {}, "abgaenge": [], "zeit": ""}
            ereignisse = []
        except (KeyError, TypeError, ValueError) as fehler:
            raise QuelleFehler from fehler
        if jetzt <= daten["zeit"]:
            return tuple(ereignisse)
        for art, stand in quellen.items():
            if stand is None:
                continue
            schluessel = f"{art}:{repo.casefold()}" if art == "Branch auf GitHub" and repo else art
            vorher = daten["quellen"].get(schluessel, {})
            if isinstance(vorher, list) and all(isinstance(e, str) for e in vorher):
                vorher = dict.fromkeys(vorher, "")
            if not isinstance(vorher, dict) or any(not isinstance(b, str) for b in vorher.values()):
                raise QuelleFehler
            aktuell = stand if isinstance(stand, dict) else dict.fromkeys(stand, "")
            neue = [Abgang(art, name, jetzt, vorher[name]) for name in sorted(vorher.keys() - aktuell.keys())]
            ereignisse = neue + ereignisse
            daten["quellen"][schluessel] = aktuell
        ereignisse = ereignisse[:HISTORIE_LIMIT]
        daten.update(zeit=jetzt, abgaenge=[asdict(e) for e in ereignisse])
        signale._atomar_schreiben(adresse, json.dumps(daten, ensure_ascii=False, indent=2))
        return tuple(ereignisse)


def aufnahme(repo: Path, *, pfad: Path | None = None, jetzt: datetime | None = None,
             befehl: Befehl = _befehl, zuordnungen_pfad: Path | None = None) -> Stand:
    zeit = (jetzt or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    fehler: list[str] = []
    try:
        slug = github_repo(befehl(repo, ["git", "remote", "get-url", "origin"]))
    except QuelleFehler:
        slug = None
    if slug is None:
        fehler.append("Kein GitHub-Repository für origin erkannt.")

    with ThreadPoolExecutor(max_workers=5) as pool:
        arbeit = {
            "Worktrees": pool.submit(_worktrees, repo, befehl),
            "Lokale Branches": pool.submit(
                lambda: tuple(befehl(repo, ["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"]).splitlines())),
        }
        if slug:
            arbeit.update({
                "GitHub-Issues": pool.submit(_issues, repo, slug, befehl),
                "GitHub-Pull-Requests": pool.submit(_prs, repo, slug, befehl),
                "GitHub-Branches": pool.submit(_remote_branches, repo, slug, befehl),
            })
        ergebnisse = {}
        for name, auftrag in arbeit.items():
            try:
                ergebnisse[name] = auftrag.result()
            except (QuelleFehler, ValueError, TypeError, OSError):
                fehler.append(f"{name}: Datenquelle nicht verfügbar.")

    issues = ergebnisse.get("GitHub-Issues")
    prs = ergebnisse.get("GitHub-Pull-Requests")
    lokal = ergebnisse.get("Lokale Branches")
    remote = ergebnisse.get("GitHub-Branches")
    worktrees = ergebnisse.get("Worktrees")
    if slug and issues is not None:
        try:
            _issue_status_aktualisieren(slug, issues, zeit, zuordnungen_pfad)
        except (OSError, ValueError, TypeError):
            fehler.append("Status der Themen-Issue-Zuordnungen konnte nicht aktualisiert werden.")
    if pfad is None:
        kennung = hashlib.sha256(str(repo.resolve()).encode()).hexdigest()[:16]
        pfad = signale.daten_ordner() / "github-workflow" / f"{kennung}.json"
    try:
        abgaenge = _verlauf(pfad, slug, zeit, {
            "lokaler Branch": lokal, "Branch auf GitHub": remote,
            "Worktree": None if worktrees is None else {x.pfad: x.branch for x in worktrees},
        })
    except (QuelleFehler, OSError):
        abgaenge = ()
        fehler.append("Aufräumverlauf konnte nicht gelesen oder gespeichert werden.")
    return Stand(slug, zeit, issues, prs, worktrees, lokal, remote, abgaenge, tuple(fehler))
