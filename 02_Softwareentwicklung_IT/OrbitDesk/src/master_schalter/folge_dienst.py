"""Ein Folgeauftrag pro lokal belegter Prüfung. Kein Versand aus einem HTTP-Lesezugriff."""
from __future__ import annotations

import argparse
import json
import re
import threading
from pathlib import Path

from . import anzeige, besitz, chat_inspektor, chat_nachricht, folgestart as fs, leitwarte_aktivitaet
from . import leitwarte_bindung as bindung, leitwarte_daten as ld, paare


def mergebeleg(repo, r, run=ld._ausfuehren):
    nummer = str(r["pr"])
    felder = "number,state,headRefOid,headRefName,baseRefName,mergeCommit,isCrossRepository,closingIssuesReferences"
    pr = json.loads(run(["gh", "pr", "view", nummer, "--json", felder], repo))
    if pr["state"] != "MERGED":
        raise fs.Warten("Wartet auf Merge")
    branch = pr["headRefName"]
    merge = (pr.get("mergeCommit") or {}).get("oid", "")
    if (pr["number"] != r["pr"] or pr["headRefOid"] != r["stand"] or pr["isCrossRepository"] is not False
            or pr["baseRefName"] != "main" or not re.fullmatch("[0-9a-f]{40}", merge)
            or not branch.endswith(f"-{r['issue']}") or bindung.projekt(ld.projekt_aus_branch(branch)) != r["projekt"]
            or [i["number"] for i in pr["closingIssuesReferences"]] != [r["issue"]]):
        raise fs.Warten("Merge passt nicht zum Prüfbeleg")
    checks = json.loads(run(["gh", "pr", "checks", nummer, "--required", "--json", "state"], repo))
    if not checks or any(c.get("state") != "SUCCESS" for c in checks):
        raise fs.Warten("Pflichtprüfungen nicht bestätigt")
    return branch, merge


def abraeumen(repo: Path, wt: Path, r: dict, branch: str, merge: str, run=ld._ausfuehren):
    """Nur den stehenden, sauberen Arbeitsbaum lösen. Nie reset, löschen oder überschreiben."""
    def git(*args, cwd=wt):
        return run(["git", *args], cwd).strip()

    if (wt.name != "wt-" + r["projekt"] or wt.resolve() == repo.resolve()
            or Path(git("rev-parse", "--show-toplevel")).resolve() != wt.resolve()
            or git("rev-parse", "--path-format=absolute", "--git-common-dir") !=
            git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=repo)):
        raise fs.Warten("Arbeitskopie nicht eindeutig")
    def sauber():
        if git("status", "--porcelain", "--untracked-files=all"):
            raise fs.Warten("Offene Änderungen oder Konflikte")
        gitdir = Path(git("rev-parse", "--absolute-git-dir"))
        if any((gitdir / name).exists() for name in
               ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "BISECT_LOG")):
            raise fs.Warten("Git-Vorgang noch offen")
    sauber()
    git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main", cwd=repo)
    main = git("rev-parse", "origin/main")
    git("merge-base", "--is-ancestor", merge, main)
    akt = git("branch", "--show-current")
    kopf = git("rev-parse", "HEAD")
    if akt:
        if akt != branch or kopf != r["stand"]:
            raise fs.Warten("Arbeitskopie inzwischen anders belegt")
    else:
        git("merge-base", "--is-ancestor", kopf, main)
    if akt or kopf != main:
        sauber()
        git("switch", "--no-overwrite-ignore", "--detach", main)
    sauber()
    if git("branch", "--show-current") or git("rev-parse", "HEAD") != main:
        raise fs.Warten("Arbeitskopie nicht auf Hauptstand")
    return main


def _bindung(repo, thema):
    if not anzeige.automatik_an() or chat_inspektor.ist_sensibles_thema(thema):
        raise fs.Warten("Automatik nicht freigegeben")
    paar = [p for p in paare.aktive() if p.thema == thema]
    if len(paar) != 1:
        raise fs.Warten("Projekt-Automatik nicht freigegeben")
    marke = besitz.lesen(besitz.pfad(repo, paar[0].laufend))
    agent = besitz.besitzer(marke)
    if not marke or agent not in ("codex", "claude", "agy", "hermes"):
        raise fs.Warten("Zuständigkeit nicht bestätigt")
    ziel = chat_inspektor.gebundene_sitzung(thema, harness=agent)
    if not ziel or ziel[0] != agent:
        raise fs.Warten("Zielchat nicht eindeutig")
    return ziel


def _bereit(ziel, thema):
    st = chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=thema)
    if st.get("aktiv") or st.get("status") != "bereit":
        raise fs.Warten("Zielchat noch nicht bereit")


def _stand(repo, r):
    thema = r["projekt"]
    ziel = _bindung(repo, thema)
    baeume = ld.worktrees_lesen(repo)
    aktiv = leitwarte_aktivitaet.worktree_zuordnen(leitwarte_aktivitaet.aktivitaeten(), {w["name"] for w in baeume})
    if r["phase"] == "quittiert":
        if fs.bindungsbeleg(ziel) != r["empfang"]:
            raise fs.Warten("Chatbindung geändert · Arbeitsbeginn unbestätigt")
        if not chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=thema).get("aktiv"):
            raise fs.Warten("Quittiert · wartet auf Arbeitsbeginn")
        aktiv = [a for a in aktiv if chat_inspektor._HARNESS_KANONISCH.get(a["harness"].lower()) == ziel[0]]
        return dict(worktrees=baeume, aktivitaet=aktiv,
                    issues=[dict(nummer=r["ziel"], labels=["projekt:" + thema])])
    branch, merge = mergebeleg(repo, r)
    if any(a["thema"] == thema for a in aktiv):
        raise fs.Warten("Arbeitsphase noch aktiv")
    _bereit(ziel, thema)
    wt = Path.home() / ".cisim" / ("wt-" + thema)
    if any(bindung.projekt(w["projekt"]) == thema and w["name"] != wt.name for w in baeume):
        raise fs.Warten("Mehrere Arbeitskopien")
    issues = json.loads(ld._ausfuehren(["gh", "issue", "list", "--state", "open", "--label", "projekt:" + thema,
                                       "--limit", "500", "--json", "number,labels"], repo))
    if len(issues) >= 500 or any(i["number"] == r["issue"] for i in issues):
        raise fs.Warten("Issue-Liste nicht abgeschlossen")
    r["hauptstand"] = abraeumen(repo, wt, r, branch, merge)
    r["bindung"] = ziel
    return dict(worktrees=ld.worktrees_lesen(repo), aktivitaet=aktiv,
                issues=[dict(nummer=i["number"], labels=[l["name"] for l in i["labels"]]) for i in issues],
                gelandet=[dict(nummer=r["pr"], projekt=thema, branch=branch)])


def _senden(repo, r, nr):
    thema = r["projekt"]
    ziel = _bindung(repo, thema)
    if ziel != r["bindung"]:
        return False
    _bereit(ziel, thema)
    wt = Path.home() / ".cisim" / ("wt-" + thema)
    if (ld._ausfuehren(["git", "status", "--porcelain"], wt).strip()
            or ld._ausfuehren(["git", "branch", "--show-current"], wt).strip()
            or ld._ausfuehren(["git", "rev-parse", "HEAD"], wt).strip() != r["hauptstand"]):
        return False
    text = (f"OrbitDesk Folgeauftrag nach PR #{r['pr']}. Prüfe die Zuständigkeit für {thema} und Issue #{nr}. "
            f"Quittiere bei gültiger Bindung im OrbitDesk-Paket mit "
            f"python -m master_schalter.folge_dienst quittieren {thema} {r['pr']} {nr}. "
            f"Nur bei erfolgreicher Quittung Issue #{nr} gemäß AGENTS.md im bestehenden wt-{thema} bearbeiten. "
            f"Der Branch muss mit -{nr} enden. Bei Konflikten stoppen. Keine zweite Arbeitskopie.")
    versand = chat_nachricht.senden(*ziel, thema, text, hintergrund=True, als_user=ziel[0] == "agy")
    return versand.status if versand.ok else "fehler"


def beobachten(stop: threading.Event):
    """Eigener Takt im Webprozess. Ohne explizite Freigabe kein GitHub- oder Agentenaufruf."""
    while not stop.wait(30):
        try:
            if not fs.status():
                continue
            repo = ld.repo_wurzel()
            if ld._ausfuehren(["git", "branch", "--show-current"], repo).strip() != "main":
                continue
            fs.takt(lambda r: _stand(repo, r), lambda r, nr: _senden(repo, r, nr))
        except Exception:
            continue  # Keine privaten Fehlertexte und keine Wiederholung reservierter Sendungen.


def main():
    parser = argparse.ArgumentParser(description="Lokaler OrbitDesk-Folgestart")
    sub = parser.add_subparsers(dest="aktion", required=True)
    for name in ("vormerken", "quittieren"):
        p = sub.add_parser(name)
        p.add_argument("projekt")
        p.add_argument("pr", type=int)
        if name == "quittieren":
            p.add_argument("ziel", type=int)
        else:
            p.add_argument("issue", type=int)
            p.add_argument("--stand", required=True)
            p.add_argument("--autoren", nargs="+", required=True)
            p.add_argument("--pruefer", required=True)
            p.add_argument("--urteil", choices=["FREI"], required=True)
            p.add_argument("--erlaubt", type=int, nargs="+", required=True)
    args = vars(parser.parse_args())
    args["projekt"] = bindung.projekt(args["projekt"])
    fn = fs.quittieren if args.pop("aktion") == "quittieren" else fs.vormerken
    try:
        if fn is fs.quittieren:
            args["empfang"] = _bindung(ld.repo_wurzel(), args["projekt"])
        ok = fn(**args)
    except (ValueError, fs.Warten):
        ok = False
    print("Bestätigt" if ok else "Nicht übernommen")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
