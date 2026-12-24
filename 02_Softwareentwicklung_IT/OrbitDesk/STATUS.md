# Status: OrbitDesk

> **Stand:** v0.7.16 / 21. November 2026 (Orbi 2.0 – Proaktiver Voice-Co-Pilot & AI-300 Leitwarte: lückenlose 6h-TTL für `antigravity_probes.json` inkl. `mtime`-Fallback in `signale.py`; sitzungsgenaue Chat-Extraktion über alle 4 Harnesses inkl. `extrahiere_codex_stand`, `extrahiere_claude_stand`, `gebundene_sitzung`, `sitzung_letzter_stand` sowie zentraler Sensibilitätssperre auf allen Lese-/Delegationswegen in `chat_inspektor.py`; proaktiver „Blauer Punkt“-Wächter in `proaktiv_waechter.py` mit wählbarem Modus `stumm | banner | voice` und UI-Schaltern in `uebersicht.py`; austauschbares Tool-Brain `orbi_brain.py` + Vor-STT-Datenschutzsperre in `sprach_agent.py`; rollenneutrale Chat-Rückdelegation `chat_nachricht.py` mit rollenunabhängiger `SessionStart`-Watch-Registrierung/`FileChanged`-Zustellung in `claude_hook.py`; AI-300 JSONL-Tracing `orbi_trace.py`, versionierte Prompts unter `prompts/` und Golden-Eval-Suite `test_orbi_eval_ai300.py`; zuvor v0.7.15: Vollständige Harness- & Modellauswahl für Master, Prüfer und Ausführer inkl. 22 Antigravity-Modelle; zuvor v0.7.14: Goal-Mitnahme bei automatischen Übergaben an Codex in `## Goal & Fortschritt`, symmetrische Sprachbedienung für Ziele/Goals, periodischer Wirklichkeitsabgleich; zuvor v0.7.13: Claude-Vorlauf vor dem Limit & absturzfestes Handoff; Details CHANGELOG)
> **Komponente:** Code-Leitwarte, OrbitDesk Steuerzentrale & Multi-Agenten-Orchestrator (`02_Softwareentwicklung_IT/OrbitDesk`)  
> **System-Status:** **STABIL & VERIFIZIERT (Dynamische Fast-Brain LLM-Sprachausgabe, Orbi Live-Aktivitätswächter, atomare 16-Bereiche Themen-Umbenennung, Chat-Inspektion & Hermes-Schutzschalter verifiziert)**

---

## 1. Aktive Kernfunktionen (OrbitDesk & Leitwarte)

Die OrbitDesk-Erweiterung baut die schlanke Leitwarte zur autonomen Steuerzentrale für parallele Coding-Projekte und Agenten (**Antigravity**, **Hermes**, **Codex**, **Claude Code**) aus:

* **Versionierte Projekt-Goals & Fortschritt (`ziele.py`):**
  * Datenklasse `Goal` mit Optimistic Locking (CAS / Versionsprüfung) unter `~/.master-schalter/ziele/<thema>.json`.
  * Felder: `titel`, `ziel_text`, `abnahmekriterien`, `entscheidungen`, `offene_aufgaben`, `fortschritt`, `naechster_schritt`, `gewuenschte_rolle`, `tatsaechliche_zustaendigkeit`, `wartegrund`, `status`.
  * Getrennte Nachweise: `zustellung_belegen` (`zustellungs_nachweis` / delivered) und `annahme_quittieren` (`annahme_ack` / accepted) zur Verhinderung doppelter Ausführung.
* **Hermes- & Budgetschutz („Hamster-Einstellungen“, `kosten_budget.py`):**
  * Token-Explosionsschutz für teure Modelle (z. B. GPT-6 Sol / GPT-6.1 Sol).
  * Zwingende Delegationspflicht (`DelegationsPflichtFehler`): Blockiert Sol und Opus bei Dokumenten-Scans, Datei-Durchsuchungen und Routineaufgaben > 15.000 Tokens; erzwingt Delegation an Luna/Flash.
  * Budget-Status mit Warnschwelle (80 %) und Stoppgrenze für Azure Foundry und OpenRouter.
* **OrbitDesk MCP-Server (`mcp_server.py`):**
  * JSON-RPC-MCP-Server über `stdio` für den Personal AI Agent Code-Chat und Desktop-Clients.
  * Tools: `orbitdesk_status`, `orbitdesk_goal_lesen`, `orbitdesk_goal_aktualisieren`, `orbitdesk_chat_wecken`, `orbitdesk_kosten_status`.
* **Orbi Sprachfluss (v0.7.1, `sprach_agent.py`, `orbi_sitzung.py`, `orbi_log.py`):**
  * Satzende über adaptiven Ruhepegel (20-%-Quantil über 3 s), Pausentoleranz 900 ms, Höchstdauer 120 s; Aufnahme und Transkription entkoppelt, die VAD läuft auch in DENKEN.
  * Nach einer Pause fortgesetzte Sprache wird, solange Orbi noch nicht antwortet, mit der vorigen zu einer Äußerung zusammengeführt (vorheriger Lauf wird zurückgenommen; Bestätigungen und ausgeführte Pläne nie). Seit v0.7.2 entscheidet das Sprechende, nicht die Ankunft des STT-Textes; der überholte Satz verstummt sofort.
  * Seit v0.7.2 gelten gesprochene Kurzformen („mach“, „setz“, „stell“, „gib“ …) als Handlung und laufen über den Planer; der Frage-Weg bekommt die gemessenen Kontingente mit.
  * Leeres STT-Ergebnis = Stille (kein Whisper-Zweitversuch), Kontext-Cache für den Frage-Weg, PCM-Wiedergabe im Programm (MP3-Rückfall), Sofortquittung nach 2,0 s, Anzeige erst bei Wiedergabebeginn.
  * `orbi.log` mit Zeitstempeln je Stufe, ohne Texte; Version im Fenstertitel.
* **Sprachsteuerungs-Zentrale („Telefonagent“, `sprach_zentrale.py`):**
  * Text-zu-Sprache-optimierte Aggregationen:
    * `was_laeuft_wo()`: Aktive Worker, Projekte, Rollen und Status.
    * `offene_pruefungen_und_blocker()`: Anstehende Prüfungen und Wartegründe.
    * `fragen_an_sebastian()`: Ungeklärte Fragen und manuelle Entscheidungen.
    * `thema_ansage(thema)`: Kompakte Projektübersicht.
* **Robuster Antigravity-Chat-Weckdienst (`agy_senden.py`, `assistent.py`):**
  * Automatische Erneuerung abgelaufener Port- und Token-Informationen aus der Umgebung (`agy-server.json`).
  * Klare Unterscheidung: `GEWECKT`, `POSTFACH_BEREIT`, `NICHT_ERREICHBAR`, `FEHLER`.
  * Kein stummes Verschlucken von Verbindungsfehlern mehr.
* **Multi-Plattform Limit-Monitor (`signale.py`):**
  * Taktet im 5-Sekunden-Rhythmus alle 4 KI-Plattformen ab.
  * Zeigt rollierende 5h- und Wochenfenster für **Claude Pro** und **OpenAI Codex (ChatGPT Plus)** inklusive exakter Reset-Zeiten.
  * Liest den Status von **Google Antigravity & Argon** dynamisch aus (Argon-Limitierung auf 100 % wird erkannt und auf Gemini 3.8 Flash umgestellt).
  * Zeigt Guthaben und Verfügbarkeit von **OpenRouter (DeepSeek V4.1 Flash)**.
* **Kaskaden-Matrix & Themen-Workflows (`matrix_konfiguration.py`, `modi.py`):**
  * Zuordnung der Rollen *Thinker (Master)*, *Reviewer (Prüfer)* und *Worker (Ausführer)* über die 4 Lagen (Lage 1, 2A, 2B, 3).
  * Presets: *Integrative Maschine* (Claude Opus 5.5 Master / Gemini 3.8 Flash Worker), *Antigravity & Argon*, *Gemini 3.8 Flash Fokus*, *Standard*.
* **Übergabe-Pipeline (`uebergabe.py`):**
  * Schnürt strukturierte, manipulationssichere `.md`-Übergabepakete nach `.hermes/uebergabe/`.
  * Integriert das versionierte Goal-Paket inklusive Fortschritt, Abnahmekriterien und Entscheidungen.
* **Chat-Erkennung (`chat_discovery.py`):**
  * Findet automatisch aktive Sitzungen von Antigravity, Claude Code und Codex und ordnet sie neuen Themen zu.

---

## 2. Ressourcen & Performance-Messung

Gemessene Werte im Produktivbetrieb (Windows 11):

| Komponente | Executable | RAM-Verbrauch | CPU-Last (Idle) | Status |
|---|---|---|---|---|
| **Haupt-Dashboard** | `master-schalter-gui.exe` | **~3,15 MB** | **0,00 %** | Aktiv (`Responding: True`) |
| **Taskleisten-Tray** | `master-leiste-gui.exe` | **~3,56 MB** | **0,00 %** | Aktiv (`Responding: True`) |

* Keine blockierenden Event-Loops: Hintergrundaktualisierungen laufen entkoppelt in Worker-Threads (`uebersicht_modell.py`).
* Instanz-Sperren (`uebersicht.lock`, `leiste.lock`) verhindern Doppelstarts zuverlässig.

---

## 3. Bedienung & Start-Wege

### A. Per Doppelklick (Desktop)
Auf dem Windows-Desktop liegt die Verknüpfung **`Master-Schalter.lnk`**:
* Führt `masterschalter.cmd` aus, räumt alte Locks auf und startet Leiste & Dashboard frisch.

### B. In der PowerShell (`masterschalter.ps1`)
```powershell
# Standard: Startet bzw. startet sauber neu
.\masterschalter.ps1

# Nur Status abfragen (zeigt PIDs und Befehle)
.\masterschalter.ps1 -Status

# Nur Leiste oder nur Übersicht starten
.\masterschalter.ps1 -NurLeiste
.\masterschalter.ps1 -NurUebersicht

# Beenden ohne Neustart
.\masterschalter.ps1 -Stop
```

### C. Im Windows-Autostart (`shell:startup`)
* `Master-Schalter.lnk` -> Startet das Dashboard beim Windows-Login.
* `Master-Schalter-Leiste.lnk` -> Startet das Tray-Symbol beim Windows-Login.

### D. Kommandozeile (`masterwechsel`)
```powershell
masterwechsel status            # Kompakter Terminal-Status
masterwechsel profil <thema>    # Rollenprofil eines Themas anzeigen
masterwechsel master-setzen <thema> <master>  # Master wechseln
masterwechsel goal <thema>      # Versioniertes Goal abfragen
masterwechsel goal-setzen <thema> --titel ... # Goal aktualisieren
masterwechsel kosten [<thema>]  # Budget- und Modellkosten einsehen
masterwechsel sprache [was-laeuft-wo|pruefungen|fragen|ansage] # Sprachausgabe
masterwechsel mcp               # OrbitDesk MCP-Server über stdio starten
```

---

## 4. Modul-Integrität (`src/master_schalter/`)

Alle 52 Module sind aktiv, syntaktisch fehlerfrei und importierbar:
* **Kern:** `zustand.py`, `modi.py`, `matrix_konfiguration.py`
* **Signale:** `signale.py`, `claude_messen.py`, `codex_messen.py`
* **Übergabe:** `uebergabe.py`, `ack.py`, `abgabe_nachweis.py`, `postfach.py`
* **Oberfläche:** `leitwarte_ui.py`, `leitwarte_steuerung.py`, `leitwarte_verwaltung.py`, `uebersicht_modell.py`, `leiste.py`, `symbol.py`
* **CLI:** `cli.py`
