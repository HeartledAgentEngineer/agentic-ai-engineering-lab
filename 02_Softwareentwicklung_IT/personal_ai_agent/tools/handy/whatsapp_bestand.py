"""Bestandsaufnahme fuer die WhatsApp-Automatik am Handy (Issue #604, Teil von #519).

Nur lesend, nur feste Texte, Zahlen, Groessen und Alter. Kein Name, keine Nummer, kein
Nachrichtentext, kein Pfad. Die Sicherung wird nie geoeffnet (nur ``stat``), der
WhatsApp-Schluessel nicht angefasst, nichts gesendet und nichts geschrieben. Fehlt eine
Quelle, steht das in der Ausgabe und der Rest laeuft weiter.

``termux/hintergrund-aktualisieren.sh`` ruft das Werkzeug beim App-Start auf und legt die
Ausgabe als ``hermes_diag/whatsapp_bestand.txt`` ab; ``diag_holen.py`` holt sie zum PC.

Exit: 0 = Ausgabe erzeugt, 2 = Aufruffehler.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/whatsapp_bestand.py
"""
import sys
sys.dont_write_bytecode = True

import datetime
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path
from typing import Any, List, Optional

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import whatsapp_sicherung_pruefen as sicherung  # noqa: E402

BACKEND = os.path.normpath(os.path.join(HIER, "..", "..", "backend"))
DOWNLOAD_INDEX = "/sdcard/Download/archiv_index.db"
DIAG_ORDNER = "/sdcard/Download/hermes_diag"
DATEN_ORDNER = "~/foto_sortierung"
TAGESLAUF_STAND = ".tageslauf_stand.json"
NACHPFLEGE_BERICHT = "nachpflege_letzte.txt"
NACHPFLEGE_JOB = "1901"      # JOB_ID in termux/nachpflege-einrichten.sh
QUELLE = "whatsapp"
GIB = 1024 ** 3


def _stat(pfad: str) -> Optional[os.stat_result]:
    try:
        return os.stat(pfad)
    except OSError:
        return None


def _alter(st: os.stat_result) -> str:
    return f"{max(0.0, (time.time() - st.st_mtime) / 3600):.1f} Stunden"


def _groesse(st: os.stat_result) -> str:
    return f"{st.st_size / sicherung.MIB:.1f} MiB"


def _genutzter_index() -> Optional[str]:
    """Derselbe Index, den der Agent benutzt (eine Quelle fuer die Pfadregel)."""
    try:
        if BACKEND not in sys.path:
            sys.path.insert(0, BACKEND)
        logging.disable(logging.CRITICAL)        # die Pfadregel protokolliert sonst Pfade
        from app.services.archiv_suche import ArchivSuche
        return ArchivSuche().pfad
    except Exception:
        return None
    finally:
        logging.disable(logging.NOTSET)


def _index_zeilen(pfad: Optional[str]) -> List[str]:
    st = _stat(pfad) if pfad else None
    if st is None:
        return ["Suchindex: nicht gefunden"]
    zeilen = [f"Suchindex: vorhanden, Groesse {_groesse(st)}, Alter {_alter(st)}"]
    try:
        with closing(sqlite3.connect(Path(pfad).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
            gesamt = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
            anzahl, ohne, ende = db.execute(
                "SELECT count(*), coalesce(sum(hat_vektor = 0), 0), max(ende) FROM chunks WHERE source = ?",
                (QUELLE,)).fetchone()
    except (sqlite3.Error, ValueError):
        return zeilen + ["Suchindex: Inhalt nicht lesbar"]
    try:
        tag = datetime.date.fromisoformat(str(ende)[:10]).isoformat()
    except ValueError:
        tag = "unbekannt"
    return zeilen + [f"Abschnitte gesamt: {int(gesamt)}",
                     f"WhatsApp-Abschnitte: {int(anzahl)}, ohne Vektor: {int(ohne)}",
                     f"neueste WhatsApp-Nachricht im Index: {tag}"]


def _download_zeile(genutzt: Optional[str], download: str) -> str:
    st = _stat(download)
    if st is None:
        return "Index im Download-Ordner: keiner"
    eigener = _stat(genutzt) if genutzt else None
    if eigener is None:
        return "Index im Download-Ordner: vorhanden, kein Vergleich moeglich"
    if os.path.realpath(genutzt) == os.path.realpath(download):
        return "Index im Download-Ordner: ist der genutzte"
    if st.st_mtime == eigener.st_mtime:
        return "Index im Download-Ordner: vorhanden, gleich alt wie der genutzte"
    wort = "neuer" if st.st_mtime > eigener.st_mtime else "aelter"
    return f"Index im Download-Ordner: vorhanden, {wort} als der genutzte"


def _sicherung_zeilen(ordner: str) -> List[str]:
    namen = sicherung._ordner_lesen(ordner)
    if namen is None:
        return ["Sicherungsordner: nicht lesbar"]
    msg = [n for n in namen if n.startswith("msgstore")]
    zusatz = [n for n in msg if n.startswith("msgstore-increment")]
    zeilen = [f"Sicherungen crypt15: {sum(n.endswith('.crypt15') for n in msg)}, "
              f"crypt14: {sum(n.endswith('.crypt14') for n in msg)}, davon Zusatzdateien: {len(zusatz)}"]
    haupt = sicherung._sicherung_info(os.path.join(ordner, sicherung.SICHERUNG_NAME))
    zeilen.append("Hauptsicherung: keine crypt15-Datei" if haupt is None else
                  f"Hauptsicherung: Groesse {_groesse(haupt)}, Alter {_alter(haupt)}")
    staende = [st for st in (_stat(os.path.join(ordner, n)) for n in zusatz) if st is not None]
    if staende:
        zeilen.append(f"neueste Zusatzdatei: Alter {_alter(max(staende, key=lambda st: st.st_mtime))}")
    return zeilen


def _jobs_ausgabe() -> Optional[str]:
    befehl = shutil.which("termux-job-scheduler")
    if not befehl:
        return None
    try:
        lauf = subprocess.run([befehl, "--pending"], capture_output=True, text=True, timeout=15,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    return lauf.stdout if lauf.returncode == 0 else None


def _job_zeilen(daten: str, diag: str) -> List[str]:
    text = _jobs_ausgabe()
    geplant = "nicht pruefbar" if text is None else sicherung._ja(
        re.search(rf"\b{NACHPFLEGE_JOB}\b", text) is not None)
    zeilen = [f"Nachpflege-Job geplant: {geplant}"]
    for name, pfad in (("Nachpflege", os.path.join(diag, NACHPFLEGE_BERICHT)),
                       ("Tageslauf", os.path.join(daten, TAGESLAUF_STAND))):
        st = _stat(pfad)
        zeilen.append(f"{name} zuletzt: " + ("noch nie" if st is None else f"vor {_alter(st)}"))
    return zeilen


def _speicher_zeile() -> str:
    try:
        return f"Freier Speicher: {shutil.disk_usage(os.path.expanduser('~')).free / GIB:.1f} GiB"
    except OSError:
        return "Freier Speicher: nicht pruefbar"


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Ist-Zustand fuer die WhatsApp-Automatik (nur lesend, nur Zahlen).")
    p.add_argument("--index", default=None, help="Suchindex (Standard: der vom Agenten genutzte)")
    p.add_argument("--download-index", default=DOWNLOAD_INDEX)
    p.add_argument("--datenbank-ordner", default=sicherung.STANDARD_DATENBANKORDNER)
    p.add_argument("--daten-ordner", default=DATEN_ORDNER)
    p.add_argument("--diag-ordner", default=DIAG_ORDNER)
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        args = _argumente(argv)
    except SystemExit as ende:
        return int(ende.code or 0)
    index = args.index or _genutzter_index()
    print(f"Stand: {datetime.datetime.now():%Y-%m-%d %H:%M}")
    for name, schritt in (
            ("Suchindex", lambda: _index_zeilen(index)),
            ("Index im Download-Ordner", lambda: [_download_zeile(index, args.download_index)]),
            ("Sicherung", lambda: _sicherung_zeilen(os.path.expanduser(args.datenbank_ordner))),
            ("Jobs", lambda: _job_zeilen(os.path.expanduser(args.daten_ordner), args.diag_ordner)),
            ("Speicher", lambda: [_speicher_zeile()])):
        try:
            zeilen = schritt()
        except Exception as fehler:              # nur der Klassenname, nie Pfad oder Inhalt
            zeilen = [f"{name}: nicht pruefbar ({fehler.__class__.__name__})"]
        for zeile in zeilen:
            print(zeile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
