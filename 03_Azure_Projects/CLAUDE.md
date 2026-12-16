<!--
  DIESE DATEI WURDE AUTOMATISCH GENERIERT (sync-rules.ps1)
  AENDERUNGEN IN DIESER DATEI WERDEN BEIM NAECHSTEN RUN UEBERSCHRIEBEN!
  Bitte aendere die globale AGENTS.md im Hauptverzeichnis oder die lokale CLAUDE_EXTENDS.md.
-->

> **Basis-Regelwerk:** Es gelten weiterhin die Kernregeln aus `../AGENTS.md` (Workspace-Wurzel).
> Sie sind hier bewusst nicht kopiert, damit es nur eine Quelle gibt. Claude Code zieht sie ueber die Wurzel-CLAUDE.md mit herein, Cline liest sie nativ.

<!-- LOKALE PROJEKT-ERWEITERUNGEN (EXTENDS) -->

# ==============================================================================
# BEREICHS-ERWEITERUNG: AZURE-PORTFOLIO (Enterprise-Ausbaustufe der Sprachwerkzeuge)
# ==============================================================================

## Was ist dieser Bereich?

Die drei Sprachwerkzeuge aus `02` (typeFREE, readFREE, shotReader) als
Enterprise-Azure-Architektur: je ein FastAPI-Server (+ Dockerfile) und ein Windows-Client,
gemeinsame Azure-Logik in `shared_core/`. Alles auf dem kostenlosen F0-Tarif; der
Glättungs-LLM ist austauschbar (Azure Foundry / GitHub Models / OpenRouter).

## Prüfbefehle (aus diesem Verzeichnis)

    ./.venv/Scripts/python.exe -m pytest tests -q

    ./.venv/Scripts/python.exe shared_core/test_smoke.py --schluessel   (live, verbraucht F0-Kontingent)

## Regeln

- Azure-Schlüssel nur in `shared_core/.env` (gitignoriert); nie in Code, Logs oder Chat.
- F0-Grenzen beachten: 5 Audio-Stunden Erkennung, 0,5 Mio. TTS-Zeichen, 5.000 Vision-Transaktionen pro Monat.
- Clients sprechen nur mit dem eigenen Server; Azure-Zugriffe laufen ausschließlich im Server.
- Dockerfiles sind für den Portfolio-Betrieb gedacht; lokal verifiziert ist der uvicorn-Weg.

