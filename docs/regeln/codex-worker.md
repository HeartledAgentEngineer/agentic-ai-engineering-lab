# Personal AI: Hermes-Master und Codex-Code-Worker

Langfassung, wörtlich aus der früheren `AGENTS.md` übernommen (Stand 15.12.2026, vor dem Aufräumen). Die geltende
Kurzregel steht in `AGENTS.md`; bei Widerspruch gilt `AGENTS.md`. Datierte Anlässe sind Verlauf,
keine zusätzliche Regel.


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
