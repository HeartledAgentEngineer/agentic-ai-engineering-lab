# Agentic Engineering – Workflow-Kontrakt (verbindlich für alle Harnesses)

Stand 17.12.2026. Abgeleitet aus der Hangar-Spec (`docs/orbitdesk/leitwarte-architektur.md`)
und Sebastians Vorgaben vom 17.12.2026 (ein Arbeitsbaum je Projekt; Issue-Titel mit Projekt,
Zielversion und Kurzthema; jedes Projekt hängt am Workspace). Gilt für Claude Code, Codex,
Hermes und Antigravity. Die Kernregeln in `AGENTS.md` bleiben unberührt; dieses Dokument regelt
den technischen Ablauf und die Zuordnung.

## 1. Begriffe

- **Hauptordner:** `workspace agentic engineering` — steht auf `main` und wird dort **nicht bebaut**.
- **Projekt:** ein Ordner unter `01_IT-OT_Integration/`, `02_Softwareentwicklung_IT/` oder
  `03_Azure_Projects/`. Jedes Projekt hängt am Workspace (oberste Ebene), weil alle Bäume vom
  Hauptordner abzweigen.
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

1. **Beladen:** Issue übernehmen, stehenden Baum zurücksetzen
   (`git fetch origin && git reset --hard origin/main`), Branch anlegen. Erst dann Code.
2. **Flug:** kleine Scheiben; Prüfbefehl des Projekts grün; Version nach Projektregel anheben.
3. **Push → PR** mit `Closes #<nr>`; kein Direkt-Commit auf `main` (Ausnahme: bewusster Hotfix,
   im Commit begründet).
4. **Landung:** alle Pflicht-Checks grün plus Gegenprüfung nach Risikostufe; Merge-Queue heißt:
   es landet immer nur ein PR. Meldet GitHub „behind", `gh pr update-branch` — **nie** force-push.
5. **Abräumen:** Branch löschen (lokal und remote), Arbeitsbaum detached auf `origin/main`
   zurücksetzen; Hauptordner `git pull --ff-only`; Tag `<projekt>-v<version>`.
6. **Sichtbar machen:** App-Neustart-Routine aus `AGENTS.md` — betroffene App neu starten,
   neue Version belegen, im Bericht mit Pflichtzeile nennen.
7. **Keine Leichen:** keine liegengebliebenen Bäume oder Branches. Einzige Ausnahme: bewusste
   Pause — dann bleibt der Baum stehen und die Fortsetzung passiert dort, auch über Harness-Wechsel.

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
| OrbitDesk | `02_Softwareentwicklung_IT/OrbitDesk` | `#4DA3FF` | `.venv/Scripts/python.exe -m pytest -q` | `orbitdesk.cmd` / `orbitdesk.ps1` | `orbitdesk-v*` |
| personal-ai-agent | `02_Softwareentwicklung_IT/personal_ai_agent` | `#7DD3FC` | `backend/.venv/Scripts/python.exe -m pytest tests/ -q` | Backend `uvicorn app.main:app` (8080) | `paa-v*` |
| typeFREE | `02_Softwareentwicklung_IT/typeFREE` | `#F59E0B` | `PYTHONPATH=. py -3.12 -m pytest windows/tests -q` | `typeFREE.exe` (Tray) | `typefree-v*` |
| readFREE | `02_Softwareentwicklung_IT/readfree` | `#34D399` | `py -3.12 -m pytest tests -q` | `installieren.ps1` / `pythonw readfree.py` | — |
| shotReader | `02_Softwareentwicklung_IT/shotreader` | `#A78BFA` | `ShotReader.ps1 -Test` | Autostart `powershell -File ShotReader.ps1` | — |
| ExamTrainer | `02_Softwareentwicklung_IT/examtrainer` | `#F472B6` | `node --test tests/*.test.mjs` | `start.bat` (Port 4173) | — |
| Concertify | `02_Softwareentwicklung_IT/concertify` | `#FB7185` | `.venv/Scripts/python.exe -m pytest tests -q` | laut README | — |
| RAG-Systeme | `02_Softwareentwicklung_IT/RAG-Systeme` | `#38BDF8` | `python -m pytest -q tests` | — | — |
| SonosMusicDrop | `02_Softwareentwicklung_IT/SonosMusicDrop` | `#FBBF24` | laut README | laut README | — |
| Azure-Projekte | `03_Azure_Projects` | `#94A3B8` | `./.venv/Scripts/python.exe -m pytest tests -q` | — | — |
| Lab/Portfolio | `agentic-engineering-lab` (Remote) | `#E879F9` | PII-Schranke im Lab | — | — |
| Workspace | Workspace-Wurzel | `#E5E7EB` | — | — | — |

## 7. Verbote

- Kein Commit im Hauptordner; kein Direkt-Push auf `main` außer begründetem Hotfix.
- Keine Issues/Aufgaben ohne Projekt; keine Nummern in Titeln; keine Metaphern im Code-Kern.
- Keine Business-Logik in der 3D-Schicht; kein CDN für Three.js (CSP `script-src 'self'`).

## 8. Offene Folgepunkte

1. Python-Modul `master_schalter` umbenennen (eigenes Issue; 151 Dateien).
2. Datenordner `~/.master-schalter` migrieren (bestehende Daten!).
3. Labels `projekt:*` auf die offenen Issues setzen; Issues nach Titel-Regel umbenennen.
4. Hermes-Kanban: Projekte anlegen und alle Aufgaben zuordnen (`projects.db` ist leer).
5. Registry maschinenlesbar machen (OrbitDesk liest Farben/Ordner daraus).
