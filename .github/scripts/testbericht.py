"""Testbericht fürs GitHub-Job-Summary: welche Tests liefen, welche fehlten, wie viel Code sie abdecken.

Aufruf (im Arbeitsordner des Projekts, nach pytest):

    python testbericht.py --titel Concertify --junit junit.xml [--coverage coverage.xml]

- ``--junit``: JUnit-Bericht von pytest (``--junitxml``, am besten mit ``-o junit_family=xunit1``,
  dann trägt jeder Test seine Datei).
- ``--coverage``: Cobertura-Bericht von pytest-cov (``--cov-report=xml:...``). Optional.

Schreibt Markdown an ``$GITHUB_STEP_SUMMARY`` (angehängt) oder, ohne die Variable oder wenn sie nicht schreibbar
ist, auf die Standardausgabe.
Der Exit-Code ist immer 0: Ob die Tests grün sind, entscheidet der pytest-Schritt, nicht der Bericht.
Fehlt der JUnit-Bericht (pytest lief nicht) oder ist ein Bericht nicht lesbar (kaputte XML, kein Zugriff),
steht das samt Grund im Bericht.
"""

from __future__ import annotations

import argparse
import html
import os
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ZEICHEN = {"bestanden": "✅", "übersprungen": "⏭️", "fehlgeschlagen": "❌", "Fehler": "💥"}
# Zeichen, mit denen Markdown im Summary formatiert oder verlinkt; als HTML-Entität bleiben sie wörtlich.
_MARKDOWN = str.maketrans({zeichen: f"&#{ord(zeichen)};" for zeichen in "\\`*_[]|~"})


def woertlich(text: str) -> str:
    """Testnamen, Dateien und Meldungen so ausgeben, dass weder HTML noch Markdown daraus wird."""
    return html.escape(text, quote=False).translate(_MARKDOWN)


def als_satz(name: str) -> str:
    """``test_add_song_persists_score[x]`` -> ``add song persists score [x]``."""
    basis, klammer, rest = name.partition("[")
    if basis.startswith("test_"):
        basis = basis[len("test_"):]
    satz = basis.replace("_", " ").strip()
    return f"{satz} [{rest}" if klammer else satz


def suite_dauer(pfad: Path) -> float:
    """Laufzeit laut <testsuite time=…> (enthält Sammeln und Fixtures, anders als die Summe der Testfälle)."""
    wurzel = ET.parse(pfad).getroot()
    suiten = [wurzel] if wurzel.tag == "testsuite" else wurzel.findall("testsuite")
    return sum(float(s.get("time") or 0) for s in suiten)


def lies_junit(pfad: Path) -> list[dict]:
    wurzel = ET.parse(pfad).getroot()
    faelle = []
    for fall in wurzel.iter("testcase"):
        status, meldung = "bestanden", ""
        for tag, name in (("failure", "fehlgeschlagen"), ("error", "Fehler"), ("skipped", "übersprungen")):
            knoten = fall.find(tag)
            if knoten is not None:
                status, meldung = name, (knoten.get("message") or "").strip()
                break
        datei = (fall.get("file") or fall.get("classname", "").replace(".", "/") + ".py").replace("\\", "/")
        faelle.append({"datei": datei, "name": fall.get("name", ""), "status": status, "meldung": meldung,
                       "zeit": float(fall.get("time") or 0)})
    return faelle


def ist_testcode(dateiname: str) -> bool:
    teile = dateiname.replace("\\", "/").split("/")
    return "tests" in teile[:-1] or teile[-1].startswith("test_") or teile[-1] == "conftest.py"


def lies_abdeckung(pfad: Path) -> tuple[dict[str, list[int]], list[int]]:
    """Zeilen je Modul (erster Ordner oder Datei auf oberster Ebene): {modul: [Zeilen, abgedeckt]}."""
    module: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    summe = [0, 0]
    for klasse in ET.parse(pfad).getroot().iter("class"):
        dateiname = klasse.get("filename", "").replace("\\", "/")
        if not dateiname or ist_testcode(dateiname):
            continue
        modul = dateiname.split("/")[0] if "/" in dateiname else dateiname
        for zeile in klasse.iter("line"):
            abgedeckt = int(zeile.get("hits", "0")) > 0
            for ziel in (module[modul], summe):
                ziel[0] += 1
                ziel[1] += abgedeckt
    return dict(module), summe


def anteil(zeilen: int, abgedeckt: int) -> str:
    return f"{100 * abgedeckt / zeilen:.0f} %" if zeilen else "–"


def nicht_lesbar(was: str, pfad: Path, fehler: Exception) -> str:
    return f"{was} nicht lesbar: <code>{woertlich(str(pfad))}</code> ({woertlich(str(fehler))})."


def abdeckungs_abschnitt(abdeckung: Path) -> list[str]:
    # Kein Path.exists() vorweg: Es wirft selbst PermissionError, wenn ein Elternordner nicht zugänglich ist.
    try:
        module, summe = lies_abdeckung(abdeckung)
    except FileNotFoundError:
        return [f"Kein Abdeckungsbericht unter <code>{woertlich(str(abdeckung))}</code>.", ""]
    except (ET.ParseError, OSError) as fehler:
        return [nicht_lesbar("Abdeckungsbericht", abdeckung, fehler), ""]
    zeilen = [f"### Abdeckung: {anteil(*summe)} der Zeilen ({summe[1]} von {summe[0]}, ohne Testcode)", "",
              "| Modul | Zeilen | abgedeckt | Anteil |", "|---|---:|---:|---:|"]
    for modul in sorted(module):
        gesamt, getroffen = module[modul]
        zeilen.append(f"| <code>{woertlich(modul)}</code> | {gesamt} | {getroffen} | {anteil(gesamt, getroffen)} |")
    return zeilen + [""]


def baue_bericht(titel: str, junit: Path, abdeckung: Path | None) -> str:
    zeilen = [f"## {titel}: Testbericht", ""]
    try:
        faelle = lies_junit(junit)
        dauer = suite_dauer(junit) or sum(f["zeit"] for f in faelle)
    except FileNotFoundError:
        return "\n".join(zeilen + [f"Kein JUnit-Bericht unter <code>{woertlich(str(junit))}</code>: "
                                   "pytest ist nicht bis zum Ende gelaufen.", ""])
    except (ET.ParseError, OSError) as fehler:
        return "\n".join(zeilen + [nicht_lesbar("JUnit-Bericht", junit, fehler), ""])
    zaehler = defaultdict(int)
    for fall in faelle:
        zaehler[fall["status"]] += 1
    zeilen.append(f"**{len(faelle)} Tests:** {zaehler['bestanden']} bestanden · {zaehler['übersprungen']} übersprungen · "
                  f"{zaehler['fehlgeschlagen']} fehlgeschlagen · {zaehler['Fehler']} Fehler · {dauer:.1f} s")
    zeilen.append("")

    for status, ueberschrift in (("fehlgeschlagen", "Fehlgeschlagen"), ("Fehler", "Fehler beim Ausführen"),
                                 ("übersprungen", "Übersprungen")):
        auswahl = [f for f in faelle if f["status"] == status]
        if not auswahl:
            continue
        zeilen.append(f"### {ueberschrift} ({len(auswahl)})")
        for fall in auswahl:
            grund = f": {woertlich(fall['meldung'].splitlines()[0][:200])}" if fall["meldung"] else ""
            zeilen.append(f"- <code>{woertlich(fall['datei'])}</code> · {woertlich(als_satz(fall['name']))}{grund}")
        zeilen.append("")

    je_datei: dict[str, list[dict]] = defaultdict(list)
    for fall in faelle:
        je_datei[fall["datei"]].append(fall)
    zeilen.append(f"<details><summary>Alle {len(faelle)} Tests nach Datei ({len(je_datei)} Dateien)</summary>")
    zeilen.append("")
    for datei in sorted(je_datei):
        zeilen.append(f"**{woertlich(datei)}**")
        zeilen.append("")
        for fall in je_datei[datei]:
            zeilen.append(f"- {ZEICHEN[fall['status']]} {woertlich(als_satz(fall['name']))}")
        zeilen.append("")
    zeilen.append("</details>")
    zeilen.append("")

    if abdeckung is not None:
        zeilen += abdeckungs_abschnitt(abdeckung)
    return "\n".join(zeilen)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Testbericht fürs GitHub-Job-Summary")
    parser.add_argument("--titel", required=True)
    parser.add_argument("--junit", required=True, type=Path)
    parser.add_argument("--coverage", type=Path)
    args = parser.parse_args(argv)

    bericht = baue_bericht(args.titel, args.junit, args.coverage)
    ziel = os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        try:
            with open(ziel, "a", encoding="utf-8") as datei:
                datei.write(bericht + "\n")
            return 0
        except OSError as fehler:
            # Der Bericht darf den Job nie rot machen: dann ins Log, mit Warnung auf der Laufseite.
            bericht = f"::warning::Job-Summary nicht schreibbar ({fehler}); der Bericht folgt im Log.\n{bericht}"
    sys.stdout.buffer.write((bericht + "\n").encode("utf-8"))  # Windows-Konsole: nicht cp1252
    return 0


if __name__ == "__main__":
    sys.exit(main())
