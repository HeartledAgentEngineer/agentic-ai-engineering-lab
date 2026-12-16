# Agentic Engineering als Methode — ausführliche Fassung

Dieser Text lag früher komplett in der [Root-README](../README.md) des Dev-Workspaces (Lab) und wurde zur Straffung hierher verschoben. Die Root-README enthält die kompakte Übersicht über Spielwiese, CI-Raum und Projekte und verlinkt hierher.

## Meine Reise: Von Claude Code zum Multi-Modell-System

| Zeit | Setup | Warum? |
|---|---|---|
| **2025** | Erste Gehversuche: Chatbots personalisiert, System-Prompts mit Ingenieurs-Denkweise optimiert | Prä-Agenten-Ära — den Grundstein für strukturierte Prompt-Architektur gelegt |
| **Januar 2026** | Start mit **Claude Code** (Enterprise-Team-Lizenz, Sonnet, Opus) | Erster KI-Coding-Agent im professionellen Einsatz |
| **März–Mai 2026** | Berufliche Praxis: TwinCAT 3, VB.NET-HMI, IO-Listen-Generierung, Schaltplan-Vergleich | KI als „Experience-Partner“ — schneller lernen, nicht langsamer; Vorreiter im Team gegen alte Denkweise |
| **Juni–Juli 2026** | Erste Erprobung von **Antigravity** + Google One (2× 12 €) | Kosten sparen; im damaligen Setup zunächst wieder zurückgestellt wegen mangelnder Eingriffskontrolle |
| **August 2026** | **Hermes** (Agent auf Termux/Handy + PC) + **OpenRouter** + Multi-Modell | Claude-Code-Limits verschärft; DSGVO-konforme, kosteneffiziente Alternative gefunden; Hermes hat sich als Arbeits-Werkzeug durchgesetzt (VS Code + Cline nicht) |
| **August 2026** | Regelumbau: Kernregeln nach `AGENTS.md`, Workflow als Skill, Permission-Riegel, Subagenten | Erkenntnis: nicht die Regelgröße kostet das Kontingent, sondern die **Anzahl der Turns** — jede Phasengrenze verlangte eine Freigabe, ohne ein einziges maschinelles Prüf-Gate |
| **Ende September 2026** | **Planner–Worker mit Agentenbus:** Claude Code (Opus) plant und prüft, günstigere Modelle bauen, Hermes verarbeitet private Daten — abgestimmt über eine dateibasierte Mailbox | Starkes Modell nur dort, wo Denken zählt; Datenschutz als harte Rollengrenze statt als Bitte (siehe [historisches Kapitel unten](#historisch-plannerworker-mit-agentenbus-290914102026-abgelöst)) |
| **Oktober–November 2026** | **Kaskaden-Matrix, OrbitDesk & CI-Raum:** Ablösung des Agentenbus (14.10.2026) durch `pruefkreis.py`; feste Rollen-Kaskade in [AGENTS.md](../AGENTS.md) (Opus 5.5 / Sonnet 5.5, Codex GPT-6 Sol / Luna, Hermes DeepSeek V4.1 Flash sowie erneute Integration von Antigravity/Gemini); **OrbitDesk** (`master-schalter`) als Steuerzentrale; technische Worktree-/Branch-Schranke (`.githooks/pre-commit`), 7 GitHub-Actions-Workflows und Trennung von Dev-Playground und kuratiertem Schaufenster | Kontingente über mehrere Abos ausbalancieren, familienfremde Plan- und Ergebnisprüfung erzwingen, `main` per PR & CI dauerhaft grün halten und Experimentier-Werkstatt sauber vom Bewerbungs-Portfolio trennen |

**Das heutige Setup:** Nicht *ein* Tool, sondern ein über **OrbitDesk** ([master-schalter](../02_Softwareentwicklung_IT/master-schalter/README.md)) und [AGENTS.md](../AGENTS.md) orchestriertes System aus Plattformen und Modellfamilien:

| Rolle / Aufgabe | Werkzeug & Route | Aktuelle Modelle (Kaskaden-Matrix in `AGENTS.md`) |
|---|---|---|
| **Planer (Thinker)** & Abnahme | Claude Code, Codex, Antigravity oder Hermes (je Kontingentlage) | **Claude Opus 5.5**, **GPT-6 Sol**, **Gemini** oder **DeepSeek V4.1 Flash** |
| **Ausführer (Worker)** | Günstigeres Worker-Modell im eigenen Worktree | **GPT-6 Luna**, **Claude Sonnet 5.5** oder **DeepSeek V4.1 Flash** |
| **Familienfremde Gegenprüfung** | [pruefkreis.py](../02_Softwareentwicklung_IT/personal_ai_agent/tools/pruefkreis/pruefkreis.py) oder [pruefe.mjs](../.claude/skills/critic/pruefe.mjs) (OpenRouter ZDR) | Stets **andere Modellfamilie** als Planer und Ausführer (z. B. **GPT-6 Sol** oder **DeepSeek V4.1 Flash**) |
| **Sensible / private Daten** | Ausschließlich **Hermes** (Zero Data Retention) | **DeepSeek V4.1 Flash** (OpenRouter ZDR) — strikt von Code-Agenten getrennt |

Der Wechsel zwischen Claude Code, Codex, Antigravity und Hermes kostet heute kaum noch Einarbeitung, weil Regeln (`AGENTS.md`), Pläne, Übergaben und Prüfprotokolle in Dateien liegen und nicht im flüchtigen Kontextfenster (siehe *Portabilität* weiter unten).

> **Die Kern-Erkenntnis:** Nicht das einzelne Tool entscheidet über Qualität, sondern das **System aus orchestrierten Modellfamilien, technischen Leitplanken und Verifikations-Gates**, das je nach Aufgabe, Kontingent und Datenschutz die passende Rolle wählt.

## Entwicklungszyklus (aktuell: kontinuierlicher Multi-Modell-Workflow)

Der frühere **phasenbasierte Zyklus** (acht Phasen: Brainstorm → Alignment → Planung → Implementierung → Testing → Recap → Refactor → Commit, aufgerufen über `/phase`) ist **abgelöst** — er war zu starr und zu langsam. Gearbeitet wird **kontinuierlich, hybrid und PR-gestützt** gemäß [AGENTS.md](../AGENTS.md):

* **5-Satz-Vertrag & Planprüfung:** Jeder Auftrag beginnt mit fünf Sätzen (*Ergebnis, Nachweis, Schutzgrenze, Abbruch, Nicht-Ziele*). Vor der Umsetzung prüft eine **andere Modellfamilie** den Plan im frischen Kontext.
* **Isolierter Worktree & Worker-Ausführung:** Umsetzung läuft in einem eigenen Git-Worktree ab `origin/main` (erzwungen durch `.githooks/pre-commit`) mit dem jeweiligen Worker-Modell aus der Kaskaden-Matrix in [AGENTS.md](../AGENTS.md) (z. B. **GPT-6 Luna**, **Claude Sonnet 5.5** oder **DeepSeek V4.1 Flash**; der frühere Stand mit `GPT-5.6 Terra` ist abgelöst).
* **CI-Gates & familienfremde Ergebnisprüfung:** Nach grünem Prüfbefehl und Push laufen die automatischen GitHub-Actions-Prüftore (`.github/workflows/`) sowie die Ergebnisprüfung über [pruefkreis.py](../02_Softwareentwicklung_IT/personal_ai_agent/tools/pruefkreis/pruefkreis.py) (andere Modellfamilie als Planer und Ausführer). Erst danach erfolgt der Merge nach `main` samt Aufräumen von Worktree und Branch.
* **Datenschutz hat immer Vorrang:** Persönliche Daten, Secrets, Archive und Bewerbungen bleiben ausschließlich bei **Hermes** (Zero Data Retention); technische Code-Agenten sehen ausschließlich bereinigten Code, Tests und technische Spezifikationen.
* **Die Kern-Gates gelten durchgängig:** Prüfbefehl mit Exit-Code („Fertig ist, was verifiziert ist“), „code + docs“ gemeinsam committet, familienfremde Gegenprüfung und kein Wegwerf-Kontext im Hauptgespräch.

## Historisch: Planner–Worker mit Agentenbus (29.09.–14.10.2026, abgelöst)

> **Status:** Der dateibasierte Agentenbus (`02_Softwareentwicklung_IT/personal_ai_agent/tools/agentbus/`) wird **seit dem 14.10.2026 nicht mehr benutzt** (siehe [AGENTS.md](../AGENTS.md)). Hermes-Aufgaben und Gegenprüfungen laufen heute über eigene Hermes-Sitzungen via [pruefkreis.py](../02_Softwareentwicklung_IT/personal_ai_agent/tools/pruefkreis/pruefkreis.py) sowie die Themensteuerung in **OrbitDesk**. Dieses Kapitel dokumentiert den damaligen Aufbau und die daraus gewonnenen Lehren.

**Die damalige Idee:** Ein starkes Modell denkt, günstigere Modelle arbeiten — und jede Rolle darf nur die Daten sehen, die zu ihr gehören.

| Rolle | Wer (Stand 09/2026) | Aufgabe | Darf nicht |
|---|---|---|---|
| **Planer / Prüfer** | Claude Code, Opus | zerlegt Aufgaben, schreibt Aufträge, prüft Ergebnisse, committet | private Daten lesen (Fotos, Chats, Archive — per Deny-Regeln gesperrt) |
| **Code-Arbeiter** | Claude-Subagenten (Sonnet) | bauen klar umrissene Werkzeuge mit Tests auf erfundenen Daten | committen, private Daten lesen |
| **Daten-Arbeiter** | **Hermes** (DeepSeek über OpenRouter, Zero Data Retention) | führt die Werkzeuge auf den echten privaten Daten aus, misst, meldet nur Zahlen | Code des Planers umschreiben |
| **Ausweich-Planer** | Codex | übernimmt Planung, wenn das Opus-Kontingent erschöpft ist | — |

**Der damalige Agentenbus** (Protokoll: [agentbus-protokoll.md](../02_Softwareentwicklung_IT/personal_ai_agent/docs/agentbus-protokoll.md)) war eine Mailbox aus einfachen Dateien — kein Server, kein Port, überstand Neustarts:

* `messages.jsonl` wurde **nur angehängt** (Aufträge, Tipps, Fragen, Erledigt-Meldungen); jeder Agent führte seine eigene Lesemarke.
* **Ansprüche** (`claim`) über atomares Anlegen einer Datei verhinderten gleichzeitige Zugriffe auf dieselben Pfade; `verify` verlangte Prüfer ≠ Arbeiter.
* Ein kleiner Wächter-Dienst stellte neue Nachrichten in die Hermes-Sitzung zu; auf Claude-Seite zeigte ein Sitzungs-Hook ungelesene Nachrichten an.

**Was sich in der Praxis gezeigt hat (29.09.2026 — Lehren gelten bis heute):**

* **Kosten:** Code entsteht im Abo des Planers; der Daten-Arbeiter startet nur Läufe und meldet Zahlen. Rechenintensive Arbeit (z. B. Gesichtserkennung über ~18.000 Fotos) läuft lokal und kostet keine Tokens. Nachtläufe werden vorher an einer Stichprobe hochgerechnet.
* **Fehler werden an den Rollengrenzen sichtbar:** Ein Nachtlauf lief mit dem falschen Python-Interpreter und schrieb stumm Zeilen ohne Gesichter. Der Daten-Arbeiter meldete nur Zahlen, der Planer fand die Ursache (Modell nicht ladbar, Fehlerfeld nicht in der Ausgabe) und baute einen **Wächter** ein, der den Lauf in diesem Fall mit Exit-Code 2 abbricht — mit Test, bevor der nächste Lauf startete.
* **Nachtläufe dürfen nicht an einer Sitzung hängen:** Ein Lauf endete mit der Sitzung des Agenten. Seitdem laufen lange Jobs als eigener Prozess mit Fortsetzungspunkt (`--fortsetzen`: bereits verarbeitete Dateien werden übersprungen, jede Zeile wird sofort geschrieben).
* **Kollisionsschutz im selben Arbeitsbaum:** Commits nur mit ausdrücklich genannten Dateien (`git commit --only …`), nie `git add -A` — heute zusätzlich abgesichert durch eigene Worktrees je Aufgabe.

Das folgende Kapitel dokumentiert den noch früheren Phasen-Aufbau (**als Geschichte** und für Kontext).

---

### Historisch: der phasenbasierte Zyklus (bis 08/2026, abgelöst)

* Im *Alignment* werden alle architektonischen Verzweigungen per Interview geklärt, bevor Code entsteht — der Agent trifft keine Gestaltungsentscheidung selbst.
* *Testing*, *Recap* und *Refactor* dürfen nie übersprungen werden.
* In den Phasen *Planung*, *Testing* und *Refactor* prüft ein **fremdes Modell** gegen. In der *Implementierung* ist das ausdrücklich untersagt: Kritik während des Bauens zerfasert die Umsetzung.

**Zwei Blöcke mit unterschiedlichem Charakter.** Die acht Phasen zerfallen in einen Dialog- und einen Ausführungsteil, und nur der erste braucht mich in jedem Schritt:

| Block | Phasen | Warum so | Permission-Modus |
|---|---|---|---|
| **Dialog** | 1–3 | Der Inhalt entsteht erst im Gespräch — hier gibt es nichts abzuarbeiten | `plan` (nur lesen) |
| **Ausführung** | 4–8 | Der Plan steht; der Agent läuft durch, mit **genau einem** Pflichtstopp nach Phase 4 | `acceptEdits` |

Der Pflichtstopp nach Phase 4 fällt bewusst nicht weg: Ob sich eine Oberfläche richtig bedienen lässt, kann kein Test beantworten. Das ist der einzige Punkt im Ausführungsblock, an dem ein Mensch wirklich gebraucht wird — und deshalb der einzige, an dem angehalten wird.

**Warum das ein bewusster Umbau war.** Vorher lag an jeder der sieben Phasengrenzen eine menschliche Freigabe, aber kein einziges maschinelles Prüf-Gate. Kontrolle wurde also mit meiner Zeit bezahlt statt mit Automatik — und genau daran ging das Kontingent kaputt, nicht an der Dateigröße der Regeln. Heute sitzt die Kontrolle an Stellen, die ohne manuelle Klick-Schleifen funktionieren: dem Prüfbefehl des Projekts mit Exit-Code, den GitHub-Actions-Workflows, der familienfremden Gegenprüfung und den durchgesetzten Permission-/Hook-Regeln. Im aktuellen Workflow gilt: **Autonom nur mit Prüfbefehl + code+docs; ohne Prüfbefehl wird jede Änderung einzeln vorgelegt; OT-/SPS-Code bleibt manuell bei Sebastian.**

## Ein Regelwerk, vier Ebenen

Damit die Regeln nicht an mehreren Stellen auseinanderlaufen, gibt es genau **eine** Quelle — und sie liegt bewusst in der werkzeugneutralen Datei, nicht in der herstellerspezifischen:

| Datei | Rolle | Wann sie gilt |
|---|---|---|
| [AGENTS.md](../AGENTS.md) | **Die Quelle:** Sprache, Leitplanken, Worktree-/PR-Pflicht, Kaskaden-Matrix, Verifikationsregel | immer, in jedem Werkzeug |
| [CLAUDE.md](../CLAUDE.md) | Nur das Claude-Code-Spezifische (Skills, Subagenten) + `@AGENTS.md` | immer, nur in Claude Code |
| `CLAUDE_EXTENDS.md` je Bereich | Zusatzregeln der Domäne: SPS-Namenskonventionen (Ungarische Präfixe, Zehner-Schrittketten) in OT, Design- und Projekt-Vorgaben in IT | sobald eine Datei des Bereichs gelesen wird |
| [.claude/settings.json](../.claude/settings.json) | Die Regeln, die **nicht** verhandelbar sind — durchgesetzt vom Harness, nicht vom Modell | in jedem Permission-Modus |

[sync-rules.ps1](../sync-rules.ps1) erzeugt daraus die Bereichs-`CLAUDE.md`: ein Verweis auf die Wurzel-Datei plus die lokale Erweiterung.

**Warum `AGENTS.md` und nicht `CLAUDE.md` die Quelle ist.** In diesem Workspace arbeiten **Claude Code**, **Codex**, **Antigravity** und **Hermes** am selben Repository. `AGENTS.md` ist die werkzeugübergreifende Konvention, die jedes Harness direkt oder per Import liest — eine Quelle, keine Kopie, kein Auseinanderdriften.

**Der Umbau dahinter:** Ursprünglich kopierte `sync-rules.ps1` das komplette Basis-Regelwerk in jede Bereichsdatei. Das erzeugte zwei Probleme — die Kopien konnten unbemerkt von der Quelle abdriften, und jeder Agent lud dieselben ~130 Zeilen ein zweites Mal in seinen Kontext. Heute steht dort ein zweizeiliger Verweis. Im zweiten Schritt wanderte der 8-Phasen-Workflow aus dem Dauerkontext in einen Skill, der nur auf `/phase` lädt: der permanent sichtbare Ablauf hatte dazu geführt, dass das Modell auf spätere Phasen vorgriff. Der dauerhaft geladene Regelanteil sank dabei von 136 auf 98 Zeilen.

## Bitten und Riegel — der Unterschied, der zählt

Eine Regel in einer Markdown-Datei ist eine **Bitte an das Modell**. Sie beschreibt, was der Agent tun *soll*. Was er tatsächlich *darf*, steht in [.claude/settings.json](../.claude/settings.json) sowie in [.githooks/pre-commit](../.githooks/pre-commit) und wird technisch durchgesetzt — unabhängig davon, was das Modell gerade denkt oder wie ein Prompt formuliert ist.

| Ebene | Inhalt | Wirkung |
|---|---|---|
| `deny` | das private Chat-Archiv | technisch gesperrt, in jedem Modus |
| `ask` | `git push`, `npm publish`, `docker push` (in Claude Code) | kontrollierte Grenze für Aktionen nach außen |
| `allow` | git-Lesebefehle, `add`/`commit`, Prüfbefehle, Fremdprüfer | damit ein Durchlauf nicht an jedem Testlauf stehenbleibt |
| `.githooks/pre-commit` | Worktree- & Branch-Schranke | blockt Commits direkt im Hauptordner oder auf `main` mit Exit 1 |

Die `deny`-Zeile ersetzt eine frühere Absichtserklärung durch eine tatsächliche Sperre; die Pre-Commit-Schranke schützt `main` lokal in jedem Harness. Erst dadurch wird Automatik verantwortbar.

## Das Verifier-Gate: woran „fertig“ hängt

Ein Schritt gilt als fertig, wenn der Prüfbefehl des Projekts **Exit-Code 0** liefert — nicht, wenn er plausibel aussieht. Die verbindlichen CI-Gates und Prüfbefehle werden je Projekt gepflegt (aktuelle Testzahlen stehen nicht statisch in dieser Methodendatei, sondern in den Projekt-READMEs und frischen CI-Läufen):

| Projekt / Bereich | Automatisches Gate / Prüfbefehl | CI-Workflow |
|---|---|---|
| **OrbitDesk** (`master-schalter`) | `pytest` (Bereichs- & Vollsuite unter Windows) | [orbitdesk.yml](../.github/workflows/orbitdesk.yml) (`OrbitDesk ok`) |
| **typeFREE** | `pytest windows/tests` + Coverage/Testbericht | [typefree.yml](../.github/workflows/typefree.yml) (`typeFREE ok`) |
| **readFREE** | `pytest` + Abnahmetests (`tests/abnahme/`) | [readfree.yml](../.github/workflows/readfree.yml) (`readFREE ok`) |
| **Concertify** | `pytest tests` | [concertify.yml](../.github/workflows/concertify.yml) (`concertify ok`) |
| **Document Automation** | Node.js-Prüfung / Smoke-Checks | [document-automation.yml](../.github/workflows/document-automation.yml) (`document_automation ok`) |
| **Personal AI Agent** | `pytest tests/` im `backend/` + Frontend-Node-Tests (siehe [Projekt-CLAUDE.md](../02_Softwareentwicklung_IT/personal_ai_agent/CLAUDE.md)) | [personal-ai-agent.yml](../.github/workflows/personal-ai-agent.yml) (`Personal AI Agent ok`, Backend-Suite auf Linux) |
| **Git-Hooks & Abnahmetests** | `.githooks/test-pre-commit.sh` & `.github/scripts/test_abnahme_waechter.py` | [githooks.yml](../.github/workflows/githooks.yml) · [abnahme-waechter.yml](../.github/workflows/abnahme-waechter.yml) |
| **ShotReader, RAG-Systeme** | Projekt-Tests lokal (ShotReader) bzw. noch kein CI-Gate (RAG-Systeme) | noch kein eigener CI-Workflow |

Daran hängt, wie viel Leine ein Projekt bekommt: Wo ein Gate existiert, läuft der Durchlauf mit Exit-Code-Nachweis. Wo keins existiert, wird jede Änderung einzeln vorgelegt — und der fehlende Prüfbefehl wird ehrlich benannt, statt durch „sieht gut aus“ ersetzt zu werden.

Für den OT-Bereich gibt es dieses Gate **grundsätzlich nicht**: SPS-Code wird manuell eingespielt, ein Testlauf auf einer laufenden Anlage ist keine Option. Dieser Bereich bleibt dauerhaft an der kurzen Leine, und der Agent liefert dort nur Blaupausen.

**Die Belegpflicht dahinter.** Ein Prüfbefehl nützt nichts, wenn „fertig“ gesagt wird, ohne ihn auszuführen. Deshalb steht in [AGENTS.md](../AGENTS.md) nicht nur die Regel, sondern das Verfahren: Welcher Befehl belegt die Behauptung? Frisch und vollständig ausführen. Ausgabe und Exit-Code lesen. Deckt die Ausgabe die Behauptung? Erst dann die Aussage — mit dem Beleg. Wurde ein Befehl nicht in derselben Antwort ausgeführt, gilt er als nicht ausgeführt.

Der Punkt, der in der Praxis am häufigsten greift, betrifft die Subagenten:

| Behauptung | Beleg | Reicht **nicht** |
|---|---|---|
| Tests grün | Ausgabe des Prüfbefehls, Exit-Code 0 | ein früherer Lauf |
| Fehler behoben | ursprüngliches Symptom erneut geprüft | „Code geändert, müsste gehen“ |
| **Subagent fertig** | **`git diff` zeigt die Änderung** | **die Erfolgsmeldung des Subagenten** |
| Anforderung erfüllt | `plan.md` Punkt für Punkt geprüft | „Tests sind grün“ |

`rechercheur` und `tester` melden Erfolg, ohne dass ihr Ergebnis im Hauptkontext sichtbar wäre — genau der Vorteil, der sie nützlich macht, macht ihre Meldung unüberprüfbar. Ungeprüft übernommen ist das eine Behauptung ohne Beleg.

## Kontext als knappe Ressource — gemessen statt geschätzt

Der Auslöser des Regelumbaus war ein schnell aufgebrauchtes Nutzungskontingent. Die naheliegende Vermutung — die Regeldateien seien zu groß — hat sich bei der Messung als **falsch** erwiesen:

| Posten beim Sitzungsstart (Messung 08/2026) | Anteil |
|---|---|
| Werkzeuge und System-Prompt der Plattform | 16,5k |
| MCP-Werkzeuge (aktiv) | 7,3k |
| Skills | 4,1k |
| Regeldateien (`AGENTS.md`, `CLAUDE.md`, Gedächtnis) | 4,0k |
| **Gesamt** | **32,1k von 1 Mio — 3 %** |

Bei drei Prozent Auslastung kann die Startlast nicht der Treiber gewesen sein. Der Treiber war die **Anzahl der Turns**: Der ursprüngliche Workflow verlangte an jeder der sieben Phasengrenzen eine menschliche Freigabe, ohne ein einziges maschinelles Prüf-Gate — jede Rückfrage kostet einen vollständigen Durchlauf über den gesamten Kontext.

Zwei Konsequenzen daraus, und beide sind der eigentliche Ertrag dieses Umbaus:

* **Turns einsparen statt Zeichen.** Verifier-Gate und Subagenten ersetzen Bestätigungsklicks durch durchgesetzte Regeln und Prüfbefehle. Das ist der große Hebel; kürzere Regeldateien sind der kleine.
* **Werkzeuge nach Bauart auswählen, nicht nach Thema.** Skill-Beschreibungen liegen in *jedem* Request im Kontext, Commands und Agents laden erst beim Aufruf, MCP-Werkzeuge werden seit Claude Code v2.1.7 verzögert geladen. In diesem Setup sind 55,1k an MCP-Werkzeugen vorhanden, aber nur 7,3k tatsächlich geladen. Fremde Plugins werden deshalb nach der Zahl ihrer Skills ausgewählt — bevorzugt solche mit null.

## Portabilität über Werkzeuggrenzen

Der Zustand einer laufenden Arbeit liegt bei mir **in Dateien, nicht im Kontextfenster**: Pläne, Übergaben (`.hermes/uebergabe/laufend/<thema>.md`) und Prüfprotokolle (`.hermes/pruefkreis/`). Das ist der Grund, warum ein `/clear` nach einem Arbeitsblock nichts kostet — und derselbe Grund, warum ein Wechsel zwischen Claude Code, Codex, Antigravity und Hermes mitten im Projekt funktioniert.

| Ebene | Portabel? | Inhalt |
|---|---|---|
| `AGENTS.md` | überall | Kernregeln, Autonomiegrenze, Verifikationsregel, Kaskaden-Matrix |
| Übergabe- & Plandateien | überall — reine Markdown-Dateien | der Zustand der laufenden Arbeit |
| `.claude/skills`, `.claude/agents`, `.claude/settings.json` | nur Claude Code | Workflow-Skills, Subagenten, Permission-Riegel |

Wer mit einem Werkzeug ohne Claude-Skills und Subagenten weiterarbeitet, verliert diese — die Kernregeln (`AGENTS.md`) und der Arbeitsstand in den Dateien bleiben.

## Ausführbare Skills statt Prosa-Regeln

Die heikelsten Stellen im Zyklus sind nicht als Merksatz formuliert, sondern als Verfahren mit festem Ablauf, Abbruchkriterium und einer Tabelle typischer Ausreden samt Gegenrede. Fünf Skills liegen im Repository: [`debrief`](../.claude/skills/debrief/SKILL.md) sichert vor dem Komprimieren Lehren und Stand, [`grillAnAgent`](../.claude/skills/grillAnAgent/SKILL.md) grillt den Brainstorm, [`fehlersuche`](../.claude/skills/fehlersuche/SKILL.md) greift bei jedem Fehler von selbst — und die beiden folgenden sind die eigentlichen Qualitätsgrills.

**[`fehlersuche`](../.claude/skills/fehlersuche/SKILL.md) — Ursache vor Reparatur.** Vier Phasen mit einer Sperre davor: keine Reparatur ohne benannte Ursache. Der wirksamste Teil ist die Anweisung, bei mehreren beteiligten Bauteilen an *jeder* Grenze auszugeben, was hinein- und was herausgeht, statt am wahrscheinlichsten Verdächtigen herumzuprobieren — danach steht fest, welches Bauteil versagt. Abgebrochen wird nach zwei gescheiterten Versuchen, und dann wird nicht „geht immer noch nicht“ gemeldet, sondern der eigentliche Befund: *Wenn jede Reparatur anderswo ein neues Problem aufdeckt, ist nicht der Fehler das Problem, sondern die Annahme über die Architektur.*

**[`grill-me`](../.claude/skills/grill-me/SKILL.md) — der Grill *vor* dem Bauen.** Alignment als ausführbares Verfahren: erst ein Register aus 8–15 Annahmen zum Widersprechen, dann sokratische Einzelfragen — eine pro Nachricht, immer mit 2–4 konkreten Optionen und einer begründeten Empfehlung, sodass eine Antwort aus einem Buchstaben bestehen kann. Danach drei Angriffe auf das eigene Ergebnis (*„Das scheitert, wenn …“*), erst dann die `alignment.md`. Die eiserne Regel: keine Datei-Änderung am Zielprojekt, bevor das Alignment freigegeben ist. Zeichnen sich mehr als ~15 Fragen ab, gilt nicht die Fragenzahl als Problem, sondern der Slice — dann wird geteilt.

**[`critic`](../.claude/skills/critic/SKILL.md) — der Grill *nach* dem Bauen.** Generator-Critic-Muster über zwei Modellfamilien: ein Modell baut, ein Modell einer anderen Familie prüft, weil beide unterschiedliche blinde Flecken haben. Zwei Konstruktionsprinzipien: Das fremde Modell bekommt den Code im Prompt übergeben — es liest keine Dateien und führt nichts aus. Und es liefert **Befunde, keine Urteile**: entschieden wird je Punkt vom Menschen, nie automatisch behoben. Einstiegspunkt ist [`pruefe.mjs`](../.claude/skills/critic/pruefe.mjs), das Prompt, Format und Fehlerbehandlung mitbringt:

| Motor | Aufruf | Kontingent | Einschränkung |
|---|---|---|---|
| **OpenRouter** (einziger Motor im Skript) | ohne Schalter: DeepSeek V4.1 Flash; `--modell <id>` für ein anderes Modell | API-Kosten | jede Anfrage verlangt Zero Data Retention (`provider.zdr`, `data_collection: deny`); ohne passenden Endpunkt lehnt OpenRouter ab; API-Key per Header; Zeitgrenze 300 s (`CRITIC_ZEITGRENZE_S`), Ausgabebudget 32.000 Tokens |
| Codex (Sonderfall) | explizit | Monatskontingent | schärfer bei Nebenläufigkeit, nur auf ausdrücklichen Wunsch |

**[`debrief`](../.claude/skills/debrief/SKILL.md) — nichts verlieren beim Komprimieren.** Lange Sitzungen werden komprimiert, und dabei gehen Details schleichend verloren. Vor dem Komprimieren, nach jedem Meilenstein und vor Übergaben schreibt der Agent fünf Punkte fest: 1–3 Lehren, jede mit dem Ort, an dem der nächste Agent sie liest (Skill, Projektregel, Chronik oder Memory), dazu den Stand, frisch per Befehl gelesen statt aus dem Gedächtnis, Blocker mit der wörtlichen Frage an Sebastian, den nächsten Schritt in einem Satz und einen Nachtrag in der laufenden Übergabe. Eine Lehre ohne Ort wird nicht notiert.

## Subagenten: Wegwerf-Kontext bleibt draußen

Ein Skill wird in den *Hauptkontext* geladen und kann mit mir reden. Ein **Subagent** hat ein eigenes Kontextfenster, arbeitet ab und gibt nur eine Zusammenfassung zurück — er kann nicht mit mir reden, spart dafür Tokens auch *während* der Arbeit. Die Entscheidungsregel ist eine einzige Frage: *Erzeugt dieser Schritt Material, das nie wieder gebraucht wird?*

| Subagent | Aufgabe | Was zurückkommt |
|---|---|---|
| [`rechercheur`](../.claude/agents/rechercheur.md) | Codesuche | Dateipfade mit Zeilennummern, max. zehn Zeilen Zusammenfassung — keine Dateiinhalte |
| [`tester`](../.claude/agents/tester.md) | Prüfläufe | Exit-Code, Trefferzahl, je Fehlschlag Datei/Zeile/Meldung — keine Logs |

Beide laufen auf einem günstigen Modell: Wegwerf-Arbeit darf auch günstig sein. Der `tester` repariert bewusst **nichts** — er meldet und hört auf. Sonst würde die Instanz, die den Fehler gemacht hat, ihr eigenes Ergebnis bewerten.

Testlogs und Suchtreffer sind der größte Wegwerf-Kontext überhaupt. Sie aus dem Hauptgespräch herauszuhalten ist das, was längeres Arbeiten in einer Sitzung überhaupt erst trägt — zusammen mit dem Prüfbefehl je Projekt.

## Was die Fremdprüfung messbar gelehrt hat

1. **Großer Prüfumfang kostet Befunde.** Gleicher Code, gleiches Modell: Bei 27.000 Tokens meldete der Critic einen schweren Befund (Feldzugriff auf ein möglicherweise nicht gesetztes Objekt). Im Wiederholungslauf mit 62.000 Tokens fehlte genau dieser Befund. Konsequenz: lieber drei gezielte Läufe über einzelne Dateien als einer über alles — das Kontingent ist reichlich, die Aufmerksamkeit des Modells ist der Engpass.
2. **Schweregrade sind unzuverlässig.** Dieselbe SQL-Injection kam je nach Modell als *kritisch* oder *hoch* zurück, ein sicherer Absturz als *mittel*. Jeder Befund wird deshalb nachgestuft und die Korrektur kenntlich gemacht, statt das Protokoll durchzureichen.
3. **Ein leeres Protokoll ist keine Freigabe.** Die Fremdprüfung findet andere Dinge als ein Testlauf, nicht dieselben — sie ersetzt die Testphase nicht.
4. **Fehlerausgaben nie unterdrücken.** Wird `stderr` verworfen, ist ein Kontingent- oder Authentifizierungsfehler nicht mehr von einem leeren Ergebnis zu unterscheiden. Genau daran ist der erste Aufbau mehrfach gescheitert.

## DSGVO-konforme Zone: OpenRouter als API-Gateway

Ein zentrales Merkmal der aktuellen Architektur: **OpenRouter dient als DSGVO-konformes API-Gateway**, das die Nutzung von Modellen (z. B. DeepSeek V4.1 Flash für die Fremdprüfung) ermöglicht, ohne dass Daten zur Produktverbesserung verwendet werden dürfen. Der Critic verlangt das je Anfrage ausdrücklich (Zero Data Retention); seit dem 23.11.2026 hat bei OpenRouter kein Gemini-Modell mehr einen solchen Endpunkt, deshalb ist Gemini als Critic-Standard abgelöst.

| Aspekt | Umsetzung |
|---|---|
| Datenverarbeitung | OpenRouter verarbeitet Anfragen DSGVO-konform; keine Nutzung der Inhalte für Modell-Training |
| API-Key-Handling | Schlüssel per Header (nie in der URL), zusätzlich abgesichert durch `.env` und `.gitignore` |
| Kostenkontrolle | Pay-per-Use statt Abo — günstiger als Flatrate-Modelle bei geringem Volumen |
| Zukunfts-Roadmap | Concertify soll von direkter Gemini-API auf OpenRouter umgestellt werden |

## Grenze der Fremdprüfung: was das Repository nicht verlässt

Im kostenlosen Tier nutzt ein Anbieter übermittelte Inhalte zur Produktverbesserung. Die Grenze verläuft deshalb **nicht** zwischen den beiden Domänen, sondern zwischen den Motoren und den Inhalten:

| | IT-Code (`02_…`) | OT-Code (`01_…`) | Prozess-Know-how, Kundenlogik, NDA |
|---|---|---|---|
| **OpenRouter mit ZDR, Haiku** (Critic mit `--modell anthropic/claude-haiku-5.5`) | erlaubt | nur nach Rückfrage bei Sebastian: `CLAUDE.md` erlaubt für OT nur diesen Weg, die Critic-`SKILL.md` schließt OT-Code aus (Klärung offen, #138) | **nie** |
| **OpenRouter mit ZDR, DeepSeek** (Critic-Standard) | erlaubt | gesperrt | **nie** |
| **Gemini-API direkt, Antigravity** (seit 23.11.2026 nicht mehr im Critic-Skript, gilt weiter für andere Werkzeuge) | erlaubt | gesperrt | **nie** |

Der Grund für die mittlere Spalte: OpenRouter verarbeitet als Gateway DSGVO-konform und schließt die Nutzung zum Modell-Training aus — die Direktverbindungen tun das im kostenlosen Tier nicht. Die rechte Spalte kennt dagegen keine Ausnahme, unabhängig vom Motor: **DSGVO-konform heißt nicht automatisch „darf den Rechner verlassen“.** Verfahrenstechnisches Wissen und alles unter NDA bleiben lokal.

Festgehalten ist das als Bereichsdirektive in [01_IT-OT_Integration/CLAUDE_EXTENDS.md](../01_IT-OT_Integration/CLAUDE_EXTENDS.md) und in der [CLAUDE.md](../CLAUDE.md) der Wurzel — an einer Stelle entschieden, nicht als guter Vorsatz.

## Qualitäts-Gates: Architekt & Wächter

Jede größere Änderung durchläuft zwei komplementäre Rollen: Der **Architekt** entwirft (strikte Schichtung `routes → services → domain → repositories`, Dependency Injection über Konstruktoren), der **Wächter** prüft anschließend gegen einen festen Katalog:

| Check | Kriterium |
|---|---|
| Kapselung | Keine Schicht greift an einer anderen vorbei |
| Dependency Injection | Abhängigkeiten über Konstruktor/Abstraktionen, keine versteckten Globals |
| Testbarkeit | Kernlogik testbar ohne echte I/O |
| Komplexität | Methoden kompakt halten, Early Returns statt Verschachtelung |
| Frontend | Event-Delegation statt Inline-Handler |

Angewendet und dokumentiert ist das System im Concertify-Projekt: [dual_engineering_system.md](../02_Softwareentwicklung_IT/concertify/docs/dual_engineering_system.md). Sichtbares Ergebnis ist die Testsuite unter [concertify/tests/](../02_Softwareentwicklung_IT/concertify/tests/) (Unit-Tests je Schicht: `domain/`, `repositories/`, `services/`).
