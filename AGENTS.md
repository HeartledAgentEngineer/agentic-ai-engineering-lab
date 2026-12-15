# Workspace Agentic Engineering — Kernregeln

Gilt werkzeugübergreifend (Claude Code, Cline, Cursor, Codex, Antigravity). Einzige Quelle
der Kernregeln — Änderungen nur hier.

## Wo welche Regeln stehen

| Ebene | Datei | Wann sie gilt |
|---|---|---|
| Kern | `AGENTS.md` (diese Datei) | immer, in jedem Werkzeug |
| Claude-Code-Spezifisches | `CLAUDE.md` | immer, nur in Claude Code |
| Bereich | `01_IT-OT_Integration/CLAUDE.md`, `02_Softwareentwicklung_IT/CLAUDE.md` | sobald Dateien aus dem Bereich gelesen werden |
| Projekt | z. B. `02_Softwareentwicklung_IT/typeFREE/CLAUDE.md` | sobald Dateien des Projekts gelesen werden |

**Bereichs- und Projekt-`CLAUDE.md` erzeugt `sync-rules.ps1` aus der jeweiligen
`CLAUDE_EXTENDS.md`.** Nicht von Hand bearbeiten — Änderungen gehen beim nächsten
Lauf verloren. Stattdessen die `CLAUDE_EXTENDS.md` ändern und das Skript erneut
ausführen.

## Sprache

Antworten auf Deutsch. Fachbegriffe beim ersten Auftreten in einem Halbsatz
erklären.

## Sicherheit: Git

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

## Synchronisation: Pull vor Agentenarbeit

Zu Beginn der Arbeit an einem Repo, noch bevor Dateien gelesen/geladen oder
Commits gemacht werden, holt der Agent den gemeinsamen Stand: `git pull` (ggf.
`--ff-only`). So startet jede Sitzung vom selben Stand, egal ob zuvor per App wie
`start-termux.sh` gepullt wurde, ein anderer Agent/Computer gepusht hat oder das
Repo nur lokal liegt. Schlägt der Pull fehl (z. B. lokale Änderungen, Konflikt),
wird er nicht übergangen, sondern Sebastian gefragt.

## Sicherheit: Persönliche Datenarchive

`Chats von GPT, GEMINI, Claude/` enthält vollständige Chat-Archive und
Google-Takeout-Daten. Die Sperre in `.gitignore` dafür bleibt bestehen. Soll
etwas daraus versioniert werden, wird die Datei außerhalb dieses Ordners neu
angelegt.

## Sicherheit: OT-Systeme

Änderungen an einer laufenden SPS führt Sebastian manuell aus. Der Agent
liefert Code-Blaupausen.

## Arbeitsweise

- Pro Antwort eine Änderung, dann Rückmeldung abwarten.
- Vor jeder Auswahlfrage zuerst dieses Briefing ausgeben:
  **Was** (1–2 Sätze) · **Warum** · **Was bleibt unverändert** ·
  **Risiko** (Keins / Gering / Mittel / Hoch)

## Risikostufen & Anti-Overthinking (Festgelegt 08.12.2026)

Grundregel (**Make it work → Make it right**): Erst eine kleine, lauffähige
Version (*Vertical Slice*), danach härten. Prüfaufwand richtet sich nach dem
Risiko — nicht jedes kleine Projekt bekommt Vollbürokratie:

| Stufe | Gilt für | Ablauf & Prüfung |
|---|---|---|
| **1. Prototyp / Lern-App / neues Tool** | Neue Ideen, erste Versionen (z. B. `examtrainer` v0.1) | **Kein Plan-Prüfkreis, kein 5-Satz-Vertrag, keine Abnahmetest-Pflicht.** Direkt lauffähig bauen, Linter/Syntax + 1–2 einfache Funktions-/Smoke-Tests grün → sofort nutzbar. Erst beim Schritt in den Alltag gilt Stufe 2. |
| **2. Alltags-Projekt** | Läuft regelmäßig (`personal_ai_agent`, `OrbitDesk`, `typeFREE`, `Concertify`) | Eigener Worktree/Branch, knappe 5-Zeilen-Absprache statt Plan-Roman, grüne Tests/CI. **Keine Plan-Prüfung** bei normalen Features/Fixes; **höchstens 1 Ergebnis-Prüfrunde** am fertigen Code (nur Blocker). |
| **3. Kritisch / Unumkehrbar** | OT/SPS, Datenschutz/Public-Repo, sensible Daten, große Architektur-Umbauten | Volle Strenge: Plan + Fremdprüfung + manuelles Go von Sebastian. |

**Harte Grenzen gegen Modell-Overthinking (für alle Prüfer & Agenten):**

- **Nur Blocker sperren:** Ein Prüfer darf nur echte Bugs, Sicherheitslücken,
  Datenverlust-Risiken oder verfehlte Kernfunktionen als Einwand werten.
  Stil-Wünsche, Doku-Wortklauberei, Zeilennummern-Kosmetik und hypothetische
  Randfälle sind **kein** Einwand (`URTEIL: FREI`, optional mit kurzem Hinweis).
- **Runden-Obergrenze:** Höchstens **1 Prüfrunde** (bei echten Blockern 1
  Nachprüfung, danach Entscheidung durch Master oder Sebastian — kein endloses
  Pingpong).
- **WIP-Limit:** Möglichst höchstens **1–2 aktive Themen** gleichzeitig, damit
  Kontingent und Fokus in sichtbaren Ergebnissen statt in Übergaben und
  Merge-Konflikten landen.

## Tüfteln erlaubt, aber strukturiert

Pragmatisches Ausprobieren ist ausdrücklich erlaubt. **Aber:** ohne gelegentliche
Reflexion driftet es ins Chaos um. Deshalb:

- Nach jedem größeren Ad-hoc-Arbeitsblock kurz **innehalten**: Was wurde gebaut?
  Wo ist Code-Wildwuchs? Konsolidieren (Squash/Refactor)? Arbeitsweise
  reflektieren? Das dokumentiert sich in der Übergabe/Changelog.
- Kein dauerhaftes "Feuerwehr von Einsatz zu Einsatz": Wird ein Bereich
  unsauber (Code-Duplikat, fehlende Tests, inkonsistente Muster), wird er
  standardisiert statt weiter darauf zu schustern.
- "Fertig ist, was verifiziert ist" und "Doku folgt dem Code" gelten **immer** —
  auch bei schnellen Tüfteleien.

## Ziele und Definition of Done (5-Satz-Vertrag)

Jeder Auftrag an einen Worker beginnt mit fünf Sätzen — egal ob Claude Code,
Codex, Hermes oder Antigravity den Auftrag übernimmt:

1. **Ergebnis:** Was soll am Ende da sein?
2. **Nachweis:** Welcher Befehl oder Beleg weist es nach?
3. **Schutzgrenze:** Was darf sich nicht ändern?
4. **Abbruch:** Wann wird abgebrochen (Runden, Zeit, Budget)?
5. **Nicht-Ziele:** Was gehört ausdrücklich nicht dazu?

- **Abnahmetests getrennt vom Worker:** Der Nachweis-Satz verweist möglichst
  auf Abnahmetests (z. B. unter `tests/abnahme/`), die Sebastians Definition of
  Done festhalten. Der Thinker gibt sie vor (zuerst rot); der Worker darf sie
  nicht abschwächen — Änderungen an Abnahmetests müssen im Pull Request
  auffallen.
- **Tüfteln vs. Auftrag:** Beim Tüfteln gibt es keinen Zielvertrag; schnelles
  Ausprobieren ist erlaubt. Sobald klar ist, was gewollt ist, wird daraus ein
  Auftrag mit dem 5-Satz-Vertrag. Neue Ideen während eines laufenden Auftrags
  kommen auf die Ideenliste (siehe `## Ablenkungen`) und nicht ins laufende
  Ziel.

## Dokumentation folgt dem Code

Jede Änderung an Code/Tools/Konfiguration wird in der zugehörigen Dokumentation
(README, docs, CHANGELOG/Änderungsprotokoll) nachgezogen und gemeinsam
committet. Die Dokumentation ist Teil der Bewerbungsmappe und muss CODEGENAU
sein: sie darf nichts behaupten, was der Code nicht tut.

- Bei jeder signifikanten Änderung: betroffenes README/docs/Protokoll prüfen →
  aktualisieren → ein gemeinsamer Commit („code + docs").
- Doku nie auf "später" verschieben: sie beschreibt den NEUEN Stand.

## Fertig ist, was verifiziert ist

Ein Schritt gilt als fertig, wenn der Prüfbefehl des Projekts Exit-Code 0
liefert. Ohne Prüfbefehl: benennen, welcher fehlt.

Vor jeder Aussage über Fertigstellung — auch vor „läuft", „behoben", „grün":
1. Welcher Befehl belegt sie? 2. Befehl frisch und vollständig ausführen.
3. Ausgabe und Exit-Code lesen. 4. Deckt die Ausgabe die Behauptung?
5. Erst dann die Aussage — zusammen mit dem Beleg.

Wurde der Befehl nicht in dieser Antwort ausgeführt, gilt er als nicht
ausgeführt. Ein früherer Lauf, die Erfolgsmeldung eines Subagenten und
„müsste jetzt gehen" sind keine Belege.

## Auslieferung (Continuous Delivery light)

Festgelegt 02.11.2026 (Sebastian): Auch Privatprojekte werden professionell
ausgeliefert — leicht, nicht schwerfällig. Gilt für Projekte **im täglichen
Einsatz** (typeFREE, Master-Schalter, Personal AI Agent, Concertify);
Prototypen sind ausgenommen, bis sie dort ankommen.

1. **Die Maschine baut, nicht die Hand.** Ein Versions-Tag (`<projekt>-vX.Y.Z`)
   löst in GitHub Actions den Bau des Pakets aus (EXE, APK, Wheel) und hängt es
   an ein Release. Kein von Hand gebautes Paket geht in den Einsatz.
2. **Jedes Paket kennt Version und Commit** und zeigt sie an (Start-Log, Tray,
   App-Info).
3. **Ausgeliefert wird nur, was die CI grün gemacht hat.** Der Release-Bau
   läuft die Tests selbst noch einmal.
4. **Rückweg ist Pflicht:** Das vorige Release bleibt herunterladbar; der Rückweg
   steht in der Projekt-README.

Reihenfolge der Umsetzung: typeFREE zuerst (Plan
`.hermes/plans/2026-10-14_typefree-cicd.md`), dann die übrigen nach Bedarf.
Bis ein Projekt seine Pipeline hat, wird wie bisher ausgeliefert — die
Projekt-README sagt ehrlich, welcher Stand gilt.

## Automatischer Durchlauf

Der feste Phasen-Workflow (`/phase`) ist **abgelöst**: gearbeitet wird
kontinuierlich und hybrid (Codex für Coding-Blöcke, Hermes für
Qualität/Orchestrierung). Es gelten weiterhin:

1. Das Projekt hat einen Prüfbefehl mit Exit-Code.
2. „code + docs": jede Änderung wird dokumentiert und gemeinsam committet.
3. Es ist kein OT-/SPS-Code (dort bleibt alles manuell bei Sebastian).

Hat ein Projekt **keinen** Prüfbefehl, wird jede Änderung einzeln vorgelegt.

## Rollen und Datenschutz im Agenten-Workflow

Kaskaden-Matrix (Sebastian, 14.10.2026). Die Lage richtet sich danach, welches
Abo im Nutzungslimit ist (Anzeige: `02_Softwareentwicklung_IT/master-schalter`,
Taskleisten-Symbol).

| Lage | Thinker (plant, prüft Ergebnisse gegen den Plan) | Reviewer (Plan- und Ergebnisprüfung) | Worker (setzt um) |
|---|---|---|---|
| 1 Beide Abos frei (0 € extra) | Claude Opus 5.5 (Claude Pro) | GPT-6 Sol (ChatGPT Plus / Codex) | GPT-6 Luna / Claude Sonnet 5.5 (Abos) |
| 2A Claude im Limit | GPT-6 Sol (ChatGPT Plus / Codex) | DeepSeek V4.1 Flash (OpenRouter) | GPT-6 Luna (ChatGPT Plus) |
| 2B ChatGPT im Limit | Claude Opus 5.5 (Claude Pro) | DeepSeek bei Claude-Ausführung; bei DeepSeek-Ausführung z. B. Gemini, sofern die Route freigegeben und verfügbar ist | Claude Sonnet 5.5 (Claude Pro) / DeepSeek V4.1 Flash (OpenRouter) |
| 3 Beide im Limit | DeepSeek V4.1 Flash (OpenRouter/Hermes) | Andere Modellfamilie, z. B. Gemini über eine freigegebene, verfügbare Route; sonst bleibt die Freigabe offen | DeepSeek V4.1 Flash (OpenRouter) |

- **Thinker denkt, Worker arbeiten:** Umsetzung läuft über Subagenten bzw. Ausführer mit dem
  günstigeren Worker-Modell, nicht auf der höchsten Stufe. Der Thinker plant und nimmt ab.
- **Oberstes Prüfgebot (Sebastian, 05.11.2026; gestuft 08.12.2026):** Gilt nach
  den drei Risikostufen unter `## Risikostufen & Anti-Overthinking`:
  Stufe 1 ohne Prüfkreis; Stufe 2 als höchstens 1-Runden-Blocker-Ergebnisprüfung
  am fertigen Code; Stufe 3 voll mit Plan- und Ergebnisprüfung. Wo eine
  Fremdprüfung stattfindet, erfolgt sie in einem frischen Kontext mit einem
  Modell aus einer anderen Familie als die Urheber des jeweiligen
  Prüfgegenstands (für die Ergebnisprüfung gegenüber Thinker und Ausführer) —
  in allen Kontingentlagen.
- Die Modellfamilie folgt dem tatsächlich verwendeten Modell. Ein anderer
  Anbieter, ein anderes Abo, ein anderer Agent oder ein neuer Kontext allein
  ändern sie nicht. Verfügbare freigegebene Routen über Abos und APIs prüfen.
  Fehlt eine belegte passende Modellfamilie, bleibt die Freigabe offen.
- **Kosten:** Im Prüfprotokoll stehen der tatsächliche Kostenweg und die
  bekannten Kosten der genutzten Route. Bei fehlenden Abrechnungsdaten werden
  die Kosten als unbekannt ausgewiesen.
- **Sensibel:** Ob etwas sensibel oder sicherheitskritisch ist, entscheidet der Thinker und
  schreibt die Einordnung in den Plan. Die Matrix gilt nur für Code; Sensibles siehe unten.
- **Keine stille Wahl** eines Modells außerhalb der Matrix.
- **Automatische Übergabe Claude → Codex: freigegeben (Sebastian 15.10.2026, v0.3.0).**
  Gilt nur für aktivierte Themen-Paare, nur bei frischer Messung an der Schwelle, ein Vorgang je
  Limitfenster; der Rückweg Codex → Claude bleibt manuell. Der abgebende Master hält die laufende
  Übergabe-Datei `.hermes/uebergabe/laufend/<thema>.md` technisch aktuell (Kopfzeile
  `Übergabebereit: ja|nein · <ISO-Zeit> · <HEAD-Kurzform>`) und prüft vor jedem neuen Schritt
  `<thema>.master`.
- **Prüfwerkzeuge und Ersatzrouten:** Vor jeder Freigabe die tatsächlich genutzte
  Modellfamilie aus dem Prüfbeleg abgleichen. Ein automatischer Fallback muss
  dieselbe Familienregel erfüllen. Ein Lauf mit unbekannter oder gleicher
  Modellfamilie gilt als technischer Hinweis und liefert keine Freigabe.

**Alles Sensible bleibt IMMER bei Hermes**, unabhängig davon, wer Master, Planer,
Ausführer oder Prüfer ist. Persönliche Texte, Lebenslaufdaten, Chats, Kontakte,
echte Kennungen, private Pfade, Zugangsschlüssel, Bildinhalte sowie persönliche
Beschreibungen und Vektoren verarbeitet ausschließlich Hermes über den vom Nutzer
freigegebenen Zugang mit Retention-Ausschluss. Codex und Claude Code bearbeiten
Code, Tests, technische Beschreibungen und Architektur. Eine Master- oder
Prüferrolle erteilt ihnen keine zusätzliche Berechtigung für sensible Inhalte.
Benötigte Datenprüfungen laufen bei Hermes; die technischen Agenten erhalten nur
bereinigte Anforderungen und Belege.
Gilt für die Entwicklungs-Agenten. Zur Laufzeit darf Sebastians Agent auf seinem
Gerät Inhalte über seinen ZDR-Zugang verarbeiten, soweit Sebastian das je Funktion
freigibt (bisher: Mail-Zusammenfassung, Bewerbungs-Einstufung).

**Freigabe und Gegenprüfung:** Umfang richtet sich nach den Risikostufen oben:
In **Stufe 1** kein Prüfkreis (direkt bauen & verifizieren). In **Stufe 2**
keine Plan-Prüfung bei normalen Features/Fixes; der Ausführer setzt in kleinen
Schritten um, danach höchstens **1** Blocker-Ergebnisprüfung am fertigen Code.
In **Stufe 3** erstellt der Master den Plan, der Prüfer gibt vor der Umsetzung
frei und prüft danach das Ergebnis anhand eigener Belege. Wo geprüft wird,
ersetzt Selbstprüfung die Gegenprüfung nicht; Freigabe, tatsächliches
Prüfmodell samt Modellfamilie und Route, geprüfter Stand sowie offene Blocker
werden lokal dokumentiert. Keine Antwort ist keine Freigabe. Veröffentlichung
und sensible Arbeit bleiben an die gesonderten Nutzergrenzen gebunden.

### Personal AI: Hermes-Master und Codex-Code-Worker

Im Thema `personal-ai-agent` bleibt Hermes der Master für sensible Inhalte, Planung und
Rollenentscheidung, solange im Master-Schalter keine andere Rolle gewählt ist. Seit v0.4.0 sind
**Master, Ausführer und Ausführermodell je Thema** getrennt wählbar (Profil v2,
`masterwechsel profil THEMA [--json]`); die Wahl ist eine gespeicherte Rollen-/Ausführervorgabe —
sie startet keine Sitzung und erzeugt kein Empfangs-ACK. Freie Codex-Quota ändert die
Masterrolle nicht.

**Vor jedem neuen Workerauftrag** liest der Master verbindlich
`masterwechsel profil THEMA --json` und nutzt den dort genannten Anbieter samt Modell
(`worker` = Provider, `modell` = Modellkennung; `modell_standard: true` heißt: Standard des
Werkzeugs). Ohne diese Abfrage wird kein Worker gestartet; die Profilwahl allein behauptet
keinen gestarteten Worker.

Codex `gpt-6-luna` aus der vorhandenen ChatGPT-Anmeldung darf ausschließlich bereinigten Code,
Tests und technische Dokumente bearbeiten. Vor dem Workerstart bestätigt Hermes lokal mit
`codex login status` die Anmeldung `chatgpt`. Die rohe Statusausgabe bleibt lokal und wird weder
protokolliert noch weitergegeben. Bei fehlender ChatGPT-Anmeldung, Limit oder Fehler gibt es
keinen API-Key-, OpenRouter- oder Abrechnungs-Fallback. Der Auftrag enthält keine Originaltexte,
Screenshots, privaten Pfade oder Zugangsdaten; der Worker arbeitet in einem eigens
bereitgestellten technischen Worktree. Für echte Aufträge wird `--ephemeral` nicht verwendet,
damit der Chat fortsetzbar bleibt.

```powershell
# Der Ordnername unter bin\ kann bei App-Updates wechseln: die zuletzt geänderte codex.exe nehmen
$CodexExe = (Get-ChildItem "$env:LOCALAPPDATA\OpenAI\Codex\bin\*\codex.exe" |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
if (-not $CodexExe) { throw 'codex.exe nicht gefunden' }
$WorkerWorktree = '<isolierter technischer Worktree>'
$PromptFile = '<bereinigter technischer Auftrag.md>'
$ResultFile = '<technisches Ergebnis.md>'
# Modell aus `masterwechsel profil <thema> --json` (Feld „modell“; bei modell_standard: true gilt der Werkzeugstandard)
$Modell = 'gpt-6-luna'
Get-Content -Raw -LiteralPath $PromptFile | & $CodexExe exec --json --ignore-user-config `
  -c model_provider=openai -c forced_login_method=chatgpt -c windows.sandbox=elevated -m $Modell `
  --sandbox workspace-write -C $WorkerWorktree --output-last-message $ResultFile -
```

`-c windows.sandbox=elevated` ist Pflicht: `--ignore-user-config` lässt auch diese Einstellung
aus der Codex-Nutzerkonfiguration weg, und ohne sie bleibt die Sandbox unter Windows trotz
`workspace-write` schreibgeschützt; Codex wies dann schon `git status` ab (belegt 06.12.2026, #247).
Der Zusatz wählt nur die Windows-Sandbox-Umsetzung; die Schreibrechte legt weiter
`--sandbox workspace-write` fest. Er umgeht nichts: Schreiben außerhalb des Arbeitsbaums blieb im
Gegenversuch gesperrt (der Temp-Ordner ist bei `workspace-write` wie üblich beschreibbar).

Der Aufruf nutzt die Codex-App-Anmeldung, nicht einen API-Schlüssel. Vorher
entfernt Hermes mögliche API-/Provider-Schlüsselvariablen ausschließlich aus
der Worker-Kindprozess-Umgebung. Der Auftrag darf nur den ausdrücklich
bereinigten Projektumfang freigeben; kein Sandbox- oder Freigabe-Bypass.

**Prüfprotokolle zeigen (Sebastian, 14.10.2026):** Sebastian ist „Human in the
Loop" als **Beobachter, nicht als Entscheider**. Nach jeder Prüfrunde — Plan- oder
Ergebnisprüfung, Codex oder Hermes — legt der Master das Protokoll
(`.hermes/pruefkreis/<thema>.md`) sofort als aufklappbare Datei in den Chat
(Claude Code: `SendUserFile`), dazu eine Zeile: Urteil und was der Master daraus
macht. Danach geht die Arbeit ohne Warten weiter; das Zeigen ist keine Rückfrage.
Grund: Codex-Prüfläufe sind flüchtig (`--ephemeral`), Hermes-Prüfsitzungen werden
nach Abschluss geschlossen — sonst sieht Sebastian nicht, was geprüft wurde.

## Lebenszyklus eigener Prüfchats

Festgelegt 10.10.2026: Feedback bleibt im Master; eigene Prüfchats werden nach
Abschluss der zugehörigen Diskussion gelöscht.

- Der Master behält das bereinigte Feedback, die Entscheidung, offene bzw.
  erledigte Befunde und notwendige Prüfbelege. Sensible Originalinhalte bleiben bei
  Hermes und werden nicht in einen Codex-/Claude-Master übernommen.
- Ein beendeter Modelllauf oder das erste Feedback allein ist KEIN Diskussionsabschluss.
  Abgeschlossen ist die Diskussion, wenn alle Befunde entschieden und dokumentiert
  sind oder der Nutzer sie ausdrücklich für abgeschlossen erklärt.
- Erst danach entfernt der Master die Anpinnung und löscht genau die zugehörigen,
  von diesem Workflow angelegten Prüfersitzungen anhand ihrer registrierten exakten
  Sitzungskennungen. Der Nutzer hat diese Bereinigung bereits freigegeben; keine
  erneute Löschrückfrage bei erfüllten Voraussetzungen.
- Master-Chats, Ausführer-Chats, fremde Sitzungen, persönliche Archive und Originaldaten
  sind AUSGESCHLOSSEN. Keine pauschale Bereinigung, kein Löschen nach
  Titelmustern, kein Prune und kein Reparieren oder Neuaufbauen der Sitzungsdatenbank.
- Prüfchats sind während der offenen Diskussion sichtbar und bei Bedarf angepinnt.
  Nach deren Abschluss dürfen sie trotz Anpinnung entfernt werden.
- Vor dem Löschen: Feedback im Master gesichert, Diskussion geschlossen, Besitz/
  Rolle der exakten Sitzungskennung geprüft. Ist etwas unklar, Sitzung behalten und
  den Blocker nennen. Nach dem Löschen nur den technischen Bereinigungsnachweis
  festhalten; keine vollständigen Prüfchat-Exporte als Ersatzkopie anlegen.

## Kontext-Hygiene

Ab etwa 60 % Kontextnutzung: Zwischenstand in die Plandatei schreiben und
`/clear` vorschlagen.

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
  und diese 10 Pflicht-Checks müssen grün sein: `PII-Schranke ok`, `OrbitDesk ok`,
  `document_automation ok`, `concertify ok`, `githooks ok`, `typeFREE ok`,
  `readFREE ok`, `examtrainer ok`, `Azure Free ok`, `Abnahme-Waechter ok`.
  Vorher war die Werkstatt privat im Free-Plan; Branch-Schutz antwortete dort
  mit HTTP 403.

## Ablenkungen

Neue Ideen während einer laufenden Aufgabe werden als To-do notiert und nach der
Aufgabe aufgegriffen.
