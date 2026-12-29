"""Orbis Chronik: das fortlaufende Log im Chat (#715).

Aus dem Kurzbericht entstehen Ereignisse mit Uhrzeit: gestartet, wartet auf dich, hakt, arbeitet weiter, gelandet. Dazu kommt der Weg
jedes Pull Requests bis zum Aufräumen (#866), dazu neue Issues und eine geänderte Reihenfolge (#881). Außer Titeln stehen alle Sätze hier fest, nie kommt Text aus einem Chat hinein. Sie bleiben wie das
Gespräch mit Orbi nach einem Neustart erhalten. Alles liegt nur in `orbi-chronik.json` im Datenordner. Nicht gespeichert werden
Gespräche, die die Datenschutzprüfung sperrt, und Antworten, die Chat-Inhalte tragen können (`nur_lokal`).
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import branch_aufraeumen, issue_thema, orbi_bericht, orbi_ueberblick, signale, sprach_agent
from .leitwarte_bindung import zuordnung

DATEI = "orbi-chronik.json"
EREIGNISSE, GESPRAECHE, HINWEISE, NEUE = 600, 100, 300, 30
PRS = 100
LIEGT = timedelta(minutes=15)      # so lange darf das Aufräumen nach dem Merge dauern
NUR_KURZ = "Diese Antwort stand nur bis zum Neustart im Chat."
RUHE = timedelta(minutes=10)      # dieselbe Meldung höchstens alle zehn Minuten
REIFE = timedelta(seconds=20)     # so lange kann ein Satz noch zurückgenommen werden
_sperre = threading.RLock()


def _pfad() -> Path:
    return signale.daten_ordner() / DATEI


def _lesen() -> dict[str, Any]:
    leer: dict[str, Any] = {"nr": 0, "lagen": {}, "ereignisse": [], "gespraeche": [], "hinweise": {}, "prs": {}, "prs_bekannt": 0,
                            "issue_max": 0, "folge": {}, "folge_neu": {}}
    try:
        roh = json.loads(_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return leer
    return {k: roh[k] if isinstance(roh, dict) and type(roh.get(k)) is type(v) else v for k, v in leer.items()}


def _schreiben(d: dict[str, Any]) -> None:
    d["ereignisse"] = sorted(d["ereignisse"], key=lambda e: str(e.get("zeit")))[-EREIGNISSE:]
    d["gespraeche"] = d["gespraeche"][-GESPRAECHE:]
    d["hinweise"] = dict(list(d["hinweise"].items())[-HINWEISE:])
    d["lagen"] = dict(list(d["lagen"].items())[-EREIGNISSE:])
    d["prs"] = dict(list(d["prs"].items())[-PRS:])
    signale._atomar_schreiben(_pfad(), json.dumps(d, ensure_ascii=False))


def _iso(zeit: datetime) -> str:
    return zeit.astimezone(timezone.utc).isoformat(timespec="seconds")


def _titel(titel: str) -> str:
    return titel.split(": ", 1)[1] if ": " in titel and " " not in titel.split(": ", 1)[0] else titel


def _pruefung(rot: list[dict[str, str]]) -> str:
    """Name der ersten gescheiterten Prüfung, wie man ihn vorliest."""
    name = re.sub(r",? *(Windows|Linux|Python [\d.]+)", "", str((rot[0] if rot else {}).get("name") or ""))
    return " ".join(re.sub(r"[()]", " ", name).split())


def _ablauf(d: dict[str, Any], board: dict[str, Any], jetzt: datetime, neu: Any) -> None:
    """#866: Pull Request, Prüfung, Nacharbeit, Landeerlaubnis und Aufräumen. Gemeldet wird nur ein belegter Wechsel."""
    board = orbi_ueberblick.mit_technik(board)
    hakt = {(z["projekt"], z["nummer"]) for z in (board.get("bericht") or {}).get("zeilen") or [] if z["lage"] == "hakt"}

    def teile(p: dict[str, Any]) -> tuple[str, int, str] | None:
        nr, projekt = re.search(r"-(\d+)$", str(p.get("branch") or "")), str(p.get("projekt") or "")
        return (projekt, int(nr[1]), f"{projekt} #{nr[1]}") if nr and orbi_bericht._offen(projekt) else None      # ohne Aufgabe, etwa Dependabot: still
    for p in board.get("prs") or []:
        if not (t := teile(p)):
            continue
        projekt, nr, wer = t
        k, ci, commit = str(p.get("nummer")), str(p.get("ci") or ""), str(p.get("pr_commit") or "")
        frei = ci == "gruen" and p.get("merge") == "bereit" and bool((p.get("landung") or {}).get("frei"))
        alt = d["prs"].get(k)
        war = alt or {"ci": "", "rot": False, "frei": ""}
        jetzt_so = dict(war, ci=ci or war["ci"], rot=war["rot"] and ci != "gruen" or ci == "rot", frei=commit if frei else war["frei"], ende="")
        d["prs"][k] = jetzt_so
        if not d["prs_bekannt"]:
            continue

        def sagen(art: str, was: str, text: str) -> None:
            neu(art, f"pr{k}{commit}{was}", text, jetzt, projekt=projekt)
        laeuft = ci == "laeuft" and war["ci"] != "laeuft"
        if alt is None:
            sagen("ablauf", "neu", f"{wer} hat einen Pull Request." + (" Die Prüfung läuft." if laeuft else ""))
        elif laeuft:
            sagen("ablauf", "laeuft", f"{wer}: Nachgearbeitet, die Prüfung läuft erneut." if war["rot"] else
                  f"{wer}: Die Prüfung läuft noch einmal." if war["ci"] == "gruen" else f"{wer}: Die Prüfung läuft.")
        if ci == "rot" and war["ci"] != "rot" and (projekt, nr) not in hakt:      # sonst sagt es schon „hakt“
            name = _pruefung(p.get("rot") or [])
            sagen("ablauf rot", "rot", f"{wer}: Prüfung fehlgeschlagen{', ' + name if name else ''}. Es geht zurück in die Nacharbeit.")
        gruen, darf = ci == "gruen" and war["ci"] != "gruen", frei and war["frei"] != commit
        if gruen or darf:
            sagen("ablauf gut", "gruen" + "frei" * darf, f"{wer}: " + (
                "Alle Prüfungen bestanden, Landeerlaubnis erteilt." if gruen and darf else "Landeerlaubnis erteilt." if darf else "Alle Prüfungen bestanden."))
    selbst = branch_aufraeumen.loeschungen(jetzt)
    for g in selbst:      # #861: Was OrbitDesk selbst gelöscht hat, je Branch ein Satz
        if g["fertig"] and orbi_bericht._offen(g["projekt"]):
            wo = " und ".join(t for o, t in (("PC", "auf dem PC"), ("GitHub", "auf GitHub")) if o in g["orte"])
            neu("ablauf gut", f"branchweg{g['branch']}{g['beginn']}", f"{g['projekt']} #{g['branch'].rpartition('-')[2]}: OrbitDesk hat den fertigen Branch "
                f"{wo} gelöscht. Seine Arbeit ist in main.", g["zeit"], einmal=True, projekt=g["projekt"])
    for p in board.get("gelandet") or []:
        war = d["prs"].get(str(p.get("nummer")))
        if war and p.get("aufzuraeumen") is False and any(g["branch"] == p.get("branch") for g in selbst):
            war["ende"] = "ok"      # der Satz oben genügt
        if not war or war.get("ende") == "ok" or p.get("aufzuraeumen") is None or not (t := teile(p)):
            continue
        gemergt, k = orbi_bericht._zeit(p.get("gemergt")) or jetzt, f"pr{p['nummer']}"
        if not p["aufzuraeumen"]:
            war["ende"] = "ok"
            neu("ablauf gut", k + "sauber", f"{t[2]}: Aufgeräumt, der Branch ist weg. Der Arbeitsordner bleibt für die nächste Aufgabe.", jetzt, projekt=t[0])
        elif war.get("ende") != "liegt" and jetzt - gemergt > LIEGT:
            war["ende"] = "liegt"
            neu("ablauf", k + "liegt", f"{t[2]}: Noch nicht aufgeräumt, der Branch liegt noch auf dem PC." + (f" {p['liegt_grund']}" if p.get("liegt_grund") else ""), jetzt, projekt=t[0])
    if board.get("prs") or board.get("gelandet"):
        d["prs_bekannt"] = 1


def _verschoben(alt: list[int], neu: list[int]) -> int | None:
    """Die eine Aufgabe, deren neuer Platz den Unterschied erklärt. Beim Tausch von Nachbarn ist es die vorgezogene."""
    return next((n for n in neu if [x for x in alt if x != n] == [x for x in neu if x != n]), None)


def _warteschlange(d: dict[str, Any], board: dict[str, Any], jetzt: datetime, neu: Any) -> None:
    """#881: Neue Issues und eine geänderte Reihenfolge in „Was noch kommt“."""
    if any(str(f).startswith("issues") for f in board.get("fehler") or []):
        return
    lokal, titel, frisch = issue_thema.laden(), {}, {}
    issues = [i for i in board.get("issues") or [] if type(i.get("nummer")) is int]
    for i in sorted(issues, key=lambda i: i["nummer"]):
        projekt = zuordnung(i, lokal)[0]
        if not projekt or not orbi_bericht._offen(projekt):
            continue
        titel[i["nummer"]] = str(i.get("titel") or "").split(": ", 1)[-1].rstrip(".")
        if d["issue_max"] and i["nummer"] > d["issue_max"]:
            frisch.setdefault(projekt, []).append(i)
    for projekt, liste in frisch.items():
        nummern = [i["nummer"] for i in liste]
        zeit = orbi_bericht._zeit(liste[-1].get("erstellt")) or jetzt
        namen = "; ".join(f"#{n} {titel[n]}" for n in nummern[:3]) + (f" und {len(nummern) - 3} weitere" if len(nummern) > 3 else "")
        neu("ablauf", f"issue{nummern[-1]}", f"{projekt}: {'Neues Issue' if len(nummern) == 1 else f'{len(nummern)} neue Issues'}, {namen}.",
            min(zeit, jetzt), einmal=True, projekt=projekt)
    d["issue_max"] = max([d["issue_max"], *(i["nummer"] for i in issues)])
    for projekt, liste in (board.get("reihenfolge") or {}).items():
        alt = d["folge"].get(projekt)
        if not orbi_bericht._offen(projekt):
            continue
        vorher, jetzt_so = [n for n in alt or [] if n in liste], [n for n in liste if n in (alt or [])]
        if alt is None or vorher == jetzt_so:      # Zugänge und Abgänge ordnen nichts um
            d["folge"][projekt] = list(liste)
            d["folge_neu"].pop(projekt, None)
            continue
        wartet = d["folge_neu"].get(projekt) or {}
        if wartet.get("liste") != jetzt_so:      # noch in Bewegung: erst melden, wenn die Liste kurz ruht
            d["folge_neu"][projekt] = {"liste": jetzt_so, "seit": _iso(jetzt)}
            continue
        seit = orbi_bericht._zeit(wartet.get("seit")) or jetzt
        if jetzt - seit < REIFE:
            continue
        n = _verschoben(vorher, jetzt_so)
        text = (f"#{n} {titel.get(n, '')}".strip() + f", jetzt Platz {liste.index(n) + 1}" if n else
                "neu sortiert, zuerst " + ", ".join(f"#{x}" for x in liste[:3]))
        neu("ablauf", f"folge{projekt}{_iso(seit)}", f"{projekt}: Reihenfolge geändert, {text}.", seit, projekt=projekt)
        d["folge"][projekt] = list(liste)
        d["folge_neu"].pop(projekt, None)


def fortschreiben(board: dict[str, Any], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Vergleicht den Kurzbericht mit dem letzten Stand, hält Neues fest und liefert die jüngsten Ereignisse."""
    jetzt = jetzt or datetime.now(timezone.utc)
    bericht = board.get("bericht") or {}
    with _sperre:
        d = _lesen()
        erstmals = not d["lagen"] and not d["ereignisse"]
        vorher = json.dumps(d, sort_keys=True)
        letzte = {e.get("kennung"): orbi_bericht._zeit(e.get("zeit")) for e in d["ereignisse"]}

        def neu(art: str, kennung: str, text: str, zeit: datetime, einmal: bool = False, projekt: str = "") -> None:
            alt = letzte.get(kennung)
            if alt and (einmal or zeit - alt < RUHE):
                return
            d["nr"] += 1
            letzte[kennung] = zeit
            d["ereignisse"].append(dict(nr=d["nr"], art=art, kennung=kennung, text=text, zeit=_iso(zeit), **({"projekt": projekt} if projekt else {})))

        for z in bericht.get("zeilen") or []:
            k, lage = f"{z['projekt']}#{z['nummer']}", z["lage"]
            war = d["lagen"].get(k)
            if war == lage or (war and lage == "still"):      # ein fehlendes Signal ist kein Ereignis
                continue
            d["lagen"][k] = "bekannt" if erstmals and lage == "still" else lage
            wer = z["projekt"] + (f" #{z['nummer']}" if z["nummer"] else "")
            if lage == "wartet":
                neu("wartet", k + "wartet", f"{wer} wartet auf dich. {z['satz']}", jetzt)
            elif lage == "hakt":
                neu("hakt", k + "hakt", f"{wer} hakt. {z['satz']}", jetzt)
            elif war in ("wartet", "hakt"):
                neu("weiter", k + "weiter", f"{wer} arbeitet weiter.", jetzt)
            elif lage == "arbeitet" and war in (None, "still") and z["nummer"] and not erstmals:
                neu("start", k + "start", f"{wer} ist gestartet: {z['thema']}.", jetzt)
        for p in orbi_bericht.gelandete(board, jetzt):
            neu("gelandet", f"gelandet{p.get('gemergt')}{p.get('titel')}", f"Gelandet, {p.get('projekt')}: {_titel(str(p.get('titel') or ''))}",
                orbi_bericht._zeit(p.get("gemergt")) or jetzt, einmal=True)
        _ablauf(d, board, jetzt, neu)
        _warteschlange(d, board, jetzt, neu)
        if json.dumps(d, sort_keys=True) != vorher:
            _schreiben(d)
        return sorted(d["ereignisse"], key=lambda e: e["nr"])[-NEUE:]


def melden(art: str, kennung: str, text: str, projekt: str = "", jetzt: datetime | None = None) -> dict[str, Any]:
    """#857: Hält ein Ergebnis fest, das nicht aus dem Stand kommt, etwa ein angelegtes oder gescheitertes Issue."""
    with _sperre:
        d = _lesen()
        if schon := next((e for e in reversed(d["ereignisse"]) if (e.get("kennung"), e.get("text")) == (kennung, text)), None):
            return schon      # nach einem Neustart nachgeholt
        d["nr"] += 1
        ereignis = dict(nr=d["nr"], art=art, kennung=kennung, text=text, zeit=_iso(jetzt or datetime.now(timezone.utc)), **({"projekt": projekt} if projekt else {}))
        d["ereignisse"].append(ereignis)
        _schreiben(d)
        return ereignis


def gespraeche(verlauf: list[dict[str, Any]], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Sichert fertige Wechsel der Sitzung und liefert die früheren, die nicht mehr in der Sitzung stehen."""
    jetzt = jetzt or datetime.now(timezone.utc)
    with _sperre:
        d = _lesen()
        da, neu = {g.get("id") for g in d["gespraeche"]}, False
        for e in verlauf:
            zeit = orbi_bericht._zeit(e.get("zeit"))
            if not e.get("id") or e["id"] in da or not e.get("fertig") or not e.get("antwort") or zeit is None or jetzt - zeit < REIFE or e.get("nicht_fern"):
                continue
            frage, antwort = str(e.get("aeusserung") or ""), str(e["antwort"])      # `nur_lokal` kann Chat-Inhalte tragen
            try:
                if sprach_agent.stt_blockiert_grund(text=f"{frage} {antwort}"):
                    continue
            except Exception:  # noqa: BLE001 - nicht prüfbar heißt: nicht speichern
                continue
            d["gespraeche"].append(dict(id=e["id"], aeusserung=frage, antwort=NUR_KURZ if e.get("nur_lokal") else antwort, zeit=str(e["zeit"])))
            neu = True
        if neu:
            _schreiben(d)
        offen = {e.get("id") for e in verlauf}
        return [g for g in d["gespraeche"] if g.get("id") not in offen]


def sitzung_sichern() -> None:
    """Läuft mit jedem Stand der Leitwarte mit, damit auch der letzte Satz vor einem Neustart erhalten bleibt."""
    from . import orbi_sitzung
    gespraeche([dict(e) for e in list(orbi_sitzung.sitzung().verlauf)])


def hinweise_datieren(hinweise: list[dict[str, Any]], jetzt: datetime | None = None) -> list[dict[str, Any]]:
    """Jeder Hinweis behält die Uhrzeit, zu der er zuerst da war. Gespeichert wird nur seine Kennung, nicht der Text."""
    jetzt = jetzt or datetime.now(timezone.utc)
    with _sperre:
        d = _lesen()
        neu = [h for h in hinweise if h.get("kennung") and h["kennung"] not in d["hinweise"]]
        for h in neu:
            d["hinweise"][h["kennung"]] = _iso(jetzt)
        if neu:
            _schreiben(d)
        return [dict(h, zeit=d["hinweise"].get(h.get("kennung"), _iso(jetzt))) for h in hinweise]


def alle() -> list[dict[str, Any]]:
    with _sperre:
        return _lesen()["ereignisse"]


def text(stunden: int, jetzt: datetime | None = None) -> str:
    """Die Ereignisse der letzten Stunden als Grundlage für Rückfragen an Orbi."""
    ab = (jetzt or datetime.now(timezone.utc)) - timedelta(hours=stunden)
    zeilen = [f"{z.astimezone():%d.%m. %H:%M} {e['text']}" for e in alle() if (z := orbi_bericht._zeit(e.get("zeit"))) and z >= ab]
    return "\n".join(["Log der letzten Ereignisse:", *zeilen[-60:]]) if zeilen else ""
