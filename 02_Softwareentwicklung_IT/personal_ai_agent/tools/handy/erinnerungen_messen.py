"""Misst, ob es die Erinnerungen neben dem Archiv noch braucht (Issue #753). Liest nur, gibt nur Zahlen aus.

- Bestand: Eintraege je Art, Wichtigkeit und Alter, dazu der Papierkorb
- Ueberschneidung: Zu wie vielen Eintraegen steht (fast) jedes tragende Wort zusammen in einer Archivstelle?
- Gespraeche mit dem Agenten selbst: Stehen sie im Archiv, und wie weit reicht der gespeicherte Verlauf zurueck?
- Nutzung, nur mit ``--fragen N``: Die letzten N eigenen Chatfragen laufen noch einmal durch dieselbe Auswahl wie im
  Chat. Dafuer geht jede Frage wie dort an das Einbettungsmodell mit Speicherausschluss (weit unter 1 US-Cent).

Exit: 0 = gemessen, 3 = Speicher fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/erinnerungen_messen.py --fragen 100
"""
import sys
sys.dont_write_bytecode = True

import argparse
import json
import logging
import os
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

DECKUNG = 0.8           # Anteil der tragenden Woerter, die eine Archivstelle enthalten muss
JE_ANTWORT = 5          # so viele Eintraege bekommt der Chat je Frage
MINDEST_WOERTER = 2


def _alter(m: Dict[str, Any], tage: Optional[int]) -> str:
    if tage is None:
        return "unbekannt"
    return "bis 30 Tage" if tage <= 30 else "31 bis 90 Tage" if tage <= 90 else "ueber 90 Tage"


def _zeile(titel: str, zaehler: Counter) -> str:
    return f"{titel}: " + (", ".join(f"{k} {n}" for k, n in sorted(zaehler.items(), key=lambda x: -x[1])) or "keine")


def bestand(aktiv: List[Dict[str, Any]], im_korb: int) -> List[str]:
    from app.services import memory_service as ms

    return [
        f"Erinnerungen aktiv: {len(aktiv)}, im Papierkorb: {im_korb}",
        _zeile("Je Art", Counter(ms._wirksame_art(m)[0] for m in aktiv)),
        _zeile("Je Wichtigkeit", Counter(f"Stufe {m.get('importance') or 3}:" for m in aktiv)),
        _zeile("Je Alter", Counter(_alter(m, ms._alter_tage(m.get("timestamp"))) for m in aktiv)),
    ]


def ueberschneidung(aktiv: List[Dict[str, Any]], archiv: Any) -> str:
    if not archiv.is_available:
        return "Im Archiv: nicht messbar, Archiv fehlt"
    drin = kurz = 0
    for m in aktiv:
        woerter = set(archiv._fts_begriffe(str(m.get("content") or "")))
        if len(woerter) < MINDEST_WOERTER:
            kurz += 1
            continue
        treffer = archiv.volltext_suche(" ".join(sorted(woerter)), top_k=20)
        beste = max((t.get("passende_begriffe", 0) for t in treffer), default=0)
        drin += beste >= DECKUNG * len(woerter)
    return (f"Fast wortgleich auch im Archiv: {drin} von {len(aktiv) - kurz} "
            f"({kurz} zu kurz zum Messen; anders formulierte Stellen zaehlen nicht mit)")


def eigener_verlauf(verlauf: Dict[str, Any], archiv: Any) -> List[str]:
    nachrichten = [n for liste in verlauf.values() if isinstance(liste, list) for n in liste if isinstance(n, dict)]
    zeiten = sorted(str(n["timestamp"])[:10] for n in nachrichten if n.get("timestamp"))
    quellen = [str(q["source"]) for q in archiv.statistik().get("quellen", [])] if archiv.is_available else []
    return [
        f"Eigener Chat: {len(nachrichten)} Nachrichten gespeichert, aelteste vom {zeiten[0] if zeiten else 'unbekannt'}",
        "Quellen im Archiv: " + (", ".join(quellen) or "keine"),
    ]


def nutzung(verlauf: Dict[str, Any], anzahl: int) -> List[str]:
    from app.services.archiv_suche import AEHNLICH_SCHWACH, AEHNLICH_STARK
    from app.db.chroma_client import chroma_client
    from app.services.memory_service import memory_service, openrouter_vektor

    fragen = [str(n.get("content") or "") for liste in verlauf.values() if isinstance(liste, list)
              for n in liste if isinstance(n, dict) and n.get("role") == "user" and n.get("content")][-anzahl:]
    benutzt: Counter = Counter()
    stark = schwach = ohne_vektor = 0
    for frage in fragen:
        gewaehlt = memory_service.retrieve_relevant_memories(frage, top_k=JE_ANTWORT)
        if not gewaehlt or gewaehlt[0]["such_modus"] != "vektor":
            ohne_vektor += 1
            continue
        # Die reine Aehnlichkeit, nicht ``relevanz``: Darin stecken Zuschlaege fuer Wichtigkeit und Termine.
        werte = chroma_client.vektor_score(openrouter_vektor(frage) or [])
        if not werte:
            ohne_vektor += 1
            continue
        benutzt.update(m["id"] for m in gewaehlt)
        bester = max(werte.get(m["id"], 0.0) for m in gewaehlt)
        stark += bester >= AEHNLICH_STARK
        schwach += bester < AEHNLICH_SCHWACH
    gemessen = len(fragen) - ohne_vektor
    return [
        f"Nachgestellte Fragen: {gemessen} ({ohne_vektor} ohne Bedeutungssuche, nicht gezaehlt)",
        f"Fragen mit klar passender Erinnerung: {stark}, ohne passende: {schwach}, dazwischen: {gemessen - stark - schwach}",
        f"Verschiedene Eintraege, die je in eine Auswahl kamen: {len(benutzt)}",
        f"Davon mindestens fuenfmal: {sum(n >= 5 for n in benutzt.values())}",
    ]


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Erinnerungen und Archiv vergleichen, nur Zahlen")
    p.add_argument("--fragen", type=int, default=0, help="so viele letzte Chatfragen nachstellen")
    wahl = p.parse_args(argv)
    logging.disable(logging.CRITICAL)           # Meldungen der Dienste koennten Inhalte nennen

    from app.db.chroma_client import chroma_client
    from app.services.archiv_suche import archiv_suche

    # Erst pruefen, dann verbinden: Das Verbinden legt einen fehlenden Speicher sonst leer an.
    if not os.path.isfile(chroma_client.store_path):
        print("Erinnerungsspeicher nicht gefunden")
        return 3
    aktiv = chroma_client.get_all_memories(limit=100000)
    try:
        with open(os.path.join(chroma_client.persist_dir, "conversations.json"), encoding="utf-8") as f:
            verlauf = json.load(f)
    except (OSError, ValueError):
        verlauf = {}
    verlauf = verlauf if isinstance(verlauf, dict) else {}

    for zeile in (*bestand(aktiv, len(chroma_client.papierkorb())), ueberschneidung(aktiv, archiv_suche),
                  *eigener_verlauf(verlauf, archiv_suche)):
        print(zeile)
    if wahl.fragen > 0:
        for zeile in nutzung(verlauf, wahl.fragen):
            print(zeile)
    print("fertig, nichts geaendert")
    return 0


if __name__ == "__main__":
    sys.exit(main())
