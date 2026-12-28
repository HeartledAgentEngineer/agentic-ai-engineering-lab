# Agentic Engineering – Workflow-Kontrakt (verbindlich für alle Harnesses)

Stand 28.12.2026. Abgeleitet aus der Hangar-Spec (`docs/orbitdesk/leitwarte-architektur.md`)
und Sebastians Vorgaben vom 17.12.2026 (ein Arbeitsbaum je Projekt; Issue-Titel mit Projekt,
Zielversion und Kurzthema; jedes Projekt hängt am Workspace). Gilt für Claude Code, Codex,
Hermes und Antigravity. Die Kernregeln in `AGENTS.md` bleiben unberührt; dieses Dokument regelt
den technischen Ablauf und die Zuordnung.

## 1. Begriffe

- **Hauptordner:** `workspace agentic engineering` — steht auf `main` und wird dort **nicht bebaut**.
- **Projekt:** ein Ordner unter `01_IT-OT_Integration/`, `02_Softwareentwicklung_IT/` oder
  `03_Azure_Projects/`. Jedes Projekt hängt am Workspace (oberste Ebene), weil alle Bäume vom
  Hauptordner abzweigen.
- **Projekt `workspace`:** die oberste Ebene selbst, mit dem Chat „Portfolio-Optimierung“. Beides ist
  **ein** Projekt. Hierher gehört, was für alle Projekte gilt:
  - Regeldateien (`AGENTS.md`, `CLAUDE.md`, `docs/regeln/`) und Skills
  - Arbeitsabläufe, gemeinsame Werkzeuge (`werkzeuge/`), Git-Hooks und die CI
  - Pflege von Issues, Branches und Pull Requests auf GitHub
  - das Schaufensterrepo aktuell halten

  Nicht hierher gehört der Code einzelner Projekte, auch nicht der von OrbitDesk. Arbeitsbaum ist
  `~/.cisim/wt-agentic-engineering`, Label `projekt:workspace`. Änderungen am Schaufensterrepo
  entstehen in eigenen Arbeitskopien `~/.cisim/wt-pf-<thema>` und werden nach dem Merge entfernt. Damit
  die Arbeit sichtbar bleibt, bekommt sie ebenfalls ein Lab-Issue mit Branch.
- **Arbeitsbaum:** genau **einer je Projekt**, `~/.cisim/wt-<projekt>`, detached auf `origin/main`.
  Eine Aufgabe bekommt einen Branch darin: `<typ>/<projekt>-<kurz>-<nr>`. Kein Worktree je Issue.
- **Code spricht Git**, die Oberfläche übersetzt ins Bild: `worktree`, `branch`, `prNumber`,
  `ciStatus`, `remoteSynced`. Keine Raumschiff-Metaphern im Code-Kern.

## 2. Projektzuordnung: keine Ausnahmen

- Jedes Issue, jede Kanban-Aufgabe und jeder Vorgang gehört zu **genau einem** Projekt.
  Ohne Projekt ist ein Datenfehler — nicht „sonstiges".
- `projectScope` ist der Ordnername im Monorepo; jede Projektfarbe ist fest (Registry unten).
- GitHub-Issues tragen das Label `projekt:<name>`; Kanban-Aufgaben tragen `project_id`.
- OrbitDesk ordnet Themen über `~/.master-schalter/github-workflow/themen-issues.json` zu —
  die Datei muss existieren und gepflegt sein (fehlt sie, ist alles „ohne Projekt").

## 3. Issue-Titel

Format: **`<Projekt> v<Zielversion>: <Kurzthema>`**

- Die Issue-**Nummer bleibt intern** und steht **nicht** im Titel.
- Zielversion = die Fassung, in der die Änderung erscheint. OrbitDesk zählt je Issue eine
  Patch-Version hoch; andere Projekte nehmen die nächste geplante Fassung.
- Beispiele: `OrbitDesk v0.10.0: Projektordner auf OrbitDesk umbenennen`,
  `personal_ai_agent v0.9.0: Kalender-Anbindung (Google/Outlook)`.
- Die Umbenennung der offenen Issues ist Aufgabe des OrbitDesk-Chats (dort als Regel hinterlegt).

## 4. Ablauf je Aufgabe (Shuttle-Zyklus)

1. Ein Chat bearbeitet nur sein Projekt. Für ein anderes Projekt ein Issue an dessen Chat geben.
   Pro Projekt ist genau ein Issue aktiv, in der Spur „Schnell“ bis zu drei kleine zusammen. Bei einer Übernahme auf Ansage erst die Masterrolle
   wechseln und den Besitz prüfen, offene Änderungen sichern und am selben Tisch fortsetzen.
2. **Stand prüfen** mit `python werkzeuge/auftrag.py stand [projekt] [--json]`. Der lokale
   Überblick zählt geänderte und neue Dateien sowie Commits, die in den lokal bekannten
   Zweigen von `origin` fehlen. Bei unklarem Stand zuerst im Arbeitsbaum nachsehen.
3. **Starten** mit `python werkzeuge/auftrag.py start <projekt> <nr> <kurzname> --typ <typ>`.
   Beispiel für den Workspace mit dem stehenden Tisch `wt-agentic-engineering` ist
   `python werkzeuge/auftrag.py start workspace 330 auftrag --typ chore`. Der Standardtyp ist
   `feat`. Benötigt werden Git, eine angemeldete GitHub-CLI, ein offenes Issue mit genau einem
   passenden Projektlabel und ein freier registrierter Tisch. Der neue Branch heißt
   `<typ>/<projekt>-<kurzname>-<nr>`. Der erste Commit ohne positive Endnummer wird gesperrt.
   Für bereits gepushte Altzweige mit lokal bekanntem gleichnamigem `origin`-Zweig gibt es
   nur einen Hinweis. Bei einer Pause im bestehenden Zweig weiterarbeiten. Der Start merkt sich
   Programm und Zeit am Zweig (`git config branch.<zweig>.gestartet`), damit OrbitDesk sofort
   zeigt, wer das Issue gestartet hat. Erkannt werden Claude Code und Codex.
   **Spur „Schnell“** (`AGENTS.md`, Abschnitt „Arbeitsweise“): `--auch <nr> <nr>` nimmt bis zu zwei
   weitere offene Issues desselben Projekts in den Zweig. Er trägt die erste Nummer, `fertig` ebenso.
   Das Werkzeug gibt die Zeile für den Pull Request aus: `Closes #1, closes #2, closes #3`.
4. **Prüfen** mit dem Projektbefehl. Code und Doku zusammen committen, Branch pushen,
   Pull Request mit `Closes #<nr>` anlegen. Grüne Pflichtprüfungen und Gegenprüfung nach
   Risikostufe und Spur abwarten, dann mergen. Den Hauptordner mit `git pull --ff-only` aktualisieren.
5. **Abschließen** mit `python werkzeuge/auftrag.py fertig <projekt> <nr>`. Das Werkzeug
   prüft den gemergten Pull Request für denselben Commit und seine Aufnahme in `origin/main`.
   Es lässt den Arbeitsbaum dort detached stehen und entfernt den Aufgabenbranch auf
   GitHub und lokal. Bei ungesicherten Änderungen, abweichendem Remote-Stand oder fehlendem
   Merge-Nachweis anhalten. Nichts verwerfen. Ein Squash-Merge braucht eine manuelle Prüfung.
6. Bei Laufzeitänderungen die App aus dem Hauptordner neu starten und Version belegen.
   Die Regeln zu Tags und Auslieferung in `AGENTS.md` gelten weiter.

**Prüfbefehle für den Ablauf**

```sh
python -m unittest discover -s werkzeuge/tests -p test_auftrag.py
bash .githooks/test-pre-commit.sh
bash .githooks/hooks-testen.sh
```

## 5. Anzeige-Vertrag (Hangar)

- Zustände und Übergänge stehen in der Hangar-Spec (Abschnitte 5, 6). Die UI liest ausschließlich
  `HangarUiState` (read-only); keine Business-Logik in Render-Loops oder Animations-Callbacks.
- `git fetch` ändert niemals einen `MissionState` (nur `remoteAheadCount`).
- Keine Rückwärtssprünge; jedes gelandete Shuttle verlässt die Bühne über `CRANE_EXIT`.
- Rechte Rampe: maximal **ein** aktives Shuttle (`APPROACH_RIGHT`/`UNLOADING_RIGHT`/`CRANE_EXIT`),
  restliche warten im Orbit (FIFO) — Git wird davon nicht ausgebremst.

## 6. Projekt-Registry (Vorschlag, Farben bis zur Bestätigung)

| Projekt | Ordner | Farbe | Prüfbefehl (Projekt-venv) | Start | Tag |
|---|---|---|---|---|---|
| OrbitDesk | `02_Softwareentwicklung_IT/OrbitDesk` | `#4DA3FF` | Vor dem Commit passende Tests (`scripts/testbereiche.py --passend`), voller Lauf auf GitHub. Lokal alles: `scripts/testbereiche.py --alle` | `orbitdesk.cmd` / `orbitdesk.ps1` | `orbitdesk-v*` |
| personal-ai-agent | `02_Softwareentwicklung_IT/personal_ai_agent` | `#7DD3FC` | `backend/.venv/Scripts/python.exe -m pytest tests/ -q` | Backend `uvicorn app.main:app` (8080) | `paa-v*` |
| typeFREE | `02_Softwareentwicklung_IT/typeFREE` | `#F59E0B` | `PYTHONPATH=. py -3.12 -m pytest windows/tests -q` | `typeFREE.exe` (Tray) | `typefree-v*` |
| readFREE | `02_Softwareentwicklung_IT/readfree` | `#34D399` | `py -3.12 -m pytest tests -q` | `installieren.ps1` / `pythonw readfree.py` | — |
| shotReader | `02_Softwareentwicklung_IT/shotreader` | `#A78BFA` | `ShotReader.ps1 -Test` | Autostart `powershell -File ShotReader.ps1` | — |
| ExamTrainer | `02_Softwareentwicklung_IT/examtrainer` | `#F472B6` | `node --test tests/*.test.mjs` | `start.bat` (Port 4173) | — |
| Concertify | `02_Softwareentwicklung_IT/concertify` | `#FB7185` | `.venv/Scripts/python.exe -m pytest tests -q` | laut README | — |
| RAG-Systeme | `02_Softwareentwicklung_IT/RAG-Systeme` | `#38BDF8` | `python -m pytest -q tests` | — | — |
| SonosMusicDrop | `02_Softwareentwicklung_IT/SonosMusicDrop` | `#FBBF24` | laut README | laut README | — |
| Azure-Projekte | `03_Azure_Projects` | `#94A3B8` | `./.venv/Scripts/python.exe -m pytest tests -q` | — | — |
| Workspace (Chat „Portfolio-Optimierung“) | Workspace-Wurzel und Schaufensterrepo | `#E5E7EB` | je Bereich: `python -m pytest werkzeuge/tests -q -p no:cacheprovider`, `python -m pytest werkzeuge/schaufenster/tests -q`, `bash .githooks/hooks-testen.sh`; im Schaufenster dessen CI | — | Schaufenster `v*`, nur nach Ja |

## 7. Verbote

- Kein Commit im Hauptordner; kein Direkt-Push auf `main` außer begründetem Hotfix.
- Keine Issues/Aufgaben ohne Projekt; keine Nummern in Titeln; keine Metaphern im Code-Kern.
- Keine Business-Logik in der 3D-Schicht; kein CDN für Three.js (CSP `script-src 'self'`).

## 8. Offene Folgepunkte

1. Erledigt mit OrbitDesk 0.11.0 (#212): Das Python-Modul heißt `orbitdesk`, `master_schalter` leitet weiter.
2. Datenordner `~/.master-schalter` migrieren (bestehende Daten!).
3. Labels `projekt:*` auf die offenen Issues setzen; Issues nach Titel-Regel umbenennen.
4. Hermes-Kanban: Projekte anlegen und alle Aufgaben zuordnen (`projects.db` ist leer).
5. Registry maschinenlesbar machen (OrbitDesk liest Farben/Ordner daraus).
