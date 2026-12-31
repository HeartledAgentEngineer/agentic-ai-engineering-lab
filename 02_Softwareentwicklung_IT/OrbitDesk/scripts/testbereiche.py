"""Bereichsaufteilung für schnelle lokale OrbitDesk-Tests und parallele Windows-CI (#176).

Teilt alle `tests/test_*.py`-Dateien eindeutig und vollständig auf vier Bereiche auf:
- `uebersicht_github` (Dashboard, Themenübersicht, GitHub-Workflow, CLI, Starter, Rollen)
- `uebergaben` (Assistent, Automatik, Besitz, Paare, Postfach, Hooks, Vorlauf)
- `quoten` (Kontingentmessung, Signale, Leiste, Symbol, Budgets, Matrix)
- `orbi` (Orbi-Sprachsteuerung, Brain, Chat-Inspektion, Proaktiv-Wächter)

Jede Testdatei landet deterministisch in genau einem Bereich (kein Doppeltest, kein Verlust).

`--passend` (#440, #605) ist der Kurztest vor dem Commit: Grundtest, geänderte Testdateien, die gleichnamigen Tests
geänderter Module und Tests, die eine geänderte Funktion beim Namen nennen (#664), höchstens zwei Minuten. Alles andere prüft GitHub vor dem Merge.
"""
from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
import tempfile
import time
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


OBERFLAECHE = "src/orbitdesk/oberflaeche/"
GRUNDTEST = (
    "tests/test_grundtest.py",
    "tests/test_version_konsistenz.py",
    "tests/test_umbenennung.py",
    "tests/test_klartext.py",
)
MIT_NUTZERN = ("orbi_sitzung",)
KURZTEST_SEKUNDEN = 120   # danach beginnt kein weiterer Test mehr; ein laufender darf zu Ende laufen
_kurztest: dict = {"ende": float("inf"), "offen": 0, "dateien": []}


def direkte_nutzer(module: list[str], wurzel: Path) -> list[str]:
    """#925: Direkte Nutzer ausgewählter Kernmodule (z. B. orbi_sitzung), kleinere/schnellere Tests zuerst."""
    ziel = [m for m in dict.fromkeys(module) if m in MIT_NUTZERN]
    if not ziel:
        return []
    muster = [re.compile(rf"(?:from\s+\S+\s+import\b[^\n]*\b{re.escape(m)}\b|\bimport\s+[^\n]*\b{re.escape(m)}\b|\b{re.escape(m)}\.)") for m in ziel]
    dateien = sorted((wurzel / "tests").glob("test_*.py"), key=lambda p: (p.stat().st_size, p.name))
    return [f"tests/{p.name}" for p in dateien if any(r.search(p.read_text(encoding="utf-8", errors="replace")) for r in muster)]


def passende(pfade: list[str], wurzel: Path) -> list[str]:
    """Testdateien für den Kurztest zu geänderten Pfaden (relativ zum Repo): Grundtest, geänderte Tests, gleichnamige Tests und direkte Nutzer."""
    vorne = f"02_Softwareentwicklung_IT/{wurzel.name}/"
    tests = sorted(f"tests/{p.name}" for p in (wurzel / "tests").glob("test_*.py"))
    eigene = [p[len(vorne):] for p in pfade if p.startswith(vorne) and p.endswith(".py")]
    namen = [Path(p).stem for p in eigene if not p.startswith("tests/")]
    if any(p.startswith(vorne + OBERFLAECHE) for p in pfade):      # HTML, CSS und JavaScript setzt leitwarte_ui zusammen (#860)
        namen.append("leitwarte_ui")
    gleichnamig = [t for t in tests if any(t == f"tests/test_{n}.py" or t.startswith(f"tests/test_{n}_") for n in namen)]
    # Reihenfolge zählt: Läuft die Zeit ab, fallen zuerst die nur verwandten Tests weg.
    return list(dict.fromkeys(t for t in (*GRUNDTEST, *eigene, *vom_pruefer(namen, wurzel), *gleichnamig, *direkte_nutzer(namen, wurzel)) if t in tests))


def vom_pruefer(module: list[str], wurzel: Path) -> list[str]:
    """#872: Tests eines fremden Prüfers nennen in ihrer Kennzeile die Module, für die sie geschrieben sind (`scripts/fremdtest.py`)."""
    treffer = []
    for p in sorted((wurzel / "tests").glob("test_fremd_*.py")):
        m = re.search(r"^# fremdtest: .* module=(\S*) ", p.read_text(encoding="utf-8", errors="replace"), re.M)
        if m and set(m[1].split(",")) & set(module):
            treffer.append(f"tests/{p.name}")
    return treffer


NAMENTLICH_HOECHSTENS = 12
_NAME = re.compile(r"^\s*(?:async\s+)?(?:def|function|class)\s+(\w+)|^\s*(?:var|let|const)\s+(\w+)\s*=\s*(?:async\s+)?function\b")


def geaenderte_namen(quelle: str, diff: str) -> set[str]:
    """Namen der Funktionen, Klassen und JS-Funktionen, in denen `diff` (ohne Umfeld, -U0) Zeilen ändert."""
    zeilen, namen = quelle.splitlines(), set()
    for ab, anzahl in re.findall(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", diff, re.M):
        for nr in range(int(ab), int(ab) + max(1, int(anzahl or 1))):
            if not 0 < nr <= len(zeilen) or not zeilen[nr - 1].strip():
                continue
            tiefe = len(zeilen[nr - 1]) - len(zeilen[nr - 1].lstrip()) + 1      # +1: die geänderte Zeile selbst kann die Definition sein
            for zeile in reversed(zeilen[:nr]):
                einzug = len(zeile) - len(zeile.lstrip())
                if zeile.strip() and einzug < tiefe:
                    if treffer := _NAME.match(zeile):
                        namen.add(treffer[1] or treffer[2])
                    tiefe = einzug
                if not tiefe:
                    break
    return {n for n in namen if len(n) > 3 and not n.startswith("__")}


def namentliche(pfade: list[str], wurzel: Path, schon: list[str]) -> list[str]:
    """#664: Tests, die eine geänderte Funktion nennen. Seltene Namen zählen mehr, denn sie sagen genauer, worum es geht."""
    vorne, namen, klartext = f"02_Softwareentwicklung_IT/{wurzel.name}/", set(), False
    for pfad in pfade:
        if not (pfad.startswith(vorne + "src/") and pfad.endswith((".py", ".js")) and (wurzel / pfad[len(vorne):]).is_file()):
            continue
        # gegen HEAD statt gegen den Index: getestet wird, was im Arbeitsbaum liegt
        diff = subprocess.run(["git", "diff", "HEAD", "-U0", "--no-ext-diff", "--no-color", "--", pfad[len(vorne):]], cwd=wurzel,
                              capture_output=True, encoding="utf-8", errors="replace", check=False).stdout or ""
        namen |= geaenderte_namen((wurzel / pfad[len(vorne):]).read_text(encoding="utf-8", errors="replace"), diff)
        klartext = klartext or bool(re.search(r"^\+.*\bWarten\(", diff, re.M))
    texte = {f"tests/{p.name}": set(re.findall(r"\w+", p.read_text(encoding="utf-8", errors="replace"))) for p in (wurzel / "tests").glob("test_*.py")}
    haeufig = {n: sum(n in t for t in texte.values()) for n in namen}
    wert = {datei: sum(1 / haeufig[n] for n in namen & worte) for datei, worte in texte.items() if namen & worte}
    if klartext and "tests/test_klartext.py" in texte:      # ein neuer Wartegrund braucht dort seinen Satz
        wert["tests/test_klartext.py"] = float("inf")
    return [d for d in sorted(wert, key=lambda d: (-wert[d], d)) if d not in schon]


# Die folgenden Hooks wirken nur, wenn der Kurztest diese Datei mit `-p scripts.testbereiche` als pytest-Erweiterung lädt.
def pytest_configure(config) -> None:
    _kurztest.update(ende=time.monotonic() + KURZTEST_SEKUNDEN, offen=0, dateien=[])


def pytest_runtest_setup(item) -> None:
    if time.monotonic() > _kurztest["ende"] and f"tests/{item.path.name}" not in GRUNDTEST:      # der Grundtest läuft immer
        import pytest
        _kurztest["offen"] += 1
        if item.path.name not in _kurztest["dateien"]:
            _kurztest["dateien"].append(item.path.name)
        pytest.skip("Zeitgrenze des Kurztests, prüft GitHub")


def pytest_terminal_summary(terminalreporter) -> None:
    if _kurztest["offen"]:
        terminalreporter.write_line(f"Zeitgrenze erreicht: {_kurztest['offen']} ausgewählte Tests übernimmt GitHub, aus: {', '.join(_kurztest['dateien'])}.")


def alle_nebeneinander(befehle: dict[str, list[str]], wurzel: Path) -> int:
    """Alle Bereiche gleichzeitig ausführen (#129); jede Ausgabe erscheint am Stück, rot sobald ein Bereich rot ist."""
    laeufe = {}
    for bereich, befehl in befehle.items():
        ausgabe = tempfile.TemporaryFile()
        laeufe[bereich] = (subprocess.Popen(befehl, cwd=wurzel, stdout=ausgabe, stderr=subprocess.STDOUT), ausgabe)
    rot = []
    for bereich, (prozess, ausgabe) in laeufe.items():
        code = prozess.wait()
        with ausgabe:
            ausgabe.seek(0)
            text = ausgabe.read().decode("utf-8", "replace")
        zeilen = text.splitlines()
        print(f"== {bereich}: {'grün' if code == 0 else f'ROT (Exit {code})'} {zeilen[-1] if zeilen else ''}", flush=True)
        if code:
            rot.append(bereich)
            print(text, flush=True)
    return 1 if rot else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OrbitDesk-Bereichstests auflisten, prüfen oder ausführen.")
    gruppe = parser.add_mutually_exclusive_group(required=True)
    gruppe.add_argument("--pruefen", action="store_true", help="Vollständigkeit und Eindeutigkeit der Aufteilung prüfen.")
    gruppe.add_argument("--liste", choices=BEREICHE, help="Testdateien eines Bereichs ausgeben.")
    gruppe.add_argument("--run", choices=BEREICHE, help="Pytest für einen Bereich ausführen.")
    gruppe.add_argument("--passend", action="store_true",
                        help="Kurztest zu den geänderten Pfaden (einer je Zeile auf der Standardeingabe) ausführen, höchstens zwei Minuten.")
    gruppe.add_argument("--alle", action="store_true", help="Alle Bereiche gleichzeitig ausführen.")
    parser.add_argument("pytest_args", nargs="*", help="Zusätzliche Argumente für pytest (nach --).")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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

    extra = [a for a in args.pytest_args if a != "--"]
    if args.passend:
        roh = sys.stdin.buffer.read().decode("utf-8", "replace")
        pfade = [z.strip() for z in roh.splitlines() if z.strip()]
        dateien = passende(pfade, wurzel)
        genannt = namentliche(pfade, wurzel, dateien)
        dateien += genannt[:NAMENTLICH_HOECHSTENS]
        gesamt = sum(len(v) for v in gruppen.values())
        print(f"Kurztest: {len(dateien)} von {gesamt} Testdateien. Die volle Suite, auch die übrigen {gesamt - len(dateien)}, "
              "prüft GitHub vor dem Merge.", flush=True)
        if genannt:
            print(f"Weil sie geänderte Funktionen nennen, dabei: {', '.join(Path(d).stem for d in genannt[:NAMENTLICH_HOECHSTENS])}"
                  + (f". Weitere {len(genannt) - NAMENTLICH_HOECHSTENS} prüft nur GitHub." if len(genannt) > NAMENTLICH_HOECHSTENS else "."), flush=True)
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "scripts.testbereiche", "-m", "not nur_github",
                               *dateien, *extra], cwd=wurzel, check=False).returncode
    if args.alle:
        ok, fehler = pruefen(wurzel / "tests")
        if not ok:
            print("\n".join(f"FEHLER: {m}" for m in fehler), file=sys.stderr)
            return 1
        # ohne gemeinsamen pytest-Zwischenspeicher: vier Läufe schrieben sonst in dieselben Dateien
        return alle_nebeneinander({b: [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *gruppen[b], *extra]
                                   for b in BEREICHE}, wurzel)
    befehl = [sys.executable, "-m", "pytest", "-q", *gruppen[args.run], *extra]
    return subprocess.run(befehl, cwd=wurzel, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
