<!--
  DIESE DATEI WURDE AUTOMATISCH GENERIERT (sync-rules.ps1)
  AENDERUNGEN IN DIESER DATEI WERDEN BEIM NAECHSTEN RUN UEBERSCHRIEBEN!
  Bitte aendere die globale AGENTS.md im Hauptverzeichnis oder die lokale CLAUDE_EXTENDS.md.
-->

> **Basis-Regelwerk:** Es gelten weiterhin die Kernregeln aus `../../AGENTS.md` (Workspace-Wurzel).
> Sie sind hier bewusst nicht kopiert, damit es nur eine Quelle gibt. Claude Code zieht sie ueber die Wurzel-CLAUDE.md mit herein, Cline liest sie nativ.

<!-- LOKALE PROJEKT-ERWEITERUNGEN (EXTENDS) -->

# OrbitDesk (`02_Softwareentwicklung_IT/master-schalter`) — Projektregeln

Ergänzt die globalen Kernregeln (`AGENTS.md`) und den IT-Bereich (`02_Softwareentwicklung_IT/CLAUDE_EXTENDS.md`)
verbindlich für alle Werkzeuge (Claude Code, Codex, Antigravity, Hermes).

## 1. Pflicht nach jedem OrbitDesk-Merge & `git pull` auf `main` (#179)

Damit Sebastian jede Änderung an OrbitDesk sofort live sieht und prüfen kann, gilt nach jedem Merge auf `main`:

1. Im Hauptarbeitsbaum `git pull --ff-only` ausführen.
2. `.githooks/post-merge` startet dabei automatisch den laufenden OrbitDesk-Webserver (`master_schalter.cli web`)
   im Hintergrund auf den neuen `main`-Stand neu (das Taskleisten-Icon `leiste` bleibt unberührt).
3. Offene OrbitDesk-Browserfenster erkennen die neue `start_id` über `GET /api/version` (15-s-Takt) und laden sich
   automatisch neu (außer während eines laufenden Live-Anrufs).
4. **Verifikationspflicht vor „fertig“:** Der Agent prüft lokal per HTTP-Abfrage auf `http://127.0.0.1:8765/leitwarte`
   (und `/api/version`), dass `HTTP 200` und die neue Versionsnummer ausgeliefert werden. Läuft der Server nach dem
   Pull nicht (z. B. wenn zuvor kein Webserver lief), startet der Agent `cli web` nach oder weist Sebastian klar
   auf `OrbitDesk.cmd` hin.

## 2. Verbindliche Architektur-Spec & Shuttle-Zyklus

- Für die Leitwarte gilt `docs/orbitdesk/leitwarte-architektur.md` (3-Layer-Hybrid, Performance-Guardrails,
  deterministische Zustandsmaschine, FIFO-Landung, Shuttle-Zyklus).
- Bei jedem Versionssprung gemeinsam anheben: `pyproject.toml`, `src/master_schalter/__init__.py`, `CHANGELOG.md`,
  `tests/test_cli.py`, `tests/test_orbi_sprachfluss.py`.

