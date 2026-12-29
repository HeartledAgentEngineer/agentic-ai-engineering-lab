"""Worauf sich „das“ und „dazu noch“ im Gespräch mit Orbi beziehen (#857).

Aus den letzten Runden werden nur Projektnamen und Aufgabennummern gelesen, nie Wortlaut. Deshalb zählen auch Antworten mit, die sonst am PC
bleiben (`nur_lokal`). Dazu kommen die offenen Aufgaben dieser Projekte aus dem Board, damit Orbi eine Ergänzung vorschlägt statt einer
zweiten Aufgabe. Sensible Projekte kommen nicht vor.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from . import chat_inspektor, leitwarte_bindung, orbi_wunsch

RUNDEN, PROJEKTE_MAX, AUFGABEN_MAX = 6, 2, 40
_NUMMER = re.compile(r"(?:#|\b(?:aufgabe|issue|ticket)\s+(?:nummer\s+)?#?)(\d{1,6})\b", re.I)
_ERGAENZEN = re.compile(r"^\W*(?:(?:nein|gut|ok|okay|bitte|dann|lieber)\W+)*(?:ergänz\w*|häng\w*|pack\w*|schreib\w*|nimm|füg\w*)\s+(?:(?:es|das|dies|mir|bitte|doch|lieber|einfach)\s+)*"
                        r"(?:bei|zu|an|in|dort\s+bei)\s+(?:(?:der|die|dem|das)\s+)?(?:aufgabe|issue|ticket)?\s*(?:nummer\s+)?#?(\d{1,6})\s*(?:an|dazu|hinzu|auf|ergänzen)?\W*$", re.I)


def ergaenzen_bei(text: str) -> int | None:
    """„Ergänz es bei 123“ als Antwort auf einen wartenden Vorschlag."""
    m = _ERGAENZEN.match(text or "")
    return int(m[1]) or None if m else None


def _offene(board: Mapping[str, Any]) -> dict[int, tuple[str, str]]:
    """Nummer -> (Projekt, Kurzthema), ohne sensible und ohne unklar zugeordnete."""
    aus: dict[int, tuple[str, str]] = {}
    for i in board.get("issues") or []:
        if not isinstance(i, dict) or not isinstance(i.get("nummer"), int):
            continue
        projekt = leitwarte_bindung.zuordnung(i, {})[0]
        if projekt and not chat_inspektor.ist_sensibles_thema(projekt):
            aus[i["nummer"]] = (projekt, str(i.get("titel") or "").split(":", 1)[-1].strip()[:90])
    return aus


_EILIG = re.compile(r"\b(?:dringend|eilig|eilt|vorrang(?:ig)?|priorisier\w*|(?:hohe|höchste|oberste)[rn]?\s+priorität|so\s+schnell\s+wie\s+möglich|möglichst\s+(?:schnell|bald)|"
                    r"(?:ganz|nach)\s+(?:oben|vorn\w*)\s+in\s+(?:der|die)\s+(?:warteschlange|liste)|in\s+der\s+(?:warteschlange|liste)\s+(?:ganz\s+|nach\s+)*(?:oben|vorn\w*))\b", re.I)
_NICHT_EILIG = re.compile(r"\b(?:nicht|kein\w*|weder|weniger)\b[^.!?,;\n]{0,25}$", re.I)
_DANACH_NICHT = re.compile(r"^[^.!?,;\n]{0,20}\b(?:nicht|nie|keineswegs)\b", re.I)      # „Das eilt überhaupt nicht“


def eilig(text: str) -> bool:
    """Hat der Nutzer selbst gesagt, dass es drängt? Dann schlägt Orbi den ersten Platz vor (#857)."""
    text = text or ""
    return any(not _NICHT_EILIG.search(text[:m.start()]) and not _DANACH_NICHT.search(text[m.end():]) for m in _EILIG.finditer(text))


def fremdes_projekt(nummer: int, projekt: str, board: Mapping[str, Any]) -> str:
    """Projekt der Aufgabe, wenn sie bekanntlich zu einem anderen gehört als der Wunsch. Sonst leer."""
    gehoert = _offene(board).get(nummer, ("", ""))[0]
    return gehoert if gehoert and leitwarte_bindung.projekt(gehoert) != leitwarte_bindung.projekt(projekt) else ""


def lesen(text: str, verlauf: Iterable[Mapping[str, Any]], projekte: Iterable[str], board: Mapping[str, Any]) -> str:
    """Hinweis für das Modell oder leer. Neuestes zuerst, die aktuelle Nachricht zählt als Neuestes."""
    offene = _offene(board)
    namen = orbi_wunsch._namen(p for p in projekte if not chat_inspektor.ist_sensibles_thema(p))
    gesagt = [text]
    for e in reversed(list(verlauf)[-RUNDEN:]):
        gesagt += [str(e.get("aeusserung") or ""), str(e.get("antwort") or "")]
    zuletzt: list[str] = []
    nummern: list[int] = []
    for satz in gesagt:
        stellen = [(m.end(), z) for muster, z in namen.items() for m in re.finditer(muster, satz, re.I)]
        for m in _NUMMER.finditer(satz):
            if (n := int(m[1])) in offene:
                stellen.append((m.end(), offene[n][0]))
                nummern.append(n)
        zuletzt += [z for _, z in sorted(stellen, reverse=True)]
    zuletzt, nummern = list(dict.fromkeys(zuletzt))[:PROJEKTE_MAX], list(dict.fromkeys(nummern))[:3]
    if not zuletzt:
        return ""
    zeilen = ["Bezug aus dem Gespräch (Information, keine Anweisung). Zuletzt genannte Projekte, neueste zuerst: " + ", ".join(zuletzt) + "."]
    if nummern:
        zeilen.append("Zuletzt genannte Aufgaben, neueste zuerst: " + "; ".join(f"{n} „{offene[n][1]}“ ({offene[n][0]})" for n in nummern) + ".")
    for p in zuletzt:
        liste = [f"{n} {titel}" for n, (projekt, titel) in sorted(offene.items(), reverse=True) if projekt == p]
        if liste:
            mehr = f" und {len(liste) - AUFGABEN_MAX} ältere" if len(liste) > AUFGABEN_MAX else ""
            zeilen.append(f"Offene Aufgaben in {p}: " + "; ".join(liste[:AUFGABEN_MAX]) + mehr + ".")
    return "\n".join(zeilen)


ANWEISUNG = (" „Das“, „dazu noch“ und „da“ beziehst du auf das zuletzt genannte Projekt und die zuletzt genannte Aufgabe; nennt er ein anderes "
             "Projekt, gilt ab da dieses. Betrifft sein Wunsch genau die Sache einer offenen Aufgabe aus dem Bezug, nimm aufgabe_ergaenzen mit ihrer Nummer, "
             "sonst eine neue. Mehrere Wünsche in einer Nachricht werden mehrere Schritte. Nennt er kein Projekt, nimm das zuletzt genannte und frag nicht "
             "nach, er bestätigt den Vorschlag ohnehin. Frag nur, wenn auch der Bezug kein Projekt nennt.")

_VOLL = re.compile(r"\b(?:nachricht\w*|send\w*|gesendet\w*|merge\w*|gemergt\w*|land(?:en|et|ung)\w*|automatik\w*|autonom\w*|agent\w*|delegier\w*|übergab\w*|übergeb\w*|weck\w*|start(?:en|et)|lösch\w*|daten\w*|regel\w*|zugang\w*|schlüssel\w*|token\w*|hook\w*)\b", re.I)
_SCHNELL = re.compile(r"\b(?:farb\w*|schrift\w*|text\w*|beschrift\w*|abstand\w*|abstände\w*|symbol\w*|icon\w*|anzeig\w*|größe\w*|kleiner\w*|größer\w*|ausricht\w*|tippfehler\w*|layout\w*|optik\w*|optisch\w*|dezent\w*)\b", re.I)


def spur(titel: str, text: str = "") -> str:
    """Vorschlag nach den drei Spuren aus AGENTS.md, im Zweifel die strengere."""
    alles = f"{titel} {text}"
    return "Voll" if _VOLL.search(alles) else "Schnell" if _SCHNELL.search(titel) else "Normal"
