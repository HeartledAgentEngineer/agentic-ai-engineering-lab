# Changelog 26.11.2026 — Projektlokale LF-Regeln (Issue #8) + osmium

**Auslöser:** Issue #8 („Shell-Zeilenenden projektlokal auf LF festlegen") und
der volle Suite-Lauf (#107): vier Start-/LF-Prüfungen waren rot, weil der
Arbeitsbaum die Shellquellen durch die globale `core.autocrlf`-Einstellung mit
CRLF auscheckte — obwohl im Index LF liegt. Auch auf manchen Rechnern
(Tools/Termux) war CRLF eingecheckt.

## Was geändert ist

1. **`.gitattributes` (neu, projektlokal):**
   - `*.sh text eol=lf`
   - `termux/* text eol=lf` (deckt auch Endungen ohne `.sh` ab, z. B.
     `agent-start`)
   - `tools/handy/* text eol=lf`
   Damit ist LF unabhängig von jeder globalen Git-Einstellung und gilt für
   jeden frischen Arbeitsbaum und jede CI.
2. **Bestandsnormalisierung:** 17 Dateien im Arbeitsbaum von CRLF auf LF
   umgestellt (9 × `termux/**` inkl. `start-vorbereiten.sh`, `agent-ensure.sh`,
   `hintergrund-aktualisieren.sh`; 2 × `termux/agent-start`,
   `termux/_nacht_waehlen.py`; 6 × `tools/handy/*.py`) — inhaltsgleich, nur
   Zeilenenden; der Index war bereits LF, deshalb bleiben die Diffs leer.
3. **osmium** in `backend/requirements-dev.txt` (OSM-Karten-Tool
   `tools/foto_sortierung/orte_aus_karte.py` + `tests/test_orte_aus_karte.py`)
   — Punkt 2 aus #107.

## Belege

- `pytest tests/test_tageslauf.py tests/test_ein_startweg.py
  tests/test_backend_start_stopp.py tests/test_pcloud_uebergabe.py -k
  'reine_lf or geaenderte_skripte or lf_dateien'` → **4 passed** (vorher alle
  rot).
- `pytest tests/test_orte_aus_karte.py` → **25 passed** (mit installiertem
  `osmium` 4.3.1).
- Voller Suite-Lauf (26.11., main+): **7007 passed, 6 failed, 3 skipped** —
  die vier LF-Failures sind mit diesem Commit behoben; offen bleiben zwei
  unabhängige (Prüfkreis-Timing, Rückweg-Handy), siehe Issue #107.
