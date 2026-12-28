# Chronik der Regeln

Datierte Entscheidungen und Lehren hinter den Kernregeln in `AGENTS.md`. Die geltende Regel steht
immer in `AGENTS.md`; die wörtlichen Langfassungen in `docs/regeln/`. Diese Liste erklärt nur,
warum es eine Regel gibt.

| Datum | Entscheidung oder Lehre | Heute in |
|---|---|---|
| 15.09.2026 | Stehende Push-Freigabe für den eigenen Aufgaben-Branch nach grünem Prüfbefehl (Sebastians Wunsch). | `AGENTS.md` Git und Arbeitsablauf |
| 10.10.2026 | Feedback bleibt im Master; eigene Prüfchats werden nach Abschluss der Diskussion gelöscht. | `docs/regeln/pruefchats.md` |
| 14.10.2026 | Kaskaden-Matrix festgelegt; Agentenbus abgelöst, Hermes-Arbeit über eigene Sitzungen (`pruefkreis.py`); Prüfprotokolle werden sofort gezeigt. | `AGENTS.md` Rollen |
| 15.10.2026 | Automatische Übergabe Claude → Codex freigegeben (v0.3.0). Lehre: `git commit --only` erfasst keine neuen Dateien; `--amend` nimmt den ganzen Index mit. | `AGENTS.md` Rollen; `docs/regeln/dauerlauf-und-zusammenarbeit.md` |
| 02.11.2026 | Continuous Delivery light für Projekte im täglichen Einsatz; Reihenfolge typeFREE zuerst (Plan `.hermes/plans/2026-10-14_typefree-cicd.md`). | `AGENTS.md` Auslieferung |
| 05.11.2026 | Oberstes Prüfgebot: Fremdprüfung durch andere Modellfamilie (am 08.12. nach Risikostufen abgestuft). | `AGENTS.md` Rollen |
| 19.11.2026 | Branch-Schutz geprüft: nicht eingerichtet. | erledigt (15.12.) |
| 21.11.2026 | Worktree-Pflicht; der Hauptordner bleibt auf `main`. | `AGENTS.md` Git und Arbeitsablauf |
| 24.11.2026 | Kleine Issues; Aufräumen nach dem Merge ist Pflicht (Anlass: 99 Worktrees und 164 Branches hatten sich angesammelt). Commits vom 24.11. landeten auf einem fremden Branch, weil der Hauptordner nicht auf `main` stand. | `AGENTS.md` Git und Arbeitsablauf |
| 25.11.2026 | Ein Worktree je Sitzung und ein Issue = ein Branch = ein Projekt (Anlass: Concertify-Commits auf einem OrbitDesk-Branch, getrennt mit PR #145); PROJEKT-SCHRANKE. Private Werkstatt im Free-Plan: Branch-Schutz antwortete mit HTTP 403. | `AGENTS.md` Git, Schranken |
| 01.12.2026 | PROJEKT-SCHRANKE fail-closed. | `AGENTS.md` Schranken |
| 06.12.2026 | Codex-Worker brauchen `-c windows.sandbox=elevated`, sonst ist die Sandbox unter Windows schreibgeschützt (#247). | `docs/regeln/codex-worker.md` |
| 08.12.2026 | Risikostufen und harte Grenzen gegen Overthinking (gelockerter Ablauf für mehr Tempo). | `AGENTS.md` Arbeitsweise |
| 11.–14.12.2026 | Lokaler Prüfbefehl ersetzte die CI, weil die private Werkstatt wegen des Abrechnungslimits keine Actions startete. | erledigt (15.12.) |
| 14.12.2026 | PII-Schranke im pre-commit und in der CI; LAB-AHNEN-SCHRANKE im pre-push. | `AGENTS.md` Schranken |
| 15.12.2026 | PII-Schranke erkennt auch Namensteile ab 4 Zeichen. Umzug ins öffentliche Lab: CI wieder Merge-Gate, Branch-Schutz mit 10 Pflicht-Checks aktiv, Playground privat archiviert, alte Worktrees nutzen die Hooks des Hauptordners. Regeldateien aufgeräumt: Kern in `AGENTS.md`, Langfassungen in `docs/regeln/`. Lab deutsch, Schaufensterrepo englisch. | `AGENTS.md` Sprache und Repos |
| 16.12.2026 | `Personal AI Agent ok` wird elfter Pflicht-Check für `main` (volle Backend-Suite unter Linux bei jedem betroffenen PR). Verifier-Gate prüft in Arbeitsbäumen mit dem venv des Hauptordners (#58). | `AGENTS.md` Git und Arbeitsablauf |
| 16.12.2026 | Bibliotheks-Check vor Eigenbau: Infrastruktur aus gepflegten Bibliotheken, Fachlogik selbst, Wahl im PR begründen (#60, aus Playground #416). | `AGENTS.md` Bibliotheks-Check |
| 24.12.2026 | Rechenlast gehört nach GitHub: Vor dem Commit laufen nur passende Tests und ein Grundtest. Anlass: OrbitDesk prüfte jede kleine Änderung 10 bis 28 Minuten auf dem PC, GitHub prüft dasselbe in rund 3 Minuten (#440). | `AGENTS.md` Git und Arbeitsablauf |
| 28.12.2026 | PII-Schranke auch vor dem Push ins Lab: alle ausgehenden Commits einzeln, samt Zwischenständen, Commit-Texten und Absendern. Die CI sah bisher nur den Endstand, und erst nach der Veröffentlichung (#581). | `AGENTS.md` Schranken |
| 28.12.2026 | Schaufensterrepo bekommt SemVer-Versionen ab v1.0.0; Tag und Release nur nach dem Ja des Repo-Eigentümers (#19). Lehre aus der Gegenprüfung: Gitleaks scannt bei Push und Pull Request nur die neuen Commits, die ganze Historie nur im Handlauf. | `AGENTS.md` Auslieferung |
| 28.12.2026 | Projekt `workspace` und Chat „Portfolio-Optimierung“ sind eins und umfassen Regeln, Abläufe, Werkzeuge, CI, GitHub-Pflege und das Schaufensterrepo (#662). Anlass: OrbitDesk zeigte „niemand arbeitet daran“, weil Chat und Projekt verschieden hießen (#647). | `docs/agentic-workflow.md` Begriffe |
| 28.12.2026 | Drei Spuren in Stufe 2: Schnell, Normal, Voll. Kleine Änderungen gehen zu dritt und ohne Gegenprüfung durch, die CI bleibt Pflicht (#663). Doppelte Stufentabelle in den Langfassungen entfernt. | `AGENTS.md` Arbeitsweise |
