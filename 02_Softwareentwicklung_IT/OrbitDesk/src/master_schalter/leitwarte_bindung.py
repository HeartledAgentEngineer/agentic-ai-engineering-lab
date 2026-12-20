"""#282 · Belegung aus bestätigten, technischen Board-Daten. Keine Chat-Inhalte."""
from __future__ import annotations

import re
from typing import Any


def projekt(name: str) -> str:
    name = str(name or "").strip().lower()
    return "personal-ai-agent" if name == "personal-ai" else name


def etikett(issue: dict) -> str:
    projekte = {projekt(s.split(":", 1)[1]) for s in issue.get("labels") or []
                if isinstance(s, str) and s.lower().startswith("projekt:")}
    return next(iter(projekte)) if len(projekte) == 1 else ""


def belegungen(board: dict) -> dict[str, dict[str, Any]]:
    """Ein Arbeitszweig reserviert das Projekt. Nur eine eindeutige Sitzung liefert Farbe."""
    zweige = [w for w in board.get("worktrees") or [] if w.get("branch") not in
              (None, "", "main", "detached") and w.get("projekt")]
    aktiv = board.get("aktivitaet") or []
    prs = board.get("prs") or []
    result = {}
    for thema in sorted({projekt(w["projekt"]) for w in zweige}):
        baeume = [w for w in zweige if projekt(w["projekt"]) == thema]
        w = baeume[0] if len(baeume) == 1 else {}
        name, branch = w.get("name", ""), w.get("branch", "")
        suffix = re.search(r"-(\d+)$", branch)
        issue = next((i for i in board.get("issues") or []
                      if suffix and i.get("nummer") == int(suffix[1]) and etikett(i) == thema), None)
        treffer = [p for p in prs if branch and p.get("branch") == branch
                   and projekt(p.get("projekt")) == thema]
        kandidaten = [a for a in aktiv if projekt(a.get("thema")) == thema
                      and a.get("bestaetigt", True) and a.get("harness")]
        veraltet = (board.get("stand_alter_s") or 0) > 60
        helfer = [{k: a.get(k, "") for k in ("harness", "art", "zeit", "text", "wartet_seit")}
                  for a in kandidaten if a.get("worker") and issue and not veraltet
                  and (not a.get("worktree") or a.get("worktree") == name)]
        kandidaten = [a for a in kandidaten if not a.get("worker")]
        exakt = [a for a in kandidaten if name and a.get("worktree") == name]
        # Hauptordner-Chats nur bei genau einem Projektlauf und einer eindeutigen Issue-Bindung.
        passend = exakt or [a for a in kandidaten if not a.get("worktree") and issue]
        konflikt = len(baeume) != 1 or len(passend) > 1 or len(treffer) > 1
        a = passend[0] if len(passend) == 1 and not konflikt and name else {}
        result[thema] = dict(worktree=name, branch=branch, issue=issue["nummer"] if issue else None,
                             pr=treffer[0].get("nummer") if len(treffer) == 1 else None,
                             status="mehrdeutig" if konflikt else "veraltet" if veraltet else "aktiv" if a else "unbekannt",
                             worker=helfer, harness="" if veraltet else a.get("harness", ""), art=a.get("art", ""), zeit=a.get("zeit", ""),
                             text=a.get("text", ""), thema=thema, wartet_seit=a.get("wartet_seit", ""))
    return result


def startsperre(thema: str) -> str:
    """Vor dem Versand nach „ja“ Git erneut lesen, unabhängig vom Board-Zwischenspeicher."""
    from . import folgestart, leitwarte_daten

    try:
        if projekt(thema) in folgestart.status():
            return "Folgeauftrag vorgemerkt. Kein zweiter Start."
        baeume = leitwarte_daten.worktrees_lesen(leitwarte_daten.repo_wurzel())
        if not baeume:
            return "Arbeitsbaum nicht prüfbar. Kein Start."
        if projekt(thema) in belegungen({"worktrees": baeume}):
            return f"{thema} ist inzwischen belegt. Kein zweiter Start."
    except Exception:  # Git-Fehler, Timeout oder fehlendes Repo: keine Pfade an den Browser geben.
        return "Arbeitsbaum nicht prüfbar. Kein Start."
    return ""
