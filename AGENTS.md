# Workspace Agentic Engineering — Kernregeln

Gilt werkzeugübergreifend (Claude Code, Codex, Antigravity, Hermes, Cline, Cursor). Einzige Quelle
der Kernregeln — Änderungen nur hier. Diese Datei enthält nur die geltenden Regeln. Die
Langfassungen mit Herleitung, Befehlen und Beispielen stehen in `docs/regeln/`, die datierten
Entscheidungen und Lehren in `docs/regeln-chronik.md`.

## Wo welche Regeln stehen

| Ebene | Datei | Wann sie gilt |
|---|---|---|
| Kern | `AGENTS.md` (diese Datei) | immer, in jedem Werkzeug |
| Claude-Code-Spezifisches | `CLAUDE.md` | immer, nur in Claude Code |
| Bereich | `01_IT-OT_Integration/CLAUDE.md`, `02_Softwareentwicklung_IT/CLAUDE.md`, `03_Azure_Projects/CLAUDE.md` | sobald Dateien aus dem Bereich gelesen werden |
| Projekt | z. B. `02_Softwareentwicklung_IT/typeFREE/CLAUDE.md` | sobald Dateien des Projekts gelesen werden |
| Langfassungen | `docs/regeln/*.md`, `docs/regeln-chronik.md` | zum Nachlesen; die Regel selbst steht hier |

Bereichs- und Projekt-`CLAUDE.md` erzeugt `sync-rules.ps1` aus der jeweiligen
`CLAUDE_EXTENDS.md`. Nicht von Hand bearbeiten, sondern die `CLAUDE_EXTENDS.md` ändern und das
Skript erneut ausführen.

## Sprache und Repos

- Antworten auf Deutsch. Fachbegriffe beim ersten Auftreten in einem Halbsatz erklären.
- **Lab** = `agentic-ai-engineering-lab`: öffentliches Arbeits-Repo, auf Deutsch. Alles, was
  gepusht wird, ist öffentlich. Im PC-Hauptordner und im Handy-Ordner ist `origin` das Lab.
- **Schaufensterrepo** = `agentic-ai-software-engineering`: kuratierte Auslieferung, auf Englisch.
  Projekte wandern geprüft vom Lab ins Schaufenster.
- **Playground** = `agentic-engineering-playground`: alter Stand, Remote `playground`, privat
  archiviert (nur lesen). Alte Worktrees mit Playground-Historie nutzen per
  `git config --worktree core.hooksPath <Hauptordner>/.githooks` die Hooks des Hauptordners. In
  ihnen nie `origin/main` mergen oder darauf rebasen; ihre Arbeit kommt als Patch
  (`git diff` → neuer Worktree ab `origin/main` → `git apply`).

## Git und Arbeitsablauf

**Autonom erlaubt:** lesen, lokal ändern, lokal committen, Tests ausführen und den eigenen
Aufgaben-Branch nach grünem Prüfbefehl pushen — sofort, ohne Nachfrage (ein Push ist rücknehmbar).

**Ablauf jeder Aufgabe, auch kleiner Fixes:**

1. Zu Beginn den gemeinsamen Stand holen (`git pull --ff-only`), bevor Dateien gelesen oder
   Commits gemacht werden. Schlägt der Pull fehl, Sebastian fragen statt übergehen.
2. Offene GitHub-Issues lesen (Labels `claude-pc`, `cloud`, `hermes`). Issue anlegen oder
   übernehmen und mit dem eigenen Label belegen. Ist das Thema belegt: nicht anfangen, im Issue
   nachfragen. Ein Issue = eine prüfbare Änderung; große Aufgaben werden geteilt.
3. Ein Projekt nutzt genau einen stehenden Arbeitsbaum und bearbeitet darin ein Issue zur Zeit,
   in der Spur „Schnell“ bis zu drei kleine zusammen (siehe `## Arbeitsweise`).
   Mit `python werkzeuge/auftrag.py stand` nachsehen. Nur bei freiem Baum einen neuen Zweig ab
   `origin/main` mit `python werkzeuge/auftrag.py start <projekt> <nr> <kurzname> --typ <typ>`
   anlegen. **Erst der Branch, dann einlesen:** Ist das Issue offen und der Baum frei, wird der Zweig
   sofort angelegt, noch vor dem Lesen des Codes. So ist die Arbeit in OrbitDesk gleich sichtbar.
   Der Branch heißt `<typ>/<projekt>-<kurzname>-<nr>`. Für Regeln, CI, Doku oder
   Pflege gelten die Typen `docs`, `chore`, `ci` oder `build`.
4. **Ein Chat, ein Projekt.** Jeder Chat arbeitet nur an seinem Projekt. Aufgaben für andere
   Projekte gibt er als Issue an den zuständigen Chat weiter. Nie gleichzeitig in denselben
   Arbeitsbaum schreiben. Eine Pause reserviert den Arbeitsbaum für das laufende Issue.
5. Prüfbefehl grün → Push → Pull Request mit `Closes #<nr>` → grüne CI und Gegenprüfung nach
   Risikostufe und Spur → Merge → `git pull --ff-only` im Hauptordner. Das Issue schließt erst mit dem Merge.
6. Nach dem Merge `python werkzeuge/auftrag.py fertig <projekt> <nr>` ausführen. Den
   veröffentlichten und lokalen Aufgabenbranch aufräumen. Der saubere Arbeitsbaum bleibt
   ohne ausgecheckten Branch (detached) auf `origin/main` stehen. Ungesichertes nie verwerfen.

**Weitere Regeln:**

- Der Hauptordner bleibt dauerhaft auf `main`: dort nur `git pull --ff-only` und Lesen von
  `.hermes/`, keine Commits, kein Branch-Wechsel.
- **Übernahme auf Ansage.** Sagt Sebastian „übernimm die Aufgabe“, übernimmt der zuständige
  Chat sofort die Masterrolle über den vorgesehenen Rollenwechsel. Besitz prüfen, den
  bisherigen Schreiber stoppen lassen, mit `stand` und `git status` offene Änderungen prüfen,
  lokal sichern und im selben Arbeitsbaum auf demselben Branch weiterarbeiten. Bei unklarer
  Besitzlage oder möglichem Datenverlust anhalten. Die Datenschutzgrenzen gelten weiterhin.
- `main` ist der Stand, der auf dem Handy läuft, und bleibt grün. Änderungen erreichen `main` nur
  per Pull Request. Gilt für alle Werkzeuge und alle Projekte.
- **CI ist Merge-Gate.** Branch-Schutz für `main`: Pull Request Pflicht (0 Freigaben nötig), gilt
  auch für Admins, kein Force-Push, kein Löschen, Branch muss aktuell sein (strict), 11
  Pflicht-Checks: `PII-Schranke ok`, `OrbitDesk ok`, `document_automation ok`, `concertify ok`,
  `githooks ok`, `typeFREE ok`, `readFREE ok`, `examtrainer ok`, `Azure Free ok`,
  `Abnahme-Waechter ok`, `Personal AI Agent ok`. Die projektbezogenen Workflows testen nur, wenn ihr Projekt betroffen
  ist; `pii-schranke.yml` und `abnahme-waechter.yml` prüfen jeden Pull Request vollständig. Der
  lokale Prüfbefehl bleibt vor dem Push Pflicht.
- **Rechenlast gehört nach GitHub** (24.12.2026, gilt für alle Softwareprojekte und Werkzeuge). Auf dem PC läuft nur
  ein Kurztest: Grundtest, geänderte Testdateien und gleichnamige Tests geänderter Module, höchstens etwa zwei Minuten.
  Langsame Tests und Browserproben laufen nur auf GitHub. Die volle Suite bleibt dort Pflicht vor dem Merge.
  Voraussetzung ist ein Pflicht-Check, der die volle Suite des Projekts ausführt; ohne ihn läuft lokal weiter alles.
  Umgestellt ist OrbitDesk (`scripts/testbereiche.py --passend`), die übrigen Projekte folgen einzeln.
- Nie `git add -A`, nie `git commit -a` in einem geteilten Arbeitsbaum; nie `--force`. Nach dem
  Push `git rev-list --left-right --count '@{u}...HEAD'` prüfen (`0 0`).
- **Rückfrage bleibt Pflicht** (es geht um Datenverlust) bei rotem oder fehlendem Prüfbefehl
  (nicht pushen, erst reparieren), Merge-/Rebase-Konflikten oder divergierenden Historien,
  Force-Push oder Überschreiben fremder Commits sowie Änderungen an OT-/SPS-Code oder
  persönlichen Datenarchiven (dort bleibt alles manuell).
- **Autonomiegrenze:** Rückfrage außerdem bei allem, was den Rechner verlässt oder ein fremdes
  System erreicht, außer dem erlaubten Push: Deploy, SPS, Versand, Veröffentlichung.

Langfassung mit Herleitung: `docs/regeln/git-und-schranken.md`.

## Technische Schranken (Git-Hooks)

`.githooks/pre-commit` und `.githooks/pre-push` erzwingen die Regeln lokal (Exit 1). Einzelheiten,
Meldungen und Ausnahmen: `docs/regeln/git-und-schranken.md`.

- **WORKTREE-SCHRANKE:** kein Commit im Hauptordner.
- **BRANCH-SCHRANKE:** kein Commit auf `main`, auch kein kleiner Fix.
- **ISSUE-SCHRANKE.** Bereits der erste Commit auf einem neuen Branch braucht eine positive
  Issue-Nummer am Ende des Branchnamens (`-<nr>`). Für bestehende Zweige mit gleichnamigem
  lokal bekanntem `origin`-Zweig ohne Nummer gibt der Hook nur einen Hinweis.
- **PROJEKT-SCHRANKE:** Ein Branch `feat|fix|test|refactor|perf|style|revert/<projekt>-…`
  committet nur Dateien seines Projekts laut `.githooks/branch-projekte.txt` (plus Regeldateien).
  `docs/…`, `chore/…`, `ci/…`, `build/…`, Merge-Abschluss und detached HEAD sind ausgenommen.
  Bei anderen Branchnamen (`claude/…`, unbekanntes Kürzel) gilt höchstens ein Projekt je Commit.
  Fail-closed: Fehlt oder bricht die Zuordnung, bricht der Commit ab. Neue Projekte und Kürzel
  kommen in die Zuordnungsdatei („orbi“ ist bewusst kein Kürzel: Orbi gibt es in zwei Projekten).
- **PII-SCHRANKE:** `werkzeuge/pii_schranke.py --staged` bricht bei Personendaten ab
  (Benutzerpfade mit Namen, fremde Mailadressen, Schlüssel, Mobilnummern, verbotene Dateien,
  lokal auch Namen und Namensteile ab 4 Zeichen). Gleiche Prüfung in der CI (`PII-Schranke ok`).
  Synthetische Zeilen tragen `pii-schranke: erlaubt`; Erlaubt-Liste `.githooks/pii-erlaubt.txt`.
  Fehlt Python, bricht der Commit ab. Vor jedem Push ins Lab prüft `--push` zusätzlich alle
  ausgehenden Commits einzeln, samt Zwischenständen, Merge-Auflösungen, Commit-Texten, Absendern
  und Tags. Ein Fund lässt sich dann nicht mit einem weiteren Commit heilen; der Commit wird neu
  geschrieben.
- **LAB-AHNEN-SCHRANKE:** Ein Push ins Lab gelingt nur mit Commits, die vom Lab-Wurzelcommit
  (`.githooks/lab-wurzel.txt`) abstammen. Fehlt die Wurzeldatei, ist der Lab-Push gesperrt.
- **Grenze der Technik:** Der Hook gehört zum ausgecheckten Stand; ältere Branches prüfen nach
  altem Stand. `git commit --no-verify` umgeht alle Schranken und wird im Commit begründet. Die
  Regeln gelten deshalb auch ohne Hook.

## Sicherheit

- **Persönliche Datenarchive:** `Chats von GPT, GEMINI, Claude/` enthält vollständige
  Chat-Archive und Google-Takeout-Daten. Die Sperre in `.gitignore` bleibt. Soll etwas daraus
  versioniert werden, wird die Datei außerhalb dieses Ordners neu angelegt.
- **OT-Systeme:** Änderungen an einer laufenden SPS führt Sebastian manuell aus. Der Agent
  liefert Code-Blaupausen.
- **Sensibles bleibt bei Hermes** — siehe `## Rollen und Datenschutz im Agenten-Workflow`.

## Arbeitsweise

- Pro Antwort eine Änderung, dann Rückmeldung abwarten.
- Vor jeder Auswahlfrage zuerst dieses Briefing: **Was** (1–2 Sätze) · **Warum** ·
  **Was bleibt unverändert** · **Risiko** (Keins / Gering / Mittel / Hoch).
- **Make it work → make it right:** erst eine kleine lauffähige Version (Vertical Slice), dann
  härten. Der Prüfaufwand richtet sich nach der Risikostufe:

| Stufe | Gilt für | Ablauf & Prüfung |
|---|---|---|
| **1. Prototyp / Lern-App / neues Tool** | Neue Ideen, erste Versionen | Kein Plan-Prüfkreis, kein 5-Satz-Vertrag, keine Abnahmetest-Pflicht. Lauffähig bauen, Linter/Syntax + 1–2 Smoke-Tests grün → nutzbar. Beim Schritt in den Alltag gilt Stufe 2. |
| **2. Alltags-Projekt** | Läuft regelmäßig (`personal_ai_agent`, OrbitDesk, `typeFREE`, `Concertify`) | Eigener Worktree/Branch, knappe 5-Zeilen-Absprache statt Plan-Roman, grüne Tests/CI. Keine Plan-Prüfung bei normalen Features/Fixes. Die Ergebnisprüfung richtet sich nach der Spur (unten). |
| **3. Kritisch / Unumkehrbar** | OT/SPS, Datenschutz/Public-Repo, sensible Daten, große Architektur-Umbauten | Volle Strenge: Plan + Fremdprüfung + manuelles Go von Sebastian. |

**Drei Spuren für Änderungen** in Stufe 2 (28.12.2026). Die CI ist in jeder Spur Pflicht.

| Spur | Gilt für | Weg |
|---|---|---|
| **Schnell** | Reine Anzeige, Texte, kleine Fehler ohne Wirkung auf Agenten oder Daten | Bis zu drei Issues desselben Projekts in einem Pull Request (`auftrag.py start … --auch <nr> <nr>`), keine Gegenprüfung |
| **Normal** | Alle übrigen Änderungen | Ein Issue je Pull Request, Gegenprüfung nur bei Bedarf |
| **Voll** | Steuerung von Agenten, Nachrichten, Merge, Daten, Regeln | Ein Issue je Pull Request, eine Gegenprüfung vor dem Merge |

Im Zweifel gilt die strengere Spur. Berührt ein Teil des Pull Requests „Voll“, gilt sie für den ganzen.
Der Pull Request nennt die Spur. Stufe 3 bleibt unberührt, auch jede Änderung am Schaufensterrepo.

- **Harte Grenzen gegen Overthinking (für alle Prüfer und Agenten):**
  - **Nur Blocker sperren:** echte Bugs, Sicherheitslücken, Datenverlust-Risiken, verfehlte
    Kernfunktion. Stil, Doku-Wortklauberei, Zeilennummern-Kosmetik und hypothetische Randfälle
    sind kein Einwand (`URTEIL: FREI`, optional mit Hinweis).
  - **Runden-Obergrenze:** höchstens 1 Prüfrunde, bei echten Blockern 1 Nachprüfung; danach
    entscheidet Master oder Sebastian.
  - **WIP-Limit:** möglichst höchstens 1–2 aktive Themen gleichzeitig.
- **Tüfteln erlaubt, aber strukturiert:** Nach jedem größeren Ad-hoc-Block innehalten — was wurde
  gebaut, wo ist Wildwuchs, konsolidieren? Das kommt in Übergabe oder Changelog. Wird ein Bereich
  unsauber (Duplikate, fehlende Tests, uneinheitliche Muster), wird er standardisiert statt
  weiter darauf zu schustern. „Fertig ist, was verifiziert ist“ und „Doku folgt dem Code“ gelten
  auch beim Tüfteln.
- **Ablenkungen:** Neue Ideen während einer Aufgabe werden als To-do notiert und danach
  aufgegriffen.
- **Kontext-Hygiene:** Ab etwa 60 % Kontextnutzung den Zwischenstand in die Plandatei schreiben
  und `/clear` vorschlagen.

## Bibliotheks-Check vor Eigenbau

Gilt in allen Bereichen (auch IT-OT) und für alle Werkzeuge. Bevor ein Agent eine Funktion neu
baut, prüft er, ob es dafür eine etablierte, gepflegte Bibliothek gibt.

- **Kriterien:** Pflege (letzte Releases, offene Sicherheitsmeldungen), Lizenz (zum Repo passend,
  im Lab öffentlich), Größe und Abhängigkeiten, Sicherheit, Passgenauigkeit zur Aufgabe.
- **Faustregel:** Infrastruktur (Parser, Protokolle, Datum/Zeit, Krypto, Visualisierung)
  kommt aus einer Bibliothek; das Herzstück des Projekts, also die eigene Fachlogik, wird selbst
  gebaut. Im OT-Bereich gelten die Bibliotheken des Steuerungsherstellers als erste Wahl.
- **Begründung im PR:** Der Pull Request nennt die geprüfte Bibliothek und den Grund für die
  Wahl oder den Eigenbau, in ein bis zwei Sätzen. Eine neue Abhängigkeit braucht dazu die
  Änderungsnotiz im selben Commit.

## Ziele und Definition of Done (5-Satz-Vertrag)

Jeder Auftrag an einen Worker beginnt mit fünf Sätzen — egal welches Werkzeug ihn übernimmt:

1. **Ergebnis:** Was soll am Ende da sein?
2. **Nachweis:** Welcher Befehl oder Beleg weist es nach?
3. **Schutzgrenze:** Was darf sich nicht ändern?
4. **Abbruch:** Wann wird abgebrochen (Runden, Zeit, Budget)?
5. **Nicht-Ziele:** Was gehört ausdrücklich nicht dazu?

- **Abnahmetests getrennt vom Worker:** Der Nachweis verweist möglichst auf Abnahmetests (z. B.
  `tests/abnahme/`), die Sebastians Definition of Done festhalten. Der Thinker gibt sie vor
  (zuerst rot); der Worker darf sie nicht abschwächen — Änderungen daran müssen im Pull Request
  auffallen.
- **Tüfteln vs. Auftrag:** Beim Tüfteln gibt es keinen Zielvertrag. Sobald klar ist, was gewollt
  ist, wird daraus ein Auftrag mit dem 5-Satz-Vertrag. Neue Ideen kommen auf die Ideenliste.

## Dokumentation folgt dem Code

Jede Änderung an Code, Werkzeugen oder Konfiguration wird in der zugehörigen Dokumentation
(README, docs, Changelog) nachgezogen und gemeinsam committet („code + docs“). Die Doku ist Teil
der Bewerbungsmappe und muss codegenau sein: Sie behauptet nichts, was der Code nicht tut, und
beschreibt immer den neuen Stand — nie „später“.

## Neustart nach jeder Änderung (Routine, 15.12.2026)

Sebastian muss jede neue Version **sehen und testen können**, ohne zu raten, ob es
sie schon gibt. Deshalb gehört zum Abschluss jeder Änderung, die Laufzeitcode
erreicht (fertiger PR, geschlossenes Issue, gemergter Branch/Worktree, Änderung im
Hauptarbeitsbaum):

1. Betroffene App **ohne Rückfrage neu starten** — alte Instanz gezielt beenden
   (PID über Port/Kommandozeile), aus dem **aktuellen** Stand starten; lief sie
   vorher nicht, jetzt starten.
2. **Belegen, dass die neue Version läuft** (Versionsnummer, neue Route, Logzeile,
   Fenstertitel — nicht nur „Port offen").
3. Im Bericht eine Pflichtzeile: App, Quellordner, Stand (Commit/Version), PID,
   und was zu tun ist (Fenster offen / Seite neu laden).

Details je App: Skill `app-neustart-nach-update`. Nicht nötig bei reinen Doku-/
Regeländerungen ohne Laufzeitbezug. Laufende Aufnahmen/Gespräche (typeFREE-Diktat,
OrbitDesk-Live-Anruf) nicht mitten drin abschießen — kurz warten, dann neu starten.

- **Sebastian testet vom Hauptordner** (17.12.2026): Die Worktree-Ordner sind für ihn
  nicht sichtbar. Start-, Test- und Dateipfade nennen wir in Berichten deshalb immer
  aus dem Hauptordner; von dort startet Sebastian auch Tests. Agenten testen in ihren
  Worktrees so viel sie wollen — der sichtbare Weg bleibt der Hauptordner.

## Workflow-Kontrakt (17.12.2026)

Technischer Ablauf und Zuordnung stehen verbindlich in `docs/agentic-workflow.md` (gilt für
alle Harnesses). Drei Regeln daraus direkt hier:

- **Projekt = ein stehender Arbeitsbaum** (`~/.cisim/wt-<projekt>`, detached auf `origin/main`);
  eine Aufgabe bekommt einen Branch darin. Nach dem Merge den Branch löschen und den Baum ohne
  ausgecheckten Zweig auf `origin/main` stehen lassen — keine Worktree- oder Branch-Leichen.
- **Keine Aufgabe ohne Projekt**; jedes Projekt hängt am Workspace (oberste Ebene).
  GitHub-Issues tragen `projekt:<name>`, Kanban-Aufgaben eine `project_id`.
- **Issue-Titel:** `<Projekt> v<Zielversion>: <Kurzthema>` — die Nummer bleibt intern und
  steht nicht im Titel.
- **Eine Aufgabe, eine Nummer:** Berichte nennen die Nummer des Issues, nicht die des Pull Requests.

## Fertig ist, was verifiziert ist

Ein Schritt gilt als fertig, wenn der Prüfbefehl des Projekts Exit-Code 0 liefert. Ohne
Prüfbefehl: benennen, welcher fehlt.

Vor jeder Aussage über Fertigstellung — auch vor „läuft“, „behoben“, „grün“:
1. Welcher Befehl belegt sie? 2. Befehl frisch und vollständig ausführen.
3. Ausgabe und Exit-Code lesen. 4. Deckt die Ausgabe die Behauptung?
5. Erst dann die Aussage — zusammen mit dem Beleg.

Wurde der Befehl nicht in dieser Antwort ausgeführt, gilt er als nicht ausgeführt. Ein früherer
Lauf, die Erfolgsmeldung eines Subagenten und „müsste jetzt gehen“ sind keine Belege.

## Auslieferung (Continuous Delivery light)

Gilt für Projekte im täglichen Einsatz (typeFREE, OrbitDesk, Personal AI Agent, Concertify);
Prototypen sind ausgenommen, bis sie dort ankommen.

1. **Die Maschine baut, nicht die Hand.** Ein Versions-Tag (`<projekt>-vX.Y.Z`) löst in GitHub
   Actions den Bau des Pakets aus (EXE, APK, Wheel) und hängt es an ein Release. Kein von Hand
   gebautes Paket geht in den Einsatz.
2. **Jedes Paket kennt Version und Commit** und zeigt sie an (Start-Log, Tray, App-Info).
3. **Ausgeliefert wird nur, was die CI grün gemacht hat.** Der Release-Bau läuft die Tests noch
   einmal.
4. **Rückweg ist Pflicht:** Das vorige Release bleibt herunterladbar; der Rückweg steht in der
   Projekt-README.

Bis ein Projekt seine Pipeline hat, wird wie bisher ausgeliefert — die Projekt-README sagt
ehrlich, welcher Stand gilt.

**Schaufensterrepo:** Das Repo als Ganzes trägt eine SemVer-Version (`vX.Y.Z`), ab v1.0.0. Die
Projekte darin behalten ihre eigenen Versionen. Ein Agent bereitet Änderungsprotokoll und Release-Text
vor und geht die Freigabeliste dort durch (`docs/release-checklist.md`: alle CI-Jobs grün, voller
Geheimnis-Scan von Hand gestartet, Gegenprüfung durch eine andere Modellfamilie). Tag und Release setzt
er erst nach dem Ja des Repo-Eigentümers zu genau dieser Version. Veröffentlichte Tags werden nie verschoben; das
vorige Release bleibt der Rückweg.

## Automatischer Durchlauf

Gearbeitet wird kontinuierlich und hybrid (Codex für Coding-Blöcke, Hermes für Qualität und
Orchestrierung); der frühere `/phase`-Ablauf ist abgelöst. Voraussetzungen: Das Projekt hat einen
Prüfbefehl mit Exit-Code, jede Änderung wird dokumentiert und gemeinsam committet, und es ist kein
OT-/SPS-Code. Ohne Prüfbefehl wird jede Änderung einzeln vorgelegt.

## Rollen und Datenschutz im Agenten-Workflow

Kaskaden-Matrix (Sebastian, 14.10.2026). Die Lage richtet sich danach, welches
Abo im Nutzungslimit ist (Anzeige: OrbitDesk in
`02_Softwareentwicklung_IT/OrbitDesk`, Taskleisten-Symbol).

| Lage | Thinker (plant, prüft Ergebnisse gegen den Plan) | Reviewer (Plan- und Ergebnisprüfung) | Worker (setzt um) |
|---|---|---|---|
| 1 Beide Abos frei (0 € extra) | Claude Opus 5.5 (Claude Pro) | GPT-6 Sol (ChatGPT Plus / Codex) | GPT-6 Luna / Claude Sonnet 5.5 (Abos) |
| 2A Claude im Limit | GPT-6 Sol (ChatGPT Plus / Codex) | DeepSeek V4.1 Flash (OpenRouter) | GPT-6 Luna (ChatGPT Plus) |
| 2B ChatGPT im Limit | Claude Opus 5.5 (Claude Pro) | DeepSeek bei Claude-Ausführung; bei DeepSeek-Ausführung z. B. Gemini, sofern die Route freigegeben und verfügbar ist | Claude Sonnet 5.5 (Claude Pro) / DeepSeek V4.1 Flash (OpenRouter) |
| 3 Beide im Limit | DeepSeek V4.1 Flash (OpenRouter/Hermes) | Andere Modellfamilie, z. B. Gemini über eine freigegebene, verfügbare Route; sonst bleibt die Freigabe offen | DeepSeek V4.1 Flash (OpenRouter) |

- **Pi in Termux (nur personal-ai-agent, #52):** Bei ausgeschaltetem PC kann der
  Bediener im Coding-Faden mit `/pi` ausdrücklich einen technischen Patchvorschlag
  anfordern. Pi ist lokaler Ausführer mit explizitem OpenRouter-Modell
  `PI_FIX_MODEL`, kein Master oder Prüfer. Kein automatischer Rückfall, kein
  Commit oder Push. Nur unpersönliche Codeaufträge. Sensibles bleibt bei Hermes.
- **Thinker denkt, Worker arbeiten:** Umsetzung läuft über Subagenten bzw. Ausführer mit dem
  günstigeren Worker-Modell. Der Thinker plant und nimmt ab.
- **Prüfgebot nach Risikostufe:** Stufe 1 ohne Prüfkreis; Stufe 2 nach Spur, höchstens eine
  Blocker-Ergebnisprüfung am fertigen Code; Stufe 3: Der Prüfer gibt den Plan vor der Umsetzung
  frei und prüft danach das Ergebnis anhand eigener Belege. Wo geprüft wird,
  dann in frischem Kontext mit einem Modell einer anderen Familie als die Urheber (bei der
  Ergebnisprüfung anders als Thinker und Ausführer) — in allen Kontingentlagen.
- **Modellfamilie folgt dem tatsächlich verwendeten Modell.** Anderer Anbieter, anderes Abo,
  anderer Agent oder neuer Kontext ändern sie nicht. Fehlt eine belegte passende Familie, bleibt
  die Freigabe offen. Verfügbare freigegebene Routen über Abos und APIs prüfen. Vor jeder Freigabe
  die tatsächlich genutzte Familie aus dem Prüfbeleg abgleichen: Ein Lauf mit unbekannter oder
  gleicher Familie ist nur ein technischer Hinweis und keine Freigabe; ein automatischer Fallback
  muss dieselbe Familienregel erfüllen.
- **Kosten:** Im Prüfprotokoll stehen der tatsächliche Kostenweg und die bekannten Kosten; ohne
  Abrechnungsdaten „unbekannt“.
- **Sensibel oder sicherheitskritisch** entscheidet der Thinker und schreibt die Einordnung in
  den Plan. Die Matrix gilt nur für Code.
- **Keine stille Wahl** eines Modells außerhalb der Matrix.
- **Automatische Übergabe Claude → Codex** ist freigegeben: nur für aktivierte Themen-Paare, nur
  bei frischer Messung an der Schwelle, ein Vorgang je Limitfenster; der Rückweg Codex → Claude
  bleibt manuell. Der abgebende Master hält `.hermes/uebergabe/laufend/<thema>.md` aktuell
  (Kopfzeile `Übergabebereit: ja|nein · <ISO-Zeit> · <HEAD-Kurzform>`) und prüft vor jedem neuen
  Schritt `<thema>.master`.
- **Freigabe dokumentieren:** Selbstprüfung ersetzt die Gegenprüfung nicht. Freigabe,
  tatsächliches Prüfmodell samt Familie und Route, geprüfter Stand und offene Blocker werden
  lokal festgehalten. Keine Antwort ist keine Freigabe.
- **Prüfprotokolle zeigen:** Nach jeder Prüfrunde legt der Master das Protokoll
  (`.hermes/pruefkreis/<thema>.md`) sofort als Datei in den Chat (Claude Code: `SendUserFile`),
  dazu eine Zeile Urteil und Folge. Danach geht die Arbeit ohne Warten weiter — Sebastian ist
  Beobachter, nicht Entscheider.
- **Eigene Prüfchats** werden nach Abschluss der Diskussion gelöscht (nur die exakt registrierten,
  nie Master-, Ausführer- oder fremde Sitzungen, keine persönlichen Archive). Der Master behält das
  bereinigte Feedback, die Entscheidung, offene bzw. erledigte Befunde und notwendige Prüfbelege;
  keine vollständigen Prüfchat-Exporte als Ersatzkopie anlegen. Keine pauschale Bereinigung, kein
  Löschen nach Titelmustern, kein Prune, kein Reparieren oder Neuaufbauen der Sitzungsdatenbank;
  ist etwas unklar, bleibt die Sitzung und der Blocker wird genannt. Ablauf:
  `docs/regeln/pruefchats.md`.

**Alles Sensible bleibt IMMER bei Hermes**, unabhängig davon, wer Master, Planer, Ausführer oder
Prüfer ist. Persönliche Texte, Lebenslaufdaten, Chats, Kontakte, echte Kennungen, private Pfade,
Zugangsschlüssel, Bildinhalte sowie persönliche Beschreibungen und Vektoren verarbeitet
ausschließlich Hermes über den vom Nutzer freigegebenen Zugang mit Retention-Ausschluss. Codex
und Claude Code bearbeiten Code, Tests, technische Beschreibungen und Architektur; eine Master-
oder Prüferrolle gibt ihnen keine weitere Berechtigung. Datenprüfungen laufen bei Hermes; die
technischen Agenten erhalten nur bereinigte Anforderungen und Belege. Zur Laufzeit darf
Sebastians Agent auf seinem Gerät Inhalte über seinen ZDR-Zugang verarbeiten, soweit Sebastian
das je Funktion freigibt (bisher: Mail-Zusammenfassung, Bewerbungs-Einstufung).

**Sensibel sind die Daten in der App, nicht die Entwicklung** (27.12.2026). Code, Issues, Tests, Entwicklungs-Chats und
Arbeitsstand von `personal-ai-agent` und `bewerbung` behandeln alle Werkzeuge wie bei jedem anderen Projekt: Start, Automatik,
Programmwechsel und Anzeige in OrbitDesk. App-Daten und persönliche Daten bleiben geschützt und kommen nie auf GitHub.

**Worker-Aufträge (Personal AI und andere Themen):** Vor jedem neuen Workerauftrag liest der
Master `masterwechsel profil THEMA --json` und nutzt den dort genannten Anbieter samt Modell;
ohne diese Abfrage startet kein Worker, und die Profilwahl allein behauptet keinen gestarteten
Worker. Codex-Worker laufen nur über die ChatGPT-Anmeldung, nur
mit bereinigtem Code/Tests/Doku, in einem eigenen technischen Worktree; bei Limit oder Fehler
gibt es keinen API-Key-, OpenRouter- oder Abrechnungs-Fallback. Vor dem Start bestätigt der Master
lokal mit `codex login status` die Anmeldung `chatgpt` (die rohe Ausgabe bleibt lokal) und entfernt
API-/Provider-Schlüsselvariablen ausschließlich aus der Umgebung des Worker-Kindprozesses. Der
Auftrag enthält keine Originaltexte, Screenshots, privaten Pfade oder Zugangsdaten und gibt nur den
bereinigten Projektumfang frei; kein Sandbox- oder Freigabe-Bypass. `-c windows.sandbox=elevated`
ist Pflicht; für echte Aufträge kein `--ephemeral`. Vollständiger Aufruf:
`docs/regeln/codex-worker.md`.
Im Thema `personal-ai-agent` verarbeitet nur Hermes die sensiblen Inhalte; für die Entwicklung gilt die
Rolle, die in OrbitDesk gewählt ist. Veröffentlichung und sensible Arbeit bleiben an die gesonderten Nutzergrenzen gebunden.

## Dauerlauf, Cloud-Sitzungen und geteilte Arbeitsbäume

- **Dauerlauf** („arbeite 4–5 Stunden durch, keine Fragen“): keine Rückfragen, Entscheidungen im
  Planjournal begründen; Plan als Datei `.hermes/plans/<thema>.md` mit Prüfkriterium je Schritt;
  Blockiertes kommt mit Grund ins Journal und es geht mit dem nächsten Schritt weiter — nie
  stehenbleiben, nie auf den Nutzer warten; jeder Schritt verifiziert und einzeln committet, kein
  Commit ohne grünen Prüfbefehl, rote Schritte werden nicht umgangen; nie löschen, nur kopieren und
  verschieben (fremde Systeme wie pCloud, Handy, bestehende Ordner; bei Unsicherheit nur lesen);
  jede schreibende Operation auf fremden Systemen ins Manifest, mit Rückweg vorab; idempotent
  bauen; billige Wege zuerst, teure an einer Stichprobe messen; Fortsetzungspunkt sichern.
- **Cloud-Sitzungen** (Claude Code bei Anthropic) sehen nur GitHub, pushen nur `claude/<thema>`
  und nie `main`. Der PC prüft solche Branches im eigenen Worktree und führt sie per Pull Request
  zusammen. GitHub-Issues sind die gemeinsame Tafel: Übergabe (Branch, Befund, Prüfstand) als
  Kommentar ins Issue; wer aufhört, hinterlässt seinen Stand gepusht und im Issue kommentiert. Ist
  das Limit wieder frei, beginnt der Master-Chat mit `git pull`, liest die Issues mit Label `cloud`
  und führt fertige `claude/*`-Branches zusammen; ist es erschöpft, beginnt die Cloud-Sitzung bei
  den offenen Issues, nicht beim Chatverlauf.
- **Geteilter Arbeitsbaum (Ausnahme):** nur `git commit --only <Pfade>`, neue Dateien vorher
  `git add`, vor jedem Commit `git log --oneline -3`, bei abgelehntem Push `git pull --rebase`.
  `git commit --amend` ohne Pfade nimmt den ganzen Index mit: vorher `git status --short` auf
  fremde `A `-Einträge prüfen, fremde gestagte Dateien mit `git rm --cached` herausnehmen und
  danach wieder `git add`en.

Langfassung: `docs/regeln/dauerlauf-und-zusammenarbeit.md`.
