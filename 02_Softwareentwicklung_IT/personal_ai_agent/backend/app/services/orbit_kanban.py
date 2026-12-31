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


def _text(wert, laenge=160):
    return wert.strip()[:laenge] if isinstance(wert, str) else ""


def _dicts(liste):
    return [e for e in liste if isinstance(e, dict)] if isinstance(liste, list) else []


def projekte_lesen(board, karten):
    """Je Projekt: Aufgabe, Agent, letzter Schritt und Prüfstand (#867). Wartende zuerst, danach arbeitende.

    ``technik`` ist der eigene Auszug von OrbitDesk für Projekte, deren Inhalte geschützt sind. Er nennt nur den technischen Stand.
    """
    from app.services import pc_bridge_service as pc

    technik = board.get("technik") if isinstance(board.get("technik"), dict) else {}
    prs = _dicts(board.get("prs")) + _dicts(technik.get("prs"))
    plaetze = {}
    for quelle in (technik.get("belegungen"), board.get("belegungen")):
        for name, platz in (quelle.items() if isinstance(quelle, dict) else ()):
            if isinstance(platz, dict) and (platz.get("branch") or _schluessel(name) not in plaetze):
                plaetze[_schluessel(name)] = (str(name), platz)
    namen = {_schluessel(k["projekt"]): k["projekt"] for k in reversed(karten) if k["projekt"] != "Unbekannt"}
    projekte = []
    nummern = Counter(k.get("nummer") for k in karten)
    for kennung in namen.keys() | plaetze.keys():
        name, platz = plaetze.get(kennung, (namen.get(kennung), {}))
        eigene = [k for k in karten if _schluessel(k["projekt"]) == kennung]
        karte = next((k for k in eigene if k["nummer"] == platz.get("issue")), {})
        pr = next((p for p in prs if platz.get("branch") and p.get("branch") == platz["branch"]
                   and p.get("merge") != "gelandet"), None)
        stand = ((pr or {}).get("landung") or {}).get("stand")
        aktiv = platz.get("status") == "aktiv"
        # Nur die normale Belegung darf den kurzen Arbeitsordner nennen.
        normal = board.get("belegungen")
        baum = platz.get("worktree")
        sichtbar = (aktiv and karte.get("repository") and nummern[karte["nummer"]] == 1
                    and platz.get("branch") and isinstance(normal, dict)
                    and normal.get(name) is platz and isinstance(baum, str)
                    and re.fullmatch(r"wt-[A-Za-z0-9][A-Za-z0-9_-]{0,59}", baum))
        projekte.append({
            **({"worktree": baum} if sichtbar else {}),
            "projekt": namen.get(kennung, name), "nummer": karte.get("nummer"), "titel": karte.get("titel", ""),
            "url": karte.get("url", ""),
            "lage": "frei" if not platz else "unklar" if not aktiv else "wartet" if platz.get("art") == "wartet" else "arbeitet",
            "agent": pc._harness_anzeige(platz.get("harness")) if aktiv and platz.get("harness") else "",
            "schritt": _text(platz.get("text")) if aktiv else "",
            "zeit": _text(platz.get("wartet_seit") or platz.get("zeit"), 40) if aktiv else "",
            "pruefung": ", ".join(_text(s) for s in stand[:2]) if isinstance(stand, list) else "",
            "offen": len(eigene),
        })
    folge = {"wartet": 0, "arbeitet": 1, "unklar": 2, "frei": 3}
    return sorted(projekte, key=lambda p: (folge[p["lage"]], p["projekt"].lower()))


def limits_lesen(board):
    """Stand der Programme. ``None`` heißt: OrbitDesk liefert ihn (noch) nicht mit."""
    if not isinstance(board.get("kontingente"), list) or not board["kontingente"]:
        return None
    from app.services import pc_bridge_service as pc

    return [{"programm": pc._harness_anzeige(k.get("harness")), "zustand": _text(k.get("zustand"), 20).lower(),
             "prozent": k["prozent"] if type(k.get("prozent")) in (int, float) else None,
             "reset": _text(k.get("reset"), 40)}
            for k in _dicts(board["kontingente"])]


def hinweise_lesen():
    """Wartende Chats und Limits. ``None`` heißt „nicht lesbar“, das ist etwas anderes als „nichts offen“."""
    from app.services import orbitdesk_mcp as omcp
    from app.services import pc_bridge_service as pc

    try:
        daten = omcp.hinweise_abfragen()
    except omcp.OrbitDeskMCPFehler:
        return None
    # Pull Requests stehen schon beim Projekt, reine Fertig-Meldungen (Stufe 0) sind keine offene Frage.
    hinweise = [{"art": h["art"], "text": _text(h.get("text"), 300)} for h in _dicts(daten.get("hinweise"))
                if h.get("art") in ("chat", "limit", "limit_nah", "messung") and h.get("stufe")
                and _text(h.get("text")) and not pc._thema_ist_sensibel(h.get("text"))]
    if not hinweise and daten.get("fehler"):
        return None
    return hinweise


def board_lesen():
    import json
    import os
    from datetime import datetime, timezone

    import httpx

    from app.services import pc_bridge_service as pc
    from app.services.orbitdesk_mcp import HTTP_GRUND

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
        projekte = [p for p in projekte_lesen(board, sichtbar) if not pc._thema_ist_sensibel(p["projekt"])]
        return {"status": "veraltet" if alt else "ok", "karten": sichtbar, "verlauf": verlauf, "projekte": projekte,
                "limits": limits_lesen(board), "hinweise": hinweise_lesen(),
                "abruf": datetime.now(timezone.utc).isoformat()}
    except httpx.RequestError:
        return {"status": "offline"}
    except httpx.HTTPStatusError as e:
        return {"status": HTTP_GRUND.get(e.response.status_code, ("fehler",))[0]}
    except (ValueError, AttributeError, KeyError, IndexError, TypeError):
        return {"status": "fehler"}
