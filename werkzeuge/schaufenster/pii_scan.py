"""PII-Scan fuer das Schaufenster: findet moegliche persoenliche Daten, zeigt sie nur MASKIERT.

Aufruf:  python pii_scan.py <ordner> [--json ausgabe.json]
Ausgabe je Fund: Datei:Zeile, Art, Maske (erster Buchstabe + Laenge) — nie der Klartext.
Exit 0 = keine Funde, 1 = Funde, 2 = Aufruffehler.

Erlaubt (kein Fund): offensichtliche Platzhalter sowie der Name des Eigentuemers.
Der eigene Name steht in pii_erlaubt.local.txt neben diesem Skript (gitignoriert,
nie im Repo) — so bleibt der Scanner wirksam, ohne Personendaten zu versionieren.
Die Vornamensliste ist bewusst breit; Fehlalarme sind billiger als ein durchgerutschter Name.
"""
import argparse
import json
import re
import sys
from pathlib import Path

# Platzhalter und Beispielnamen sind immer erlaubt; eigene Namen kommen aus der lokalen Datei.
ERLAUBT = {"max mustermann", "erika mustermann", "maria musterfrau", "john doe", "jane doe",
           "alice", "bob"}
_lokal = Path(__file__).with_name("pii_erlaubt.local.txt")
if _lokal.is_file():
    ERLAUBT |= {z.strip().lower() for z in _lokal.read_text(encoding="utf-8").splitlines() if z.strip()}

VORNAMEN = set("""
alexander andreas anna anja annika anton ben benjamin bernd birgit carina carsten christian christina  # pii-schranke: erlaubt
christine claudia daniel daniela david dennis dieter dirk elena elias emil emma eric erik eva fabian  # pii-schranke: erlaubt
felix finn florian frank franziska frieda gabriele georg gerhard gisela hanna hannah hans heike heinz
helga helmut henrik holger ina ingrid jan jana janina jens jessica joachim johanna johannes jonas jonathan  # pii-schranke: erlaubt
jörg julia julian jürgen kai karin karl katharina kathrin katrin kerstin kevin klaus kristina lara lars  # pii-schranke: erlaubt
laura lea lena leon leonie lisa lukas maik manfred manuel marc marcel marco maria marie marina mario
marion markus martin martina marvin matthias max maximilian melanie michael michaela mia moritz nadine  # pii-schranke: erlaubt
natalie nico nicole niklas nils nina noah norbert oliver olaf patrick paul peter petra philipp ralf
ramona rebecca reinhard renate robert robin rolf ruth sabine sandra sara sarah sascha silke simon
simone sophie stefan stefanie steffen susanne sven svenja swen thomas thorsten tim timo tobias tom
torsten ulrich ursula uwe vanessa vera viktor volker walter werner wolfgang yvonne
""".split())

GESUNDHEIT = re.compile(r"\b(therapie|therapeut\w*|diagnose\w*|depression\w*|adhs|autis\w*|psychiat\w*|"
                        r"psycholog\w*|klinik\w*|krankenhaus|medikament\w*|reha\b|krankschreib\w*|"
                        r"schwerbehindert\w*|burn-?out|angststörung\w*|panikattack\w*)\b", re.I)
MUSTER = {
    "E-Mail": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "Telefon": re.compile(r"(?<!\d)(?:\+49|0049|0)[\s/-]?\d{2,5}[\s/-]?\d{3,}[\s-]?\d{0,6}(?!\d)"),
    "Adresse": re.compile(r"\b[A-ZÄÖÜ][\wäöüß-]+(?:str\.|straße|strasse|weg|allee|platz|ring|damm|chaussee)"
                          r"\s+\d{1,4}[a-z]?\b"),
    "PLZ-Ort": re.compile(r"\b\d{5}\s+[A-ZÄÖÜ][a-zäöüß]{2,}\b"),
    "Geburtsdatum": re.compile(r"\b(geb\.|geboren|birth|born|geburtstag)\b[^\n]{0,30}\d{1,2}\.\s?\d{1,2}\.\s?\d{2,4}",
                               re.I),
    "IBAN": re.compile(r"\bDE\d{2}[\s]?(?:\d{4}[\s]?){4}\d{2}\b"),
}
NAME = re.compile(r"\b([A-ZÄÖÜ][a-zäöüß]+)(?:\s+([A-ZÄÖÜ][a-zäöüß]+))?")
TEXT_ENDUNGEN = {".md", ".txt", ".py", ".js", ".mjs", ".ts", ".json", ".yml", ".yaml", ".toml", ".html",
                 ".css", ".c", ".h", ".java", ".sh", ".ps1", ".cmd", ".bat", ".ini", ".cfg", ".csv", ".xml"}
UEBERSPRINGEN = {".git", "node_modules", ".venv", "__pycache__", ".backup", "dist", "build"}


def maske(text):
    text = text.strip()
    return f"{text[:1]}{'…' * min(len(text) - 1, 6)} ({len(text)} Zeichen)"


def zeile_pruefen(zeile):
    funde = []
    for art, muster in MUSTER.items():
        for m in muster.finditer(zeile):
            treffer = m.group(0)
            if art == "E-Mail" and re.search(r"noreply|example\.|@users\.noreply|anthropic\.com|"
                                             r"nousresearch|supabase\.co", treffer, re.I):
                continue
            if art == "Telefon" and len(re.sub(r"\D", "", treffer)) < 9:
                continue
            # Ziffern innerhalb von UUIDs, Hex-Ketten oder Platzhalter-Schluesseln sind keine Nummer
            if art == "Telefon" and (re.match(r"[\w-]", zeile[m.end():m.end() + 1] or " ")
                                     or re.search(r"[A-Za-z_-]$", zeile[:m.start()])):
                continue
            funde.append((art, treffer))
    for m in GESUNDHEIT.finditer(zeile):
        funde.append(("Gesundheit", m.group(0)))
    for m in NAME.finditer(zeile):
        vor, nach = m.group(1), m.group(2)
        if vor.lower() in VORNAMEN:
            ganz = f"{vor} {nach}" if nach else vor
            if ganz.lower() in ERLAUBT or vor.lower() in ERLAUBT:
                continue
            funde.append(("Name", ganz))
    return funde


def scannen(wurzel):
    ergebnisse = []
    for datei in sorted(wurzel.rglob("*")):
        if not datei.is_file() or any(teil in UEBERSPRINGEN for teil in datei.parts):
            continue
        if datei.suffix.lower() not in TEXT_ENDUNGEN:
            continue
        roh = datei.read_bytes()
        for kodierung in ("utf-8", "cp1252"):
            try:
                text = roh.decode(kodierung)
                break
            except UnicodeDecodeError:
                continue
        for nr, zeile in enumerate(text.splitlines(), 1):
            for art, treffer in zeile_pruefen(zeile):
                ergebnisse.append({"datei": str(datei.relative_to(wurzel)), "zeile": nr, "art": art,
                                   "maske": maske(treffer)})
    return ergebnisse


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ordner")
    parser.add_argument("--json")
    args = parser.parse_args(argv)
    wurzel = Path(args.ordner)
    if not wurzel.is_dir():
        print("Ordner fehlt", file=sys.stderr)
        return 2
    funde = scannen(wurzel)
    zaehler = {}
    for f in funde:
        zaehler[f["art"]] = zaehler.get(f["art"], 0) + 1
    print(f"PII-Scan: {len(funde)} Funde " + json.dumps(zaehler, ensure_ascii=False))
    if args.json:
        Path(args.json).write_text(json.dumps(funde, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if funde else 0


if __name__ == "__main__":
    sys.exit(main())
