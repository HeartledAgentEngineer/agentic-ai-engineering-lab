# Workspace Agentic Engineering

@AGENTS.md

## Claude Code

- Session-Kontext: `.claude/memory/CONTEXT.md` (gitignored) bei Bedarf lesen.
- Der feste `/phase`-Ablauf ist abgelöst (siehe AGENTS.md, „Automatischer Durchlauf").
- Bereichsregeln stehen in der jeweiligen Bereichs-`CLAUDE.md`. Sie laden, sobald
  eine Datei aus dem Bereich gelesen wird, und werden von `sync-rules.ps1` aus
  der zugehörigen `CLAUDE_EXTENDS.md` erzeugt.
- Suche und Testläufe an die Subagenten `rechercheur` und `tester` geben, damit
  Suchtreffer und Logs nicht im Hauptkontext landen.
- Fehler, fehlgeschlagene Tests und unerwartetes Verhalten laufen über den Skill
  `fehlersuche` — Ursache vor Reparatur. Er lädt von selbst, ohne Aufruf.
- Vor dem Komprimieren oder `/clear`, nach Meilensteinen und vor Übergaben läuft der
  Skill `debrief`: Lehren mit Zielort, frisch belegter Stand, Blocker, nächster Schritt.
- Fremdprüfung (andere Modellfamilie, siehe `AGENTS.md`) läuft über den
  Prüfkreis nach der Matrix: Hermes (`pruefkreis.py`), Codex oder Antigravity.
  Der critic (`node .claude/skills/critic/pruefe.mjs`, OpenRouter ZDR) ist nur
  Ersatzweg, wenn keiner davon erreichbar ist, oder läuft auf Zuruf („critic“).
  - Eigener öffentlicher Lern-/Demo-Code (inkl. `01_IT-OT_Integration`): regulär
    über Prüfkreis oder Ersatzweg critic (andere Modellfamilie als der Urheber).
  - Verfahrenstechnisches Prozess-Know-how, kundenspezifische Anlagenlogik,
    produktive SPSen und alles unter NDA: verlassen den Rechner nie — auch nicht
    über OpenRouter; Änderungen an einer laufenden SPS bleiben manuell.
