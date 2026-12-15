# Git, Worktrees und technische Schranken

Langfassung, wörtlich aus der früheren `AGENTS.md` übernommen (Stand 15.12.2026, vor dem Aufräumen). Die geltende
Kurzregel steht in `AGENTS.md`; bei Widerspruch gilt `AGENTS.md`. Datierte Anlässe sind Verlauf,
keine zusätzliche Regel.

## Sicherheit: Git (Langfassung)

- Autonom erlaubt: lesen, lokal ändern, lokal committen, Tests ausführen.
- **Push: stehende Freigabe (Stand 15.09.2026, auf Sebastians ausdrücklichen
  Wunsch).** Ein Push des eigenen Aufgaben-Branches nach **grünem Prüfbefehl**
  ist autonom erlaubt — ein Push ist jederzeit rücknehmbar (`git revert` /
  Zurücksetzen im Remote). Der Agent pusht **sofort nach** einer verifizierten
  Änderung auf seinen Branch, ohne jedes Mal nachzufragen.
- **Branches und Worktree-Pflicht (aktualisiert 21.11.2026):**
  - Der Hauptordner (`workspace agentic engineering`) bleibt dauerhaft auf
    `main` — dort nur `git pull --ff-only` und Lesen von `.hermes/`, **keine
    Commits und kein Branch-Wechsel**.
  - Jede Aufgabe — auch kleine Fixes — läuft über Issue → eigener Worktree
    (z. B. `C:\Users\<user>\.cisim\wt-<thema>`) mit eigenem Branch frisch ab
    `origin/main` → Push des Branches nach grünem Prüfbefehl → Pull Request →
    grüne CI + Gegenprüfung (andere Modellfamilie) → Merge nach `main` →
    `git pull --ff-only` im Hauptordner.
  - **Ein Worktree je Sitzung (25.11.2026):** Jede Sitzung — Chat, Codex-Lauf,
    Hermes-Auftrag, Cron — arbeitet in ihrem eigenen Worktree auf ihrem eigenen
    Branch. Zwei Sitzungen teilen nie einen Arbeitsbaum, auch nicht den
    Hauptordner. Anlass: Am 24.11. arbeiteten mehrere Chats im Hauptordner auf
    einem OrbitDesk-Branch; Concertify-Commits landeten darauf (getrennt mit
    PR #145).
  - **Ein Issue = ein Branch = ein Projekt (25.11.2026):** Branchname
    `<typ>/<projekt>-<kurzname>`, z. B. `feat/orbitdesk-…`, `fix/concertify-…`.
    Betrifft eine Aufgabe mehrere Projekte, gibt es mehrere Issues und Branches.
    Übergreifende Arbeit (Regeln, CI, Doku, Pflege) läuft auf `docs/…`,
    `chore/…`, `ci/…` oder `build/…`.
  - **Kleine Issues (24.11.2026):** ein Issue = eine prüfbare Änderung. Wird
    eine Aufgabe groß, wird sie in mehrere Issues geteilt.
  - **Der PR schließt sein Issue:** Die PR-Beschreibung enthält
    `Closes #<nr>`. Das Issue schließt erst mit dem Merge, nicht vorher.
  - **Aufräumen nach dem Merge ist Pflicht (24.11.2026):** Wer den PR
    merged, löscht danach den Worktree (`git worktree remove <pfad>`), den
    lokalen Branch (`git branch -d <name>`) und den Branch auf GitHub
    (`git push origin --delete <name>`). Ein Worktree mit ungespeicherten
    Änderungen wird nicht entfernt, sondern erst gesichert. Grund: Ohne diesen
    Schritt hatten sich bis 24.11. 99 Worktrees und 164 Branches angesammelt.
  - Gilt werkzeugübergreifend für alle Harnesses (Claude Code, Codex,
    Antigravity, Hermes) und alle Projekte (inkl. `OrbitDesk`,
    `personal_ai_agent`, `Concertify`, `typeFREE`). `main` ist der Stand, der
    auf dem Handy läuft, und bleibt dadurch immer grün.
  - **Technische Schranke:** `.githooks/pre-commit` erzwingt lokal (Exit 1):
    WORKTREE-SCHRANKE (kein Commit im Hauptordner), BRANCH-SCHRANKE (kein
    Commit auf `main`, auch kein kleiner Fix) und PROJEKT-SCHRANKE (seit
    25.11.2026, `.githooks/branch-projekt.sh`):
    - Ein Branch `feat|fix|test|refactor|perf|style|revert/<projekt>-…`
      committet nur Dateien aus den Pfaden, die `.githooks/branch-projekte.txt`
      seinem Projekt zuweist (Projektordner, eigener Workflow), dazu die
      Regeldateien `AGENTS.md`, `CLAUDE.md` und die Bereichs-`CLAUDE.md` /
      `CLAUDE_EXTENDS.md`.
    - Ausgenommen: `docs/…`, `chore/…`, `ci/…`, `build/…`, der Abschluss
      eines Merges und detached HEAD (kein Branch). Bei anderen Namen (`claude/…`, unbekanntes Kürzel) gilt
      höchstens ein Projekt je Commit.
    - Fail-closed (seit 01.12.2026): Fehlt `branch-projekt.sh` oder
      `branch-projekte.txt`, ist die Zuordnung leer oder fehlerhaft (unbekannte
      Steuerzeile, Zeile ohne Pfad oder Projektnamen, keine Projektzeile, kein
      `@projektgebunden`) oder endet die Prüfung unerwartet, bricht der Commit
      ab. Die Meldung nennt Ursache, Behebung und den Notausgang
      `git commit --no-verify`.
    - Neue Projekte und Kürzel kommen in die Zuordnungsdatei. „orbi“ ist
      bewusst kein Kürzel: Orbi gibt es in OrbitDesk und in `personal_ai_agent`.
    - `.github/workflows/githooks.yml` prüft die Hooks automatisch auf Windows.
    - **PII-Schranke (seit 14.12.2026):** Der Hook ruft `werkzeuge/pii_schranke.py --staged`
      auf und bricht bei Personendaten in den hinzugefügten Zeilen ab: Windows-Benutzerpfade
      mit Namen, fremde E-Mail-Adressen, Zugangsschlüssel, deutsche Mobilnummern, verbotene
      Dateien (z. B. `personen.local.json`, `.env`, `*.log`) und – nur lokal – Personennamen
      aus `personen.local.json` bzw. `.githooks/pii-namen.local.txt` (Namen erscheinen nie in
      der Ausgabe). Seit 15.12.2026 auch einzelne Namensteile ab 4 Zeichen, mit
      Nicht-Buchstaben als Grenze (erkennt etwa `JID_<NAME>`). Erlaubt-Liste: `.githooks/pii-erlaubt.txt`; absichtlich synthetische Zeilen
      tragen `pii-schranke: erlaubt`. Fehlt Python, bricht der Commit ab. Dieselbe Prüfung läuft
      in der CI (`.github/workflows/pii-schranke.yml`, Check `PII-Schranke ok`); dort entfällt
      die Namensliste. Notausgang nur für bewusste Ausnahmen: `git commit --no-verify`.
    - **Umzug ins öffentliche Lab (15.12.2026):** Arbeits-Repo ist
      `agentic-ai-engineering-lab` (öffentlich): Alles, was gepusht wird, ist
      öffentlich. Im PC-Hauptordner und im Handy-Ordner ist `origin` das Lab; der
      alte Playground heißt dort `playground` und wird nach dem Umzug privat
      archiviert (nur lesen). Alte Worktrees mit Playground-Historie nutzen per
      `git config --worktree core.hooksPath <Hauptordner>/.githooks` die Hooks des
      Hauptordners, damit die Lab-Ahnen-Schranke auch dort greift. In solchen
      Worktrees nie `origin/main` mergen oder darauf rebasen; ihre Arbeit kommt als
      Patch in einen neuen Worktree ab `origin/main`.
    - **LAB-AHNEN-SCHRANKE (seit 14.12.2026, `.githooks/pre-push`):** Geht ein Push an das
      öffentliche Lab, muss jeder übertragene Commit vom Lab-Wurzelcommit abstammen
      (`.githooks/lab-wurzel.txt`). Ein alter Playground-Branch oder ein Merge mit alter
      Historie bricht den Push ab, weil die alte Historie unbereinigte Personendaten enthält.
      Alte Arbeit kommt als Patch ins Lab (`git diff` → neuer Worktree ab `main` →
      `git apply`). Fehlt die Wurzeldatei, ist der Lab-Push gesperrt (fail-closed).
  - **Grenze der Technik:** Der Hook gehört zum ausgecheckten Stand. Ein Branch,
    der älter ist als eine Schranke, prüft nach dem alten Stand, bis er `main`
    aufnimmt — ebenso der Hauptordner, solange er nicht auf `main` steht (so
    entstanden die Commits vom 24.11.). Worktrees der Claude-App können über
    `config.worktree` den Hook des Hauptordners nutzen. `git commit --no-verify`
    umgeht alle Schranken und wird im Commit begründet. Die Regeln oben gelten
    deshalb auch ohne Hook.
- **Rückfrage bleibt Pflicht** (es geht um Datenverlust) bei:
  - **rotem/fehlendem Prüfbefehl** — nicht pushen, erst reparieren,
  - **Merge-/Rebase-Konflikten** oder divergierenden Historien,
  - **force-push / Überschreiben fremder Commits**,
  - Änderungen an **OT-/SPS-Code** oder **persönlichen Datenarchiven**
    (dort gilt weiterhin alles manuell).
- **Autonomiegrenze:** Rückfrage außerdem bei allem, was den Rechner verlässt
  oder ein fremdes System erreicht, außer dem erlaubten Push: Deploy, SPS,
  Versand, Veröffentlichung.
