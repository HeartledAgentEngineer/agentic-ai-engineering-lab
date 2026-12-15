# Arbeitsweise, Ziele, Doku, Verifikation und Auslieferung

Langfassung, wörtlich aus der früheren `AGENTS.md` übernommen (Stand 15.12.2026, vor dem Aufräumen). Die
geltende Kurzregel steht in `AGENTS.md`; bei Widerspruch gilt `AGENTS.md`. Datierte Anlässe sind Verlauf,
keine zusätzliche Regel.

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

## Kontext-Hygiene

Ab etwa 60 % Kontextnutzung: Zwischenstand in die Plandatei schreiben und
`/clear` vorschlagen.

## Ablenkungen

Neue Ideen während einer laufenden Aufgabe werden als To-do notiert und nach der
Aufgabe aufgegriffen.
