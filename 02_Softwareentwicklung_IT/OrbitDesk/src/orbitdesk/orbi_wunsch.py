"""Ein Wunsch nach einem neuen Issue, erkannt ohne Sprachmodell und ohne Nachsehen (#857).

Sicher erkannt heißt: Der Satz bittet ausdrücklich um ein Issue. Fragen, Verneinungen, Weitergaben an einen Chat und mehrere Wünsche
auf einmal gehen den üblichen Weg. Stehen Projekt und Inhalt da, ist der Vorschlag sofort fertig, sonst ergänzt ihn das Modell.
Hier wird nichts angelegt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

from . import orbi_planer, sprach_agent

LANG = 160      # wie `sprach_agent.LESEBEFEHL_KURZ`: ab hier ist es ein Bericht, kein Kurzbefehl
_ART = r"(?:issue|ticket|aufgabe)"
_FUELL = r"(?:bitte|mal|mir|uns|doch|da|dafür|dazu|daraus|davon|hierfür|hierzu|noch|gleich|jetzt|kurz|schnell|auch|einfach|direkt|sofort)"
_ZU = r"(?:für|fürs|zu|zum|bei|beim|in|im|auf)"
_NEU = r"(?:neue[sn]?|weitere[sn]?|eigene[sn]?|kleine[sn]?|github)[\s-]+"
_EIN = rf"(?:eine?n?\s+(?:{_NEU})*|{_NEU})"
_VORN = rf"\b(?:leg|erstell|mach|eröffn|schreib|erfass|notier)(?:e|en)?\s+(?:{_FUELL}\s+){{0,4}}(?:{_ZU}\s+(?:[\w-]+\s+){{1,4}}?(?:{_FUELL}\s+){{0,3}})?{_EIN}{_ART}\b(?!\s+(?:fertig|weiter|zu\s*(?:[.!?]|$)))"
_BITTE = r"(?:kannst|könntest|würdest|bitte|ich\s+(?:möchte|will|hätte|brauche|bräuchte|würde)|lass\s+uns|wir\s+(?:sollten|brauchen|müssen)|du\s+(?:sollst|kannst))"
_HINTEN = rf"\b{_BITTE}\b[^.!?:\n]{{0,60}}?\b{_EIN}{_ART}\b(?:[^.!?:,\n]{{0,60}}?\b(?:anlegen|anlegst|erstellen|erstellst|aufmachen|machen|eröffnen|schreiben|haben)\b)?"
_KOPF = rf"(?:^|(?<=[.!?\n]))\W*(?:(?:{_FUELL}|ok|okay|hey|hallo|orbi|so|und|also|dann|gut)\b\W*)*(?:ein\w*\s+)?{_NEU}(?:{_ART}|idee)\b(?=\s*(?:$|[:,.–—-]|(?:{_ZU}|bitte|anlegen)\b|[\w-]+(?:\s[\w-]+){{0,2}}\s*:))"
_WUNSCH = re.compile(rf"{_VORN}|{_HINTEN}|{_KOPF}", re.I)
_NICHT = re.compile(rf"\bkein\w*\s+(?:\w+\s+)?{_ART}\b|\b{_ART}\s+(?:\w+\s+){{0,2}}nicht\s+(?:an|erstell|mach)|\b(?:nein|lieber|besser|doch)\W+nicht\b", re.I)
_OHNE = r"\b(?:nicht|nie|niemals|ohne|statt|anstatt|kein\w*|unterlass\w*|vermeid\w*|verzicht\w*|hör\s+auf)\b"
_VERNEINT = re.compile(rf"{_OHNE}[^.!?\n]{{0,80}}\b{_ART}\b", re.I)      # „Ich möchte nicht, dass du ein Issue anlegst“
_ANDERS = re.compile(      # Fragen, Bedingungen und Aufträge an jemand anderen
    r"^\W*(?:ja|nein|hast|habt|hat|haben|wurden?|wird|ist|sind|gibt|gab|welche\w*|wie|wann|warum|wieso|wozu|wo|wer|was|muss|wenn|falls|nachdem|ob|soll(?:en|te|ten)?|"
    r"kann\s+ich|sag|frag|antworte|melde|delegier\w*|schreib\w*\s+(?:dem|der|an)|gib|beauftrag\w*|richte|lass\s+(?!uns))\b", re.I)
_DAZU = re.compile(r"\b(?:start|delegier|übergib|beauftrag|bearbeit|leg)\w*\s+(?:\w+\s+){0,2}(?:gleich|sofort|direkt|los|damit)\b|\b(?:gleich|sofort|direkt)\s+(?:starten|loslegen|bearbeiten|delegieren)\b|"
                   r"\bund\s+(?:dann\s+)?(?:starte?|delegiere?|übergib)\b", re.I)
_STARK = re.compile(r"\b(?:fehlermeldung|traceback|stack\s?trace|errno|\w*error\b|\w*exception\b|fehlgeschlagen|absturz|abgestürzt|stürzt|folgende\w*\s+fehler)|\bfehler\s*:", re.I)
_BEFEHL = re.compile(r"(?:^|[.!?\n])\s*(?:bitte\s+)?(?:sag|schreib|frag|antworte|delegier|start|übernimm|übergib|erklär|prüf|schau|such|find|zeig|fass|lies|hilf|stell|setz|mach|gib|beheb|reparier|fix)\w*\b", re.I)
_AUFZAEHLUNG = re.compile(r"(?:^|[\s:])(?:erstens|zweitens|drittens|viertens|fünftens)\b|(?:^|\n|:)\s*(?:\d{1,2}[.)]|[-*•])\s+\w", re.I)
_VORREDE = re.compile(r"^(?:mir\s+ist\s+(?:gerade\s+|eben\s+)?aufgefallen|ich\s+habe?\s+(?:gerade\s+|eben\s+)?(?:gemerkt|gesehen|bemerkt)|es\s+wäre\s+(?:gut|schön|toll))\W+(?:dass|wenn)\s+", re.I)
# Nur wenn klar ist, wo der Name endet: am nächsten Trenner, am doppelten Anführungszeichen oder am Zeilenende (O'Neil hat ein einfaches). Sonst bleibt der Pfad stehen,
# und die Prüfung auf persönliche Daten hält das Issue auf. Ein Name kann aus mehreren Wörtern bestehen.
_ORDNER = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?:[^\\/:*?\"<>|\r\n]{1,40}(?=[\\/])|[^\\/\s\"]+(?=\"|[ \t]*(?:\r?\n|\Z)))", re.I)


@dataclass(frozen=True)
class Wunsch:
    """Ohne `titel` ist der Wunsch erkannt, aber Projekt oder Inhalt fehlen."""
    projekt: str = ""
    titel: str = ""
    text: str = ""


def _namen(projekte: Iterable[str]) -> dict[str, str]:
    """Muster je Schreibweise: „Orbit Desk“ und „type-free“ meinen dasselbe Projekt wie der Name."""
    da = set(projekte)
    arten = {**{a: z for a, z in orbi_planer.THEMA_ALIASSE.items() if z in da}, **{p: p for p in da}}
    return {r"(?<!\w)" + r"[\W_]*".join(re.escape(t) for t in re.split(r"[\W_]+", a) if t) + r"(?!\w)": z for a, z in arten.items() if a}


def _genannt(text: str, namen: dict[str, str]) -> str:
    treffer = {z for muster, z in namen.items() if re.search(muster, text, re.I)}
    return treffer.pop() if len(treffer) == 1 else ""


def _kurztitel(inhalt: str) -> str:
    teile = [t.strip() for t in re.split(r"(?<=[.!?])\s+|\n+", inhalt) if t.strip()]
    satz = teile[0] if teile else ""
    if len(satz.split()) < 3 and len(teile) > 1:      # „Folgender Fehler.“ sagt noch nichts
        satz += " " + teile[1]
    satz = _VORREDE.sub("", satz).strip(" .:,;!?-–—\"„“")
    if len(satz) > 80:
        satz = satz[:80].rsplit(" ", 1)[0].rstrip(" .:,;-–—")
    return satz[:1].upper() + satz[1:]


def _fertig(projekt: str, inhalt: str) -> Wunsch:
    inhalt = _ORDNER.sub("(Benutzerordner)", inhalt).strip()      # der Rest läuft durch die Prüfung auf persönliche Daten
    titel = _kurztitel(inhalt)
    if not projekt or len(re.findall(r"\w{2,}", titel)) < 2:
        return Wunsch(projekt)
    return Wunsch(projekt, titel, "" if inhalt.strip(" .!?").lower() == titel.lower() else inhalt)


def _inhalt(vor: str, nach: str, namen: dict[str, str]) -> str:
    """Was beschrieben wird: der Teil hinter der Bitte und alles, was davor steht. Leer, wenn die Trennung nicht klar ist."""
    projekt = rf"(?:{_ZU}\s+)?(?:(?:das|dem|den|der|die|unser\w*)\s+)?(?:projekt\s+)?(?:{'|'.join(namen) or '(?!)'})"
    rest = re.sub(rf"^(?:\s*(?:an|anlegen|erstellen|machen|aufmachen|auf|{_FUELL}|{projekt})(?!\w))+", "", nach, flags=re.I)
    getrennt = re.match(r"\s*[:,;.!?–—-][\s:,;.!?–—-]*(?:(?:dass|und\s+zwar|titel:?)\s+)?|\s+dass\s+|\s*\n\s*", rest, re.I)
    if rest.strip() and not getrennt:
        return ""
    rest = rest[getrennt.end():].strip() if getrennt else ""
    vor = re.sub(rf"^\W*(?:(?:{_FUELL}|ok|okay|hey|hallo|orbi|so|also|gut)\b\W*)+", "", vor, flags=re.I).strip()
    if len(re.findall(r"\w{2,}", rest)) < 2:      # „Die Schrift ist zu klein. Leg dafür ein Issue an.“
        return vor
    return f"{rest}\n{vor}" if vor else rest


def _verneint(text: str) -> bool:
    return bool(_NICHT.search(text) or _VERNEINT.search(text))


def abgelehnt(text: str) -> bool:
    """Ausdrücklich kein neues Issue: „Ich möchte nicht, dass du ein Issue anlegst.“"""
    return bool(_WUNSCH.search(text or "") and _verneint(text))


def erkennen(text: str, projekte: Callable[[], Iterable[str]]) -> Wunsch | None:
    """`None`: kein Wunsch. `projekte` wird erst gefragt, wenn einer da ist."""
    text = (text or "").strip()
    if (m := sprach_agent._RE_IDEE.search(text)) and m["a"] and not _DAZU.search(text) and not _ANDERS.search(text) and not _verneint(text):      # #392: „Mir ist zu OrbitDesk etwas eingefallen: …“
        if projekt := _genannt(m["a"], _namen(projekte())):
            return _fertig(projekt, m["text"].strip())
    treffer = list(_WUNSCH.finditer(text))
    if not treffer:
        return _bericht(text, projekte)
    m = treffer[0]
    anfang = max((e.end() for e in re.finditer(r"[.!?:]\s+|\n", text[:m.start() + 1])), default=0)
    satz = text[anfang:m.end() + 40]
    if _ANDERS.search(satz) or _verneint(satz) or (m.start() > 200 and re.search(r"[.!?\n]\s*\w", text[m.end():])):
        return None      # mitten in einem langen Text ist es ein Zitat, keine Bitte
    if len(treffer) > 1 or _DAZU.search(text) or len(_AUFZAEHLUNG.findall(text)) > 1:
        return Wunsch()      # mehrere Schritte ordnet das Modell
    namen = _namen(projekte())
    inhalt = _inhalt(text[:anfang], text[m.end():], namen)
    kopf = text[anfang:m.end()] + " " + (text[m.end():].replace(inhalt.split("\n")[0], " ", 1) if inhalt else text[m.end():])
    return _fertig(_genannt(kopf, namen) or _genannt(text, namen), inhalt)


def _bericht(text: str, projekte: Callable[[], Iterable[str]]) -> Wunsch | None:
    """Eine lange Fehlermeldung ohne Frage und ohne Befehl ist eine Beschreibung, die ein Issue werden kann."""
    if len(text) <= LANG or not _STARK.search(text) or text.endswith("?") or _verneint(text) or _ANDERS.search(text) or _BEFEHL.search(text) \
            or sprach_agent.einzelschritt_erkennen(text) is not None:
        return None
    return _fertig(_genannt(text, _namen(projekte())), text)
