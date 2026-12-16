---
name: debrief
description: Einzusetzen vor dem Komprimieren oder vor /clear (Kontext bei etwa 60 %), nach jedem Meilenstein (PR gemergt, Release, Issue geschlossen), vor einer Übergabe an ein anderes Werkzeug und wenn Sebastian "debrief" sagt. Hält Lehren, frisch belegten Stand, Blocker und nächsten Schritt fest, damit beim Komprimieren nichts verloren geht.
---

# Debrief

Lange Sitzungen werden komprimiert. Dabei geht nichts Großes verloren, aber
Details schleichend: die eine Falle, die zwei Stunden gekostet hat, der genaue
Stand eines PRs, die offene Frage an Sebastian. Der Debrief schreibt genau das
an den Ort, an dem der nächste Agent es findet. Er ist kurz und kein Bericht.

## Wann

- Kontext bei etwa 60 % (Kontext-Hygiene in `AGENTS.md`), spätestens vor dem
  Komprimieren oder vor `/clear`.
- Nach einem Meilenstein: PR gemergt, Release gebaut, Issue geschlossen.
- Vor jeder Übergabe an ein anderes Werkzeug (Codex, Antigravity, Hermes).
- Wenn Sebastian „debrief“ sagt.

## Die fünf Punkte

1. **Lehren (1–3).** Was hat überrascht oder Zeit gekostet? Je Lehre die
   Ursache in einem Satz, nicht das Symptom. Jede Lehre bekommt einen Ort, an
   dem der nächste Agent sie liest:
   - Werkzeug- oder Ablauf-Falle → der Skill oder die Projekt-`CLAUDE_EXTENDS.md`,
     die das Werkzeug beschreibt (danach `sync-rules.ps1`);
   - Regeländerung → `AGENTS.md` und `docs/regeln-chronik.md`, nur per PR;
   - Arbeitsweise mit Sebastian → Claude-Memory.

   Eine Lehre ohne Ort wird nicht notiert.
2. **Stand, frisch gelesen.** Branch, letzter Commit, offene PRs mit Nummer und
   CI-Stand, Worktrees mit ungesicherten Änderungen. Jede Angabe kommt aus einem
   Befehl in diesem Debrief (`git log -1`, `git status --short`,
   `gh pr view`), nicht aus dem Gedächtnis.
3. **Blocker und offene Fragen.** Was wartet auf Sebastian? Die Frage wörtlich,
   mit dem Briefing aus `AGENTS.md` (Was · Warum · Was bleibt · Risiko).
4. **Nächster Schritt.** Ein Satz, so konkret, dass ein frischer Chat ohne
   Rückfrage anfangen kann (Datei, Befehl, Issue-Nummer).
5. **Festhalten.** In `.hermes/uebergabe/laufend/<thema>.md` die Kopfzeile
   `Übergabebereit: ja|nein · <ISO-Zeit> · <HEAD-Kurzform>` erneuern und die
   Punkte 2–4 als datierten Nachtrag oben einfügen. Im Dauerlauf zusätzlich
   eine Zeile ins Planjournal `.hermes/plans/<thema>.md`.
   Jede Lehre aus Punkt 1 und jede Entscheidung zusätzlich als eine Zeile in
   die Wissens-DB: `python werkzeuge/wissen_db.py add --art lehre --thema <thema>
   --quelle <Commit oder PR> "<Lehre>"`. Vor dem Start einer neuen Aufgabe
   findet `python werkzeuge/wissen_db.py suche "<Stichwort>"` frühere Lehren.

## Grenzen

- Nur technische Inhalte. Keine Namen, keine Pfade mit Benutzernamen, keine
  Chat- oder Mailinhalte: Sensibles bleibt bei Hermes (`AGENTS.md`, Rollen und
  Datenschutz).
- Höchstens etwa 15 Zeilen Nachtrag. Was länger wird, gehört in die
  Projekt-Doku.
- Der Debrief ändert keinen Code und startet keine Arbeit. Danach komprimieren,
  `/clear` vorschlagen oder mit dem nächsten Schritt weitermachen.
