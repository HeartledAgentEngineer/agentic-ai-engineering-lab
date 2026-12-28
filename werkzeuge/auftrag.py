"""Stehende Arbeitsbäume: lokal nachsehen, ein offenes Issue starten, nach Merge freigeben."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TYPEN = ("feat", "fix", "test", "refactor", "perf", "style", "revert", "docs", "chore", "ci", "build")
# Abweichende Namen bestehender Tische und GitHub-Labels.
ALIASE = {"agentic-engineering": "workspace", "personal-ai": "personal-ai-agent",
           "personal_ai_agent": "personal-ai-agent", "document-automation": "docauto"}


def projekt(name):
    name = name.lower()
    return ALIASE.get(name, name)


def git(ort, *args):
    return subprocess.run(
        ["git", "--no-optional-locks", *args], cwd=ort, capture_output=True,
        check=True, timeout=60, encoding="utf-8", errors="replace",
    ).stdout.rstrip("\n")


def github(*args):
    return json.loads(subprocess.run(
        ["gh", *args], cwd=REPO, check=True, capture_output=True, timeout=30, encoding="utf-8",
    ).stdout)


def baeume():
    """Nur registrierte, lokale Projekttische. Der Hauptordner ist kein Auftrag."""
    daten = git(REPO, "worktree", "list", "--porcelain", "-z")
    for block in daten.split("\0\0"):
        felder = dict(teil.partition(" ")[::2] for teil in block.split("\0") if teil)
        if "worktree" not in felder:
            continue
        ort = Path(felder["worktree"])
        if not ort.name.startswith("wt-") or ort.drive.lower() == "p:" or ort.drive.startswith("\\\\"):
            continue
        if not re.fullmatch(r"wt-[a-zA-Z0-9_-]+", ort.name):
            continue
        yield projekt(ort.name[3:]), ort, felder


def pruefe(ort, felder):
    if ("locked" in felder or "prunable" in felder or not (ort / ".git").is_file()
            or Path(git(ort, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
            != Path(git(REPO, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()):
        raise ValueError("Arbeitsbaum fehlt, ist gesperrt oder gehört nicht zum Workspace.")
    for datei in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer"):
        if (ort / git(ort, "rev-parse", "--git-path", datei)).exists():
            raise ValueError("Git-Vorgang offen. Zuerst dort fortsetzen.")


def anzahl(ort):
    status = git(ort, "status", "--porcelain=v1", "--untracked-files=all", "-z")
    teile = iter(status.split("\0"))
    n = 0
    for feld in teile:
        if feld:
            n += 1
            if set(feld[:2]) & {"R", "C"}:
                next(teile, None)
    return n


def stand(name=None):
    zeilen = []
    for prj, ort, felder in baeume():
        if name and prj != name:
            continue
        branch = felder.get("branch", "").removeprefix("refs/heads/")
        nr = re.search(r"-([1-9]\d*)$", branch)
        z = dict(projekt=prj, arbeitsbaum=ort.name, branch=branch, issue=int(nr[1]) if nr else None,
                 ungesichert=None, ungepusht=None, status="prüfen")
        try:
            pruefe(ort, felder)
            n = anzahl(ort)
            lokal = int(git(ort, "rev-list", "--count", "HEAD", "--not", "--remotes=origin"))
            z.update(ungesichert=n, ungepusht=lokal)
            if branch:
                z["status"] = "belegt"
            elif not n and not lokal and "detached" in felder:
                git(ort, "merge-base", "--is-ancestor", "HEAD", "refs/remotes/origin/main")
                z["status"] = "frei"
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
        zeilen.append(z)
    if name and not zeilen:
        raise ValueError("Kein registrierter Arbeitsbaum für dieses Projekt.")
    return zeilen


def programm(umgebung=os.environ):
    """Das Programm, das diesen Befehl ausführt. Sind beide Kennungen da, ist es unklar: lieber nichts als etwas Falsches."""
    da = [n for n, k in (("codex", "CODEX_THREAD_ID"), ("claude", "CLAUDE_CODE_SESSION_ID")) if umgebung.get(k)]
    return da[0] if len(da) == 1 else ""


def tisch(name):
    treffer = [(ort, f) for p, ort, f in baeume() if name == p]
    if len(treffer) != 1:
        raise ValueError("Genau ein registrierter Projekttisch erforderlich.")
    ort, felder = treffer[0]
    pruefe(ort, felder)
    if anzahl(ort):
        raise ValueError("Lokale Änderungen vorhanden. Im selben Baum weiterarbeiten und sichern.")
    return ort, felder


def pruefe_issue(name, nr):
    issue = github("issue", "view", str(nr), "--json", "number,state,labels")
    labels = [projekt(l["name"].split(":", 1)[1]) for l in issue["labels"] if l["name"].startswith("projekt:")]
    if issue["number"] != nr or issue["state"] != "OPEN" or labels != [name]:
        raise ValueError(f"Issue {nr} ist nicht offen oder nicht eindeutig diesem Projekt zugeordnet.")


def closes(nr, auch):
    """Zeile für den Pull Request. GitHub schließt nur Issues, vor denen jeweils ein eigenes „closes“ steht."""
    return ", ".join([f"Closes #{nr}", *(f"closes #{n}" for n in auch)])


def start(name, nr, kurz, typ, auch=()):
    """`auch`: bis zu zwei weitere kleine Issues desselben Projekts (Schnellspur, #663). Der Zweig trägt die erste Nummer."""
    if len(auch) > 2 or len({nr, *auch}) != 1 + len(auch) or any(n < 1 for n in auch):
        raise ValueError("Höchstens drei verschiedene Issues je Zweig.")
    ort, f = tisch(name)
    if "detached" not in f:
        raise ValueError("Projekt belegt. Bestehenden Auftrag fortsetzen.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", kurz):
        raise ValueError("Kurzname nur mit Kleinbuchstaben, Ziffern und Bindestrichen.")
    for n in (nr, *auch):
        pruefe_issue(name, n)
    branch = f"{typ}/{name}-{kurz}-{nr}"
    git(ort, "fetch", "origin", "main")
    git(ort, "merge-base", "--is-ancestor", "HEAD", "refs/remotes/origin/main")
    if git(ort, "ls-remote", "--heads", "origin", "refs/heads/" + branch):
        raise ValueError("Zweig ist bereits veröffentlicht. Bestehende Arbeit prüfen.")
    if tisch(name) != (ort, f):
        raise ValueError("Arbeitsbaum hat sich während der Prüfung geändert.")
    git(ort, "switch", "--no-overwrite-ignore", "--no-track", "-c", branch, "refs/remotes/origin/main")
    if wer := programm():
        try:      # Nur für die Anzeige in OrbitDesk. `git branch -d` entfernt den Eintrag wieder.
            git(ort, "config", f"branch.{branch}.gestartet", f"{wer} {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
        except (OSError, subprocess.SubprocessError):
            pass
    return branch


def fertig(name, nr):
    ort, f = tisch(name)
    branch = f.get("branch", "").removeprefix("refs/heads/")
    if not re.fullmatch(r"[a-z]+/" + re.escape(name) + r"-.+-" + str(nr), branch):
        raise ValueError("Projekt oder Issue stimmt nicht mit dem Arbeitszweig überein.")
    kopf = f["HEAD"]
    prs = github("pr", "list", "--state", "merged", "--base", "main", "--head", branch,
                 "--json", "headRefOid,isCrossRepository")
    if not any(p["headRefOid"] == kopf and not p["isCrossRepository"] for p in prs):
        raise ValueError("Kein gemergter Pull Request für den aktuellen Commit.")
    git(ort, "fetch", "origin", "main")
    git(ort, "merge-base", "--is-ancestor", kopf, "refs/remotes/origin/main")
    ref = "refs/heads/" + branch
    remote = git(ort, "ls-remote", "--heads", "origin", ref)
    if remote and remote.split() != [kopf, ref]:
        raise ValueError("Der veröffentlichte Zweig hat sich geändert.")
    if tisch(name) != (ort, f):
        raise ValueError("Arbeitsbaum hat sich während der Prüfung geändert.")
    git(ort, "switch", "--no-overwrite-ignore", "--detach", "refs/remotes/origin/main")
    if remote:
        git(ort, "push", "origin", "--delete", ref)
    git(ort, "branch", "-d", branch)
    return branch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    befehle = parser.add_subparsers(dest="aktion", required=True)
    s = befehle.add_parser("stand", help="Lokaler Überblick ohne Netzabruf")
    s.add_argument("projekt", nargs="?", type=projekt)
    s.add_argument("--json", action="store_true")
    for wort in ("start", "fertig"):
        b = befehle.add_parser(wort)
        b.add_argument("projekt", type=projekt)
        b.add_argument("issue", type=int)
        if wort == "start":
            b.add_argument("kurz")
            b.add_argument("--typ", choices=TYPEN, default="feat")
            b.add_argument("--auch", type=int, nargs="+", default=[], metavar="NR",
                           help="Schnellspur: bis zu zwei weitere kleine Issues desselben Projekts")
    a = parser.parse_args()
    try:
        if a.aktion == "stand":
            daten = stand(a.projekt)
            if a.json:
                print(json.dumps(daten))
            else:
                for z in daten:
                    print("{arbeitsbaum} | {status} | {branch} | ungesichert {ungesichert} | ungepusht {ungepusht}"
                          .format(**{k: "?" if v is None else v for k, v in z.items()}))
        elif a.issue < 1:
            raise ValueError("Positive Issue-Nummer erforderlich.")
        elif a.aktion == "start":
            print("Gestartet", start(a.projekt, a.issue, a.kurz, a.typ, a.auch))
            if a.auch:
                print("Für den Pull Request:", closes(a.issue, a.auch))
        else:
            print("Abgeschlossen", fertig(a.projekt, a.issue))
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as e:
        grund = str(e) if type(e) is ValueError else "Git/GitHub nicht bereit. Stand und Merge prüfen."
        parser.exit(1, f"Stopp: {grund}\n")


if __name__ == "__main__":
    main()
