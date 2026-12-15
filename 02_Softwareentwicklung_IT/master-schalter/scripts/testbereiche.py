"""Bereichsaufteilung für schnelle lokale OrbitDesk-Tests und parallele Windows-CI (#176).

Teilt alle `tests/test_*.py`-Dateien eindeutig und vollständig auf vier Bereiche auf:
- `uebersicht_github` (Dashboard, Themenübersicht, GitHub-Workflow, CLI, Starter, Rollen)
- `uebergaben` (Assistent, Automatik, Besitz, Paare, Postfach, Hooks, Vorlauf)
- `quoten` (Kontingentmessung, Signale, Leiste, Symbol, Budgets, Matrix)
- `orbi` (Orbi-Sprachsteuerung, Brain, Chat-Inspektion, Proaktiv-Wächter)

Jede Testdatei landet deterministisch in genau einem Bereich (kein Doppeltest, kein Verlust).
"""
from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from pathlib import Path

BEREICHE: tuple[str, ...] = ("uebersicht_github", "uebergaben", "quoten", "orbi")

# Geordnete Musterregeln; erster Treffer gewinnt, unbekannte neue Testdateien fallen
# deterministisch in `uebersicht_github`, damit kein neuer Test still verloren geht.
_REGELN: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "orbi",
        (
            "test_orbi_*.py",
            "test_sprach_*.py",
            "test_proaktiv_*.py",
            "test_chat_*.py",
            "test_desktop_steuerung.py",
        ),
    ),
    (
        "quoten",
        (
            "test_signale*.py",
            "test_claude_messen*.py",
            "test_claude_anmeldung*.py",
            "test_codex_messen*.py",
            "test_limit_*.py",
            "test_limits_*.py",
            "test_kosten_budget*.py",
            "test_messfehler*.py",
            "test_symbol*.py",
            "test_leiste*.py",
            "test_matrix_konfiguration*.py",
            "test_modelle*.py",
        ),
    ),
    (
        "uebergaben",
        (
            "test_uebergabe*.py",
            "test_hop_kette*.py",
            "test_kaskade*.py",
            "test_assistent*.py",
            "test_automatik*.py",
            "test_agy_*.py",
            "test_claude_hook*.py",
            "test_claude_vorlauf*.py",
            "test_codex_senden*.py",
            "test_orbitdesk_vorlauf*.py",
            "test_ack*.py",
            "test_alle*.py",
            "test_auftraege*.py",
            "test_modi*.py",
            "test_paare*.py",
            "test_postfach*.py",
            "test_rueckgabe*.py",
            "test_thema_ohne_paar*.py",
            "test_vorgaenge*.py",
            "test_wartet*.py",
            "test_wechsel*.py",
            "test_zustand*.py",
        ),
    ),
    (
        "uebersicht_github",
        (
            "test_uebersicht*.py",
            "test_github_workflow*.py",
            "test_themenstatus_uebersicht*.py",
            "test_fenster*.py",
            "test_dialog*.py",
            "test_kurz*.py",
            "test_anzeige*.py",
            "test_cli*.py",
            "test_orbitdesk_starter*.py",
            "test_rollen*.py",
            "test_pruefer_wahl*.py",
            "test_arbeitsweise*.py",
            "test_ziele*.py",
            "test_entscheidungen*.py",
            "test_entscheidungs_deck*.py",
            "test_mobile_*.py",
            "test_protokoll*.py",
            "test_mcp_server*.py",
            "test_bereichstests*.py",
        ),
    ),
)


def projekt_wurzel() -> Path:
    return Path(__file__).resolve().parent.parent


def bereich_fuer_datei(dateiname: str) -> str:
    for bereich, muster in _REGELN:
        if any(fnmatch.fnmatch(dateiname, m) for m in muster):
            return bereich
    return "uebersicht_github"


def aufteilen(tests_dir: Path | None = None) -> dict[str, list[str]]:
    basis = tests_dir if tests_dir is not None else projekt_wurzel() / "tests"
    gruppen: dict[str, list[str]] = {b: [] for b in BEREICHE}
    for pfad in sorted(basis.glob("test_*.py"), key=lambda p: p.name):
        gruppen[bereich_fuer_datei(pfad.name)].append(f"tests/{pfad.name}")
    return gruppen


def pruefen(tests_dir: Path | None = None) -> tuple[bool, list[str]]:
    basis = tests_dir if tests_dir is not None else projekt_wurzel() / "tests"
    alle = sorted(f"tests/{p.name}" for p in basis.glob("test_*.py"))
    gruppen = aufteilen(basis)
    fehler: list[str] = []

    gesehen: dict[str, str] = {}
    for bereich in BEREICHE:
        dateien = gruppen[bereich]
        if not dateien:
            fehler.append(f"Bereich '{bereich}' ist leer.")
        for datei in dateien:
            if datei in gesehen:
                fehler.append(f"Doppelt zugeordnet: {datei} ({gesehen[datei]} und {bereich})")
            gesehen[datei] = bereich

    zugeordnet = sorted(gesehen.keys())
    fehlend = sorted(set(alle) - set(zugeordnet))
    ueberzaehlig = sorted(set(zugeordnet) - set(alle))
    if fehlend:
        fehler.append(f"Nicht zugeordnet: {', '.join(fehlend)}")
    if ueberzaehlig:
        fehler.append(f"Unbekannte Dateien: {', '.join(ueberzaehlig)}")
    return not fehler, fehler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OrbitDesk-Bereichstests auflisten, prüfen oder ausführen.")
    gruppe = parser.add_mutually_exclusive_group(required=True)
    gruppe.add_argument("--pruefen", action="store_true", help="Vollständigkeit und Eindeutigkeit der Aufteilung prüfen.")
    gruppe.add_argument("--liste", choices=BEREICHE, help="Testdateien eines Bereichs ausgeben.")
    gruppe.add_argument("--run", choices=BEREICHE, help="Pytest für einen Bereich ausführen.")
    parser.add_argument("pytest_args", nargs="*", help="Zusätzliche Argumente für pytest (nach --).")
    args = parser.parse_args(argv)

    wurzel = projekt_wurzel()
    gruppen = aufteilen(wurzel / "tests")

    if args.pruefen:
        ok, fehler = pruefen(wurzel / "tests")
        gesamt = sum(len(v) for v in gruppen.values())
        for b in BEREICHE:
            print(f"{b}: {len(gruppen[b])} Dateien")
        print(f"Gesamt: {gesamt} Testdateien")
        if not ok:
            for meldung in fehler:
                print(f"FEHLER: {meldung}", file=sys.stderr)
            return 1
        return 0

    if args.liste:
        for datei in gruppen[args.liste]:
            print(datei)
        return 0

    dateien = gruppen[args.run]
    extra = [a for a in args.pytest_args if a != "--"]
    befehl = [sys.executable, "-m", "pytest", "-q", *dateien, *extra]
    return subprocess.run(befehl, cwd=wurzel, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
