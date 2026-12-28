#!/usr/bin/env python
"""Schaufenster-Export — kopiert kuratierte Projekte ins oeffentliche Portfolio und prueft auf private Daten.

Warum (Sebastian, 27.10.2026):
    "Mein Portfolio muesste ... neu aufgesetzt werden. Ich hab gesehen, da ist
    so viel Muell drin." Das neue Repo "Agentic Software Engineering" bekommt
    nur, was die Kuratierungsliste (.hermes/plans/portfolio-kuratierung.md)
    freigibt — als frische Historie, ohne Daten und ohne Familieninformationen.

Aufbau:
    * ``schaufenster_manifest.toml`` — die Whitelist: je Projekt Quelle, Ziel,
      ``rein``- und ``raus``-Muster. Was nicht drinsteht, wird nicht kopiert.
    * Zusaetzlich kopiert der Export nur, was git in der Werkstatt versioniert
      (``git ls-files``). Git-ignorierte Dateien — Browserprofile, Kursdaten,
      Build-Ordner, ``.env`` — kommen nie ins Schaufenster. Ohne git-Repo als
      Quelle bricht der Export ab (Exit 2).
    * Kopieren ist idempotent: Eine Datei wird nur geschrieben, wenn sich ihr
      Inhalt geaendert hat. Geschuetzte Dateien (die englischen README.md des
      Schaufensters) werden nie ueberschrieben.
    * Geloescht wird nie (Arbeitsregel). Dateien im Ziel, die nicht mehr zur
      Whitelist gehoeren, meldet das Werkzeug als ``verwaist``.
    * Danach prueft der Datenschutz-Scan das GESAMTE Ziel: E-Mail-Adressen,
      private Pfade, Schluesselmuster, Telefonnummern, IP-Adressen, Namen aus
      einer lokalen Blockliste (liegt nie im Repo) und verbotene Dateitypen.
    * ``[[ersetzen]]`` im Manifest schreibt beim Kopieren z. B. den eigenen
      Windows-Nutzernamen in Pfaden auf ``<user>`` um. Die Werkstatt bleibt
      unveraendert; nur die Kopie im Schaufenster ist bereinigt. Regeln unter
      ``[[projekt.ersetzen]]`` gelten nur fuer dieses eine Projekt.

Exit-Code: 0 = kopiert und 0 Treffer · 1 = Treffer · 2 = Fehler im Aufruf/Manifest.

Aufruf (PowerShell):
    python werkzeuge\\schaufenster\\schaufenster_export.py --ziel "$HOME\\Desktop\\agentic-software-engineering"
    python werkzeuge\\schaufenster\\schaufenster_export.py --ziel <...> --trocken    # nur zeigen
    python werkzeuge\\schaufenster\\schaufenster_export.py --ziel <...> --nur-scan   # nichts kopieren
    python werkzeuge\\schaufenster\\schaufenster_export.py --ziel <...> --projekt OrbitDesk   # nur ein Projekt
"""
from __future__ import annotations

import argparse
import fnmatch
import ipaddress
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

HIER = Path(__file__).resolve().parent
STANDARD_MANIFEST = HIER / "schaufenster_manifest.toml"
STANDARD_QUELLE = HIER.parents[1]
STANDARD_BLOCKLISTE = Path.home() / ".schaufenster" / "blockliste.txt"

# Ordner im Ziel, die der Scan nie betritt (Git-Interna, lokale Sicherungen).
SCAN_UEBERSPRINGEN = {".git", ".backup"}
MAX_SCAN_BYTES = 2_000_000


# ---------------------------------------------------------------- Manifest --

@dataclass
class Projekt:
    name: str
    quelle: str
    ziel: str
    rein: list[str]
    raus: list[str] = field(default_factory=list)
    ersetzen: list[tuple[re.Pattern, str]] = field(default_factory=list)   # nur fuer dieses Projekt


@dataclass
class Manifest:
    projekte: list[Projekt]
    raus_global: list[str]
    geschuetzt: list[str]
    verbotene_endungen: set[str]
    erlaubte_treffer: set[str]
    ersetzen: list[tuple[re.Pattern, str]] = field(default_factory=list)


def lade_ersetzen(eintrag: dict) -> list[tuple[re.Pattern, str]]:
    return [(re.compile(e["muster"]), e["durch"]) for e in eintrag.get("ersetzen", [])]


def lade_manifest(pfad: Path) -> Manifest:
    try:
        daten = tomllib.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as fehler:
        raise SystemExit(f"Manifest nicht lesbar: {pfad}: {fehler}") from None
    projekte = []
    for eintrag in daten.get("projekt", []):
        fehlend = {"name", "quelle", "ziel", "rein"} - eintrag.keys()
        if fehlend:
            raise SystemExit(f"Manifest: Projekt {eintrag.get('name', '?')} ohne {sorted(fehlend)}")
        projekte.append(Projekt(eintrag["name"], eintrag["quelle"], eintrag["ziel"],
                                list(eintrag["rein"]), list(eintrag.get("raus", [])),
                                lade_ersetzen(eintrag)))
    allgemein = daten.get("allgemein", {})
    return Manifest(
        projekte=projekte,
        raus_global=list(allgemein.get("raus", [])),
        geschuetzt=list(allgemein.get("geschuetzt", [])),
        verbotene_endungen={e.lower() for e in allgemein.get("verbotene_endungen", [])},
        erlaubte_treffer=set(daten.get("erlaubt", {}).get("treffer", [])),
        ersetzen=lade_ersetzen(daten),
    )


def passt(relpfad: str, muster: list[str]) -> bool:
    """Glob-Abgleich auf POSIX-Pfaden wie bei .gitignore.

    ``*`` passt auch ueber ``/`` hinweg, ``**/`` auch auf null Ordner, und ein
    Muster ohne ``/`` (z. B. ``*.pyc``) trifft den Dateinamen in jeder Tiefe.
    """
    for m in muster:
        if fnmatch.fnmatchcase(relpfad, m):
            return True
        if m.startswith("**/") and fnmatch.fnmatchcase(relpfad, m[3:]):
            return True
        if "/" not in m and fnmatch.fnmatchcase(PurePosixPath(relpfad).name, m):
            return True
    return False


# --------------------------------------------------------------- Kopieren --

def inhalt(datei: Path, ersetzen: list[tuple[re.Pattern, str]]) -> bytes:
    """Dateiinhalt, wie er ins Schaufenster kommt (Textdateien mit Ersetzungen)."""
    roh = datei.read_bytes()
    if not ersetzen or b"\x00" in roh[:8192]:
        return roh
    try:
        text = roh.decode("utf-8")
    except UnicodeDecodeError:
        return roh
    for muster, durch in ersetzen:
        text = muster.sub(durch, text)
    return text.encode("utf-8")


@dataclass
class Plan:
    kopien: list[tuple[bytes, Path, str]] = field(default_factory=list)   # inhalt, ziel, art
    geschuetzt: list[Path] = field(default_factory=list)
    verwaist: list[Path] = field(default_factory=list)


def versionierte_dateien(quelle: Path) -> set[str]:
    """POSIX-Pfade relativ zur Quelle, die git versioniert (oder vorgemerkt hat).

    Fail-closed: Ist die Quelle kein git-Repo, wird gar nicht kopiert. Grund
    (28.10.2026): ``rein = ["**/*"]`` haette sonst ein lokales Browserprofil,
    Kursdaten und Build-Ordner mitgenommen — alles git-ignoriert.
    """
    try:
        lauf = subprocess.run(["git", "-C", str(quelle), "ls-files", "-z"],
                              capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as fehler:
        raise SystemExit(f"Quelle ist kein git-Repo, Export abgebrochen: {quelle} ({fehler})")
    return {p for p in lauf.stdout.decode("utf-8").split("\0") if p}


def plane(manifest: Manifest, quelle: Path, ziel: Path, nur: str | None = None) -> Plan:
    """Was wohin kopiert wird. ``nur`` beschraenkt Kopien und Meldungen auf ein Projekt (Name im Manifest)."""
    if nur is not None and nur not in {p.name for p in manifest.projekte}:
        raise SystemExit(f"Unbekanntes Projekt: {nur}. Bekannt: {', '.join(p.name for p in manifest.projekte)}")
    plan = Plan()
    versioniert = versionierte_dateien(quelle)
    # Ueber ALLE Projekte gesammelt: ein Projekt kann in den Unterordner eines anderen liefern.
    erwartet: set[Path] = set()
    zielordner_alle: list[Path] = []
    for projekt in manifest.projekte:
        wurzel = quelle / projekt.quelle
        if not wurzel.exists():
            raise SystemExit(f"Quelle fehlt fuer {projekt.name}: {wurzel}")
        dateien = [wurzel] if wurzel.is_file() else sorted(p for p in wurzel.rglob("*") if p.is_file())
        for datei in dateien:
            rel = datei.name if wurzel.is_file() else datei.relative_to(wurzel).as_posix()
            if datei.relative_to(quelle).as_posix() not in versioniert:
                continue
            if not passt(rel, projekt.rein):
                continue
            if passt(rel, projekt.raus) or passt(rel, manifest.raus_global):
                continue
            zieldatei = ziel / projekt.ziel / rel
            ziel_rel = zieldatei.relative_to(ziel).as_posix()
            erwartet.add(zieldatei)
            if nur is not None and projekt.name != nur:
                continue
            if passt(ziel_rel, manifest.geschuetzt):
                plan.geschuetzt.append(zieldatei)
                continue
            neu = inhalt(datei, manifest.ersetzen + projekt.ersetzen)
            if not zieldatei.exists():
                plan.kopien.append((neu, zieldatei, "neu"))
            elif zieldatei.read_bytes() != neu:
                plan.kopien.append((neu, zieldatei, "geaendert"))
        if not wurzel.is_file() and nur in (None, projekt.name):
            zielordner_alle.append(ziel / projekt.ziel)
    # Globale Ausschluesse ohne Markdown: eine CLAUDE.md im Ziel soll als verwaist auffallen.
    artefakte = [m for m in manifest.raus_global if not m.endswith(".md")]
    gesehen: set[Path] = set()
    for zielordner in zielordner_alle:
        if not zielordner.is_dir():
            continue
        for vorhanden in sorted(p for p in zielordner.rglob("*") if p.is_file()):
            rel = vorhanden.relative_to(ziel).as_posix()
            if (vorhanden in gesehen or vorhanden in erwartet or passt(rel, manifest.geschuetzt)
                    or passt(rel, artefakte)):   # Build-Artefakte sind kein Whitelist-Rest
                continue
            gesehen.add(vorhanden)
            plan.verwaist.append(vorhanden)
    return plan


def fuehre_aus(plan: Plan) -> None:
    for daten, ziel, _art in plan.kopien:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)


# ------------------------------------------------------------------- Scan --

@dataclass
class Treffer:
    datei: Path
    zeile: int
    art: str
    text: str


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# RFC 2606: .test, .example, .invalid sind reserviert und nie zustellbar.
ERLAUBTE_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "anthropic.com",
                          ".test", ".example", ".invalid")
PRIVATER_PFAD = re.compile(r"(?i)(?:[a-z]:[\\/]+users[\\/]+|/c/users/|/home/|/users/)([^\\/\s\"'`]+)(?=[\\/])")
NEUTRALE_BENUTZER = {"<user>", "user", "username", "public", "default", "runner", "you", "<name>",
                     "%username%", "$env:username", "{user}", "${user}", "$user", "*"}
SCHLUESSEL = [
    ("Schluessel Anthropic", re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}")),
    ("Schluessel OpenRouter", re.compile(r"sk-or-v1-[A-Za-z0-9]{10,}")),
    ("Schluessel OpenAI/allg.", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{20,}")),
    ("Schluessel Google", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Schluessel GitHub", re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}")),
    ("Schluessel Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Schluessel AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Privater Schluessel", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Geheimnis im Klartext", re.compile(
        r"(?i)\b(?:api[_-]?key|secret|token|passwor[dt])\b[\"']?\s*[:=]\s*[\"']([^\"'\s]{12,})[\"']")),
]
TELEFON = re.compile(r"(?:\+49|0049)[\s/-]?\(?\d{2,5}\)?[\s/-]?\d{3,}[\d\s/-]*|\b01[5-7]\d[\s/-]?\d{6,8}\b")
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


HEIMNETZE = [ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]


def _ip_ist_harmlos(text: str) -> bool:
    """Gemeldet werden nur konkrete Geraete in Heim-/VPN-Netzen (z. B. 192.168.178.20).

    Oeffentliche Adressen (8.8.8.8), Netzadressen in CIDR-Angaben (10.0.0.0)
    und Versionsnummern (1.1.0.1 in TwinCAT- und Manifest-Dateien) verraten
    nichts ueber Sebastians Netz und wuerden den Scan nur verrauschen.
    """
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError:
        return True
    if text.endswith(".0"):
        return True
    return not any(ip in netz for netz in HEIMNETZE)


def lade_blockliste(pfad: Path) -> list[str]:
    if not pfad.exists():
        return []
    namen = []
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#"):
            namen.append(zeile)
    return namen


def maskiere(text: str) -> str:
    return text if len(text) <= 8 else text[:4] + "…" + text[-2:]


def scanne_zeile(zeile: str, namen_muster: list[tuple[str, re.Pattern]], erlaubt: set[str]) -> list[tuple[str, str]]:
    funde: list[tuple[str, str]] = []
    for m in EMAIL.finditer(zeile):
        adresse = m.group(0)
        domain = adresse.rsplit("@", 1)[1].lower()
        if not domain.endswith(ERLAUBTE_EMAIL_DOMAINS):
            funde.append(("E-Mail", adresse))
    for m in PRIVATER_PFAD.finditer(zeile):
        if m.group(1).lower() not in NEUTRALE_BENUTZER:
            funde.append(("Privater Pfad", m.group(0)))
    for art, muster in SCHLUESSEL:
        for m in muster.finditer(zeile):
            funde.append((art, m.group(0)))
    for m in TELEFON.finditer(zeile):
        funde.append(("Telefon", m.group(0).strip()))
    for m in IPV4.finditer(zeile):
        if not _ip_ist_harmlos(m.group(0)):
            funde.append(("IP-Adresse", m.group(0)))
    for name, muster in namen_muster:
        if muster.search(zeile):
            funde.append(("Name aus Blockliste", name[:2] + "…"))   # Name nie im Klartext ausgeben
    # Erlaubt wird gegen den vollen Fund geprueft, ausgegeben wird maskiert.
    geheim = {art for art, _ in SCHLUESSEL}
    return [(art, maskiere(text) if art in geheim else text) for art, text in funde if text not in erlaubt]


def scanne(ziel: Path, manifest: Manifest, namen: list[str]) -> list[Treffer]:
    namen_muster = [(n, re.compile(r"(?i)(?<!\w)" + re.escape(n) + r"(?!\w)")) for n in namen]
    treffer: list[Treffer] = []
    for datei in sorted(p for p in ziel.rglob("*") if p.is_file()):
        rel = datei.relative_to(ziel)
        if SCAN_UEBERSPRINGEN & set(rel.parts[:-1]):
            continue
        if datei.suffix.lower() in manifest.verbotene_endungen or ".log." in datei.name:
            treffer.append(Treffer(rel, 0, "Verbotener Dateityp", datei.suffix or datei.name))
            continue
        roh = datei.read_bytes()[:MAX_SCAN_BYTES]
        if b"\x00" in roh[:8192]:
            continue          # Binaerdatei (Icons, Bilder) — Endungsregel oben greift
        text = roh.decode("utf-8", errors="replace")
        for nr, zeile in enumerate(text.splitlines(), start=1):
            for art, fund in scanne_zeile(zeile, namen_muster, manifest.erlaubte_treffer):
                treffer.append(Treffer(rel, nr, art, fund))
    return treffer


# ------------------------------------------------------------------- Main --

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ziel", type=Path, required=True, help="Ordner des Schaufenster-Repos")
    parser.add_argument("--quelle", type=Path, default=STANDARD_QUELLE, help="Workspace (Standard: dieses Repo)")
    parser.add_argument("--manifest", type=Path, default=STANDARD_MANIFEST)
    parser.add_argument("--blockliste", type=Path, default=STANDARD_BLOCKLISTE,
                        help="Namen, je Zeile einer; liegt nie im Repo")
    parser.add_argument("--projekt", help="nur dieses Projekt kopieren (Name im Manifest); geprueft wird immer alles")
    parser.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts schreiben")
    parser.add_argument("--nur-scan", action="store_true", help="nichts kopieren, nur das Ziel pruefen")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0

    try:
        manifest = lade_manifest(args.manifest)
        if not args.ziel.is_dir():
            raise SystemExit(f"Ziel fehlt: {args.ziel}")
        if not args.nur_scan:
            plan = plane(manifest, args.quelle, args.ziel, args.projekt)
    except SystemExit as fehler:
        print(f"FEHLER: {fehler}", file=sys.stderr)
        return 2

    if not args.nur_scan:
        for _q, z, art in plan.kopien:
            print(f"  {art:9} {z.relative_to(args.ziel).as_posix()}")
        for z in plan.geschuetzt:
            print(f"  geschuetzt {z.relative_to(args.ziel).as_posix()} (bleibt wie im Schaufenster)")
        for z in plan.verwaist:
            print(f"  verwaist  {z.relative_to(args.ziel).as_posix()} (nicht mehr in der Whitelist, nicht geloescht)")
        print(f"Kopieren: {len(plan.kopien)} Datei(en){' — TROCKEN, nichts geschrieben' if args.trocken else ''}, "
              f"{len(plan.verwaist)} verwaist")
        if args.trocken:
            return 0
        fuehre_aus(plan)

    namen = lade_blockliste(args.blockliste)
    if not namen:
        print(f"WARNUNG: Blockliste fehlt oder ist leer ({args.blockliste}) — Namen werden nicht geprueft.")
    treffer = scanne(args.ziel, manifest, namen)
    for t in treffer:
        print(f"  TREFFER {t.datei.as_posix()}:{t.zeile}: {t.art}: {t.text}")
    print(f"Datenschutz-Scan: {len(treffer)} Treffer")
    return 1 if treffer else 0


if __name__ == "__main__":
    sys.exit(main())
