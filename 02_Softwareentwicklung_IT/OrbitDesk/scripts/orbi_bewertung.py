"""Versteht Orbis Modell noch, was gemeint ist? (#132)

Schickt erfundene Sätze mit Orbis echter Anweisung an ein Modell und prüft den Plan nach festen Regeln: richtiges Werkzeug, richtiges
Projekt, richtige Zahl der Schritte. Es wird nichts ausgeführt. Ein Richter-Modell gibt es nicht.

    python scripts/orbi_bewertung.py [--modell deepseek/deepseek-v4.1-flash-1214] [--schwelle 85]

Exit 0: Schwelle erreicht. 1: darunter. 2: nicht gemessen (kein Schlüssel oder zu viele Ausfälle).
Ein Lauf sind 12 kurze Aufrufe über den OpenRouter-Zugang von Orbi, geschätzt höchstens wenige Cent. Er läuft
nur von Hand, nicht auf GitHub: Dort liegt kein Schlüssel.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

THEMEN = ["orbitdesk", "concertify", "typefree"]
# Satz, erwartete Schritte als (Werkzeug, Projekt); `None`: kein Schritt, also Antwort oder Rückfrage.
FAELLE: list[tuple[str, list[tuple[str, str]] | None]] = [
    ("Für OrbitDesk drei Sachen: Die Schrift ist zu klein, die Liste hängt beim Öffnen, und die Randfarbe passt nicht.", [("aufgabe_anlegen", "orbitdesk")] * 3),
    ("Notier dir für Concertify, dass die Suche leer bleibt.", [("aufgabe_anlegen", "concertify")]),
    ("Mir ist aufgefallen, dass typeFREE beim zweiten Diktat hängt. Mach daraus eine Aufgabe.", [("aufgabe_anlegen", "typefree")]),
    ("Zwei neue Aufgaben: Bei Concertify fehlt das Datum, und bei typeFREE ist der Ton zu laut.", [("aufgabe_anlegen", "concertify"), ("aufgabe_anlegen", "typefree")]),
    ("Sag dem Chat von Concertify, er soll die Tests noch einmal laufen lassen.", [("chat_anweisen", "concertify")]),
    ("Setz den Master für typeFREE auf Codex.", [("master_setzen", "typefree")]),
    ("Übergib OrbitDesk an Codex.", [("thema_uebergeben", "orbitdesk")]),
    ("Der Ausführer bei Concertify soll Claude sein.", [("worker_setzen", "concertify")]),
    ("Setz bei OrbitDesk Codex als Prüfer ein.", [("pruefer_setzen", "orbitdesk")]),
    ("Leg bitte keine Aufgabe an, ich denke nur laut nach.", None),
    ("Danke, das war es erst einmal.", None),
    ("Wie funktioniert eigentlich eine Warteschlange?", None),
]


def bewerten(roh: str, soll: list[tuple[str, str]] | None) -> str:
    """Leer, wenn der Plan passt, sonst der Grund."""
    try:
        daten = json.loads(roh)
    except ValueError:
        return "kein gültiges JSON"
    if not isinstance(daten, dict):
        return "kein Plan"
    schritte = daten.get("schritte") or []
    if not isinstance(schritte, list) or not all(isinstance(s, dict) and isinstance(s.get("args") or {}, dict) for s in schritte):
        return "Schritte unlesbar"
    if soll is None:
        from orbitdesk import orbi_planer
        falsch = [s.get("werkzeug") for s in schritte if s.get("werkzeug") not in orbi_planer.WERKZEUGE or orbi_planer.WERKZEUGE[s["werkzeug"]].art != orbi_planer.LESEN]
        return f"wollte handeln: {falsch}" if falsch else ""
    ist = [(str(s.get("werkzeug")), str((s.get("args") or {}).get("thema") or "").lower()) for s in schritte]
    return "" if sorted(ist) == sorted(soll) else f"erwartet {soll}, bekommen {ist}"


def lauf(fragen: Callable[[str], str], faelle: list[tuple[str, Any]] = FAELLE, sagen: Callable[[str], None] = print) -> tuple[int, int, int]:
    """(richtig, geantwortet, ausgefallen). Ein Ausfall des Netzes ist kein Fehler des Modells."""
    richtig = geantwortet = ausgefallen = 0
    for satz, soll in faelle:
        ab = time.monotonic()
        try:
            roh = fragen(satz)
        except Exception as fehler:  # noqa: BLE001 - der Text könnte Zugangsdaten nennen, deshalb nur die Art
            ausgefallen += 1
            sagen(f"AUSFALL  {satz} ({type(fehler).__name__})")
            continue
        geantwortet += 1
        grund = bewerten(roh, soll)
        richtig += not grund
        sagen(f"{'gut    ' if not grund else 'FALSCH '}  {time.monotonic() - ab:4.1f} s  {satz}" + (f"\n         {grund}" if grund else ""))
    return richtig, geantwortet, ausgefallen


def ergebnis(richtig: int, geantwortet: int, ausgefallen: int, schwelle: float) -> int:
    if not geantwortet or ausgefallen > geantwortet / 4:
        return 2
    return 0 if richtig * 100 >= schwelle * geantwortet else 1


def main(argv: list[str] | None = None) -> int:
    from orbitdesk import modi, orbi_brain, orbi_sitzung
    p = argparse.ArgumentParser(description="Orbis Pläne mit erfundenen Sätzen bewerten")
    p.add_argument("--modell", default=modi.HERMES_MODELL)
    p.add_argument("--schwelle", type=float, default=85.0)
    a = p.parse_args(argv)
    if not (os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_TTS_KEY")):
        print("Nicht gemessen: In dieser Umgebung ist kein OpenRouter-Schlüssel gesetzt.")
        return 2
    wahl = orbi_brain.BrainWahl("openrouter_deepseek", "openrouter", a.modell, "Bewertung")
    sitzung = orbi_sitzung.Sitzung()

    def fragen(satz: str) -> str:
        nachrichten = sitzung._nachrichten(satz, THEMEN, None, "")
        return orbi_brain._http_aufrufen(orbi_brain._payload_bauen(nachrichten, wahl, True), wahl, 30, os.environ)
    r, g, w = lauf(fragen)
    code = ergebnis(r, g, w, a.schwelle)
    print(f"{a.modell}: {r} von {g} richtig, {w} ausgefallen. " + ("Schwelle erreicht." if code == 0 else "Unter der Schwelle." if code == 1 else "Nicht aussagekräftig."))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
