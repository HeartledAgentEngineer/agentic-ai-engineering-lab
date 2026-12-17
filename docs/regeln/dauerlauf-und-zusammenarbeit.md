# Dauerlauf, Kollisionsschutz und zwei Claude-Modi

Langfassung, wörtlich aus der früheren `AGENTS.md` übernommen (Stand 15.12.2026, vor dem Aufräumen). Die geltende
Kurzregel steht in `AGENTS.md`; bei Widerspruch gilt `AGENTS.md`. Datierte Anlässe sind Verlauf,
keine zusätzliche Regel.

## Dauerlauf / Nachtarbeit (autonom)

Sebastian kann einen **Dauerlauf** beauftragen („arbeite 4–5 Stunden durch, keine
Fragen"). Dann gilt zusätzlich:

1. **Keine Rückfragen.** Entscheidungen selbst treffen und im Planjournal
   begründen — Auswahlfragen werden nicht gestellt, sondern entschieden.
2. **Plan als Datei.** Vor dem Start `.hermes/plans/<thema>.md` anlegen:
   nummerierte Schritte, je Schritt das Prüfkriterium. Erledigtes wird abgehakt,
   Blockiertes landet **mit Grund** im Journal — und es geht mit dem **nächsten**
   Schritt weiter. Nie stehenbleiben, nie auf den Nutzer warten.
3. **Jeder Schritt wird verifiziert und einzeln committet** („code + docs").
   Kein Commit ohne grünen Prüfbefehl; rote Schritte werden nicht umgangen.
4. **NIE löschen — nur kopieren und verschieben.** Gilt für alle fremden Systeme
   (pCloud, Handy, bestehende Ordner). Bei Unsicherheit: nur lesen.
5. **Rückholbarkeit ist Pflicht.** Jede schreibende Operation auf einem fremden
   System kommt in ein **Manifest** (Quelle → Ziel, Zeit, Kennung). „Wie mache ich
   das rückgängig?" wird **vor** der Operation beantwortet, nicht danach.
6. **Idempotent bauen.** Jedes Werkzeug muss mehrfach laufen dürfen, ohne Schaden
   (vorhandenes Ziel = überspringen, nie doppelt anlegen).
7. **Kostengrenze.** Billigste Wege zuerst (Vorschaubilder statt Originale,
   Stapel statt Einzelaufrufe). Teure Wege (Vision über alles) vorher an einer
   Stichprobe messen, nicht ins Blaue fahren.
8. **Wiederaufnahme sichern.** Fortsetzungspunkt festhalten (Plan + Journal),
   damit ein Neustart — neue Sitzung, Cron-Aufruf, anderer Rechner — dort
   weitermacht statt von vorn.

### Mehrere Agenten im selben Arbeitsbaum (Kollisionsschutz)

Regelfall ist ein eigener Worktree je Aufgabe (siehe `Branches`). Nur wenn
ausnahmsweise zwei Läufe (andere Sitzung, Cron, Handy) im **selben**
Arbeitsbaum arbeiten, gilt zusätzlich:

- **Nie `git add -A`, nie `git commit -a`.** Stattdessen
  **`git commit --only <Pfad> <Pfad>`** mit ausdrücklich genannten Dateien —
  so bleiben fremde, halbfertige Änderungen draußen.
- **Neue Dateien und amend (Lehre 15.10.):** `git commit --only` erfasst **keine** neuen
  (untracked) Dateien — neue Dateien vorher mit `git add <Pfad>` vormerken, sonst entsteht ein
  unvollständiger Commit (der Hook bleibt trotzdem grün, weil er den Arbeitsbaum testet).
  `git commit --amend` (ohne Pfade) nimmt den **ganzen** Index mit — vorher
  `git status --short` auf fremde `A `-Einträge prüfen; liegen fremde gestagte Dateien im Index,
  sie mit `git rm --cached <Pfad>` aus dem eigenen Commit nehmen und danach wieder `git add`en
  (Staging-Stand des anderen Strangs wiederherstellen).
- Bei `cannot lock ref 'HEAD'` oder abgelehntem Push: **`git pull --rebase`**,
  dann erneut committen/pushen. **Niemals** `--force`.
- Vor jedem Commit `git log --oneline -3` lesen: hat jemand anders gerade
  gearbeitet, erst einordnen, dann den eigenen Schritt machen.
- Nach dem Push `git rev-list --left-right --count '@{u}...HEAD'` prüfen
  (`0 0` = lokaler Branch und sein Remote-Branch gleich; Anführungszeichen
  wegen PowerShell). Nach dem PR-Merge und `git pull --ff-only` im Hauptordner
  auf `main` gilt `git rev-list --left-right --count origin/main...HEAD` (`0 0`).

### Zwei Claude-Modi und Hermes (GitHub-Issues als gemeinsame Tafel)

| | Master-Chat (Claude Code am PC) | Cloud-Sitzung (Claude Code bei Anthropic) |
|---|---|---|
| Wann | 5-Stunden-Limit des Abos frei | Limit erschöpft, PC aus oder unterwegs |
| Sieht | PC, Hermes, Handy per Kabel | nur GitHub (`.hermes/` ist per `.gitignore` gesperrt) |
| Pusht | eigener Branch im Worktree → PR nach `main` | nur `claude/<thema>` → PR, nie `main` |
| Absprache | GitHub-Issues; Hermes über eigene Sitzungen | GitHub-Issues |
| Issue-Label | `claude-pc` | `cloud` |

Der Agentenbus (`personal_ai_agent/tools/agentbus/`) wird seit 14.10.2026 nicht
mehr benutzt; Hermes-Arbeit läuft über eigene Hermes-Sitzungen
(`tools/pruefkreis/pruefkreis.py`), die der Master startet und schließt.

- **Änderungen erreichen `main` nur per Pull Request** nach grünem Prüfbefehl/CI
  und Gegenprüfung (andere Modellfamilie). Lokale Windows-Prüfbefehle und
  Handytests per Kabel laufen am PC im Worktree; das Handy zieht `main` beim
  Start, also bleibt `main` grün.
- **CI ist wieder Merge-Gate (seit 15.12.2026):** Das Lab ist öffentlich,
  GitHub-Actions laufen dort ohne Kosten. Jeder Pull Request startet alle
  Workflows unter `.github/workflows/`. Die projektbezogenen prüfen zuerst, ob
  ihr Projekt betroffen ist, und testen nur dann — sonst melden sie nach wenigen
  Sekunden „ok“. `pii-schranke.yml` und `abnahme-waechter.yml` haben für Pull Requests
  keinen Pfadfilter und prüfen bei jedem Pull Request vollständig. Gemergt wird erst,
  wenn alle Pflicht-Checks grün sind. Der lokale
  Prüfbefehl im Worktree bleibt vor dem Push Pflicht. (Vom 11. bis 14.12.2026
  ersetzte der lokale Prüfbefehl die CI, weil die private Werkstatt wegen des
  Abrechnungslimits keine Actions startete.)
- **Cloud-Branches prüft der PC im eigenen Worktree:** `git fetch` →
  Worktree auf `origin/claude/<thema>` → Prüfbefehl + Gegenprüfung →
  Zusammenführen per Pull Request nach `main` → `git pull --ff-only` im
  Hauptordner.
- **Vor Arbeitsbeginn die offenen GitHub-Issues lesen** — beide Modi und Hermes
  (Label `hermes`). Dann Issue anlegen oder übernehmen und mit dem eigenen Label
  belegen. Ist das Thema belegt: nicht anfangen, im Issue nachfragen. Übergabe
  (Branch, Befund, Prüfstand) als Kommentar ins Issue; geschlossen wird nach dem
  Zusammenführen.
- **Moduswechsel:** Wer aufhört, hinterlässt seinen Stand gepusht und im Issue
  kommentiert.
  - Limit wieder frei: Der Master-Chat beginnt mit `git pull`, liest die Issues mit
    Label `cloud` und führt fertige `claude/*`-Branches zusammen.
  - Limit erschöpft: Die Cloud-Sitzung beginnt bei den offenen Issues, nicht beim
    Chatverlauf.
- Für Master-Chat und Hermes im selben Arbeitsbaum gilt zusätzlich der
  Kollisionsschutz oben.
- Leitplanke auf GitHub: Branch Protection für `main`, im öffentlichen Lab seit
  15.12.2026 aktiv: Pull Request Pflicht (0 Freigaben nötig), gilt auch für
  Admins, kein Force-Push, kein Löschen, der Branch muss aktuell sein (strict),
  und diese 11 Pflicht-Checks müssen grün sein: `PII-Schranke ok`, `OrbitDesk ok`,
  `document_automation ok`, `concertify ok`, `githooks ok`, `typeFREE ok`,
  `readFREE ok`, `examtrainer ok`, `Azure Free ok`, `Abnahme-Waechter ok`,
  `Personal AI Agent ok` (der elfte seit 16.12.2026).
  Vorher war die Werkstatt privat im Free-Plan; Branch-Schutz antwortete dort
  mit HTTP 403.
