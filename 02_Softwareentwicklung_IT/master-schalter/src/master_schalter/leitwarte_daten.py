"""Datenquelle der Web-Leitwarte (Epic #383, Schritt W1 / Issue #384).

Bündelt in einem Datensatz, was das Board zeigt: Themen (aus der Statusübersicht), Worktrees,
offene Pull Requests, offene Issues und die Harness-Wechsel je Thema (Zeitachse aus
`protokoll.jsonl`). Die Daten kommen aus `git worktree list --porcelain` und
`gh … --json` (Ergebnis 60 s zwischengespeichert, damit das Board beim Aktualisieren GitHub nicht
überlastet).

Datenschutz: Von Worktrees wird nur der Ordnername gezeigt, nie der volle Pfad. Worktrees, PRs und
Issues eines sensiblen Projekts (`chat_inspektor.ist_sensibles_thema`) erscheinen nur als Anzahl.
Scheitert eine Quelle, steht das in `fehler`; die übrigen Quellen werden trotzdem geliefert.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, protokoll

Runner = Callable[[list[str], Path], str]
GH_CACHE_SEKUNDEN = 60.0
GH_TIMEOUT_SEKUNDEN = 12
GH_LIMIT = 60

_cache: dict[tuple[str, ...], tuple[float, Any]] = {}
_cache_fehler: dict[tuple[str, ...], str] = {}
_gh_laufend: set[tuple[str, ...]] = set()
_cache_sperre = threading.Lock()

_BRANCH_MUSTER = re.compile(r"^(?:[a-z]+/)?([a-z0-9]+(?:-ai)?)(?:-|$)")


def _ausfuehren(befehl: list[str], cwd: Path) -> str:
    return subprocess.run(
        befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=GH_TIMEOUT_SEKUNDEN, check=True,
    ).stdout


def projekt_aus_branch(branch: str) -> str:
    """`fix/orbitdesk-x` → `orbitdesk`, `feat/personal-ai-y` → `personal-ai`; ohne Muster leer."""
    kurz = (branch or "").removeprefix("refs/heads/")
    if "/" in kurz:
        kurz = kurz.split("/", 1)[1]
    treffer = _BRANCH_MUSTER.match(kurz)
    return treffer.group(1) if treffer else ""


_BRANCH_ALIASSE = {"personal-ai": "personal-ai-agent"}   # Branch-Kürzel → Themenname


def _sensibel(projekt: str) -> bool:
    return bool(projekt) and chat_inspektor.ist_sensibles_thema(_BRANCH_ALIASSE.get(projekt, projekt))


def worktrees_lesen(repo: Path, runner: Runner = _ausfuehren) -> list[dict[str, str]]:
    """Worktrees als `{name, branch, projekt}`; `name` ist nur der letzte Ordnername."""
    eintraege: list[dict[str, str]] = []
    aktuell: dict[str, str] = {}
    for zeile in runner(["git", "worktree", "list", "--porcelain"], repo).splitlines() + [""]:
        if not zeile.strip():
            if aktuell.get("pfad"):
                branch = aktuell.get("branch", "")
                eintraege.append({
                    "name": Path(aktuell["pfad"]).name,
                    "branch": branch,
                    "projekt": projekt_aus_branch(branch),
                })
            aktuell = {}
        elif zeile.startswith("worktree "):
            aktuell["pfad"] = zeile[len("worktree "):].strip()
        elif zeile.startswith("branch "):
            aktuell["branch"] = zeile[len("branch "):].strip().removeprefix("refs/heads/")
    return eintraege


def _gh_json(
    art: str,
    felder: str,
    repo: Path,
    runner: Runner,
    uhr: Callable[[], float],
    *,
    async_nachladen: bool = False,
) -> list[dict[str, Any]]:
    schluessel = (str(repo), art, felder)
    jetzt = uhr()
    with _cache_sperre:
        treffer = _cache.get(schluessel)
        if treffer is not None and jetzt - treffer[0] < GH_CACHE_SEKUNDEN:
            return treffer[1]
        if async_nachladen:
            if schluessel not in _gh_laufend:
                _gh_laufend.add(schluessel)

                def _bg() -> None:
                    try:
                        frisch = json.loads(
                            runner(["gh", art, "list", "--state", "open", "--limit", str(GH_LIMIT),
                                    "--json", felder], repo) or "[]"
                        )
                        with _cache_sperre:
                            _cache[schluessel] = (uhr(), frisch)
                            _cache_fehler.pop(schluessel, None)
                    except Exception as exc:  # noqa: BLE001 - Hintergrundfehler merken statt abstuerzen
                        with _cache_sperre:
                            _cache_fehler[schluessel] = f"{art}: {type(exc).__name__}"
                    finally:
                        with _cache_sperre:
                            _gh_laufend.discard(schluessel)

                threading.Thread(target=_bg, daemon=True, name=f"orbitdesk-gh-{art}").start()
            return treffer[1] if treffer is not None else []
    daten = json.loads(runner(["gh", art, "list", "--state", "open", "--limit", str(GH_LIMIT),
                               "--json", felder], repo) or "[]")
    with _cache_sperre:
        _cache[schluessel] = (jetzt, daten)
        _cache_fehler.pop(schluessel, None)
    return daten


def _github_url(wert: Any) -> str:
    """Nur echte GitHub-Links durchreichen (die Seite setzt sie als `href`)."""
    url = str(wert or "")
    return url if url.startswith("https://github.com/") else ""


def prs_lesen(
    repo: Path,
    runner: Runner = _ausfuehren,
    uhr: Callable[[], float] = time.monotonic,
    *,
    async_nachladen: bool = False,
) -> list[dict[str, Any]]:
    roh = _gh_json("pr", "number,title,headRefName,isDraft,updatedAt,url", repo, runner, uhr,
                   async_nachladen=async_nachladen)
    return [{
        "nummer": p.get("number"),
        "titel": p.get("title", ""),
        "branch": p.get("headRefName", ""),
        "entwurf": bool(p.get("isDraft")),
        "aktualisiert": p.get("updatedAt", ""),
        "projekt": projekt_aus_branch(p.get("headRefName", "")),
        "url": _github_url(p.get("url")),
    } for p in roh]


def issues_lesen(
    repo: Path,
    runner: Runner = _ausfuehren,
    uhr: Callable[[], float] = time.monotonic,
    *,
    async_nachladen: bool = False,
) -> list[dict[str, Any]]:
    roh = _gh_json("issue", "number,title,labels,updatedAt,url", repo, runner, uhr,
                   async_nachladen=async_nachladen)
    return [{
        "nummer": i.get("number"),
        "titel": i.get("title", ""),
        "labels": [l.get("name", "") for l in i.get("labels") or []],
        "aktualisiert": i.get("updatedAt", ""),
        "url": _github_url(i.get("url")),
    } for i in roh]


WECHSEL_ENTSCHEIDUNGEN = ("angelegt", "kaskade_ausgeloest", "rolle_gesetzt", "gesendet", "bestaetigt", "verworfen")
WECHSEL_MAX = 200


def wechsel_lesen(lesen_fn: Callable[[], list[dict[str, Any]]] = protokoll.lesen) -> list[dict[str, str]]:
    """Harness-Wechsel je Thema für die Zeitachse (neueste zuletzt); sensible Themen fehlen."""
    eintraege = [
        {"zeit": str(e.get("zeit", "")), "thema": str(e.get("thema", "")), "vorgang": str(e.get("vorgang", "")),
         "entscheidung": str(e.get("entscheidung", "")), "grund": str(e.get("grund", ""))[:120]}
        for e in lesen_fn()
        if e.get("entscheidung") in WECHSEL_ENTSCHEIDUNGEN and not _sensibel(str(e.get("thema", "")))
    ]
    return eintraege[-WECHSEL_MAX:]


def _filtern(eintraege: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    offen = [e for e in eintraege if not _sensibel(e.get("projekt", ""))]
    return offen, len(eintraege) - len(offen)


def _repo_kurzstand(rolle: str, pfad: Path, runner: Runner = _ausfuehren) -> dict[str, Any]:
    """Kompakter Stand eines Git-Repos ohne vollen Dateipfad (nur Ordnername, Branch, Kurz-SHA)."""
    try:
        branch = runner(["git", "rev-parse", "--abbrev-ref", "HEAD"], pfad).strip()
        head = runner(["git", "rev-parse", "--short", "HEAD"], pfad).strip()
        status_zeilen = [z for z in runner(["git", "status", "--porcelain"], pfad).splitlines() if z.strip()]
        return {
            "rolle": rolle,
            "name": pfad.name,
            "branch": branch,
            "head": head,
            "aenderungen": len(status_zeilen),
            "verfuegbar": True,
        }
    except Exception:  # noqa: BLE001 - optionales Repo darf das Board nicht stoeren
        return {"rolle": rolle, "name": pfad.name, "branch": "", "head": "", "aenderungen": 0, "verfuegbar": False}


def repo_staende_lesen(repo: Path, runner: Runner = _ausfuehren) -> list[dict[str, Any]]:
    """Liefert den Stand des Labor-Repos und – falls vorhanden – des Schaufenster-Portfolios."""
    staende = [_repo_kurzstand("labor", repo, runner)]
    portfolio_env = (os.environ.get("ORBITDESK_PORTFOLIO_REPO") or "").strip()
    portfolio_pfad: Path | None = Path(portfolio_env) if portfolio_env else None
    if portfolio_pfad is None:
        try:
            eltern = repo.resolve().parent
            for kind in sorted(eltern.iterdir()):
                if kind.is_dir() and kind != repo.resolve() and "portfolio" in kind.name.lower() and (kind / ".git").exists():
                    portfolio_pfad = kind
                    break
        except OSError:
            portfolio_pfad = None
    if portfolio_pfad is not None and portfolio_pfad.exists():
        staende.append(_repo_kurzstand("schaufenster", portfolio_pfad, runner))
    else:
        staende.append({
            "rolle": "schaufenster",
            "name": "Schaufenster-Portfolio",
            "branch": "",
            "head": "",
            "aenderungen": 0,
            "verfuegbar": False,
        })
    return staende


def board_daten(
    repo: Path,
    *,
    themen_fn: Callable[[], list[dict[str, Any]]],
    runner: Runner = _ausfuehren,
    uhr: Callable[[], float] = time.monotonic,
    wechsel_fn: Callable[[], list[dict[str, str]]] = wechsel_lesen,
    gh_async: bool = False,
    kontingente_fn: Callable[[], list[dict[str, Any]]] | None = None,
    lage_fn: Callable[[], str] | None = None,
    repos_fn: Callable[[], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Ein Datensatz für das Board; jede Quelle scheitert einzeln (Eintrag in `fehler`)."""
    fehler: list[str] = []
    ergebnis: dict[str, Any] = {
        "themen": [],
        "worktrees": [],
        "prs": [],
        "issues": [],
        "wechsel": [],
        "kontingente": [],
        "lage": "",
        "repos": [],
        "gh_laedt": False,
        "sensibel_anzahl": 0,
    }

    def quelle(name: str, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - eine kaputte Quelle darf das Board nicht leeren
            fehler.append(f"{name}: {type(exc).__name__}")
            return []

    ergebnis["themen"] = quelle("themen", themen_fn)
    worktrees, w_sensibel = _filtern(quelle("worktrees", lambda: worktrees_lesen(repo, runner)))
    prs, p_sensibel = _filtern(quelle("prs", lambda: prs_lesen(repo, runner, uhr, async_nachladen=gh_async)))
    issues = quelle("issues", lambda: issues_lesen(repo, runner, uhr, async_nachladen=gh_async))
    ergebnis.update(worktrees=worktrees, prs=prs, issues=issues, sensibel_anzahl=w_sensibel + p_sensibel)
    ergebnis["wechsel"] = quelle("wechsel", wechsel_fn)
    if kontingente_fn is not None:
        ergebnis["kontingente"] = quelle("kontingente", kontingente_fn)
    if lage_fn is not None:
        try:
            ergebnis["lage"] = str(lage_fn() or "")
        except Exception:  # noqa: BLE001
            ergebnis["lage"] = ""
    if repos_fn is not None:
        ergebnis["repos"] = quelle("repos", repos_fn)
    if gh_async:
        with _cache_sperre:
            ergebnis["gh_laedt"] = any(k[0] == str(repo) for k in _gh_laufend)
            for k, meldung in _cache_fehler.items():
                if k[0] == str(repo) and meldung not in fehler:
                    fehler.append(meldung)
    ergebnis["fehler"] = fehler
    return ergebnis


def repo_wurzel() -> Path:
    """Wurzel des Git-Repos, in dem dieses Paket liegt (für den Standard-Datensatz des Servers)."""
    hier = Path(__file__).resolve().parent
    return Path(_ausfuehren(["git", "rev-parse", "--show-toplevel"], hier).strip())
