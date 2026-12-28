"""#599: Laufende Chats erfahren im nächsten Auftrag, dass sich `AGENTS.md` auf `main` geändert hat.

Je Chat merkt sich OrbitDesk, welcher Stand der Datei zuletzt mitgegeben wurde. Weicht der veröffentlichte Stand davon ab, hängt
`chat_nachricht.senden` einen Satz mit den geänderten Abschnitten an den ohnehin fälligen Auftrag. Es wird dafür kein Chat geweckt und
nichts extra gesendet. Gelesen wird nur das örtlich bekannte `origin/main`, ohne Netz. Gespeichert werden ein Kürzel des Chats und die
Kennung des Dateistands, keine Texte. Scheitert hier etwas, geht der Auftrag ohne den Satz hinaus.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

from . import signale

DATEI = "regelstand.json"
HOECHSTENS = 300             # so viele Chats merkt sich die Datei, die ältesten fallen heraus
ABSCHNITTE_MAX = 6
_STAND = re.compile(r"[0-9a-f]{40,64}")
OFFENE_MAX = 5               # so viele Aufträge je Chat lassen sich noch zurücknehmen
_ANGEHAENGT = re.compile(r"\n\nRegelstand: [^\n]*git show origin/main:AGENTS\.md\s*\Z")
_sperre = threading.Lock()
_nachholen: list[tuple[str, str, str]] = []      # Zurückgezogenes, das wegen einer gesperrten Datei noch nicht vermerkt ist


def _schluessel(harness: str, sitzung: str) -> str:
    return hashlib.sha256(f"{harness}:{sitzung}".encode()).hexdigest()[:16]


def _pfad() -> Path:
    return signale.daten_ordner() / DATEI


def _lesen() -> dict[str, dict[str, Any]]:
    """Nur eine fehlende oder unlesbare Datei gilt als leer. Eine gerade gesperrte wirft, sonst überschriebe `_aendern` alle Einträge."""
    try:
        daten = json.loads(signale.erneut_bei_sperre(lambda: _pfad().read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        return {}
    return {k: v for k, v in daten.items() if isinstance(v, dict)} if isinstance(daten, dict) else {}


def _aendern(aenderung: Callable[[dict[str, dict[str, Any]]], None]) -> None:
    with _sperre:
        alle = _lesen()
        aenderung(alle)
        signale._atomar_schreiben(_pfad(), json.dumps(dict(list(alle.items())[-HOECHSTENS:]), ensure_ascii=False))


def _offen(eintrag: dict[str, Any]) -> dict[str, str]:
    offen = eintrag.get("offen")
    return offen if isinstance(offen, dict) else {}


def _git(*args: str) -> str:
    from . import leitwarte_daten      # erst hier: das Modul zieht die ganze Leitwarte nach
    return leitwarte_daten._git(leitwarte_daten.repo_wurzel(), *args).decode("utf-8", "replace")


def aktuell() -> str:
    """Kennung des veröffentlichten Stands von `AGENTS.md`, leer ohne lesbares Repo."""
    try:
        stand = _git("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main:AGENTS.md").strip()
    except Exception:  # noqa: BLE001 - der Hinweis ist nie wichtiger als der Auftrag
        return ""
    return stand if _STAND.fullmatch(stand) else ""


def _abschnitte(text: str) -> dict[str, str]:
    """Überschrift `## …` → Text darunter. Was vor der ersten steht, heißt „Einleitung“. `##` in Codeblöcken zählt nicht."""
    aus, name, im_block = {"Einleitung": ""}, "Einleitung", False
    for zeile in text.splitlines():
        if zeile.lstrip().startswith("```"):
            im_block = not im_block
        if not im_block and zeile.startswith("## "):
            name = " ".join(zeile[3:].split())[:80]
            aus.setdefault(name, "")
            continue
        aus[name] += zeile.rstrip() + "\n"
    return {n: t.strip() for n, t in aus.items()}      # Leerzeilen am Rand sind keine Änderung


def geaendert(alt: str, neu: str) -> list[str]:
    vorher, jetzt = _abschnitte(alt), _abschnitte(neu)
    return [n for n, t in jetzt.items() if vorher.get(n) != t] + [f"{n} (entfallen)" for n in vorher if n not in jetzt]


def hinweis(harness: str, sitzung: str, stand: str) -> str:
    """Der Satz für diesen Chat, leer, wenn er den Stand schon bekommen hat. Wirft nie: Der Auftrag ist wichtiger."""
    try:
        for offen in [_nachholen.pop() for _ in range(len(_nachholen))]:
            zurueck(*offen)
        return _hinweis(harness, sitzung, stand) if stand else ""
    except Exception:  # noqa: BLE001 - etwa eine beschädigte Merkdatei
        return ""


def ohne_hinweis(text: str) -> str:
    """Ein Auftrag ohne den angehängten Satz, damit er nirgends als Wort des Nutzers gilt."""
    return _ANGEHAENGT.sub("", text)


def _hinweis(harness: str, sitzung: str, stand: str) -> str:
    alt = str(_lesen().get(_schluessel(harness, sitzung), {}).get("stand") or "")
    if alt == stand:
        return ""
    quelle = "git show origin/main:AGENTS.md"
    if not _STAND.fullmatch(alt):      # OrbitDesk hat diesem Chat noch nie etwas mitgegeben und weiß nicht, was er kennt
        try:
            seit = _git("log", "-1", "--format=%cd", "--date=format:%d.%m.%Y %H:%M", "refs/remotes/origin/main", "--", "AGENTS.md").strip()
        except Exception:  # noqa: BLE001
            seit = ""
        return f"Regelstand: AGENTS.md wurde zuletzt am {seit} geändert. Hast du sie davor gelesen, lies sie vor dem Weiterarbeiten neu: {quelle}" if seit else ""
    try:
        namen = geaendert(_git("cat-file", "blob", alt), _git("cat-file", "blob", stand))
    except Exception:  # noqa: BLE001 - alter Stand nicht mehr im Repo
        namen = []
    # Nur das Nötige lesen spart Kontingent. Eine unvollständige Liste wäre aber falsch, dann die ganze Datei.
    was = f"Betroffen: {', '.join(namen)}. Lies diese Abschnitte" if 0 < len(namen) <= ABSCHNITTE_MAX else "Lies sie ganz"
    return f"Regelstand: Die Regeln in AGENTS.md haben sich auf main geändert. {was} vor dem Weiterarbeiten neu: {quelle}"


def merken(harness: str, sitzung: str, stand: str, nid: str = "") -> None:
    """Nach dem Versand: Dieser Chat hat den Stand bekommen. `nid` erlaubt, das mit einem zurückgezogenen Auftrag zurückzunehmen."""
    def aenderung(alle: dict[str, dict[str, Any]]) -> None:
        k = _schluessel(harness, sitzung)
        alt = alle.pop(k, {})      # neu ans Ende, damit nur lange stille Chats herausfallen
        offen = {**_offen(alt), **({nid: alt.get("stand") or ""} if nid else {})}      # Auftrag -> Stand davor
        alle[k] = {"stand": stand, "offen": dict(list(offen.items())[-OFFENE_MAX:])}
    try:
        _aendern(aenderung)
    except Exception:  # noqa: BLE001 - der Auftrag ist schon unterwegs
        pass      # der Hinweis kommt dann höchstens noch einmal


def zurueck(harness: str, sitzung: str, nid: str) -> None:
    """Der Auftrag mit dem Hinweis wurde ungelesen zurückgezogen: Der nächste muss ihn wieder tragen."""
    def aenderung(alle: dict[str, dict[str, Any]]) -> None:
        k = _schluessel(harness, sitzung)
        offen = _offen(alle.get(k, {}))
        if nid in offen:      # auch wenn danach schon ein weiterer Auftrag kam: lieber eine Änderung doppelt nennen als nie
            frueher = list(offen.items())[:list(offen).index(nid)]      # ältere Aufträge bleiben zurücknehmbar, spätere zählen nicht mehr
            alle[k] = {"stand": offen[nid], "offen": dict(frueher)}
    try:
        _aendern(aenderung)
    except Exception:  # noqa: BLE001 - das Zurückziehen selbst hat geklappt, vor dem nächsten Hinweis noch einmal
        _nachholen.append((harness, sitzung, nid))
