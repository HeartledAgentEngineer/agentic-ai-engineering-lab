"""Fertige Branches selbst aufräumen (#861), im Takt von `folge_dienst`, ohne Sprachmodell.

Gelöscht wird nur, was nachweislich fertig ist: Der Name folgt dem Muster aus `werkzeuge/auftrag.py`, der Pull Request ist nach main
gemergt, sein letzter Commit liegt in `origin/main`, der Branch enthält nichts darüber hinaus und ist in keinem Arbeitsordner
ausgecheckt. Alles andere bleibt mit einem Grund liegen, auch nach einem Squash-Merge.

Auf dem PC löscht `git update-ref -d <ref> <sha>`: Git vergleicht und löscht in einem Schritt. Steht der Branch inzwischen auf einem anderen
Commit, bleibt er. Wurde er in diesem Moment ausgecheckt, legt OrbitDesk ihn sofort wieder an. Auf GitHub löscht `git push --force-with-lease=<ref>:<sha> origin --delete <ref>`.
Trotz des Namens erzwingt das nichts Unbekanntes: Git bricht mit „stale info“ ab, wenn der Branch dort nicht genau auf <sha> steht, und
schickt <sha> als erwarteten alten Stand mit. Der Server löscht also auch dann nicht, wenn im letzten Moment jemand hochlädt.

Vor jeder Löschung steht der Commit in `branch-aufraeumen.jsonl` im Datenordner. Zurück geht es mit `git branch <name> <commit>` und
`git push origin <commit>:refs/heads/<name>`.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from . import chat_discovery, chat_inspektor, leitwarte_aktivitaet as la, leitwarte_bindung as bindung, leitwarte_daten as ld, signale, zustand

TAKT_S, MAX_JE_TAKT = 300.0, 2
RUHE_S = 600.0          # `auftrag.py fertig` stellt den Ordner um und löscht erst danach, je Befehl höchstens 60 s
FRIST_S = 60.0          # ein Push prüft vorher den Hook, 12 s wie beim Board reichen dafür nicht
ZUSAMMEN = timedelta(seconds=90)      # PC und GitHub ergeben einen Satz im Ablauf
PRS_MAX = 200
REGUNG_S = 3600.0       # so weit zurück muss die Liste der Chats vollständig sein
UNBEKANNT = "?"         # ein Chat arbeitet, aber niemand weiß woran
MUSTER = re.compile(r"(?:feat|fix|test|refactor|perf|style|revert|docs|chore|ci|build)/([a-z0-9_]+(?:-[a-z0-9_]+)+)-([1-9]\d*)")
_sperre = threading.Lock()
_faden: threading.Thread | None = None
_stand: dict[str, Any] = {"naechster": 0.0, "gruende": {}, "versucht": {}}


def _ausfuehren(befehl: list[str], cwd: Path) -> str:
    if befehl[0] == "git":
        befehl = ["git", *ld.OHNE_SPERRE, *befehl[1:]]
    return subprocess.run(befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=FRIST_S, check=True,
                          stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


# --- Protokoll ---------------------------------------------------------------

def datei() -> Path:
    return signale.daten_ordner() / "branch-aufraeumen.jsonl"


def _vermerken(stand: str, e: dict[str, Any], uhr: Callable[[], float]) -> None:
    """Hängt eine Zeile an und wartet, bis sie auf der Platte ist. Ein Fehler hält die Löschung auf."""
    zeile = {"zeit": datetime.fromtimestamp(uhr(), timezone.utc).isoformat(timespec="seconds"), "stand": stand,
             **{k: e[k] for k in ("branch", "commit", "ort", "pr", "projekt")}}
    datei().parent.mkdir(parents=True, exist_ok=True)
    with open(datei(), "a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def eintraege() -> list[dict[str, Any]]:
    ergebnis = []
    try:
        zeilen = datei().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for zeile in zeilen:
        try:
            e = json.loads(zeile)
            datetime.fromisoformat(e["zeit"])
            if all(isinstance(e[k], str) for k in ("stand", "branch", "commit", "ort", "projekt")):
                ergebnis.append(e)
        except (ValueError, KeyError, TypeError):
            continue
    return ergebnis


def loeschungen(jetzt: datetime) -> list[dict[str, Any]]:
    """Für den Ablauf: die Löschungen des letzten Tages. `fertig` heißt, dass für diesen Branch gerade nichts mehr nachkommt."""
    gruppen: list[dict[str, Any]] = []
    for e in eintraege():
        zeit = datetime.fromisoformat(e["zeit"])
        if e["stand"] != "geloescht" or jetzt - zeit > timedelta(days=1):
            continue
        g = next((g for g in gruppen if g["branch"] == e["branch"] and zeit - g["zeit"] <= ZUSAMMEN), None)
        if g is None:
            g = {"branch": e["branch"], "projekt": e["projekt"], "beginn": e["zeit"], "orte": []}
            gruppen.append(g)
        g["zeit"] = zeit
        g["orte"].append(e["ort"])
    for g in gruppen:
        g["fertig"] = len(set(g["orte"])) == 2 or jetzt - g["zeit"] > ZUSAMMEN
    return gruppen


def _klaeren(lokal: dict[str, str], fern: dict[str, str], uhr: Callable[[], float]) -> None:
    """Nach einem Abbruch steht eine Löschung nur als begonnen da. Was daraus wurde, zeigt der Branch selbst."""
    letzte = {(e["branch"], e["ort"]): e for e in eintraege()}
    for e in letzte.values():
        if e["stand"] == "beginnt":
            _vermerken("geblieben" if e["branch"] in (lokal if e["ort"] == "PC" else fern) else "geloescht", e, uhr)


# --- Belege ------------------------------------------------------------------

def _refs(text: str, trenner: str) -> dict[str, str]:
    paare = (z.split(trenner, 1) for z in text.splitlines() if trenner in z)
    return {ref.strip().removeprefix("refs/heads/"): sha for sha, ref in paare}


def _prs(repo: Path, run: ld.Runner) -> tuple[list[dict[str, Any]], set[str]]:
    """Gemergte Pull Requests nach main und alle Branches, die ein offener noch braucht, auch als Ziel."""
    def liste(*filter_: str) -> list[dict[str, Any]]:
        return json.loads(run(["gh", "pr", "list", *filter_, "--limit", str(PRS_MAX), "--json",
                               "number,headRefName,headRefOid,baseRefName,isCrossRepository"], repo))
    offen = liste("--state", "open")
    if len(offen) >= PRS_MAX:
        raise ValueError("Liste der offenen Pull Requests ist nicht vollständig")
    return (liste("--state", "merged", "--base", "main"), {p[k] for p in offen for k in ("headRefName", "baseRefName")})


def _kurznamen(repo: Path, baeume: list[dict[str, str]]) -> dict[str, str]:
    """Kürzel → Projekt: aus der Zuordnung der Git-Hooks und aus den Namen der Arbeitsordner."""
    namen: dict[str, str] = {}
    try:
        zeilen = (repo / ".githooks" / "branch-projekte.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        zeilen = []
    for zeile in zeilen:
        teile = zeile.split("#", 1)[0].split()
        if len(teile) > 1 and not teile[0].startswith("@"):
            alle = teile[0].lower().split("|")
            namen.update(dict.fromkeys(alle, bindung.projekt(alle[0])))
    for w in baeume:
        if w["name"].startswith("wt-"):
            kurz = w["name"][3:].lower()
            ziel = namen.get(kurz, bindung.projekt(kurz))
            namen.update({kurz: ziel, ziel: ziel})
    return namen


def _projekt(rest: str, namen: dict[str, str]) -> str:
    treffer = [n for n in namen if rest.startswith(n + "-")]
    return namen[max(treffer, key=len)] if treffer else ""


def _liste_vollstaendig(uhr: Callable[[], float] = time.time) -> None:
    """`wer_rechnet_gerade` kennt nur die neuesten Chats und übergeht Lesefehler. Vor dem Löschen reicht das nicht.

    Claude und Codex: Mehr Chats der letzten Stunde, als die Liste fasst, oder ein nicht lesbarer Zustand brechen mit einer Ausnahme ab.
    Hermes und Antigravity: Dort fehlen Chats ohne Titel in der Liste, und ein Lesefehler sieht aus wie Ruhe. Deshalb zählt nur, ob sich
    in den letzten zehn Minuten irgendein Chat geregt hat. Eine nicht lesbare Quelle bricht immer ab.
    """
    seit, gesamt = uhr() - REGUNG_S, 0
    for ordner, muster, hoechstens in ((signale.daten_ordner() / "status", ("claude-*.json",), 10), (chat_discovery.codex_sessions_ordner(), ("*.json", "**/rollout-*.jsonl"), 10)):
        zahl = sum(d.stat().st_mtime >= seit for m in muster for d in ordner.glob(m)) if ordner.exists() else 0
        if zahl > hoechstens:
            raise ValueError("zu viele Chats")
        gesamt += zahl
    for pfad, frage in ((chat_discovery.antigravity_db_pfad(), "SELECT last_modified_time FROM conversation_summaries ORDER BY last_modified_time DESC LIMIT 20"),
                        (chat_discovery.hermes_db_pfad(), "SELECT last_activity_at FROM sessions ORDER BY last_activity_at DESC LIMIT 20")):
        if not pfad.exists():
            continue
        with contextlib.closing(sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=5)) as con:
            if any(zeit and _sekunden(zeit) >= uhr() - RUHE_S for (zeit,) in con.execute(frage)):
                raise ValueError("gerade noch benutzt")
    for c in chat_discovery.codex_chats_finden() if gesamt else []:
        if _sekunden(c.zeit) >= seit and chat_inspektor.agent_ausfuehrungs_status("Codex", c.sitzung_id, thema=c.titel).get("detail") == "Keine Session-Datei":
            raise ValueError("Zustand nicht lesbar")


def _sekunden(zeit: Any) -> float:
    try:
        return float(zeit)
    except (TypeError, ValueError):
        wann = datetime.fromisoformat(str(zeit).strip().replace("Z", "+00:00"))
        return (wann if wann.tzinfo else wann.replace(tzinfo=timezone.utc)).timestamp()


def arbeitende() -> set[str]:
    """Projekte, an denen gerade ein Agent rechnet. Lässt sich ein Chat nicht zuordnen, steht `UNBEKANNT` darin.

    Eine Ausnahme heißt: nicht sicher feststellbar. Dann wird nicht gelöscht.
    """
    _liste_vollstaendig()
    projekte = set()
    for r in chat_inspektor.wer_rechnet_gerade():
        thema, ordner = str(r.get("thema") or ""), ""
        if not chat_inspektor.ist_sensibles_thema(thema):
            protokoll = la.protokoll_finden(str(r.get("harness") or ""), str(r.get("session_id") or ""))
            teile = Path(la.arbeitsordner(protokoll)).parts if protokoll else ()
            ordner = next((t[3:].lower() for t in reversed(teile) if t.startswith("wt-")), "")
        projekte |= {n for n in (bindung.chat_projekt(thema), ordner) if n} or {UNBEKANNT}
    return projekte


def _grund(repo: Path, name: str, hier: str, dort: str, projekt: str, prs: list[dict[str, Any]], gebraucht: set[str],
           baeume: list[dict[str, str]], run: ld.Runner) -> tuple[str, int]:
    """(Grund, warum der Branch liegen bleibt, 0) oder ("", Nummer des gemergten Pull Requests)."""
    if not MUSTER.fullmatch(name) or not projekt:
        return "Der Name folgt nicht dem Muster Typ, Projekt, Kurzname und Nummer. Solche Branches löscht OrbitDesk nie.", 0
    if ordner := next((w["name"] for w in baeume if w["branch"] == name), ""):
        return f"Er ist noch im Arbeitsordner {ordner} ausgecheckt.", 0
    if name in gebraucht:
        return "Ein offener Pull Request braucht ihn noch.", 0
    eigene = [p for p in prs if p["headRefName"] == name and p["baseRefName"] == "main" and p["isCrossRepository"] is False]
    if not eigene:
        return f"Unter den letzten {PRS_MAX} zusammengeführten Pull Requests gehört keiner zu ihm.", 0
    if dort:
        eigene = [p for p in eigene if p["headRefOid"] == dort]
        if not eigene:
            return "Auf GitHub liegt ein anderer Stand als im zusammengeführten Pull Request.", 0
    eigene = [p for p in eigene if ld.in_main_enthalten(repo, p["headRefOid"], run)]
    if not eigene:
        return "Sein letzter Commit ist nicht in main nachweisbar, etwa nach einem Squash-Merge.", 0
    if hier:      # „Branch aktualisieren“ auf GitHub lässt den Branch auf dem PC zurück, deshalb genügt hier: enthalten
        def enthalten(p: dict[str, Any]) -> bool:
            try:
                run(["git", "merge-base", "--is-ancestor", hier, p["headRefOid"]], repo)
                return True
            except subprocess.CalledProcessError:
                return False
        eigene = [p for p in eigene if enthalten(p)]
        if not eigene:
            return "Auf dem PC liegen Commits, die nicht im zusammengeführten Pull Request stecken.", 0
    return "", int(eigene[0]["number"])


def _beschaeftigt(projekt: str, namen: dict[str, str], baeume: list[dict[str, str]], run: ld.Runner, uhr: Callable[[], float],
                  arbeitende_fn: Callable[[], set[str]]) -> str:
    """Wird im Projekt gerade gearbeitet oder aufgeräumt? Unlesbares zählt als ja."""
    try:
        for w in baeume:
            if projekt not in (namen.get(w["name"].lower().removeprefix("wt-")), _projekt(w["branch"].partition("/")[2], namen)):
                continue
            verlauf, sperre = (Path(run(["git", "rev-parse", "--path-format=absolute", "--git-path", n], Path(w["pfad"])).strip())
                               for n in ("logs/HEAD", "index.lock"))
            if sperre.exists() or uhr() - verlauf.stat().st_mtime < RUHE_S:      # jeder Commit und jedes Umstellen schreibt diesen Verlauf
                return f"Im Arbeitsordner {w['name']} lief gerade noch Git. OrbitDesk wartet zehn Minuten Ruhe ab."
        aktiv = {namen.get(n, n) for n in arbeitende_fn()}
    except Exception:  # noqa: BLE001 - nicht prüfbar heißt: nicht löschen
        return "OrbitDesk kann gerade nicht prüfen, ob im Projekt gearbeitet wird."
    if projekt in aktiv:
        return "Im Projekt arbeitet gerade ein Agent."
    return "Ein Chat ohne erkennbares Projekt arbeitet gerade." if UNBEKANNT in aktiv else ""


# --- Löschen -----------------------------------------------------------------

def _ausgecheckt(repo: Path, name: str, run: ld.Runner) -> str:
    return next((w["name"] for w in ld.worktrees_lesen(repo, run, lokal=True) if w["branch"] == name), "")


def _auf_dem_pc(repo: Path, name: str, sha: str, run: ld.Runner) -> str:
    """Löscht den Branch nur, wenn er genau auf `sha` steht. Gibt den Grund zurück, wenn er bleibt."""
    ref = "refs/heads/" + name
    if ordner := _ausgecheckt(repo, name, run):
        return f"Er ist noch im Arbeitsordner {ordner} ausgecheckt."
    try:
        run(["git", "update-ref", "-d", ref, sha], repo)
    except subprocess.CalledProcessError:
        return "Der Branch hat sich gerade geändert."
    try:
        ordner = _ausgecheckt(repo, name, run)
    except (OSError, subprocess.SubprocessError, ValueError):
        ordner = "?"
    if ordner:      # genau dazwischen ausgecheckt: zurück auf denselben Commit, aber nur, wenn ihn niemand neu angelegt hat
        with contextlib.suppress(subprocess.CalledProcessError):
            run(["git", "update-ref", ref, sha, "0" * 40], repo)
        return "Der Branch wurde gerade in einem Arbeitsordner geöffnet."
    with contextlib.suppress(OSError, subprocess.SubprocessError):      # nur die Zuordnung zu GitHub, sonst bliebe ein leerer Eintrag
        run(["git", "config", "--local", "--remove-section", "branch." + name], repo)
    return ""


def _loeschen(repo: Path, e: dict[str, Any], hier: str, dort: str, run: ld.Runner, uhr: Callable[[], float], belegt: Callable[[], str]) -> str:
    """Erst der PC, dann GitHub, jeweils mit eigener Prüfung davor. Gibt den Grund zurück, wenn etwas liegen bleibt."""
    ref = "refs/heads/" + e["branch"]
    if hier:
        if grund := belegt():
            return grund
        e = dict(e, ort="PC", commit=hier)
        _vermerken("beginnt", e, uhr)
        if grund := _auf_dem_pc(repo, e["branch"], hier, run):
            _vermerken("geblieben", e, uhr)
            return grund
        _vermerken("geloescht", e, uhr)
    if dort:
        if grund := belegt():
            return grund
        e = dict(e, ort="GitHub", commit=dort)
        _vermerken("beginnt", e, uhr)
        try:
            run(["git", "push", f"--force-with-lease={ref}:{dort}", "origin", "--delete", ref], repo)
        except subprocess.CalledProcessError:      # ob GitHub noch gelöscht hat, zeigt der nächste Durchgang
            return "GitHub hat ihn nicht gelöscht. Entweder liegt dort ein neuer Stand oder die Verbindung fehlte."
        _vermerken("geloescht", e, uhr)
    return ""


def durchgang(repo: Path, uhr: Callable[[], float] = time.time, run: ld.Runner = _ausfuehren,
              prs_fn: Callable[[Path, ld.Runner], tuple[list[dict[str, Any]], set[str]]] = _prs,
              arbeitende_fn: Callable[[], set[str]] = arbeitende) -> dict[str, str]:
    """Prüft alle Branches, löscht höchstens `MAX_JE_TAKT` und liefert je liegen gebliebenem Branch den Grund."""
    fern = _refs(run(["git", "ls-remote", "--heads", "origin"], repo), "\t")
    if "main" not in fern:
        raise ValueError("Branches auf GitHub nicht lesbar")
    prs, gebraucht = prs_fn(repo, run)
    run(["git", "fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main"], repo)
    # Der Stand auf dem PC kommt zuletzt, weil er sich am schnellsten ändert.
    baeume = ld.worktrees_lesen(repo, run, lokal=True)
    lokal = _refs(run(["git", "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads"], repo), " ")
    _klaeren(lokal, fern, uhr)
    namen, gruende, rest, versucht = _kurznamen(repo, baeume), {}, MAX_JE_TAKT, _stand["versucht"]
    for name in sorted({*lokal, *fern} - {"main"}, key=lambda n: (versucht.get(n, 0.0), n)):      # Gescheitertes hält die übrigen nicht auf
        projekt, hier, dort = _projekt(name.partition("/")[2], namen), lokal.get(name, ""), fern.get(name, "")
        grund, pr = _grund(repo, name, hier, dort, projekt, prs, gebraucht, baeume, run)

        def belegt(projekt: str = projekt) -> str:
            return _beschaeftigt(projekt, namen, baeume, run, uhr, arbeitende_fn)
        if not grund:
            grund = belegt() or ("" if rest else "Er ist fertig und kommt in einem der nächsten Durchgänge an die Reihe.")
        if not grund:
            rest -= 1
            versucht[name] = uhr()
            try:
                grund = _loeschen(repo, dict(branch=name, projekt=projekt, pr=pr), hier, dort, run, uhr, belegt)
            except (OSError, subprocess.SubprocessError):
                grund = "Das Löschen wurde unterbrochen. OrbitDesk sieht beim nächsten Durchgang nach."
        if grund:
            gruende[name] = grund
    return gruende


def takt(repo: Path, uhr: Callable[[], float] = time.time, darf: Callable[[], bool] = lambda: True, **quellen: Any) -> None:
    """Höchstens alle fünf Minuten und nie in zwei Programmen zugleich. Ein Fehler lässt alles liegen."""
    with _sperre:
        if uhr() < _stand["naechster"]:
            return
        _stand["naechster"] = uhr() + TAKT_S
    with zustand.instanz_sperre("branch-aufraeumen") as frei:
        if frei and darf():
            gruende = durchgang(repo, uhr, **quellen)
            with _sperre:
                _stand["gruende"] = gruende


def anstossen(repo: Path, darf: Callable[[], bool] = lambda: True, **quellen: Any) -> None:
    """Läuft neben dem Folgedienst her: Folgeaufträge und Landungen warten nie auf das Aufräumen. Höchstens ein Lauf zugleich."""
    global _faden

    def lauf() -> None:
        try:
            takt(repo, darf=darf, **quellen)
        except Exception:  # noqa: BLE001 - Git oder GitHub nicht lesbar: alles bleibt liegen
            pass
    with _sperre:
        if (_faden is not None and _faden.is_alive()) or time.time() < _stand["naechster"]:
            return
        _faden = threading.Thread(target=lauf, name="branch-aufraeumen", daemon=True)
        _faden.start()


def gruende() -> dict[str, str]:
    """Für „Branch übrig“: warum ein Branch noch da ist, Stand des letzten Durchgangs."""
    with _sperre:
        return dict(_stand["gruende"])
