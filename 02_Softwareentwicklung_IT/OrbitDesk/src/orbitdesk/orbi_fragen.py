"""„Das brauchen die Chats von dir“: alle offenen Fragen an einer Stelle beantworten (#649).

Quellen sind geparkte Aufgaben (#634) und Fragen, die Orbi nicht selbst beantworten darf (#632). Eine Antwort geht genau einmal hinaus:
bei einer geparkten Aufgabe über den Rückholweg, sonst an den Chat, der das Projekt gerade führt. Unmittelbar vor dem Senden wird
geprüft, ob noch dieselbe Frage offen ist. Sensible Projekte kommen nie vor.
"""
from __future__ import annotations

from typing import Any

from . import chat_inspektor, chat_nachricht, folge_dienst as fd, folgestart as fs, geparkt, leitwarte_bindung as bindung, leitwarte_daten as ld
from . import orbi_anstoss

TEXT_MAX = 1000
ERLEDIGT = "Das habe ich erledigt."


class Abgelehnt(ValueError):
    """Verständlicher Grund für den Nutzer."""


def _geparkte() -> list[dict[str, Any]]:
    return [dict(projekt=z["projekt"], issue=z["issue"], frage=z["frage"], zeit=z["zeit"], art="geparkt")
              for z in geparkt.status().values() if z["phase"] == "geparkt"]


def einzelfragen() -> list[dict[str, Any]]:
    """Einzelne Chat- und Parkfragen für die Leitwarte. Keine zusammengefasste Sammelantwort."""
    park = [f for f in _geparkte() if not chat_inspektor.ist_sensibles_thema(f["projekt"])]
    return sorted(park + orbi_anstoss.einzelne_chatfragen(), key=lambda f: f["zeit"])


def liste() -> list[dict[str, Any]]:
    """Offene Fragen, älteste zuerst."""
    fragen = _geparkte()
    fragen += [dict(projekt=p, issue=z["issue"], frage=z["frage"] or z["text"], zeit=z["zeit"], art="chat")
               for p, z in orbi_anstoss.status().items() if z["phase"] == "nutzer"]
    return sorted((f for f in fragen if not chat_inspektor.ist_sensibles_thema(f["projekt"])), key=lambda f: f["zeit"])


def _name(f: dict[str, Any]) -> str:
    return f["projekt"] + (f", Issue {f['issue']}" if f["issue"] else "")


def text(projekt: str | None = None) -> str:
    alle = [f for f in liste() if not projekt or f["projekt"] == bindung.projekt(projekt)]
    if not alle:
        return "Gerade braucht kein Chat eine Antwort von dir."
    kopf = "Ein Chat braucht" if len(alle) == 1 else f"{len(alle)} Fragen brauchen"
    return f"{kopf} eine Antwort von dir.\n" + "\n".join(f"{_name(f)}: {f['frage']}" for f in alle[:6]) + (
        f"\nDazu {len(alle) - 6} weitere." if len(alle) > 6 else "") + "\nSag zum Beispiel: Antworte " + alle[0]["projekt"] + ", und dann deine Antwort."


def finden(projekt: str = "", nummer: int | None = None) -> dict[str, Any]:
    """Genau eine offene Frage. Bei mehreren wird nachgefragt, nie geraten."""
    projekt = bindung.projekt(projekt) if projekt else ""
    passend = [f for f in liste() if (not projekt or f["projekt"] == projekt) and (nummer is None or f["issue"] == nummer)]
    if not passend:
        raise Abgelehnt("Dazu ist gerade keine Frage offen.")
    if len(passend) > 1:
        raise Abgelehnt("Da sind mehrere Fragen offen: " + "; ".join(_name(f) for f in passend[:4]) + ". Welche meinst du?")
    return passend[0]


def antworten(frage: dict[str, Any], antwort: str, *, einzeln: bool = False) -> str:
    antwort = " ".join(str(antwort or "").split())
    if not 1 <= len(antwort) <= TEXT_MAX:
        raise Abgelehnt(f"Bitte eine Antwort mit höchstens {TEXT_MAX} Zeichen.")
    if einzeln:
        if frage.get("art") not in ("chat", "offen") or frage not in einzelfragen():
            raise Abgelehnt("Diese Frage ist nicht mehr offen. Ich habe nichts gesendet.")
    elif not any(f["projekt"] == frage["projekt"] and f["issue"] == frage["issue"] and f["frage"] == frage["frage"] for f in liste()):
        raise Abgelehnt("Diese Frage ist nicht mehr offen. Ich habe nichts gesendet.")
    projekt = frage["projekt"]
    if frage["art"] == "geparkt":
        try:
            return geparkt.antworten(projekt, frage["issue"], antwort)
        except ValueError as fehler:
            raise Abgelehnt(str(fehler)) from None
    try:
        ziel = fd._bindung(ld.repo_wurzel(), projekt, freigegeben=True)
    except fs.Warten as grund:
        raise Abgelehnt(f"Der Chat zu {projekt} ist gerade nicht erreichbar: {grund}. Ich habe nichts gesendet.") from None
    belegt = orbi_anstoss.einzelantwort(frage) if einzeln else orbi_anstoss.beantwortet(projekt, frage["frage"])
    if not belegt:      # vor dem Senden: nie doppelt, auch nicht vom zweiten Gerät
        raise Abgelehnt("Diese Frage ist nicht mehr offen. Ich habe nichts gesendet.")
    aufgabe = f" zu Issue #{frage['issue']}" if frage["issue"] else ""
    nachricht = (f"OrbitDesk: Der Nutzer antwortet{aufgabe}. Frage: {frage['frage']} Antwort: {antwort} Prüfe mit der Besitzdatei, ob du für "
                 f"{projekt} noch zuständig bist, und arbeite dann weiter. Die Antwort gilt nur für diese Frage.")
    try:
        erg = chat_nachricht.senden(*ziel, fd._chat(projekt), nachricht, hintergrund=True, als_user=ziel[0] == "agy")
    except Exception:  # noqa: BLE001 - vielleicht doch angekommen: nicht wiederholen
        return f"Die Zustellung an {projekt} ist nicht bestätigt. Bitte schau im Chat nach, bevor du es wiederholst."
    if not erg.ok:
        if einzeln:
            if not orbi_anstoss.einzelantwort(frage, zurueck=True):
                raise Abgelehnt("Zustellung abgelehnt. Bitte den aktuellen Chatstand prüfen.")
        else:
            orbi_anstoss.wieder_offen(projekt, frage["frage"])
        raise Abgelehnt(f"Der Chat zu {projekt} hat die Antwort nicht angenommen. Die Frage bleibt offen.")
    if frage.get("issue"):
        from . import issue_wartet
        issue_wartet.freigeben(projekt, int(frage["issue"]), art="antwort")
    return f"Deine Antwort ist an {projekt} unterwegs."
