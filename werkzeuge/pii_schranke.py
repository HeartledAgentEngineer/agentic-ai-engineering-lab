#!/usr/bin/env python3
"""PII-Schranke: blockiert Personendaten vor dem Commit und im Pull Request.

Aufruf (im Repo, nur Standardbibliothek, Python 3.10+):

    python werkzeuge/pii_schranke.py --staged        # Index (Pre-Commit-Hook)
    python werkzeuge/pii_schranke.py --diff <basis>  # <basis>...HEAD (CI im PR)
    python werkzeuge/pii_schranke.py --alles         # alle getrackten Dateien

Exit 0 = keine Funde, 1 = mindestens ein Fund, 2 = Bedienungs- oder Prüfstandfehler
(fail-closed: der Aufrufer bricht auch dann ab).

Kategorien: a) Windows-Benutzerpfad mit Namen, b) E-Mail-Adresse, c) Zugangsschlüssel,
d) deutsche Mobilnummer, e) verbotene Dateien, f) Personennamen (nur lokal).

Zeilen mit der Markierung ``pii-schranke: erlaubt`` werden übersprungen (nur für
absichtlich synthetische Werte). Die Ausgabe maskiert Funde; Namen aus Kategorie f)
werden nie ausgegeben, auch nicht der Zeilentext.
"""
from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple

MARKIERUNG = "pii-schranke: erlaubt"
ERLAUBT_DATEI = Path(".githooks") / "pii-erlaubt.txt"
NAMEN_LOKAL_DATEI = Path(".githooks") / "pii-namen.local.txt"
PERSONEN_ORDNER = Path("02_Softwareentwicklung_IT") / "personal_ai_agent" / "backend"
PERSONEN_DATEI = "personen.local.json"
UEBERSPRUNGENE_ORDNER = {".git", ".venv", "venv", "node_modules", "__pycache__"}

# --- eingebaute Erlaubt-Werte (erweiterbar über .githooks/pii-erlaubt.txt) -----------
STD_NUTZER = {
    "testnutzer", "public", "default", "all users",
}
STD_DOMAINS = {
    "example.com", "example.org", "example.net", "beispiel.de",
    "users.noreply.github.com", "s.whatsapp.net",
    # reservierte Endungen nach RFC 2606: nie echte Adressen
    "invalid", "test", "example", "localhost",
}
STD_ADRESSEN = {"git@github.com"}
STD_PRAEFIXE = {"noreply@"}
STD_TESTNUMMERN = {"+4915100000001"}

# --- Muster -------------------------------------------------------------------------
RE_PFAD = re.compile(
    r"(?:(?<![A-Za-z0-9])[A-Za-z]:(?:\\+|/)|(?<![\w/])(?:/mnt)?/[A-Za-z]/)Users(?:\\+|/)"
    r"([^\\/\s\"'`|*?<>]+)",
    re.IGNORECASE,
)
RE_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]+@((?:[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,})"
    r"(?![A-Za-z0-9\-])"
)
RE_SCHLUESSEL = [
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}"),
    re.compile(r"(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9\-]{8,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
RE_MOBIL = re.compile(
    r"(?<![\w+\-./])(?:\+49|0049|0)[ ]?1[567]\d(?:[ \-/]?\d){7,9}(?!\d)"
)

KAT_PFAD = "Windows-Benutzerpfad"
KAT_EMAIL = "E-Mail-Adresse"
KAT_SCHLUESSEL = "Zugangsschluessel"
KAT_MOBIL = "Mobilnummer"
KAT_DATEI = "Verbotene Datei"
KAT_NAME = "Personenname"


class Fund(NamedTuple):
    datei: str
    zeile: int  # 0 = Dateiname (keine Zeile)
    kategorie: str
    text: str


class Fehler(Exception):
    """Bedienungs- oder Prüfstandfehler (Exit 2)."""


def maskiere(text: str) -> str:
    return text[:3] + "***"


# --- Git ----------------------------------------------------------------------------
def git(args: list[str], cwd: str | None = None) -> bytes:
    try:
        erg = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
    except OSError as exc:
        raise Fehler(f"git nicht ausführbar: {exc}") from exc
    if erg.returncode != 0:
        meldung = erg.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Fehler(f"git {' '.join(args[:3])} endete mit Exit {erg.returncode}: "
                     f"{meldung[-1] if meldung else '(keine Meldung)'}")
    return erg.stdout


def repo_wurzeln() -> tuple[str, str | None]:
    """Arbeitsbaum-Wurzel und (falls anders) Wurzel des Hauptordners."""
    wurzel = git(["rev-parse", "--show-toplevel"]).decode("utf-8", "replace").strip()
    if not wurzel:
        raise Fehler("Kein Git-Arbeitsbaum gefunden.")
    haupt: str | None = None
    try:
        gemeinsam = git(["rev-parse", "--path-format=absolute", "--git-common-dir"],
                        cwd=wurzel).decode("utf-8", "replace").strip()
        if gemeinsam and os.path.basename(os.path.normpath(gemeinsam)) == ".git":
            kandidat = os.path.dirname(os.path.normpath(gemeinsam))
            if os.path.normcase(os.path.realpath(kandidat)) != os.path.normcase(
                    os.path.realpath(wurzel)):
                haupt = kandidat
    except Fehler:
        haupt = None
    return wurzel, haupt


def dekodiere(daten: bytes) -> str:
    return daten.decode("utf-8", "replace")


def hinzugefuegte_zeilen(diff_text: str) -> Iterator[tuple[str, int, str]]:
    """(Pfad, Zeilennummer, Text) je hinzugefügter Zeile aus ``git diff -U0 --no-prefix``."""
    pfad: str | None = None
    kopf = False
    nummer = 0
    for zeile in diff_text.split("\n"):
        if zeile.startswith("diff --git "):
            kopf, pfad = True, None
            continue
        if kopf:
            if zeile.startswith("+++ "):
                ziel = zeile[4:].split("\t")[0].rstrip("\r")
                if len(ziel) >= 2 and ziel[0] == '"' and ziel[-1] == '"':
                    ziel = ziel[1:-1]
                pfad = None if ziel == "/dev/null" else ziel
                continue
            if zeile.startswith("@@"):
                kopf = False
            else:
                continue
        if zeile.startswith("@@"):
            treffer = re.match(r"@@ -\S+ \+(\d+)(?:,\d+)? @@", zeile)
            nummer = int(treffer.group(1)) if treffer else 0
            continue
        if pfad is not None and zeile.startswith("+"):
            yield pfad, nummer, zeile[1:].rstrip("\r")
            nummer += 1


def ist_binaer(daten: bytes) -> bool:
    return b"\x00" in daten[:8000]


# --- Erlaubt-Liste ------------------------------------------------------------------
class Erlaubt:
    def __init__(self) -> None:
        self.nutzer = set(STD_NUTZER)
        self.domains = set(STD_DOMAINS)
        self.adressen = set(STD_ADRESSEN)
        self.praefixe = set(STD_PRAEFIXE)
        self.nummern = set(STD_TESTNUMMERN)

    def lade(self, datei: Path) -> None:
        if not datei.is_file():
            return
        for roh in dekodiere(datei.read_bytes()).splitlines():
            zeile = roh.split("#", 1)[0].strip()
            if ":" not in zeile:
                continue
            art, wert = (t.strip().lower() for t in zeile.split(":", 1))
            if not wert:
                continue
            if art == "domain":
                self.domains.add(wert)
            elif art == "adresse":
                self.adressen.add(wert)
            elif art == "praefix":
                self.praefixe.add(wert)
            elif art == "nutzer":
                self.nutzer.add(wert)

    def nutzer_ok(self, name: str) -> bool:
        name = name.rstrip(".,;:)]}'\"“”»«").lower()
        # Auslassungszeichen („/c/Users/…“) und leere Namen sind Platzhalter.
        return (not name.strip(".…") or name[0] in "<{%$" or name in self.nutzer)

    def email_ok(self, adresse: str, domain: str) -> bool:
        adresse, domain = adresse.lower(), domain.lower()
        if adresse in self.adressen or any(adresse.startswith(p) for p in self.praefixe):
            return True
        return any(domain == d or domain.endswith("." + d) for d in self.domains)


# --- Namen (Kategorie f) ------------------------------------------------------------
def _strings(wert: object) -> Iterator[str]:
    if isinstance(wert, str):
        yield wert
    elif isinstance(wert, dict):
        for schluessel, inhalt in wert.items():
            if schluessel == "_hinweis":
                continue
            yield from _strings(inhalt)
    elif isinstance(wert, list):
        for inhalt in wert:
            yield from _strings(inhalt)


def finde_personen_dateien(wurzel: str) -> list[Path]:
    start = Path(wurzel) / PERSONEN_ORDNER
    treffer: list[Path] = []
    if not start.is_dir():
        return treffer
    for ordner, unterordner, dateien in os.walk(start):
        unterordner[:] = sorted(u for u in unterordner if u not in UEBERSPRUNGENE_ORDNER)
        if PERSONEN_DATEI in dateien:
            treffer.append(Path(ordner) / PERSONEN_DATEI)
    return treffer


def lade_namen(quellen: Iterable[Path]) -> list[str]:
    """Nummerierte Liste der Namen. Inhalte werden nie ausgegeben."""
    namen: list[str] = []
    for quelle in quellen:
        try:
            if quelle.name == PERSONEN_DATEI:
                roh = json.loads(dekodiere(quelle.read_bytes()))
                kandidaten = list(_strings(roh))
            else:
                kandidaten = [z.split("#", 1)[0].strip()
                              for z in dekodiere(quelle.read_bytes()).splitlines()]
        except (OSError, ValueError) as exc:
            raise Fehler(f"Namensquelle nicht lesbar ({type(exc).__name__}); "
                         f"Prüfung f) wäre sonst still aus.") from exc
        for name in kandidaten:
            name = name.strip()
            if len(name) >= 3 and any(c.isalpha() for c in name):
                namen.append(name)
    # Einzelteile ab 4 Zeichen hinten anhängen (die Nummern ganzer Einträge bleiben stabil):
    # Ein Vorname steht oft allein, etwa in JID_<NAME>.
    for name in list(namen):
        for teil in re.split(r"[\s,;/|@]+", name):
            teil = teil.strip(".-()")
            if len(teil) >= 4 and not teil.isdigit() and teil not in namen:
                namen.append(teil)
    return namen


# Grenze sind Nicht-Buchstaben: Unterstrich und Ziffern trennen also (JID_NAME, name2).
_KEIN_BUCHSTABE_DAVOR = r"(?<![^\W\d_])"
_KEIN_BUCHSTABE_DANACH = r"(?![^\W\d_])"


def namen_muster(namen: list[str]) -> list[tuple[int, re.Pattern[str]]]:
    return [(i, re.compile(_KEIN_BUCHSTABE_DAVOR + re.escape(n) + _KEIN_BUCHSTABE_DANACH,
                           re.IGNORECASE))
            for i, n in enumerate(namen, start=1)]


# --- Prüfung ------------------------------------------------------------------------
def verbotene_datei(pfad: str) -> str | None:
    p = pfad.replace("\\", "/").lower().removeprefix("./")
    teile = [t for t in p.split("/") if t]
    if not teile:
        return None
    name = teile[-1]
    ordner = teile[:-1]
    if name == PERSONEN_DATEI:
        return "personen.local.json"
    if name == ".env" or (name.startswith(".env.") and name not in (
            ".env.example", ".env.sample", ".env.template")):
        return ".env"
    for endung in (".log", ".db", ".sqlite", ".sqlite3"):
        if name.endswith(endung):
            return "*" + endung
    if "chroma_data" in teile:
        return "chroma_data/"
    if name in ("memory_store.json", "conversations.json"):
        return name
    if "referenzaudio" in ordner and (fnmatch.fnmatch(name, "*.wav")
                                      or fnmatch.fnmatch(name, "*.mp3")):
        return "referenzaudio/*.wav|*.mp3"
    for gesperrt in ("chats von gpt, gemini, claude", "bewerbungen",
                     "bewerbungen & weiterbildung"):
        if gesperrt in ordner:
            return gesperrt + "/"
    if ordner[:1] == [".githooks"] and name.endswith(".local.txt"):
        return ".githooks/*.local.txt"
    return None


def pruefe_zeile(datei: str, nr: int, text: str, erlaubt: Erlaubt,
                 namen: list[tuple[int, re.Pattern[str]]]) -> list[Fund]:
    if MARKIERUNG in text:
        return []
    funde: list[Fund] = []
    # Vorfilter: billige Teilstring-Tests, damit lange Zeilen (z. B. minifiziertes JSON)
    # nicht jedes Muster durchlaufen.
    kleinschrift = text.lower()
    for m in (RE_PFAD.finditer(text) if "users" in kleinschrift else ()):
        if not erlaubt.nutzer_ok(m.group(1)):
            funde.append(Fund(datei, nr, KAT_PFAD, maskiere(m.group(0))))
    for m in (RE_EMAIL.finditer(text) if "@" in text else ()):
        if not erlaubt.email_ok(m.group(0), m.group(1)):
            funde.append(Fund(datei, nr, KAT_EMAIL, maskiere(m.group(0))))
    for muster in RE_SCHLUESSEL:
        for m in muster.finditer(text):
            funde.append(Fund(datei, nr, KAT_SCHLUESSEL, maskiere(m.group(0))))
    for m in RE_MOBIL.finditer(text):
        ziffern = re.sub(r"\D", "", m.group(0))
        kompakt = m.group(0).replace(" ", "").replace("-", "").replace("/", "")
        if "0000" in ziffern or "1234567" in ziffern or kompakt in erlaubt.nummern:
            continue
        funde.append(Fund(datei, nr, KAT_MOBIL, maskiere(m.group(0))))
    for index, muster in namen:
        if muster.search(text):
            # Kein Name, kein Zeilentext: nur die laufende Nummer des Eintrags.
            funde.append(Fund(datei, nr, KAT_NAME,
                              f"Personenname (Eintrag Nr. {index} der lokalen Liste)"))
    return funde


def sammle(modus: str, basis: str | None, wurzel: str) -> tuple[list[str], Iterator[tuple[str, int, str]]]:
    """Pfade für die Dateiregel und ein Iterator (Pfad, Zeile, Text) für den Inhalt."""
    if modus in ("staged", "diff"):
        bereich = ["--cached"] if modus == "staged" else [f"{basis}...HEAD"]
        gemeinsam = ["diff", *bereich, "--no-color", "--no-ext-diff", "--no-textconv",
                     "--no-renames", "--no-prefix"]
        pfade = [p for p in dekodiere(git(
            [*gemeinsam, "--name-only", "-z", "--diff-filter=ACMR"], cwd=wurzel)).split("\0") if p]
        diff = dekodiere(git([*gemeinsam, "-U0"], cwd=wurzel))
        return pfade, hinzugefuegte_zeilen(diff)
    pfade = [p for p in dekodiere(git(["ls-files", "-z"], cwd=wurzel)).split("\0") if p]

    def zeilen() -> Iterator[tuple[str, int, str]]:
        for pfad in pfade:
            voll = Path(wurzel) / pfad
            try:
                if voll.is_symlink() or not voll.is_file():
                    continue
                daten = voll.read_bytes()
            except OSError:
                continue
            if ist_binaer(daten):
                continue
            for nr, text in enumerate(dekodiere(daten).split("\n"), start=1):
                yield pfad, nr, text.rstrip("\r")
    return pfade, zeilen()


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Blockiert Personendaten (Pfade, Adressen, Schlüssel, Nummern, Namen).")
    modus = parser.add_mutually_exclusive_group(required=True)
    modus.add_argument("--staged", action="store_true", help="Index prüfen (Pre-Commit)")
    modus.add_argument("--diff", metavar="BASIS", help="hinzugefügte Zeilen BASIS...HEAD")
    modus.add_argument("--alles", action="store_true", help="alle getrackten Dateien")
    parser.add_argument("--namen-aus", action="append", default=[], metavar="DATEI",
                        help="zusätzliche Namensquelle (eine Zeile je Name), mehrfach möglich")
    parser.add_argument("--keine-lokalen-namen", action="store_true",
                        help="die lokalen Standard-Namenslisten nicht laden (nur --namen-aus)")
    args = parser.parse_args(argv)
    art = "staged" if args.staged else "diff" if args.diff else "alles"

    try:
        wurzel, haupt = repo_wurzeln()
        erlaubt = Erlaubt()
        erlaubt.lade(Path(wurzel) / ERLAUBT_DATEI)

        quellen: list[Path] = []
        if not args.keine_lokalen_namen:
            gesehen: set[str] = set()
            for basis_ordner in [wurzel, *([haupt] if haupt else [])]:
                kandidaten = [*finde_personen_dateien(basis_ordner),
                              Path(basis_ordner) / NAMEN_LOKAL_DATEI]
                for kandidat in kandidaten:
                    schluessel = os.path.normcase(os.path.realpath(kandidat))
                    if kandidat.is_file() and schluessel not in gesehen:
                        gesehen.add(schluessel)
                        quellen.append(kandidat)
        for extra in args.namen_aus:
            if not Path(extra).is_file():
                raise Fehler("--namen-aus: Datei nicht gefunden.")
            quellen.append(Path(extra))
        namen = namen_muster(lade_namen(quellen)) if quellen else []
        if not namen:
            print("Hinweis: keine lokale Namensliste gefunden – Namensprüfung (f) entfällt.")

        pfade, zeilen = sammle(art, args.diff, wurzel)
        funde: list[Fund] = []
        for pfad in pfade:
            grund = verbotene_datei(pfad)
            if grund:
                funde.append(Fund(pfad, 0, KAT_DATEI, f"Dateimuster {grund}"))
        for pfad, nr, text in zeilen:
            funde.extend(pruefe_zeile(pfad, nr, text, erlaubt, namen))
    except Fehler as exc:
        print(f"PII-SCHRANKE FEHLER: {exc}")
        print("  Ohne funktionierende Prüfung wird nicht committet.")
        return 2

    for f in funde:
        ort = f"{f.datei}:{f.zeile}" if f.zeile else f.datei
        print(f"  {ort} · {f.kategorie} · {f.text}")
    if funde:
        print(f"PII-SCHRANKE: {len(funde)} Fund(e). Behebung: Wert entfernen oder durch einen "
              f"Platzhalter ersetzen (z. B. <user>, example.com); echte Daten gehören nicht ins "
              f"Repo. Absichtlich synthetische Werte: Zeile mit '{MARKIERUNG}' markieren. "
              f"'git commit --no-verify' nur für bewusste, begründete Ausnahmen.")
        return 1
    print("PII-SCHRANKE: keine Funde.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
