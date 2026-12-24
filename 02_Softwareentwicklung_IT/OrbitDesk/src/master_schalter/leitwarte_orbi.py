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
    ziel = leitwarte_bindung.zuordnung(issue, issue_thema.laden())[0]
    passend = [t for t in themen if ziel and leitwarte_bindung.projekt(t) == ziel]
    return passend[0] if len(passend) == 1 else ""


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
    karte = leitwarte_bindung.issue_stand(board)["karten"][str(nummer)]
    if not karte["startklar"]:
        raise FrageFehler(f"Issue #{nummer} · {karte['grund']}")
    thema = karte["thema"]
    titel = str(issue.get("titel") or "")[:200]
    url = str(issue.get("url") or "")
    nachricht = (f"Bitte übernimm Issue #{nummer} „{titel}“ nach AGENTS.md: Issue mit deinem Label belegen, "
                 f"bestehenden Projekt-Worktree prüfen, bei belegtem Projekt keinen zweiten Start auslösen. "
                 "Prüfe zuerst den Bestand: Ist das Issue auf GitHub noch offen, und was davon ist schon erledigt? "
                 "Ist alles erledigt, nenne den Beleg im Issue und schlage das Schließen vor. Sonst setze nur die "
                 "sinnvolle Restarbeit um; was darüber hinausgeht, formuliere als neues Issue. "
                 f"Prüfbefehl grün, Pull Request mit Closes #{nummer}."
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
        "antwort": " ".join(filter(None, (karte["hinweis"], str(erg.get("antwort") or " ".join(saetze)).strip()))),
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


def antwortgeber(meta: Any) -> dict[str, str]:
    """Wer geantwortet hat und ob die Automatik wechseln musste (#198, #391); leer bei lokalen Antworten."""
    if not isinstance(meta, dict) or not meta.get("profil"):
        return {}
    name = {"claude": "Claude", "codex": "Codex", "antigravity": "Antigravity", "hermes": "Hermes",
            "gemini_fast": "Gemini", "openai_luna": "Codex", "openrouter_deepseek": "Hermes"}.get(meta["profil"], "")
    ergebnis = {"antwortgeber": f"{name} · {meta.get('modell') or ''}".strip(" ·")}
    if meta.get("ersatz_grund"):
        ergebnis["ersatz"] = str(meta["ersatz_grund"])
    return ergebnis


def frage(
    text: str,
    *,
    antworten_fn: Callable[..., str] | None = None,
    lauf_fn: Callable[[], Any] | None = None,
    board_fn: Callable[[], dict] | None = None,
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
    if board_fn is not None:
        lauf.board_fn = board_fn
    rueckgabe = antworten_fn(text, saetze.append, None, lauf=lauf)
    art, intent = getattr(lauf, "weg", ("llm", "-"))
    eintrag = getattr(lauf, "eintrag", None) or {}
    return {
        "antwort": str(rueckgabe or " ".join(saetze)).strip(),
        "weg": art,
        "intent": intent,
        **antwortgeber(getattr(lauf, "_brain_meta", None)),
        **({"board_veraltet": True} if getattr(lauf, "board_veraltet", False) else {}),
        "schritte": _schritte(eintrag.get("schritte")),
        **({"zeigen": lauf.zeigen} if getattr(lauf, "zeigen", None) else {}),
        **({"wartet": True} if getattr(lauf, "wartet", False) else {}),
        **({"quellen": lauf.quellen} if getattr(lauf, "quellen", None) else {}),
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
                  "schritte": _schritte(e.get("schritte")), **({"zeit": str(e["zeit"])} if e.get("zeit") else {})}
                 for e in roh_verlauf[-VERLAUF_MAX:] if isinstance(e, dict)]
    roh_traces = traces_fn() if traces_fn else orbi_trace.lesen(letzte=TRACE_MAX)
    traces = [{k: t.get(k) for k in TRACE_FELDER if k in t} for t in roh_traces[-TRACE_MAX:] if isinstance(t, dict)]
    return {"verlauf": eintraege, "traces": traces}
