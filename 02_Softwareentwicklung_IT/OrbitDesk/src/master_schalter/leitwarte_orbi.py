"""Orbi-Seitenchat der Web-Leitwarte (Epic #383, Schritt W3 / Issue #407).

`frage` nutzt denselben Eingang wie Sprache und das Textfeld der Übersicht (`orbi_sitzung.antworten`):
Datenschutz-Sperre, lokale Lesebefehle, Planer mit Bestätigung („ja“) und Brain-Weg gelten unverändert.
Zurück gehen Antwort, Weg und die Werkzeugschritte, damit sichtbar wird, was Orbi tut.

`verlauf` zeigt den gemeinsamen Sitzungsverlauf (Sprache und Web) und die letzten Traces. Aus den Traces
werden nur technische Felder übernommen (Quelle, Provider, Modell, Werkzeug, Ergebnis, Zeiten, Zeichenzahlen),
nie Wortlaut. Werkzeugschritte enthalten nur Werkzeugname und gekürztes Ergebnis, keine Argumente.
"""
from __future__ import annotations

from typing import Any, Callable

from . import issue_thema, leitwarte_bindung

from . import orbi_trace

TEXT_MAX = 2000
VERLAUF_MAX = 30
TRACE_MAX = 40
TRACE_FELDER = ("zeit", "quelle", "brain_provider", "brain_modell", "brain_ms", "stt_ms", "tts_ttft_ms",
                "erkanntes_werkzeug", "bestaetigung", "ergebnis", "zeichen_eingabe", "zeichen_ausgabe")


class FrageFehler(ValueError):
    """Leere oder zu lange Eingabe."""


# --- #103: Auftrag aus einer Karte starten -------------------------------------------------------------
HARNESS_WAHL = ("auto", "claude", "codex", "agy", "hermes")
HARNESS_NAME = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}


def thema_fuer_issue(issue: dict[str, Any], themen: list[str]) -> str:
    """Erst die gespeicherte Zuordnung (#235), dann wie die Seite: Name im Titel oder in den Labels."""
    try:
        aus_zuordnung = issue_thema.laden().get(int(issue.get("nummer") or 0), "")
    except (TypeError, ValueError):
        aus_zuordnung = ""
    labels = [l for l in issue.get("labels") or [] if str(l).lower().startswith("projekt:")]
    if labels:
        ziel = leitwarte_bindung.etikett(issue)
        if not ziel or (aus_zuordnung and leitwarte_bindung.projekt(aus_zuordnung) != ziel):
            return ""
        return next((t for t in themen if leitwarte_bindung.projekt(t) == ziel), "")
    if aus_zuordnung:
        return aus_zuordnung
    text = (str(issue.get("titel") or "") + " " + " ".join(str(l) for l in issue.get("labels") or [])).lower()
    for name in sorted(themen, key=len, reverse=True):
        if name and name.lower() in text:
            return name
    return ""


def starten(
    nummer: Any,
    harness: Any,
    *,
    board: dict[str, Any],
    vorschlagen_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Baut aus einem Issue des Boards einen ausstehenden Auftrag für Orbi. Gesendet wird erst nach „ja“.

    Der Text an den Harness entsteht nur aus Board-Daten (Nummer, Titel, Link), nie aus Eingaben der Seite.
    `auto` lässt den Superagent-Router wählen (`auftrag_delegieren`), sonst geht er an den gewählten Harness
    (`chat_anweisen`)."""
    if harness not in HARNESS_WAHL:
        raise FrageFehler("Unbekannter Treibstoff.")
    if isinstance(nummer, bool) or not isinstance(nummer, int):
        raise FrageFehler("Issue-Nummer fehlt.")
    issue = next((i for i in board.get("issues") or [] if isinstance(i, dict) and i.get("nummer") == nummer), None)
    if issue is None:
        raise FrageFehler(f"Issue #{nummer} steht nicht auf dem Board.")
    themen = [str(t.get("thema")) for t in board.get("themen") or [] if isinstance(t, dict) and t.get("thema")]
    thema = thema_fuer_issue(issue, themen)
    if not thema:
        raise FrageFehler(f"Zu Issue #{nummer} finde ich kein Thema: Der Projektname steht nicht im Titel.")
    if leitwarte_bindung.projekt(thema) in board.get("folgestarts", {}):
        raise FrageFehler("Folgeauftrag vorgemerkt. Kein zweiter Start.")
    belegt = leitwarte_bindung.belegungen(board).get(leitwarte_bindung.projekt(thema))
    if belegt:
        lauf = f"Issue #{belegt['issue']}" if belegt["issue"] else "Arbeitsbaum"
        raise FrageFehler(f"{thema} ist belegt · {lauf}. Kein zweiter Start.")
    if any(str(f).startswith("worktrees:") for f in board.get("fehler") or []):
        raise FrageFehler("Arbeitsbaum nicht prüfbar. Bitte den Stand aktualisieren.")
    titel = str(issue.get("titel") or "")[:200]
    url = str(issue.get("url") or "")
    nachricht = (f"Bitte übernimm Issue #{nummer} „{titel}“ nach AGENTS.md: Issue mit deinem Label belegen, "
                 f"bestehenden Projekt-Worktree prüfen, bei belegtem Projekt keinen zweiten Start auslösen, Prüfbefehl grün, Pull Request mit Closes #{nummer}."
                 + (f" {url}" if url else ""))
    if harness == "auto":
        aeusserung = f"Starte Issue #{nummer} in {thema} mit dem Harness, der Kapazität hat."
        roh = [{"werkzeug": "auftrag_delegieren", "args": {"thema": thema, "nachricht": nachricht}}]
    else:
        aeusserung = f"Starte Issue #{nummer} in {thema} mit {HARNESS_NAME[harness]}."
        roh = [{"werkzeug": "chat_anweisen", "args": {"thema": thema, "nachricht": nachricht, "harness": harness}}]
    if vorschlagen_fn is None:
        from . import orbi_sitzung   # spät: lädt den Sprachagenten erst beim ersten Start
        vorschlagen_fn = orbi_sitzung.plan_vorschlagen
    saetze: list[str] = []
    erg = vorschlagen_fn(aeusserung, roh, saetze.append)
    return {
        "antwort": str(erg.get("antwort") or " ".join(saetze)).strip(),
        "weg": "karte",
        "intent": "starten",
        "wartet": bool(erg.get("wartet")),
        "thema": thema,
        "schritte": _schritte(erg.get("schritte")),
    }


def _schritte(roh: Any) -> list[dict[str, str]]:
    if not isinstance(roh, list):
        return []
    return [{"werkzeug": str(s.get("werkzeug") or ""), "ergebnis": str(s.get("ergebnis") or s.get("status") or "")[:200]}
            for s in roh if isinstance(s, dict)]


def frage(
    text: str,
    *,
    antworten_fn: Callable[..., str] | None = None,
    lauf_fn: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Eine Textfrage an Orbi; liefert Antwort, Weg (Art, Lesebefehl) und Werkzeugschritte."""
    if antworten_fn is None or lauf_fn is None:
        from . import orbi_sitzung   # spät: lädt den Sprachagenten erst beim ersten Chat
        antworten_fn = antworten_fn or orbi_sitzung.antworten
        lauf_fn = lauf_fn or orbi_sitzung.neuer_lauf
    text = (text or "").strip()
    if not text:
        raise FrageFehler("Leere Frage.")
    if len(text) > TEXT_MAX:
        raise FrageFehler(f"Frage zu lang (höchstens {TEXT_MAX} Zeichen).")
    saetze: list[str] = []
    lauf = lauf_fn()
    rueckgabe = antworten_fn(text, saetze.append, None, lauf=lauf)
    art, intent = getattr(lauf, "weg", ("llm", "-"))
    eintrag = getattr(lauf, "eintrag", None) or {}
    return {
        "antwort": str(rueckgabe or " ".join(saetze)).strip(),
        "weg": art,
        "intent": intent,
        "schritte": _schritte(eintrag.get("schritte")),
    }


def verlauf(
    *,
    verlauf_fn: Callable[[], list[dict[str, Any]]] | None = None,
    traces_fn: Callable[[], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Gemeinsamer Orbi-Verlauf (neueste zuletzt) und technische Traces für das Log-Panel."""
    if verlauf_fn is None:
        from . import orbi_sitzung
        roh_verlauf = list(orbi_sitzung.sitzung().verlauf)
    else:
        roh_verlauf = verlauf_fn()
    eintraege = [{"aeusserung": str(e.get("aeusserung") or ""), "antwort": str(e.get("antwort") or ""),
                  "schritte": _schritte(e.get("schritte"))}
                 for e in roh_verlauf[-VERLAUF_MAX:] if isinstance(e, dict)]
    roh_traces = traces_fn() if traces_fn else orbi_trace.lesen(letzte=TRACE_MAX)
    traces = [{k: t.get(k) for k in TRACE_FELDER if k in t} for t in roh_traces[-TRACE_MAX:] if isinstance(t, dict)]
    return {"verlauf": eintraege, "traces": traces}
