"""Lesemodell für mobile Karten aus dem freigegebenen orbitdesk_board."""
from collections import Counter
import re


def _repo(url, art, nummer):
    if not isinstance(url, str):
        return ""
    match = re.fullmatch(
        r"https://github\.com/([a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+)/" + art + r"/([1-9][0-9]*)", url
    )
    if not match or match[2] != str(nummer) or match[1].split("/")[1] in (".", ".."):
        return ""
    return match[1].lower()


def _schluessel(projekt):
    """Labels schreiben personal_ai_agent, Branches personal-ai-agent: beides ist dasselbe Projekt."""
    return str(projekt or "").strip().lower().replace("_", "-")


def _label_projekte(issue):
    return {wert[8:].strip() for wert in issue.get("labels") or []
            if isinstance(wert, str) and wert.startswith("projekt:") and wert[8:].strip()}


def _projekt(issue, karten, eindeutig):
    ziele = _label_projekte(issue)
    if len(ziele) == 1:
        return ziele.pop()
    if not ziele and eindeutig:
        return karten.get(str(issue["nummer"]), {}).get("projekt") or "Unbekannt"
    return "Unbekannt"


def _zweig_passt(eintrag, projekt, nummer):
    zweig = eintrag.get("branch") or ""
    return (_schluessel(eintrag.get("projekt")) == _schluessel(projekt) and isinstance(zweig, str)
            and zweig.endswith(f"-{nummer}"))


def _status(board, projekt, nummer, repo, eindeutig):
    if not repo or projekt == "Unbekannt":
        return "Offen"
    # Gemergte Branches: Ihr Arbeitsbaum kann noch auf dem PC liegen, gearbeitet wird dort nicht mehr.
    gelandet = {pr.get("branch") for pr in board.get("gelandet") or []
                if isinstance(pr, dict) and _repo(pr.get("url"), "pull", pr.get("nummer")) == repo}
    for pr in board.get("prs") or []:
        if (_repo(pr.get("url"), "pull", pr.get("nummer")) == repo
                and _zweig_passt(pr, projekt, nummer)):
            if pr.get("merge") != "gelandet":
                return "In Prüfung"
            gelandet.add(pr["branch"])    # alte PR-Liste: liegt schon in main, wartet nicht mehr
    # Arbeitsbäume enthalten keine Repository-URL. Bei Kollisionen nie raten.
    if eindeutig and any(_zweig_passt(w, projekt, nummer) and w["branch"] not in gelandet
                         for w in board.get("worktrees") or []):
        return "In Arbeit"
    return "Offen"


def karten_lesen(board):
    """Nur Anzeigefelder übernehmen. Fehlende Daten von einer leeren Liste unterscheiden."""
    issues = board.get("issues")
    if not isinstance(issues, list) or not all(isinstance(i, dict) for i in issues):
        raise ValueError("Keine gültige Ticketliste")
    stand = board.get("issue_stand") or {}
    if stand.get("verfuegbar") is False and not issues:
        raise ValueError("Ticketliste nicht verfügbar")
    anzahl = Counter(str(i.get("nummer")) for i in issues)
    karten = []
    for issue in issues:
        nummer = issue.get("nummer")
        if type(nummer) is not int or nummer < 1:
            raise ValueError("Ungültige Ticketnummer")
        repo = _repo(issue.get("url"), "issues", nummer)
        eindeutig = bool(repo) and anzahl[str(nummer)] == 1
        projekt = _projekt(issue, stand.get("karten") or {}, eindeutig)
        karten.append({
            "projekt": projekt, "repository": repo, "nummer": nummer,
            "titel": str(issue.get("titel") or ""), "url": issue["url"] if repo else "",
            "status": _status(board, projekt, nummer, repo, eindeutig),
        })
    return karten


def verlauf_lesen(board):
    """Zuletzt fertige Arbeiten, neueste zuerst. Genannt wird die Issue-Nummer aus dem Branch."""
    verlauf = []
    for pr in board.get("gelandet") or []:
        if not isinstance(pr, dict) or not _repo(pr.get("url"), "pull", pr.get("nummer")):
            continue
        nummer = re.search(r"-([1-9][0-9]*)$", str(pr.get("branch") or ""))
        verlauf.append({
            "projekt": str(pr.get("projekt") or "Unbekannt"), "nummer": int(nummer[1]) if nummer else None,
            "titel": str(pr.get("titel") or ""), "zeit": str(pr.get("gemergt") or ""), "url": pr["url"],
        })
    return sorted(verlauf, key=lambda e: e["zeit"], reverse=True)


def board_lesen():
    import json
    import os
    from datetime import datetime, timezone

    import httpx

    from app.services import pc_bridge_service as pc

    basis = os.environ.get("ORBITDESK_PC_URL", "").strip().rstrip("/")
    if not basis or not os.environ.get("ORBITDESK_PC_TOKEN", "").strip():
        return {"status": "einrichten"}
    if not pc._ist_lokale_pc_url(basis):
        return {"status": "gesperrt"}
    anfrage = {
        "jsonrpc": "2.0", "id": "kanban", "method": "tools/call",
        "params": {"name": "orbitdesk_board", "arguments": {}},
    }
    try:
        antwort = pc._http_aufruf("POST", basis + "/api/mcp", anfrage)
        if antwort.get("id") != "kanban" or "error" in antwort:
            return {"status": "fehler"}
        result = antwort["result"]
        if result.get("isError"):
            return {"status": "fehler"}
        board = json.loads(result["content"][0]["text"])
        karten = karten_lesen(board)
        # Ein sensibles Label genügt: Mehrere Projekte ergeben sonst nur „Unbekannt“.
        sichtbar = [k for i, k in zip(board["issues"], karten)
                    if not any(pc._thema_ist_sensibel(p) for p in _label_projekte(i) | {k["projekt"]})]
        alt = bool(board.get("fehler") or board.get("stand_alter_s", 0) > 60
                   or (board.get("issue_stand") or {}).get("verfuegbar") is False)
        verlauf = [e for e in verlauf_lesen(board) if not pc._thema_ist_sensibel(e["projekt"])]
        return {"status": "veraltet" if alt else "ok", "karten": sichtbar, "verlauf": verlauf,
                "abruf": datetime.now(timezone.utc).isoformat()}
    except httpx.RequestError:
        return {"status": "offline"}
    except (httpx.HTTPStatusError, ValueError, AttributeError, KeyError, IndexError, TypeError):
        return {"status": "fehler"}
