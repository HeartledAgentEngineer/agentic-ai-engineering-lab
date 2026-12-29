"""Was für einen Pull Request wirklich belegt ist (#559): Prüfungen auf GitHub und die Abnahme an einem echten Gerät, getrennt.

Ein grüner Haken kann heißen, dass die Tests des Projekts übersprungen wurden. Sammelprüfungen („… ok“) und fremde Workflows zählen deshalb nicht als
Test. Abnahmen stehen nur lokal in `abnahmen.json`: Projekt, Commit, Prüftyp, Ergebnis, Zeit. Kein freier Text, keine Gerätekennung.
Das hier ist Anzeige. Ob gemergt werden darf, entscheidet weiter der Branchschutz auf GitHub.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from datetime import datetime, timezone
from typing import Any, Callable

from . import leitwarte_bindung as bindung, signale

DATEI = "abnahmen.json"
TYPEN = {"pc": "am PC", "tablet": "am Tablet", "handy": "am Handy", "browser": "im Browser"}
HOECHSTENS = 200
_sperre = threading.Lock()


def _schluessel(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _gehoert(workflow: Any, ziel: str) -> bool:
    """Der Prüflauf darf auch anders heißen als das Projekt: `document_automation` gehört zu `docauto`."""
    erstes = (str(workflow or "").split() or [""])[0].replace("_", "-")
    return _schluessel(workflow).startswith(ziel) or _schluessel(bindung.projekt(erstes)) == ziel


def juengste(rollup: Any) -> list[dict[str, Any]]:
    """#871: Je Prüfung nur der jüngste Lauf. GitHub lässt abgebrochene und wiederholte Läufe in der Liste stehen.

    Ein noch offener Lauf ist immer der jüngste. Bei gleicher Startzeit gewinnt der nicht bestandene.
    Ein nicht bestandener ohne Startzeit gilt als jüngster, weil niemand weiß, ob er überholt ist. Einträge ohne Namen bleiben alle.
    """
    laeufe: dict[Any, tuple[Any, dict[str, Any]]] = {}
    for i, c in enumerate(rollup if isinstance(rollup, list) else []):
        if not isinstance(c, dict):
            continue
        name = c.get("name") or c.get("context")
        k = (str(c.get("workflowName") or ""), str(name)) if name else i
        ergebnis = str(c.get("conclusion") or c.get("state") or "").upper()
        offen = ergebnis in ("", "PENDING", "EXPECTED") or str(c.get("status") or "COMPLETED").upper() != "COMPLETED"
        schlecht, start = ergebnis not in ("SUCCESS", "SKIPPED", "NEUTRAL"), str(c.get("startedAt") or "")
        rang = (offen, "~" if schlecht and (not start or start.startswith("0001")) else start, schlecht)
        if k not in laeufe or rang >= laeufe[k][0]:
            laeufe[k] = (rang, c)
    return [c for _, c in laeufe.values()]


_NAMEN = {"PII-Schranke ok": "Datenschutz", "Abnahmetests im PR pruefen": "Abnahmetests unverändert", "Skript-Tests (.github/scripts)": "Hilfsskripte",
          "pytest (volle Suite)": "Alle Tests", "pytest": "Tests", "Android Unit-Tests & Debug-Build (Gradle)": "Android-App bauen und testen",
          "ESLint + node:test": "Codestil und Tests", "Betroffen?": "Muss getestet werden?"}


def _alltag(name: str) -> str:
    """„Tests (orbi, Windows, Python 3.12)“ wird zu „Tests: orbi“."""
    if name in _NAMEN:
        return _NAMEN[name]
    treffer = re.fullmatch(r"(.+?) \(([^()]*)\)", name)
    if not treffer:
        return name[:60]
    rest = [t for t in treffer[2].split(", ") if not re.match(r"(?:Windows|Linux|Python [\d.]+|ohne Azure-Zugang)$", t)]
    return (treffer[1] + (": " + ", ".join(rest).replace("_", " und ") if rest else ""))[:60]


def schritte(rollup: Any, link: Callable[[Any], str]) -> dict[str, Any]:
    """#868: Jede Prüfung, die wirklich läuft, mit Stand, Dauer und Versuch. Übersprungene Workflows stehen nur als Zahl da.

    Sammelprüfungen („… ok“) melden nur weiter und fehlen, solange sie nicht als einzige rot sind.
    """
    alle = [c for c in rollup if isinstance(c, dict) and c.get("name")] if isinstance(rollup, list) else []
    versuche: dict[tuple[str, str], int] = {}
    je_ablauf: dict[str, list[dict[str, Any]]] = {}
    for c in alle:
        k = (str(c.get("workflowName") or ""), str(c["name"]))
        versuche[k] = versuche.get(k, 0) + 1
    for c in juengste(alle):
        je_ablauf.setdefault(str(c.get("workflowName") or ""), []).append(c)
    liste, unnoetig = [], 0
    for ablauf, checks in je_ablauf.items():
        zeilen = []
        for c in checks:
            name, ergebnis = str(c["name"]), str(c.get("conclusion") or "").upper()
            offen = str(c.get("status") or "").upper() != "COMPLETED" or not ergebnis
            if ergebnis in ("SKIPPED", "NEUTRAL") or name == "Betroffen?" and not offen and ergebnis == "SUCCESS":
                continue
            if name.endswith(" ok") and len(checks) > 1 and (offen or ergebnis == "SUCCESS"):
                continue
            von, bis = _zeit(c.get("startedAt")), _zeit(c.get("completedAt"))
            stand = ("laeuft" if str(c.get("status") or "").upper() == "IN_PROGRESS" else "wartet") if offen else "gut" if ergebnis == "SUCCESS" else "rot"
            zeilen.append(dict(name=_alltag(name), stand=stand, link=link(c.get("detailsUrl")), versuch=versuche[(ablauf, name)],
                               dauer=int((bis - von).total_seconds()) if not offen and von and bis and bis >= von else None))
        zeilen = [z for z in zeilen if not (z["stand"] == "rot" and z["name"].endswith(" ok") and any(x["stand"] == "rot" and x is not z for x in zeilen))]
        liste += zeilen
        unnoetig += not zeilen
    return dict(liste=liste[:30], fertig=sum(z["stand"] == "gut" for z in liste), unnoetig=unnoetig)


def _zeit(wert: Any) -> datetime | None:
    try:
        zeit = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
        return zeit if zeit.year > 2000 else None
    except ValueError:
        return None


def github(rollup: Any, projekt: str) -> dict[str, str]:
    """`art`: belegt, uebersprungen, laeuft, rot, ohne (keine eigene Prüfung) oder leer (Pull Request ohne Projekt)."""
    ziel = _schluessel(bindung.projekt(projekt))
    if not ziel:
        return {"art": "", "text": ""}
    tests = []
    for c in juengste(rollup):
        name = str(c.get("name") or "")
        if name and _gehoert(c.get("workflowName"), ziel) and name != "Betroffen?" and not name.endswith(" ok"):
            tests.append((name, str(c.get("conclusion") or "").upper(), str(c.get("status") or "").upper()))
    gut = [n for n, e, _ in tests if e == "SUCCESS"]
    if not tests:
        return {"art": "ohne", "text": "GitHub: keine eigene Prüfung für dieses Projekt"}
    if any(e not in ("SUCCESS", "SKIPPED", "NEUTRAL", "") for _, e, _ in tests):
        return {"art": "rot", "text": "GitHub: eine Prüfung dieses Projekts ist nicht bestanden"}
    if any(not e for _, e, _ in tests):
        return {"art": "laeuft", "text": "GitHub: die Tests dieses Projekts laufen noch"}
    if not gut:
        return {"art": "uebersprungen", "text": "GitHub: kein Test dieses Projekts ausgeführt, nur übersprungen"}
    mehr = f" und {len(gut) - 2} weitere" if len(gut) > 2 else ""
    return {"art": "belegt", "text": "GitHub: bestanden " + ", ".join(gut[:2]) + mehr}


def _lesen() -> list[dict[str, Any]]:
    try:
        roh = json.loads((signale.daten_ordner() / DATEI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in roh if isinstance(e, dict)] if isinstance(roh, list) else []


def voller_commit(commit: str) -> str:
    """Schlägt eine Kurzform im Hauptordner nach. Unbekannt oder mehrdeutig ist ein Fehler, geraten wird nicht."""
    if re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9a-f]{7,39}", commit):
        return commit      # das Format prüft `eintragen`
    from . import leitwarte_daten as ld      # erst hier, weil es dieses Modul benutzt
    try:
        return ld._ausfuehren(["git", "rev-parse", "--verify", "--quiet", commit + "^{commit}"], ld.repo_wurzel()).strip()
    except (OSError, subprocess.SubprocessError) as fehler:
        raise ValueError("Der Commit ist hier nicht bekannt oder nicht eindeutig.") from fehler


def eintragen(projekt: str, commit: str, typ: str, bestanden: bool) -> dict[str, Any]:
    """Hält eine Abnahme fest. Nur feste Angaben, damit nie Persönliches in der Datei landet."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", projekt):
        raise ValueError("Das Projekt ist ungültig.")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):      # eine Kurzform könnte zu zwei Commits passen
        raise ValueError("Der Commit ist ungültig, gebraucht wird die volle Kennung mit 40 Zeichen.")
    if typ not in TYPEN:
        raise ValueError("Der Prüftyp ist unbekannt. Erlaubt: " + ", ".join(TYPEN))
    e = dict(projekt=bindung.projekt(projekt), commit=commit, typ=typ, bestanden=bool(bestanden),
             zeit=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with _sperre:
        signale._atomar_schreiben(signale.daten_ordner() / DATEI, json.dumps([*_lesen(), e][-HOECHSTENS:], ensure_ascii=False))
    return e


def lokal(projekt: str, commit: str, noetig: bool, alle: list[dict[str, Any]] | None = None) -> str:
    """Eine Zeile zur Abnahme am Gerät. Leer, wenn das Projekt keine kennt und GitHub selbst prüft."""
    ziel = bindung.projekt(projekt)
    eigene = [e for e in (_lesen() if alle is None else alle) if ziel and e.get("projekt") == ziel]
    if not eigene:
        return "Abnahme am Gerät: nicht nachgewiesen" if noetig else ""
    e = next((e for e in reversed(eigene) if commit and e.get("commit") == commit), None)
    if e is None:
        return "Abnahme am Gerät: veraltet, sie galt einem anderen Commit"
    wo = TYPEN.get(str(e.get("typ")), "")
    return f"Abnahme {wo}: " + ("bestanden" if e.get("bestanden") is True else "nicht bestanden")


def zeilen(p: dict[str, Any], commit: str, alle: list[dict[str, Any]] | None = None) -> list[str]:
    """`commit` ist die volle Kennung. Das gekürzte `pr_commit` der Anzeige reicht als Beleg nicht."""
    b = p.get("beleg") or {}
    merge = "Merge: in main bestätigt" if p.get("merge") == "gelandet" else "Merge: noch nicht erfolgt"
    return [t for t in (b.get("text"), lokal(str(p.get("projekt") or ""), str(commit or ""), b.get("art") == "ohne", alle), merge) if t]
