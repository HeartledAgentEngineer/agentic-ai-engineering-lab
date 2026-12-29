# Git, Worktrees und technische Schranken

Die Kernregeln stehen in `AGENTS.md`. Den Ablauf und die Werkzeugaufrufe erklärt
[`docs/agentic-workflow.md`](../agentic-workflow.md).

## Sicherheit: Git (Langfassung)

- Autonom erlaubt: lesen, lokal ändern, lokal committen, Tests ausführen.
- **Push: stehende Freigabe (Stand 15.09.2026, auf Sebastians ausdrücklichen
  Wunsch).** Ein Push des eigenen Aufgaben-Branches nach **grünem Prüfbefehl**
  ist autonom erlaubt — ein Push ist jederzeit rücknehmbar (`git revert` /
  Zurücksetzen im Remote). Der Agent pusht **sofort nach** einer verifizierten
  Änderung auf seinen Branch, ohne jedes Mal nachzufragen.
- **Branches und Worktree-Pflicht (aktualisiert 21.12.2026):**
  - Der Hauptordner (`workspace agentic engineering`) bleibt dauerhaft auf
    `main` — dort nur `git pull --ff-only` und Lesen von `.hermes/`, **keine
    Commits und kein Branch-Wechsel**.
  - Jeder Chat arbeitet in genau einem Projekt. Fremde Aufträge gehen als Issue an dessen Chat.
    Pro Projekt bleibt ein Arbeitsbaum dauerhaft registriert. Darin arbeitet nur ein Schreiber
    an einem Issue. Bei Übernahme auf Ansage die Masterrolle wechseln, Besitz prüfen, offene
    Änderungen sichern und im selben Arbeitsbaum fortsetzen.
  - Mit `python werkzeuge/auftrag.py stand` prüfen. Für ein offenes, zugeordnetes Issue
    `python werkzeuge/auftrag.py start <projekt> <nr> <kurzname> --typ <typ>` nutzen.
    Der neue Branch ab `origin/main` heißt `<typ>/<projekt>-<kurzname>-<nr>`.
    Für übergreifende Arbeit gibt es `docs`, `chore`, `ci` und `build`.
  - Die Issue-Schranke in `.githooks/pre-commit` prüft ab dem ersten Commit auf einem benannten
    Zweig die Endung `-<nr>` mit positiver Zahl ohne führende Null. Bei einem bereits lokal
    bekannten gleichnamigen Zweig unter `refs/remotes/origin/` erfolgt nur eine Warnung.
    Der Hook arbeitet offline. Das Werkzeug prüft beim Start das Projektlabel über GitHub.
  - **Kleine Issues (24.11.2026):** ein Issue = eine prüfbare Änderung. Wird
    eine Aufgabe groß, wird sie in mehrere Issues geteilt. Kleinkram der Spur
    „Schnell“ darf zu dritt in einen Zweig (`auftrag.py start … --auch <nr> <nr>`).
  - **Der PR schließt sein Issue:** Die PR-Beschreibung enthält
    `Closes #<nr>`. Das Issue schließt erst mit dem Merge, nicht vorher.
  - Lokale Tests, Push, Pull Request, grüne CI, Gegenprüfung nach Risikostufe und Spur, Merge und
    `git pull --ff-only` im Hauptordner. Dann `python werkzeuge/auftrag.py fertig <projekt> <nr>`.
    Der Arbeitsbaum bleibt sauber und detached auf `origin/main`. Die Aufgabenbranches
    werden lokal und auf GitHub entfernt. Bei ungesicherten Änderungen zuerst sichern.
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
    - **WECHSEL-SCHRANKE (seit 29.12.2026, #827, `.githooks/pre-commit`):** Löst OrbitDesk einen
      Claude- oder Codex-Chat beim Limit ab, committet dieser Chat im Arbeitsordner nicht weiter,
      solange laut Besitzdatei ein anderes Programm zuständig ist. Die Änderungen bleiben liegen.
      Andere Chats, andere Ordner und Handarbeit sind nicht betroffen. Sind zwei Chatkennungen in
      der Umgebung, wird nicht gesperrt.
    - **LAB-AHNEN-SCHRANKE (seit 14.12.2026, `.githooks/pre-push`):** Geht ein Push an das
      öffentliche Lab, muss jeder übertragene Commit vom Lab-Wurzelcommit abstammen
      (`.githooks/lab-wurzel.txt`). Ein alter Playground-Branch oder ein Merge mit alter
      Historie bricht den Push ab, weil die alte Historie unbereinigte Personendaten enthält.
      Alte Arbeit kommt als Patch ins Lab (`git diff` → neuer Worktree ab `main` →
      `git apply`). Fehlt die Wurzeldatei, ist der Lab-Push gesperrt (fail-closed).
    - **PII-Schranke vor dem Push (seit 28.12.2026, #581):** Nach der Ahnenprüfung ruft
      `.githooks/pre-push` bei Pushes ins Lab `werkzeuge/pii_schranke.py --push <url>` auf. Geprüft
      wird jeder Commit einzeln, den das Lab noch nicht hat: hinzugefügte Zeilen, verbotene
      Dateien, Commit-Text, Autor und Committer, dazu Tag-Texte und Zielnamen. Bei Merges zählt
      nur, was in keinem Elternteil steht (die Auflösung). Der Grund: Die CI vergleicht nur den
      Endstand mit der Basis und läuft erst, wenn die Commits schon öffentlich sind.
      - **Bekannt** ist nur, was dieses Ziel schon hat (gemeldeter alter Stand und Remote-Zweige
        mit derselben Adresse). Stände anderer Remotes zählen nicht.
      - **Bei einem Fund** wird nichts übertragen. Den Wert in einem weiteren Commit zu löschen,
        reicht nicht. Letzter Commit: `git commit --amend`. Ältere: neuer Zweig ab `origin/main`
        und `git merge --squash <alter-zweig>`.
      - **Fail-closed:** Fehlt Python 3.10+ oder das Skript neben dem Hook, oder endet die
        Prüfung unerwartet, bricht der Push ab. Reines Löschen von Zweigen bleibt möglich.
      - **Grenzen:** Binärdateien werden nur über ihren Namen geprüft. `git push --no-verify`
        umgeht die Schranke. Pushes an andere Remotes prüft sie nicht. Tests:
        `werkzeuge/tests/test_pii_push.py` (laufen im Pflicht-Check `PII-Schranke ok`).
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
