"""Issue-Aktionen aus der Leitwarte (#235): schliessen und umbenennen.

Bewusst klein: nur diese zwei Aktionen, jede ueber `gh` mit derselben harten Frist und ohne
Konsolenfenster wie das Board. Projekt-Zuordnung (Thema) ist kein GitHub-Begriff und folgt separat.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from . import issue_thema

FRIST_SEKUNDEN = 20.0
AKTIONEN = ("schliessen", "titel", "thema", "thema_weg", "antwort", "parkantwort", "chatantwort")
TITEL_MIN, TITEL_MAX = 3, 200


class AktionsFehler(Exception):
    """Ungueltige Aktion oder ungueltiger Wert."""


Runner = Callable[[list[str], Path], str]


def _ausfuehren(befehl: list[str], cwd: Path) -> str:
    return subprocess.run(
        befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=FRIST_SEKUNDEN, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def ausfuehren(aktion: str, nummer: int, *, wert: str | None = None, repo: Path | None = None,
               runner: Runner | None = None, frage: str = "", ziel: dict | None = None) -> dict:
    """Fuehrt eine erlaubte Issue-Aktion aus und liefert eine kurze Rueckmeldung."""
    aktion = str(aktion or "").strip().lower()
    if aktion not in AKTIONEN:
        raise AktionsFehler(f"Unbekannte Aktion (erlaubt: {', '.join(AKTIONEN)}).")
    try:
        nr = int(nummer)
    except (TypeError, ValueError):
        raise AktionsFehler("Ungueltige Issue-Nummer.") from None
    if aktion == "chatantwort":      # #955: Nur diese Aktion akzeptiert 0 für eine Frage ohne Issue.
        from . import orbi_fragen
        if not isinstance(ziel, dict) or not frage or nr < 0:
            raise AktionsFehler("Bitte die Rückfrage erneut auswählen.")
        f = dict(projekt=ziel.get("projekt"), zeit=ziel.get("zeit"), art=ziel.get("art"), issue=nr or None, frage=frage)
        try:
            return {"ok": True, "text": orbi_fragen.antworten(f, str(wert or ""), einzeln=True)}
        except orbi_fragen.Abgelehnt as fehler:
            raise AktionsFehler(str(fehler)) from None
    if nr <= 0:
        raise AktionsFehler("Ungueltige Issue-Nummer.")
    lauf = runner or _ausfuehren
    ordner = repo or Path.cwd()
    if aktion == "thema":
        thema = str(wert or "").strip()
        try:
            issue_thema.setzen(nr, thema)
        except ValueError as fehler:
            raise AktionsFehler(str(fehler)) from None
        return {"ok": True, "text": f"#{nr} dem Projekt {thema} zugeordnet"}
    if aktion == "parkantwort":      # #940: kein Ausweichen auf eine spätere Chatfrage zum selben Issue
        from . import geparkt, orbi_fragen
        if not isinstance(ziel, dict) or not frage:
            raise AktionsFehler("Bitte die offene Rückfrage erneut auswählen.")
        try:
            offen = orbi_fragen.finden(nummer=nr)
            if (offen["art"] != "geparkt" or offen["projekt"] != ziel.get("projekt")
                    or offen["zeit"] != ziel.get("zeit") or offen["frage"] != frage):
                raise ValueError("Diese Rückfrage ist nicht mehr aktuell.")
            text = geparkt.antworten(offen["projekt"], nr, str(wert or ""), erwartet=offen)
            return {"ok": True, "text": text}
        except ValueError as fehler:
            raise AktionsFehler(str(fehler)) from None
    if aktion == "antwort":      # #634: Entscheidung zu einer geparkten Aufgabe
        from . import geparkt, orbi_fragen
        liegt = geparkt.status().get(str(nr)) or {}
        projekt = liegt.get("projekt", "")
        try:
            if projekt and frage and liegt["frage"] != frage:
                raise ValueError("Der Chat hat inzwischen etwas anderes gefragt. Ich habe nichts gesendet.")
            if not projekt:      # #649: Frage eines Chats, der nicht geparkt hat
                offen = orbi_fragen.finden(nummer=nr)
                if frage and offen["frage"] != frage:      # beantwortet wird nur, was der Nutzer gelesen hat
                    raise ValueError("Der Chat hat inzwischen etwas anderes gefragt. Ich habe nichts gesendet.")
                return {"ok": True, "text": orbi_fragen.antworten(offen, str(wert or ""))}
            return {"ok": True, "text": geparkt.antworten(projekt, nr, str(wert or ""))}
        except ValueError as fehler:
            raise AktionsFehler(str(fehler)) from None
    if aktion == "thema_weg":
        issue_thema.entfernen(nr)
        return {"ok": True, "text": f"Zuordnung von #{nr} entfernt"}
    if aktion == "schliessen":
        lauf(["gh", "issue", "close", str(nr)], ordner)
        return {"ok": True, "text": f"#{nr} geschlossen"}
    titel = str(wert or "").strip()
    if not TITEL_MIN <= len(titel) <= TITEL_MAX:
        raise AktionsFehler(f"Titel muss {TITEL_MIN} bis {TITEL_MAX} Zeichen haben.")
    lauf(["gh", "issue", "edit", str(nr), "--title", titel], ordner)
    return {"ok": True, "text": f"#{nr} umbenannt"}
