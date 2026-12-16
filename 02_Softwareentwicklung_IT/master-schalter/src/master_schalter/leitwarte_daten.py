"""Datenquelle der Web-Leitwarte (Epic #383, Schritt W1 / Issue #384).

Bündelt in einem Datensatz, was das Board zeigt: Themen (aus der Statusübersicht), Worktrees,
offene Pull Requests, offene Issues und die Harness-Wechsel je Thema (Zeitachse aus
`protokoll.jsonl`). Die Daten kommen aus `git worktree list --porcelain` und
`gh … --json` (Ergebnis 60 s zwischengespeichert, damit das Board beim Aktualisieren GitHub nicht
überlastet).

Datenschutz: Von Worktrees wird nur der Ordnername gezeigt, nie der volle Pfad. Worktrees, PRs und
Issues eines sensiblen Projekts (`chat_inspektor.ist_sensibles_thema`) erscheinen nur als Anzahl.
Scheitert eine Quelle, steht das in `fehler`; die übrigen Quellen werden trotzdem geliefert.

`Vorhalter` (#96): Der Server hält den letzten Datensatz vor. Jede Anfrage bekommt ihn sofort (mit
`stand_alter_s`); ist er älter als `max_alter_s`, wird er in einem Hintergrund-Faden erneuert — nie
zwei Läufe gleichzeitig. Nur der allererste Abruf wartet auf die Daten.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, protokoll

Runner = Callable[[list[str], Path], str]
GH_CACHE_SEKUNDEN = 60.0
GH_LIMIT = 60

_cache: dict[tuple[str, ...], tuple[float, Any]] = {}
_cache_sperre = threading.Lock()

_BRANCH_MUSTER = re.compile(r"^(?:[a-z]+/)?([a-z0-9]+(?:-ai)?)(?:-|$)")


def _ausfuehren(befehl: list[str], cwd: Path) -> str:
    return subprocess.run(
        befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30, check=True,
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


def _gh_json(art: str, felder: str, repo: Path, runner: Runner, uhr: Callable[[], float],
             zustand: str = "open", limit: int = GH_LIMIT) -> list[dict[str, Any]]:
    schluessel = (str(repo), art, felder, zustand, str(limit))
    jetzt = uhr()
    with _cache_sperre:
        treffer = _cache.get(schluessel)
        if treffer is not None and jetzt - treffer[0] < GH_CACHE_SEKUNDEN:
            return treffer[1]
    daten = json.loads(runner(["gh", art, "list", "--state", zustand, "--limit", str(limit),
                               "--json", felder], repo) or "[]")
    with _cache_sperre:
        _cache[schluessel] = (jetzt, daten)
    return daten


def _github_url(wert: Any) -> str:
    """Nur echte GitHub-Links durchreichen (die Seite setzt sie als `href`)."""
    url = str(wert or "")
    return url if url.startswith("https://github.com/") else ""


_CI_ROT = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "ERROR", "STARTUP_FAILURE"}
_CI_LAEUFT = {"IN_PROGRESS", "QUEUED", "PENDING", "WAITING", "REQUESTED", "EXPECTED"}


def ci_zustand(rollup: Any) -> str:
    """CI-Stand eines PR aus `statusCheckRollup`: rot, laeuft, gruen oder leer (keine Checks)."""
    if not isinstance(rollup, list) or not rollup:
        return ""
    ergebnisse = []
    for check in rollup:
        if not isinstance(check, dict):
            continue
        ergebnis = str(check.get("conclusion") or check.get("state") or "").upper()
        status = str(check.get("status") or "").upper()
        ergebnisse.append((ergebnis, status))
    if any(e in _CI_ROT for e, _ in ergebnisse):
        return "rot"
    if any(s in _CI_LAEUFT or e in _CI_LAEUFT or (not e and s != "COMPLETED") for e, s in ergebnisse):
        return "laeuft"
    return "gruen"


def prs_lesen(repo: Path, runner: Runner = _ausfuehren, uhr: Callable[[], float] = time.monotonic) -> list[dict[str, Any]]:
    roh = _gh_json("pr", "number,title,headRefName,isDraft,updatedAt,url,statusCheckRollup", repo, runner, uhr)
    return [{
        "nummer": p.get("number"),
        "titel": p.get("title", ""),
        "branch": p.get("headRefName", ""),
        "entwurf": bool(p.get("isDraft")),
        "aktualisiert": p.get("updatedAt", ""),
        "projekt": projekt_aus_branch(p.get("headRefName", "")),
        "url": _github_url(p.get("url")),
        "ci": ci_zustand(p.get("statusCheckRollup")),
    } for p in roh]


def issues_lesen(repo: Path, runner: Runner = _ausfuehren, uhr: Callable[[], float] = time.monotonic) -> list[dict[str, Any]]:
    roh = _gh_json("issue", "number,title,labels,updatedAt,url", repo, runner, uhr)
    return [{
        "nummer": i.get("number"),
        "titel": i.get("title", ""),
        "labels": [l.get("name", "") for l in i.get("labels") or []],
        "aktualisiert": i.get("updatedAt", ""),
        "url": _github_url(i.get("url")),
    } for i in roh]


GELANDET_LIMIT = 12


def gelandet_lesen(repo: Path, runner: Runner = _ausfuehren,
                   uhr: Callable[[], float] = time.monotonic) -> list[dict[str, Any]]:
    """Zuletzt gemergte Pull Requests (Spalte „Gelandet“ und Lichter am Dock)."""
    roh = _gh_json("pr", "number,title,headRefName,mergedAt,url", repo, runner, uhr,
                   zustand="merged", limit=GELANDET_LIMIT)
    return [{
        "nummer": p.get("number"),
        "titel": p.get("title", ""),
        "branch": p.get("headRefName", ""),
        "gemergt": p.get("mergedAt", ""),
        "projekt": projekt_aus_branch(p.get("headRefName", "")),
        "url": _github_url(p.get("url")),
    } for p in roh]


def kontingente_lesen(staende_fn: Callable[[], dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Kontingent je Harness für die Energieleiste (Zustand, höchster Prozentwert, Reset, Grund)."""
    if staende_fn is None:
        from . import kaskade
        staende_fn = kaskade.alle_verfuegbarkeiten
    ergebnis = []
    for harness, stand in staende_fn().items():
        reset = getattr(stand, "reset", None)
        prozent = getattr(stand, "max_prozent", None)
        ergebnis.append({
            "harness": harness,
            "zustand": str(getattr(stand, "zustand", "") or "UNBEKANNT").upper(),   # kaskade liefert klein
            "prozent": float(prozent) if isinstance(prozent, (int, float)) else None,
            "reset": reset.isoformat() if reset is not None else "",
            "grund": str(getattr(stand, "grund", ""))[:120],
        })
    return ergebnis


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


def board_daten(
    repo: Path,
    *,
    themen_fn: Callable[[], list[dict[str, Any]]],
    runner: Runner = _ausfuehren,
    uhr: Callable[[], float] = time.monotonic,
    wechsel_fn: Callable[[], list[dict[str, str]]] = wechsel_lesen,
    kontingent_fn: Callable[[], list[dict[str, Any]]] | None = None,
    gelandet: bool = False,
) -> dict[str, Any]:
    """Ein Datensatz für das Board; jede Quelle scheitert einzeln (Eintrag in `fehler`)."""
    fehler: list[str] = []
    ergebnis: dict[str, Any] = {"themen": [], "worktrees": [], "prs": [], "issues": [], "wechsel": [],
                                "gelandet": [], "kontingente": [], "sensibel_anzahl": 0}

    def quelle(name: str, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - eine kaputte Quelle darf das Board nicht leeren
            fehler.append(f"{name}: {type(exc).__name__}")
            return []

    ergebnis["themen"] = quelle("themen", themen_fn)
    worktrees, w_sensibel = _filtern(quelle("worktrees", lambda: worktrees_lesen(repo, runner)))
    prs, p_sensibel = _filtern(quelle("prs", lambda: prs_lesen(repo, runner, uhr)))
    issues = quelle("issues", lambda: issues_lesen(repo, runner, uhr))
    ergebnis.update(worktrees=worktrees, prs=prs, issues=issues, sensibel_anzahl=w_sensibel + p_sensibel)
    ergebnis["wechsel"] = quelle("wechsel", wechsel_fn)
    if gelandet:
        ergebnis["gelandet"], g_sensibel = _filtern(quelle("gelandet", lambda: gelandet_lesen(repo, runner, uhr)))
        ergebnis["sensibel_anzahl"] += g_sensibel
    if kontingent_fn is not None:
        ergebnis["kontingente"] = quelle("kontingente", kontingent_fn)
    ergebnis["fehler"] = fehler
    return ergebnis


class Vorhalter:
    """Hält das Ergebnis einer langsamen Funktion vor und erneuert es im Hintergrund (stale-while-revalidate)."""

    def __init__(self, fn: Callable[[], dict[str, Any]], *, max_alter_s: float = 20.0,
                 uhr: Callable[[], float] = time.monotonic,
                 faden: Callable[..., Any] = threading.Thread) -> None:
        self._fn = fn
        self._max_alter_s = max_alter_s
        self._uhr = uhr
        self._faden = faden
        self._sperre = threading.Lock()        # schützt Wert, Zeit und Lauf-Merker
        self._lauf_sperre = threading.Lock()   # höchstens ein Lauf von `fn` zugleich
        self._wert: dict[str, Any] | None = None
        self._zeit = 0.0
        self._laeuft = False

    def _erneuern(self) -> None:
        try:
            with self._lauf_sperre:
                wert = self._fn()
            with self._sperre:
                self._wert, self._zeit = wert, self._uhr()
        except Exception:  # noqa: BLE001 - der alte Stand bleibt stehen; der nächste Abruf versucht es erneut
            pass
        finally:
            with self._sperre:
                self._laeuft = False

    def vorwaermen(self) -> None:
        """Ersten Lauf im Hintergrund anstoßen (z. B. beim Serverstart)."""
        with self._sperre:
            if self._laeuft:
                return
            self._laeuft = True
        self._faden(target=self._erneuern, daemon=True).start()

    def holen(self) -> dict[str, Any]:
        with self._sperre:
            wert, zeit = self._wert, self._zeit
        if wert is None:                      # noch nie geladen: einmal warten (auch auf ein laufendes Vorwärmen)
            with self._lauf_sperre:
                with self._sperre:
                    wert, zeit = self._wert, self._zeit
                if wert is None:
                    wert = self._fn()
                    with self._sperre:
                        self._wert, self._zeit = wert, self._uhr()
                    zeit = self._zeit
        alter = max(0.0, self._uhr() - zeit)
        if alter > self._max_alter_s:
            self.vorwaermen()
        return {**wert, "stand_alter_s": round(alter, 1)}


def repo_wurzel() -> Path:
    """Wurzel des Git-Repos, in dem dieses Paket liegt (für den Standard-Datensatz des Servers)."""
    hier = Path(__file__).resolve().parent
    return Path(_ausfuehren(["git", "rev-parse", "--show-toplevel"], hier).strip())
