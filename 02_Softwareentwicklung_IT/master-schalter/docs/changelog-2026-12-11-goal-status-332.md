# Changelog 11.12.2026 — goal-setzen und goal-lesen nutzen dieselbe Statusliste (Issue #332)

**Befund (10.12.2026, beim Aktualisieren des personal-ai-agent-Goals):**
`masterwechsel goal-setzen THEMA --status aktiv …` meldete Erfolg (Datei wurde
geschrieben, Revision stieg) — aber jeder Leser zeigte danach „Kein Goal für
Thema vorhanden". Das Goal war unsichtbar.

## Ursache (im Code belegt)

Setzer und Leser führten **zwei verschiedene** Statuslisten:

- Setzer: `src/master_schalter/cli.py` — `choices=("aktiv", "pausiert", "fertig", "blockiert")`
- Leser: `src/master_schalter/ziele.py` — `ERLAUBTE_STATUS = ("offen", "in_arbeit", "abgenommen", "blockiert", "pausiert")`

`Goal.aus_dict` wirft bei unbekanntem Status `ZielFehler`, `goal_lesen` fing
den Fehler still ab und meldete „Kein Goal". Nur die Schnittmenge
(pausiert, blockiert) funktionierte.

## Fix

- `cli.py` (Parser): `--status`-Auswahl kommt jetzt aus der **einen Quelle**
  `ziele.ERLAUBTE_STATUS`; die alten Schreibweisen `aktiv`/`fertig` bleiben als
  **Kurzformen** wählbar.
- `cli.py` (`_goal_setzen_cli`): Kurzformen werden abgebildet
  (`aktiv → in_arbeit`, `fertig → abgenommen`); ein sonst unbekannter Status
  wird mit klarer Meldung auf stderr und Exit-Code 2 abgewiesen statt still zu
  verschwinden.

## Belege

- Neu in `tests/test_cli_orbitdesk.py`:
  `test_cli_goal_setzen_jeder_status_ist_lesbar` (parametrisiert über **jeden**
  Wert aus `ziele.ERLAUBTE_STATUS` — setzen, JSON lesen, Status vergleichen) und
  `test_cli_goal_kurzformen_werden_abgebildet` (aktiv/fertig → in_arbeit/
  abgenommen). Gezielter Lauf: **10 passed**.
- Voller Projekt-Prüfbefehl (`.venv/Scripts/python.exe -m pytest -q`) im
  Branch-Arbeitsbaum → Ergebnis im Pull Request.

**Nebenbefund (nicht Teil dieses Fixes, Scope-Treue):** `goal-setzen` ohne
`--ziel` endet in einem `TypeError` (Traceback), weil `zieltext` Pflicht ist.
Der bestehende Test gibt `--ziel` immer mit. Gehört als eigener kleiner Fix
nachgetragen, falls gewünscht.
