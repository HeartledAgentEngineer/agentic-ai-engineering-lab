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

from . import orbi_trace

TEXT_MAX = 2000
VERLAUF_MAX = 30
TRACE_MAX = 40
TRACE_FELDER = ("zeit", "quelle", "brain_provider", "brain_modell", "brain_ms", "stt_ms", "tts_ttft_ms",
                "erkanntes_werkzeug", "bestaetigung", "ergebnis", "zeichen_eingabe", "zeichen_ausgabe")


class FrageFehler(ValueError):
    """Leere oder zu lange Eingabe."""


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
