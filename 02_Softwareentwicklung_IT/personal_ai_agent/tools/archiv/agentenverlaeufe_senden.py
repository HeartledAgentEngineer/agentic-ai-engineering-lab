"""Agentenverlaeufe am PC einsammeln und fuers Handy in die eigene pCloud legen (Issue #653, Schritt 2).

Sammelt mit ``agentenverlaeufe_lesen.py`` und laedt das Paket nach ``/Agent/verlaeufe``. Gleicher Inhalt wird
nicht noch einmal geladen. Ohne ``--schreiben`` ein Probelauf ohne Netz. Ausgabe nur Zahlen.

    backend/.venv/Scripts/python.exe tools/archiv/agentenverlaeufe_senden.py --schreiben

Jeden Abend von selbst: ``tools/archiv/verlaeufe-taeglich.ps1 -Einrichten``.

Exit: 0 = fertig, 1 = Speichern oder Hochladen fehlgeschlagen, 2 = Schutzfehler, 3 = keine Verlaeufe gefunden.
"""
import argparse
import sys
from pathlib import Path
from typing import List, Optional

HIER = Path(__file__).resolve().parent
for ordner in (HIER, HIER.parent / "pcloud"):
    if str(ordner) not in sys.path:
        sys.path.insert(0, str(ordner))

import agentenverlaeufe_lesen as lesen  # noqa: E402
import uebergabe_hochladen as pcloud  # noqa: E402

PCLOUD_ORDNER = "/Agent/verlaeufe"


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Agentenverlaeufe einsammeln und in die eigene pCloud legen.")
    p.add_argument("--schreiben", action="store_true", help="speichern und hochladen (sonst Probelauf)")
    p.add_argument("--ziel", type=Path, default=Path.home() / "agent_uebergabe", help="Ablage des Pakets am PC")
    p.add_argument("--heim", type=Path, default=Path.home(), help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    code = lesen.main(["--ziel", str(args.ziel), "--heim", str(args.heim)] + (["--schreiben"] if args.schreiben else []))
    if code or not args.schreiben:
        return code
    ziel = args.ziel.expanduser()
    manifest = str(ziel / "manifest.jsonl")
    try:
        bekannt = pcloud.manifest_lesen(manifest)
        plan = pcloud.planen([str(ziel / lesen.PAKET)], manifest_eintraege=bekannt)
        ergebnis = pcloud.hochladen_lauf(plan, schreiben=True, ziel_liste=bekannt, ziel_ordner=PCLOUD_ORDNER,
                                         manifest=manifest)
    except (pcloud.UebergabeFehler, OSError):
        print("Hochladen in die pCloud fehlgeschlagen", file=sys.stderr)
        return 1
    if ergebnis["fehler"]:
        print("Hochladen in die pCloud fehlgeschlagen", file=sys.stderr)
        return 1
    print("in die pCloud geladen" if ergebnis["zaehler"]["hochgeladen"] else "unveraendert, nichts geladen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
