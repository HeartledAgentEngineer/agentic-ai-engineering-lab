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
  Der critic (`node .claude/skills/critic/pruefe.mjs`) ist nur Ersatzweg, wenn
  keiner davon erreichbar ist, oder läuft, wenn Sebastian „critic“ sagt.
  - IT-Code (`02_Softwareentwicklung_IT`): alle Motoren erlaubt.
  - OT-Code (`01_IT-OT_Integration`): **nur** über das OpenRouter-Gateway
    (Haiku: `--modell anthropic/claude-haiku-5.5`). Gemini-Direktverbindung und Antigravity sind
    für OT gesperrt.
  - Unabhängig vom Motor gilt weiterhin: Verfahrenstechnisches Prozess-Know-how,
    kundenspezifische Anlagenlogik und alles unter NDA verlassen den Rechner
    nicht — auch nicht über OpenRouter.
