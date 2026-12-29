"""Ein Prüfer aus einer anderen Modellfamilie schreibt eigene Tests für genau den neuen Teil (#872).

    python scripts/fremdtest.py schreiben 872 --pruefer codex     # Tests schreiben lassen und auswerten
    python scripts/fremdtest.py nachbessern 872 --hinweis "…"     # höchstens einmal: der Entwickler widerspricht einem roten Test
    python scripts/fremdtest.py auswerten 872                      # nach einer Korrektur am Code erneut
    python scripts/fremdtest.py anpassen 872 --hinweis "…"         # später: der Test muss mit dem Code mitwachsen, der Grund bleibt sichtbar
    python scripts/fremdtest.py pruefen                            # nichts abgeschwächt oder gelöscht, läuft auch auf GitHub

Der Prüfer bekommt das Ziel aus dem Issue und die Änderung, nicht die Begründung oder die Tests des Entwicklers. Die Tests bleiben als
`tests/test_fremd_<nr>.py` im Projekt und laufen auf GitHub mit. Ausgewertet wird zweimal: am alten und am neuen Stand. Nur ein Test, der
ohne die Änderung rot ist, prüft etwas Neues.

Neuer fremder Testcode läuft zuerst nur in Kopien. Verändert er dort Projektdateien, wird er abgelehnt, erst danach nimmt ihn der Kurztest im echten Ordner mit. Er läuft mit leerem Benutzerordner, ohne Schlüssel und nur mit erlaubten Importen. Das schützt vor Versehen, eine Sandbox ist es nicht.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

WURZEL = Path(__file__).resolve().parent.parent
VORNE = f"02_Softwareentwicklung_IT/{WURZEL.name}/"
MODELLE = {"codex": "gpt-6-sol", "claude": "sonnet"}      # beide über das vorhandene Abo
NAMEN = {"codex": "Codex", "claude": "Claude Code"}
TESTS_HOECHSTENS, DIFF_HOECHSTENS, ZEITGRENZE_S = 6, 120_000, 1200
_MARKE = re.compile(r"^# fremdtest: nr=(\d+) pruefer=(\w+) modell=(\S+) runde=(\d) module=(\S*) pruefsumme=([0-9a-f]{16})$", re.M)
_KOPF = "# Diese Tests hat ein fremder Prüfer geschrieben: "
_HINWEIS = "# Muss ein Test später mit dem Code mitwachsen, steht darunter eine Zeile „angepasst“ mit dem Grund."
_ANGEPASST = re.compile(r"^# angepasst ([0-9a-f]{16}): (\S.{9,})\n?", re.M)
ENTFERNT = "fremdtests_entfernt.txt"
_VERBOTEN_IM_AUFTRAG = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]|/home/|sk-or-|ghp_|github_pat_|BEGIN [A-Z ]*PRIVATE KEY", re.I)
ERLAUBT = {"__future__", "base64", "collections", "contextlib", "copy", "dataclasses", "datetime", "functools", "hashlib", "io", "itertools", "json",
           "math", "orbitdesk", "pathlib", "pytest", "queue", "re", "sqlite3", "string", "struct", "textwrap", "threading", "time", "types", "typing",
           "unittest", "zlib"}
GESPERRT = {"eval", "exec", "compile", "__import__", "breakpoint", "input", "home", "expanduser", "system", "popen", "Popen", "rmtree", "unlink", "rmdir",
            "undo"}


class Fehler(Exception):
    """Mit einem Satz, der den Grund nennt."""


@dataclass
class Auswertung:
    neu: list[str] = field(default_factory=list)            # ohne die Änderung rot, mit ihr grün
    absicherung: list[str] = field(default_factory=list)    # in beiden Ständen grün
    rot: dict[str, str] = field(default_factory=dict)       # mit der Änderung rot: zurück an den Entwickler
    uebersprungen: list[str] = field(default_factory=list)
    modul_neu: bool = False                                 # am alten Stand fehlte, was die Datei importiert
    abdeckung: tuple[int, int] | None = None                # berührte und messbare neue Zeilen

    @property
    def ok(self) -> bool:
        return bool(self.neu) and not self.rot


def _git(*args: str, roh: bool = False):
    erg = subprocess.run(["git", *args], cwd=WURZEL, capture_output=True, check=False)
    if erg.returncode:
        raise Fehler(f"git {args[0]} ist fehlgeschlagen: {erg.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return erg.stdout if roh else erg.stdout.decode("utf-8", "replace")


def datei(nr: int) -> Path:
    return WURZEL / "tests" / f"test_fremd_{nr}.py"


def ziel(nr: int) -> str:
    erg = subprocess.run(["gh", "issue", "view", str(nr), "--json", "title,body"], cwd=WURZEL, capture_output=True, encoding="utf-8", check=False)
    if erg.returncode:
        raise Fehler("Das Issue ist auf GitHub gerade nicht lesbar.")
    d = json.loads(erg.stdout)
    return f"{d['title']}\n\n{d['body']}"


def aenderung(basis: str) -> tuple[str, list[str]]:
    """Nur Programmcode. Tests, README und Commit-Texte zeigen, was der Entwickler dachte, und bleiben deshalb draußen."""
    if neu := _git("ls-files", "--others", "--exclude-standard", "--", "src").split():
        raise Fehler(f"Noch nicht vorgemerkt: {', '.join(neu)}. Erst `git add`, sonst sieht der Prüfer sie nicht.")
    diff = _git("diff", basis, "--no-ext-diff", "--no-color", "--", "src")
    geaendert = _git("diff", basis, "--name-only", "--", "src").splitlines()
    module = [Path(p).stem for p in geaendert if p.endswith(".py") and not p.endswith("__init__.py")]
    if "leitwarte_ui" not in module and any("/oberflaeche/" in p for p in geaendert):      # wird dort zusammengesetzt (#860)
        module.append("leitwarte_ui")
    if not module:
        raise Fehler("Am Programmcode hat sich nichts geändert.")
    if len(diff) > DIFF_HOECHSTENS:
        raise Fehler(f"Die Änderung ist mit {len(diff)} Zeichen zu groß für eine gezielte Prüfung. Teile das Issue.")
    return diff, module


def auftrag(zieltext: str, diff: str, module: list[str]) -> str:
    text = f"""Du bist Prüfer in einem fremden Projekt und sollst die Änderung unten zu brechen versuchen. Schreibe dafür eigene Tests.

Regeln:
- Leite aus dem Ziel ab, was versprochen ist. Prüfe dieses Verhalten, nicht die Umsetzung. Ein Test, der nur den Code nachspricht, ist wertlos.
- Höchstens {TESTS_HOECHSTENS} gezielte Tests, vor allem Grenzfälle, Fehlerwege, Datenverlust, doppelte Ausführung und falsche Empfänger.
- Mindestens ein Test muss ohne die Änderung scheitern.
- Alle Daten sind erfunden. Kein Netz, keine Unterprozesse, keine echten Programme, keine Dateien außerhalb von `tmp_path`.
- Erlaubte Importe: {', '.join(sorted(ERLAUBT))}. Gemeinsame Hilfen stehen in `tests/conftest.py`. Ersetze alles Äußere mit `monkeypatch`.
- Du darfst Dateien im Projekt lesen, aber nichts schreiben und nichts starten.
- Hältst du den Code an einer Stelle für falsch, schreibe trotzdem den Test, der das richtige Verhalten verlangt.
- Jeder Test hat einen deutschen Namen, der das erwartete Verhalten nennt.

Antworte nur mit einem einzigen Block ```python … ``` mit der vollständigen Testdatei.

Betroffene Module: {', '.join(module)}

# Ziel

{zieltext}

# Änderung

```diff
{diff}
```
"""
    if fund := _VERBOTEN_IM_AUFTRAG.search(text):
        raise Fehler(f"Der Auftrag enthält einen Pfad oder Schlüssel („{fund[0][:12]}…“). Er wird nicht verschickt.")
    return text


def _umgebung() -> dict[str, str]:
    from orbitdesk import orbi_harness
    return orbi_harness.umgebung()


def fragen(pruefer: str, text: str) -> str:
    from orbitdesk import orbi_harness
    anfang = orbi_harness.programm(pruefer)
    if not anfang:
        raise Fehler(f"{NAMEN[pruefer]} ist hier nicht installiert.")
    with tempfile.TemporaryDirectory(prefix="fremdtest-", ignore_cleanup_errors=True) as ordner:
        ausgabe = Path(ordner) / "antwort.txt"
        if pruefer == "codex":
            befehl = [*anfang, "exec", "--ephemeral", "-s", "read-only", "-m", MODELLE["codex"], "-c", "model_reasoning_effort=high", "-o", str(ausgabe), "-"]
        else:
            befehl = [*anfang, "-p", "--model", MODELLE["claude"], "--tools", "Read,Grep,Glob", "--strict-mcp-config", "--setting-sources", "",
                      "--no-session-persistence", "--disable-slash-commands"]
        try:
            erg = subprocess.run(befehl, cwd=WURZEL, input=text, capture_output=True, encoding="utf-8", errors="replace", env=_umgebung(),
                                 timeout=ZEITGRENZE_S, check=False)
        except subprocess.TimeoutExpired:
            raise Fehler(f"{NAMEN[pruefer]} hat nicht rechtzeitig geantwortet.") from None
        antwort = ausgabe.read_text(encoding="utf-8") if ausgabe.is_file() else erg.stdout
    if erg.returncode or not antwort.strip():
        raise Fehler(f"{NAMEN[pruefer]} hat nicht geantwortet (Exit {erg.returncode}).")
    return antwort


def testcode(antwort: str) -> str:
    bloecke = re.findall(r"```(?:python|py)\s*\n(.*?)\n```", antwort, re.S)
    if len(bloecke) != 1:
        raise Fehler(f"Erwartet war genau ein Python-Block, es kamen {len(bloecke)}.")
    code = bloecke[0].replace("\r\n", "\n").strip() + "\n"
    code_pruefen(code)
    return code


def code_pruefen(code: str) -> None:
    try:
        baum = ast.parse(code)
    except SyntaxError as f:
        raise Fehler(f"Der Test ist kein gültiges Python (Zeile {f.lineno}).") from None
    for k in ast.walk(baum):
        namen = [a.name for a in k.names] if isinstance(k, ast.Import) else [k.module or ""] if isinstance(k, ast.ImportFrom) else []
        if isinstance(k, ast.ImportFrom) and k.level or any(n.split(".")[0] not in ERLAUBT for n in namen):
            raise Fehler(f"Nicht erlaubter Import in Zeile {k.lineno}: {', '.join(namen) or 'relativ'}.")
        name = k.id if isinstance(k, ast.Name) else k.attr if isinstance(k, ast.Attribute) else ""
        if name in GESPERRT:
            raise Fehler(f"Nicht erlaubter Aufruf in Zeile {k.lineno}: {name}.")
    anzahl = sum(isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)) and k.name.startswith("test_") for k in ast.walk(baum))
    if not 0 < anzahl <= TESTS_HOECHSTENS:
        raise Fehler(f"Erwartet waren 1 bis {TESTS_HOECHSTENS} Tests, es kamen {anzahl}.")


def _summe(code: str) -> str:
    """Über den ganzen Code ohne die Begründungszeilen."""
    return hashlib.sha256(_ANGEPASST.sub("", code.replace("\r\n", "\n")).strip().encode("utf-8")).hexdigest()[:16]


def zusammensetzen(nr: int, pruefer: str, runde: int, module: list[str], code: str) -> str:
    return (f"{_KOPF}{NAMEN[pruefer]} am {date.today():%d.%m.%Y}. Der Entwickler ändert sie nicht.\n"
            f"{_HINWEIS}\n"
            f"# fremdtest: nr={nr} pruefer={pruefer} modell={MODELLE[pruefer]} runde={runde} module={','.join(module)} pruefsumme={_summe(code)}\n{code}")


def lesen(text: str) -> tuple[re.Match[str], str]:
    """Die Kennzeile ist immer die dritte, davor stehen nur zwei feste Kommentare. So kann über ihr kein ungeprüfter Code liegen."""
    text = text.replace("\r\n", "\n")
    m, zeilen = _MARKE.search(text), text.split("\n", 3)
    if not m or text[:m.start()].count("\n") != 2 or not zeilen[0].startswith(_KOPF) or zeilen[1] != _HINWEIS:
        raise Fehler("Die Kennzeile „# fremdtest: …“ fehlt oder steht nicht an ihrem Platz.")
    return m, text[m.end():]


def unveraendert(text: str) -> str:
    """Leer, wenn die Datei so ist, wie der Prüfer sie schrieb, oder die Änderung begründet ist. Sonst der Grund."""
    try:
        m, code = lesen(text)
    except Fehler as f:
        return str(f)
    gruende = _ANGEPASST.findall(code)
    if _summe(code) == (gruende[-1][0] if gruende else m[6]):      # jede Begründung gilt nur für genau einen Stand
        return ""
    return "Der Test des Prüfers wurde geändert. Nimm die Änderung zurück oder begründe sie mit `fremdtest.py anpassen`."


def pruefen(basis: str = "") -> list[str]:
    """Stimmen alle Prüfsummen? Mit `basis` zusätzlich: Wurde seitdem ein Test gelöscht, seine Kennzeile neu geschrieben oder eine Begründung entfernt?"""
    tests = WURZEL / "tests"
    funde = [f"{p.name}: {g}" for p in sorted(tests.glob("test_fremd_*.py")) if (g := unveraendert(p.read_text(encoding="utf-8")))]
    if not basis:
        return funde
    liste = tests / ENTFERNT
    erlaubt = {z.split(":", 1)[0].strip() for z in (liste.read_text(encoding="utf-8").splitlines() if liste.is_file() else []) if len(z.partition(":")[2].strip()) >= 10}
    for pfad in _git("ls-tree", "--name-only", basis, "tests/").splitlines():
        name = pfad.rsplit("/", 1)[-1]
        if not re.fullmatch(r"test_fremd_\d+\.py", name):
            continue
        if not (tests / name).is_file():
            if name not in erlaubt:
                funde.append(f"{name}: gelöscht. Hole den Test zurück oder nenne den Grund in tests/{ENTFERNT} („{name}: <Grund>“).")
            continue
        try:
            (alt, alter_code), (neu, neuer_code) = lesen(_git("show", f"{basis}:./tests/{name}")), lesen((tests / name).read_text(encoding="utf-8"))
        except Fehler:
            continue      # eine kaputte Kennzeile ist oben schon gemeldet
        vorher = _ANGEPASST.findall(alter_code)
        if alt[0] != neu[0] or _ANGEPASST.findall(neuer_code)[:len(vorher)] != vorher:
            funde.append(f"{name}: Kennzeile oder frühere Begründung geändert. Beides bleibt, wie es war.")
    return funde


def anpassen(nr: int, grund: str) -> None:
    grund = " ".join(grund.split())
    if len(grund) < 10:
        raise Fehler("Die Begründung ist zu kurz.")
    text = datei(nr).read_text(encoding="utf-8").replace("\r\n", "\n")
    m, code = lesen(text)
    if not unveraendert(text):
        raise Fehler("Am Test hat sich nichts geändert.")
    code_pruefen(code)
    ende = max((t.end() for t in _ANGEPASST.finditer(text)), default=m.end() + 1)
    datei(nr).write_text(f"{text[:ende]}# angepasst {_summe(code)}: {grund}\n{text[ende:]}", encoding="utf-8", newline="\n")


# --- Auswerten ------------------------------------------------------------------------------------------------------

def _pytest(ordner: Path, dateien: list[str], abdeckung: Path | None = None) -> dict[str, tuple[str, str]]:
    """Testname zu (grün, rot, übersprungen, laden) und Meldung. Eigener leerer Benutzerordner, keine Schlüssel, kurzer Suchpfad."""
    with tempfile.TemporaryDirectory(prefix="fremdlauf-", ignore_cleanup_errors=True) as heim:
        git = shutil.which("git")
        umgebung = {k: v for k, v in _umgebung().items() if k.upper() in {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL"}}
        umgebung |= {k: heim for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR", "ORBITDESK_DATEN")}
        umgebung |= {"PATH": os.pathsep.join([str(Path(sys.executable).parent), *([str(Path(git).parent)] if git else [])]),
                     "PYTHONPATH": str(ordner / "src"), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        bericht = Path(heim) / "bericht.xml"
        messen = ["-m", "coverage", "run", f"--data-file={abdeckung}", f"--source={ordner / 'src'}"] if abdeckung else []
        subprocess.run([sys.executable, *messen, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", f"--junitxml={bericht}",
                        f"--basetemp={Path(heim) / 'pt'}", *dateien],
                       cwd=ordner, env=umgebung, capture_output=True, timeout=300, check=False)
        if not bericht.is_file():
            raise Fehler("Die Tests ließen sich nicht starten.")
        erg: dict[str, tuple[str, str]] = {}
        for fall in ET.parse(bericht).getroot().iter("testcase"):
            art, meldung = "grün", ""
            for kind in fall:
                if kind.tag in ("failure", "error"):
                    art, meldung = "rot", (kind.get("message") or "").strip()[:300]
                    if not fall.get("classname"):      # beim Laden: nur ein fehlender Import zeigt, dass es den Teil vorher nicht gab
                        art = "import" if re.search(r"^E\s+(ModuleNotFoundError|ImportError)\b", kind.text or "", re.M) else "laden"
                elif kind.tag == "skipped":
                    art = "übersprungen"
            erg[str(fall.get("name"))] = (art, meldung)
        return erg


def _alter_stand(basis: str, ziel_ordner: Path) -> Path:
    with tarfile.open(fileobj=io.BytesIO(_git("archive", "--format=tar", basis, ".", roh=True))) as archiv:      # im Projektordner: nur dieses Projekt
        archiv.extractall(ziel_ordner, filter="data")
    return ziel_ordner


def _abdruck(ordner: Path) -> dict[str, str]:
    return {p.relative_to(ordner).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in ordner.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def _neuer_stand(ziel_ordner: Path) -> Path:
    """Kopie des Arbeitsstands. Schreibt ein Test versehentlich um sich, trifft es nur sie."""
    for name in _git("ls-files", "-z").split("\0"):
        if name and (WURZEL / name).is_file():
            (ziel_ordner / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(WURZEL / name, ziel_ordner / name)
    return ziel_ordner


def einordnen(alt: dict[str, tuple[str, str]], neu: dict[str, tuple[str, str]]) -> Auswertung:
    a = Auswertung(modul_neu=any(art == "import" for art, _ in alt.values()))
    for name, (art, meldung) in neu.items():
        if art in ("rot", "laden", "import"):
            a.rot[name] = meldung
        elif art == "übersprungen":
            a.uebersprungen.append(name)
        elif a.modul_neu or alt.get(name, ("fehlt", ""))[0] == "rot":      # fehlt er am alten Stand, beweist das nichts
            a.neu.append(name)
        else:
            a.absicherung.append(name)
    return a


def neue_zeilen(diff: str) -> dict[str, set[int]]:
    """Hinzugefügte Zeilen je Datei aus `git diff -U0`."""
    erg: dict[str, set[int]] = {}
    pfad = ""
    for zeile in diff.splitlines():
        if zeile.startswith("+++ "):
            pfad = zeile[6:] if zeile.startswith("+++ b/") else ""
        elif pfad and (m := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", zeile)):
            erg.setdefault(pfad, set()).update(range(int(m[1]), int(m[1]) + int(m[2] or 1)))
    return erg


def _abdeckung(basis: str, stand: Path, dateien: list[str]) -> tuple[int, int] | None:
    """Wie viele neue Python-Zeilen die passenden Tests berühren. Ohne `coverage` None. JavaScript in Zeichenketten zählt nicht."""
    try:
        import coverage
    except ImportError:
        return None
    with tempfile.TemporaryDirectory(prefix="abdeckung-", ignore_cleanup_errors=True) as ordner:
        daten = Path(ordner) / "daten"
        _pytest(stand, dateien, daten)
        messung = coverage.Coverage(data_file=str(daten))
        messung.load()
        getroffen = gesamt = 0
        for pfad, zeilen in neue_zeilen(_git("diff", basis, "-U0", "--relative", "--no-ext-diff", "--no-color", "--", "src")).items():
            if pfad.endswith(".py") and (stand / pfad).is_file():
                _, messbar, _, fehlend, _ = messung.analysis2(str(stand / pfad))
                gesamt += len(zeilen & set(messbar))
                getroffen += len((zeilen & set(messbar)) - set(fehlend))
        return getroffen, gesamt


def auswerten(nr: int, basis: str) -> Auswertung:
    if grund := unveraendert(datei(nr).read_text(encoding="utf-8")):
        raise Fehler(grund)
    name = f"tests/{datei(nr).name}"
    with tempfile.TemporaryDirectory(prefix="fremdstand-", ignore_cleanup_errors=True) as ordner:
        ablage = Path(ordner).resolve()
        (ablage / "alt").mkdir()
        alt, neu = _alter_stand(basis, ablage / "alt"), _neuer_stand(ablage / "neu")
        shutil.copy(datei(nr), alt / name)
        shutil.copy(datei(nr), neu / name)
        shutil.copy(WURZEL / "tests" / "conftest.py", alt / "tests" / "conftest.py")
        vorher = _abdruck(neu)
        am_neuen = _pytest(neu, [name])
        nachher = _abdruck(neu)
        if beruehrt := sorted(p for p in vorher.keys() | nachher.keys() if vorher.get(p) != nachher.get(p)):
            raise Fehler(f"Der Test verändert Projektdateien, erlaubt ist nur `tmp_path`: {', '.join(beruehrt[:3])}")
        erg = einordnen(_pytest(alt, [name]), am_neuen)
        if erg.ok:
            import testbereiche
            geaendert = _git("diff", basis, "--name-only", "--", ".").splitlines()
            erg.abdeckung = _abdeckung(basis, neu, list(dict.fromkeys([name, *testbereiche.passende(geaendert, WURZEL)])))
    return erg


def bericht(nr: int, a: Auswertung) -> str:
    """Absatz für den Pull Request."""
    m, code = lesen(datei(nr).read_text(encoding="utf-8"))
    bestanden = len(a.neu) + len(a.absicherung)
    zeilen = [f"**Eigene Tests vom Prüfer: {bestanden} bestanden**, {len(a.rot)} nicht. Geschrieben von {NAMEN[m[2]]} (`{m[3]}`), "
              f"Runde {m[4]}, in `tests/{datei(nr).name}`.",
              f"- Ohne die Änderung rot: {len(a.neu)}" + (" (das Modul gab es vorher nicht)" if a.modul_neu else "") + f". Zusätzliche Absicherung: {len(a.absicherung)}."]
    if a.abdeckung and a.abdeckung[1]:
        zeilen.append(f"- Neue Python-Zeilen, die von den passenden Tests berührt werden: {a.abdeckung[0]} von {a.abdeckung[1]} "
                      f"({round(100 * a.abdeckung[0] / a.abdeckung[1])} %). JavaScript ist darin nicht messbar.")
    zeilen += [f"- Vom Entwickler angepasst: {grund}" for _, grund in _ANGEPASST.findall(code)]
    if a.uebersprungen:
        zeilen.append(f"- Hier übersprungen: {len(a.uebersprungen)}.")
    zeilen += [f"- Rot: `{n}`: {t}" for n, t in a.rot.items()]
    return "\n".join(zeilen)


def schreiben(nr: int, basis: str, pruefer: str, *, frage: Callable[[str, str], str] = fragen, zieltext: str = "") -> None:
    if datei(nr).exists():
        raise Fehler(f"{datei(nr).name} gibt es schon. Nutze `auswerten` oder einmal `nachbessern`.")
    diff, module = aenderung(basis)
    code = testcode(frage(pruefer, auftrag(zieltext or ziel(nr), diff, module)))
    datei(nr).write_text(zusammensetzen(nr, pruefer, 1, module, code), encoding="utf-8", newline="\n")


def nachbessern(nr: int, basis: str, hinweis: str, *, frage: Callable[[str, str], str] = fragen, zieltext: str = "") -> None:
    m, alt = lesen(datei(nr).read_text(encoding="utf-8"))
    if _summe(alt) != m[6]:
        raise Fehler("Der Test wurde von Hand geändert. Nimm das erst zurück.")
    if int(m[4]) >= 2:
        raise Fehler("Eine Nachprüfung gab es schon. Jetzt entscheidet der Master und begründet es im Pull Request.")
    diff, module = aenderung(basis)
    text = auftrag(zieltext or ziel(nr), diff, module) + f"""
# Deine Tests aus der ersten Runde

```
{alt.strip()}
```

# Einwand des Entwicklers

{hinweis}

Prüfe den Einwand am Code. Ist dein Test falsch, berichtige ihn. Ist er richtig, lass ihn unverändert. Antworte wieder mit der vollständigen Testdatei.
"""
    if _VERBOTEN_IM_AUFTRAG.search(hinweis):
        raise Fehler("Der Hinweis enthält einen Pfad oder Schlüssel. Er wird nicht verschickt.")
    code = testcode(frage(m[2], text))
    datei(nr).write_text(zusammensetzen(nr, m[2], 2, module, code), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Tests von einem fremden Prüfer schreiben lassen und auswerten.")
    p.add_argument("befehl", choices=("schreiben", "nachbessern", "auswerten", "anpassen", "pruefen"))
    p.add_argument("nr", type=int, nargs="?")
    p.add_argument("--basis", default="origin/main")
    p.add_argument("--pruefer", choices=tuple(MODELLE), default="codex", help="Andere Modellfamilie als der Entwickler.")
    p.add_argument("--hinweis", default="")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path[:0] = [str(WURZEL / "src"), str(WURZEL / "scripts")]
    if a.befehl == "pruefen":
        try:
            funde = pruefen(_git("merge-base", a.basis, "HEAD").strip())
        except Fehler as f:
            funde = [str(f)]
        print("\n".join(funde) or "Alle Tests der Prüfer sind unverändert.")
        return 1 if funde else 0
    if not a.nr:
        p.error("Welches Issue?")
    try:
        if a.befehl == "anpassen":
            anpassen(a.nr, a.hinweis)
            print("Der Grund steht jetzt im Test und im Bericht.")
            return 0
        basis = _git("merge-base", a.basis, "HEAD").strip()
        if a.befehl == "schreiben":
            schreiben(a.nr, basis, a.pruefer)
        elif a.befehl == "nachbessern":
            if not a.hinweis:
                p.error("Der Widerspruch braucht eine Begründung (--hinweis).")
            nachbessern(a.nr, basis, a.hinweis)
        erg = auswerten(a.nr, basis)
    except Fehler as f:
        print(f"Abgebrochen: {f}", file=sys.stderr)
        return 2
    print(bericht(a.nr, erg))
    if erg.rot:
        print("\nZurück an den Entwickler: Code berichtigen und `auswerten`, oder einmal begründet widersprechen mit `nachbessern`.")
        return 3
    if not erg.neu:
        print("\nKein Test ist ohne die Änderung rot. Er prüft also nichts Neues.")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
