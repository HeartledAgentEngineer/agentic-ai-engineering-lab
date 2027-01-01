"""Eine Aufgabe mit offener Entscheidung parken und mit der nächsten weitermachen (#634).

Braucht ein Chat eine Entscheidung, die nur der Nutzer treffen darf (#632), bittet Orbi ihn: Stand committen, pushen, Aufgabe parken,
nächste Aufgabe beginnen. Der gepushte Branch bewahrt die Arbeit, der eine Arbeitsordner wird wieder frei. Nach der Antwort holt
derselbe Weg den Branch zurück und zieht `main` nach.

Schranken: Geparkt wird nur, was sauber committet und vollständig gepusht ist. Nichts wird verworfen, gelöscht oder überschrieben.
Höchstens zwei geparkte Aufgaben je Projekt, und nie rückt eine nach, die auf einer geparkten aufbaut.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from . import chat_inspektor, chat_nachricht, folge_dienst as fd, folgestart as fs, leitwarte_bindung as bindung, leitwarte_daten as ld
from . import projekt_folge

HOECHSTENS = 2
BITTE_S = 1800.0      # so lange darf der Chat zum Parken brauchen
GIT_S = 120.0         # eigene Frist: Die 12 s der Anzeige reichen auf einem ausgelasteten PC nicht zum Holen und Mergen
HOLEN_S = 900.0       # so lange zum Zurückholen, danach darf der Nutzer noch einmal antworten
OFFEN = ("gebeten", "geparkt", "beantwortet", "versand")
SCHEMA = """CREATE TABLE IF NOT EXISTS geparkt (projekt TEXT, issue INTEGER, branch TEXT, frage TEXT, antwort TEXT, phase TEXT, zeit REAL,
            PRIMARY KEY (projekt, issue))"""
_BAUT_AUF = re.compile(r"(?:baut auf|braucht|setzt|wartet auf|erst nach|nach)\s+#(\d+)", re.I)
Git = Callable[..., str]


def _zeilen() -> list[dict[str, Any]]:
    if not fs.ir.PFAD.is_file():
        return []
    with fs._db() as db:
        db.execute(SCHEMA)
        return [dict(z) for z in db.execute("SELECT * FROM geparkt ORDER BY zeit")]


def _merken(z: dict[str, Any]) -> None:
    with fs._db() as db:
        db.execute(SCHEMA)
        db.execute("INSERT OR REPLACE INTO geparkt VALUES (:projekt,:issue,:branch,:frage,:antwort,:phase,:zeit)", z)


def _wechsel(z: dict[str, Any], phase: str, **neu: Any) -> bool:
    """Nur wenn Zustand und Antwort noch die gelesenen sind."""
    n = {**z, **neu, "phase": phase}
    with fs._db() as db:
        return bool(db.execute("UPDATE geparkt SET branch=?,antwort=?,phase=?,zeit=? WHERE projekt=? AND issue=? AND phase=? AND antwort=? AND zeit=? AND frage=?",
                               (n["branch"], n["antwort"], phase, n["zeit"], z["projekt"], z["issue"], z["phase"], z["antwort"], z["zeit"], z["frage"])).rowcount)


def offene(projekt: str) -> dict[int, dict[str, Any]]:
    projekt = bindung.projekt(projekt)
    return {z["issue"]: z for z in _zeilen() if z["projekt"] == projekt and z["phase"] in OFFEN}


def branches() -> set[str]:
    """Geparkte Branches: Ihre Pull Requests warten auf den Nutzer, nicht auf den Chat."""
    return {z["branch"] for z in _zeilen() if z["phase"] in ("geparkt", "beantwortet")}


def _startbar(projekt: str, texte: dict[int, str], ohne: set[int]) -> list[int]:
    return [nr for nr, text in texte.items() if nr not in ohne and not ohne & {int(n) for n in _BAUT_AUF.findall(text)}]


def ohne_geparkte(projekt: str, issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Für den Folgestart: weder Geparktes noch etwas, das darauf aufbaut. Geschlossenes gilt als erledigt."""
    schon = offene(projekt)
    if any(z["phase"] == "versand" for z in schon.values()):
        raise fs.Warten("Arbeitskopie oder Chat noch belegt")      # der Chat holt gerade eine geparkte Aufgabe zurück
    nummern = {i["number"] for i in issues}
    for nr, z in list(schon.items()):
        if nr not in nummern:
            _wechsel(z, "fertig")
            del schon[nr]
    erlaubt = set(_startbar(projekt, {i["number"]: i.get("body") or "" for i in issues}, set(schon)))
    return [i for i in issues if i["number"] in erlaubt]


def naechste(repo: Path, projekt: str, ohne: set[int], run: Git = ld._ausfuehren) -> int | None:
    """Die oberste Aufgabe der Warteschlange, die weder geparkt ist noch auf einer geparkten aufbaut."""
    alle = json.loads(run(["gh", "issue", "list", "--state", "open", "--limit", "500", "--json", "number,title,labels,body"], repo))
    board = {"issues": [dict(nummer=i["number"], titel=i["title"], labels=[l["name"] for l in i["labels"]]) for i in alle],
             "worktrees": ld.worktrees_lesen(repo)}
    from . import issue_wartet
    eintraege = issue_wartet._alle_eintraege(projekt)
    wartende = {i["number"] for i in alle if issue_wartet.ist_wartend(i, eintraege)}
    erlaubt = set(_startbar(projekt, {i["number"]: i.get("body") or "" for i in alle}, ohne | wartende))
    return next((nr for nr in fs.ir.lesen(board).get(bindung.projekt(projekt), []) if nr in erlaubt), None)


def bitten(repo: Path, projekt: str, issue: int | None, branch: str, frage: str, uhr: Callable[[], float] = time.time) -> str:
    """Text für den Chat, oder leer, wenn Parken hier nicht geht. Dann wartet das Projekt auf den Nutzer."""
    projekt = bindung.projekt(projekt)
    schon = offene(projekt)
    if not issue or not branch or not frage or issue in schon or len(schon) >= HOECHSTENS:
        return ""
    nach = naechste(repo, projekt, {*schon, issue})
    if nach is None:
        return ""
    _merken(dict(projekt=projekt, issue=issue, branch=branch, frage=frage, antwort="", phase="gebeten", zeit=uhr()))
    return (f"OrbitDesk: Deine Frage zu Issue #{issue} entscheidet der Nutzer selbst. Warte nicht, sondern parke die Aufgabe. Prüfe zuerst mit "
            f"der Besitzdatei, ob du für {projekt} noch zuständig bist. Dann: 1. Stand auf dem Branch committen und pushen, die offene Frage "
            f"ins Issue schreiben. 2. Im OrbitDesk-Paket python -m orbitdesk.geparkt parken {projekt} {issue} ausführen. 3. Nur wenn das "
            f"gelingt, Issue #{nach} von main beginnen und gemäß AGENTS.md bis zum Merge bearbeiten. Verwirf nichts und umgehe keine "
            "Prüfung: Lässt sich der Stand nicht sauber sichern, bleibt die Aufgabe offen und du hältst an.")


def nicht_geparkt(projekt: str, issue: int, *, melden: bool = True, uhr: Callable[[], float] = time.time) -> None:
    """Die Bitte kam nicht an oder blieb folgenlos: Die Frage steht wieder am Projekt und geht nicht verloren."""
    from . import orbi_anstoss as oa      # erst hier, weil es dieses Modul benutzt
    projekt = bindung.projekt(projekt)
    z = offene(projekt).get(issue)
    if not z or z["phase"] != "gebeten":
        return
    if melden:      # zuerst merken: lieber steht die Frage kurz doppelt da als gar nicht
        a = oa._zeilen().get(projekt) or dict(projekt=projekt, issue=issue, beleg="", stand="", antwort="", zahl=0, gesamt=0)
        frage = z["frage"] if a["issue"] == issue else f"Zu Issue #{issue}: {z['frage']}"
        if a.get("phase") == "nutzer" and a["frage"] and z["frage"] not in a["frage"]:      # eine neuere Frage bleibt stehen
            frage = f"{a['frage']} Noch offen: {frage}"
        oa._merken({**a, "phase": "nutzer", "frage": frage, "zeit": uhr()})
    _wechsel(z, "nicht geparkt")


def _git(ort: Path) -> Callable[..., str]:
    return lambda *args: subprocess.run(["git", *ld.OHNE_SPERRE, *args], cwd=ort, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                        timeout=GIT_S, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()


def _sauber(git: Callable[..., str]) -> None:
    if git("status", "--porcelain", "--untracked-files=all"):
        raise fs.Warten("Offene Änderungen vorhanden. Erst committen")
    ordner = Path(git("rev-parse", "--absolute-git-dir"))
    if any((ordner / n).exists() for n in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "BISECT_LOG")):
        raise fs.Warten("Ein Git-Vorgang ist noch offen")


def _fern(git: Callable[..., str], branch: str) -> str:
    return (git("ls-remote", "--heads", "origin", "refs/heads/" + branch).split() or [""])[0]


def parken(repo: Path, projekt: str, issue: int, wt: Path | None = None, uhr: Callable[[], float] = time.time) -> str:
    projekt = bindung.projekt(projekt)
    z = offene(projekt).get(issue)
    if not z or z["phase"] != "gebeten":
        raise fs.Warten("Für diese Aufgabe ist kein Parken vorgesehen")
    git = _git(wt or fd._ordner(projekt, ld.worktrees_lesen(repo)))
    _sauber(git)
    branch, kopf = git("branch", "--show-current"), git("rev-parse", "HEAD")
    if not branch.endswith(f"-{issue}") or bindung.projekt(ld.projekt_aus_branch(branch)) != projekt:
        raise fs.Warten("Im Arbeitsordner liegt ein anderer Branch")
    if _fern(git, branch) != kopf:
        raise fs.Warten("Der Branch ist nicht vollständig gepusht")
    git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main")
    git("switch", "--no-overwrite-ignore", "--detach", "refs/remotes/origin/main")
    if not _wechsel(z, "geparkt", branch=branch, zeit=uhr()):
        raise fs.Warten("Der Stand hat sich gerade geändert")
    return branch


def holen(repo: Path, projekt: str, issue: int, wt: Path | None = None, uhr: Callable[[], float] = time.time) -> str:
    projekt = bindung.projekt(projekt)
    z = offene(projekt).get(issue)
    if not z or not z["antwort"] or z["phase"] not in ("geparkt", "beantwortet", "versand"):
        raise fs.Warten("Diese Aufgabe ist nicht geparkt oder noch nicht beantwortet")
    git = _git(wt or fd._ordner(projekt, ld.worktrees_lesen(repo)))
    _sauber(git)
    if git("branch", "--show-current"):
        raise fs.Warten("Im Arbeitsordner läuft noch eine andere Aufgabe")
    git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main",
        f"refs/heads/{z['branch']}:refs/remotes/origin/{z['branch']}")
    git("switch", "--no-overwrite-ignore", z["branch"])
    git("merge", "--ff-only", "refs/remotes/origin/" + z["branch"])
    while not _wechsel(z, "fertig", zeit=uhr()):      # der Nutzer hat gerade neu geantwortet: Es gilt seine letzte Antwort
        z = offene(projekt).get(issue)
        if not z:
            raise fs.Warten("Der Stand hat sich gerade geändert")
    gilt = f" Es gilt diese Antwort des Nutzers: {z['antwort']}"
    try:
        git("merge", "--no-edit", "refs/remotes/origin/main")
    except (subprocess.SubprocessError, OSError, RuntimeError):
        return f"{z['branch']} ist wieder da. main ließ sich nicht von allein einfügen: Löse den Konflikt im Arbeitsordner." + gilt
    return f"{z['branch']} ist wieder da, main ist eingefügt." + gilt


def antworten(projekt: str, issue: int, text: str, uhr: Callable[[], float] = time.time, *,
              erwartet: dict[str, Any] | None = None) -> str:
    """Die Entscheidung des Nutzers. Fortgesetzt wird, sobald der Arbeitsordner frei ist."""
    text = " ".join(str(text or "").split())
    if not 1 <= len(text) <= 1000:
        raise ValueError("Bitte eine Antwort mit höchstens 1000 Zeichen schreiben.")
    z = offene(projekt).get(issue)
    if erwartet is not None and (not z or z["phase"] != "geparkt" or any(
            z[k] != erwartet[k] for k in ("projekt", "issue", "zeit", "frage"))):
        raise ValueError("Diese Rückfrage ist nicht mehr offen.")
    if not z or z["phase"] not in ("geparkt", "beantwortet") or not _wechsel(z, "beantwortet", antwort=text, zeit=uhr()):
        raise ValueError("Diese Aufgabe ist nicht mehr geparkt.")
    from . import issue_wartet
    issue_wartet.freigeben(projekt, issue, art="antwort")
    return f"Gemerkt. Issue #{issue} geht weiter, sobald die laufende Aufgabe fertig ist."


def _weitergezogen(repo: Path, z: dict[str, Any], run: Git) -> bool | None:
    """#694: Der Chat hat statt zu parken weitergearbeitet. True: gemergt. False: anderer Branch. None: nichts davon belegt."""
    projekt = bindung.projekt(z["projekt"])
    fertig = json.loads(run(["gh", "pr", "list", "--state", "merged", "--head", z["branch"], "--limit", "1", "--json", "mergedAt"], repo))
    if fertig and datetime.fromisoformat(fertig[0]["mergedAt"].replace("Z", "+00:00")).timestamp() >= z["zeit"]:      # ein älterer Merge sagt nichts
        return True
    baum = next((w for w in ld.worktrees_lesen(repo) if w["name"].startswith("wt-") and bindung.projekt(w["name"][3:]) == projekt), None)
    return False if baum and baum.get("branch") not in ("", None, "detached", z["branch"]) else None      # ohne Branch parkt er vielleicht gerade


def takt(repo: Path, uhr: Callable[[], float] = time.time, run: Git = ld._ausfuehren) -> None:
    """Beantwortetes kommt als Nächstes an die Reihe, sobald Arbeitsordner und Chat frei sind."""
    erlaubt = set(projekt_folge.weiter())
    for z in _zeilen():
        if z["phase"] == "gebeten":      # der Merge zählt vor der Frist, sonst käme nach einer Pause eine erledigte Frage zurück
            try:
                weiter = _weitergezogen(repo, z, run)
            except Exception:  # noqa: BLE001 - nicht lesbar: nächster Takt
                weiter = None
            if weiter is not None or uhr() - z["zeit"] > BITTE_S:      # nach einem Merge ist die Frage erledigt, sonst steht sie wieder am Projekt
                nicht_geparkt(z["projekt"], z["issue"], melden=not weiter, uhr=uhr)
        if z["phase"] == "versand" and uhr() - z["zeit"] > HOLEN_S:
            _wechsel(z, "geparkt")      # nicht zurückgeholt: Der Nutzer entscheidet, ob die Antwort noch einmal hinausgeht
        if z["phase"] != "beantwortet" or z["projekt"] not in erlaubt:
            continue
        try:
            projekt, nr = z["projekt"], z["issue"]
            if any(o["phase"] == "versand" for o in offene(projekt).values()):
                continue      # immer nur eine zurückholen
            if any(r["projekt"] == projekt and r["phase"] == "versand" and not str(r["text"]).startswith("Überholt") for r in fs._offen()):
                continue      # erst den schon verschickten Auftrag abwarten
            ziel = fd._bindung(repo, projekt, freigegeben=True)
            wt = fd._ordner(projekt, ld.worktrees_lesen(repo))
            git = _git(wt)
            if git("branch", "--show-current") or git("status", "--porcelain"):
                continue
            fd._frei(ziel[0], fd._chat(projekt))
            fd._bereit(ziel, fd._chat(projekt))
            if fd._bindung(repo, projekt, freigegeben=True) != ziel:
                continue      # die Prüfungen dauern Sekunden
        except Exception:  # noqa: BLE001 - Warten oder nicht lesbar: nächster Takt
            continue
        if not _wechsel(z, "versand", zeit=uhr()):      # vor dem Aufruf: nie doppelt
            continue
        text = (f"OrbitDesk: Der Nutzer hat zu Issue #{nr} entschieden. Frage: {z['frage']} Prüfe mit der Besitzdatei, "
                f"ob du für {projekt} noch zuständig bist. Hol dann den geparkten Branch im OrbitDesk-Paket mit python -m orbitdesk.geparkt "
                f"holen {projekt} {nr} zurück und arbeite gemäß AGENTS.md bis zum Merge weiter. "
                "Seine Antwort nennt dieser Befehl, sie gilt nur für diese Frage. Gelingt er nicht, ist der Auftrag überholt.")
        try:
            ok = chat_nachricht.senden(*ziel, fd._chat(projekt), text, hintergrund=True, als_user=ziel[0] == "agy").ok
            if not ok and (jetzt := offene(projekt).get(nr)) and jetzt["phase"] == "versand":
                _wechsel(jetzt, "geparkt")
        except Exception:  # noqa: BLE001 - vielleicht doch angekommen, nicht wiederholen
            continue


def status() -> dict[str, dict[str, Any]]:
    """Für Hangar und Warteschlange, nach Issue-Nummer."""
    texte = {"gebeten": "Wird gerade geparkt.", "geparkt": "Geparkt. Wartet auf deine Entscheidung.",
             "beantwortet": "Beantwortet. Geht weiter, sobald der Arbeitsordner frei ist.", "versand": "Der Chat holt die Aufgabe zurück."}
    return {str(z["issue"]): {k: z[k] for k in ("projekt", "issue", "phase", "frage", "antwort", "branch", "zeit")} | {"text": texte[z["phase"]]}
            | ({"text": "Der Chat hat die Aufgabe nicht zurückgeholt. Schick deine Antwort noch einmal."}
               if z["phase"] == "geparkt" and z["antwort"] else {})
            for z in _zeilen() if z["phase"] in OFFEN and not chat_inspektor.ist_sensibles_thema(z["projekt"])}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Aufgabe mit offener Entscheidung parken oder zurückholen")
    p.add_argument("aktion", choices=["parken", "holen"])
    p.add_argument("projekt")
    p.add_argument("issue", type=int)
    a = p.parse_args(argv)
    try:
        print(("Geparkt: " if a.aktion == "parken" else "") + (parken if a.aktion == "parken" else holen)(ld.repo_wurzel(), a.projekt, a.issue))
        return 0
    except fs.Warten as grund:
        print(f"Stopp: {grund}.")
    except (OSError, subprocess.SubprocessError, RuntimeError):
        print("Stopp: Git hat abgebrochen. Nichts wurde verworfen, bitte im Arbeitsordner nachsehen.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
