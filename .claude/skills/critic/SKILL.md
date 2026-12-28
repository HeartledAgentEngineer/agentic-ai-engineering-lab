---
name: critic
description: Ersatzweg der Fremdprüfung. Einzusetzen, wenn Sebastian "critic" oder "/critic" sagt, oder wenn keiner der regulären Prüfwege (Hermes über pruefkreis.py, Codex, Antigravity) erreichbar ist. Regulär läuft die Fremdprüfung über den Prüfkreis nach der Matrix in AGENTS.md. Holt eine unabhängige Zweitmeinung von einem fremden KI-Modell. Einziger gültiger Aufruf ist `node .claude/skills/critic/pruefe.mjs` — niemals `gemini`, niemals `agy exec`. Nicht während Phase 4 einsetzen.
---

# Critic — Fremdprüfung durch ein zweites Modell

## Überblick

Generator-Critic-Muster über zwei Modellfamilien. Ich baue (Generator), ein fremdes Modell prüft (Critic). Zweck: Modelle haben blinde Flecken in ihrem eigenen Code. Ein Modell einer anderen Familie hat andere.

**Kernprinzip:** Der Critic liefert Befunde, keine Urteile. Sebastian entscheidet, was zählt. Ich ändere aufgrund einer Fremdkritik **nie** eigenmächtig Code.

**Zweites Kernprinzip:** Das fremde Modell darf nichts anfassen. Der zu prüfende Code wird ihm im Prompt übergeben — es liest keine Dateien selbst und führt nichts aus.

## Der Aufruf

```bash
node .claude/skills/critic/pruefe.mjs --diff                    # uncommittete Änderungen, Standard-Modell via OpenRouter
node .claude/skills/critic/pruefe.mjs datei.py                  # einzelne Dateien
node .claude/skills/critic/pruefe.mjs --modell <id> datei.py    # anderes OpenRouter-Modell
node .claude/skills/critic/pruefe.mjs -- --datei.js             # Dateiname beginnt mit --
```

Prüfbefehl ohne Netz und Schlüssel: `node --test .claude/skills/critic/pruefe.test.mjs`. Das Werkzeug prüft Namen von Umgebungsvariablen vor dem PowerShell-Aufruf und überspringt neue Dateien mit Binärdaten.

> [!CAUTION]
> **Zwei Aufrufe, die es nicht gibt — beide haben schon Zeit gekostet:**
> - `gemini …` — die Gemini CLI ist seit 18.06.2026 für Privatnutzer abgeschaltet (`IneligibleTierError`). Am 30.07.2026 hielt jemand deshalb den Skill für kaputt.
> - `agy exec …` — dieses Unterkommando existiert nicht. Antigravity nutzt `-p` für Einzelaufträge. Stand am 30.07.2026 fälschlich in dieser Datei.
>
> **Immer `pruefe.mjs` aufrufen, nie ein CLI-Werkzeug direkt.**

> **Standard-Critic-Modell (seit 28.12.2026, #707):** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter, die Fassung vom 14.12.2026.
> Die Kennung ohne Datum (seit 23.11.2026, #138) zeigt bei OpenRouter auf die Fassung vom September. Am 28.12.2026 hatte
> 1214 dort 61 ZDR-Endpunkte. Rückweg: `--modell deepseek/deepseek-v4.1-flash-1017`.
> Vorher (ab 20.08.2026) `google/gemini-3.7-flash`. Gemini schied aus, weil am 23.11.2026 kein Gemini-Modell mehr einen
> ZDR-Endpunkt bei OpenRouter hatte (Abfrage `GET /api/v1/endpoints/zdr`; DeepSeek V4.1 Flash: 31 Endpunkte) und weil
> DeepSeek ein Vielfaches günstiger ist.

### Ein Motor: OpenRouter

`pruefe.mjs` kennt genau einen Weg: OpenRouter, Schlüssel aus `OPENROUTER_API_KEY` (fehlt er in der Session, liest das
Skript ihn aus der Windows-Benutzerumgebung). Einen Antigravity-Motor (`--agy`) oder einen direkten Gemini-Schlüssel gibt
es im Skript nicht.

| Option | Wirkung |
|---|---|
| ohne | `deepseek/deepseek-v4.1-flash-1214` |
| `--modell <id>` | ein anderes OpenRouter-Modell, z. B. `anthropic/claude-haiku-5.5` |
| `CRITIC_ZEITGRENZE_S=<s>` (Umgebung) | Zeitgrenze für die Antwort, Standard 300 s, höchstens 3600 s (ungültige Werte → Standard); danach Exit 1 mit Hinweis statt endlosem Warten |
| fest | Keine Temperatur-Vorgabe, es gilt die Voreinstellung des Modells. Mit `0.1` drehte sich DeepSeek V4.1 Flash beim Denken im Kreis und lieferte kein Urteil (#36). |
| fest | Ausgabebudget 32.000 Tokens (Nachdenken plus Antwort). Bricht ein Anbieter vorher ab (`finish_reason "length"`), meldet das Skript Anbieter und Grund: ohne Inhalt als FEHLER, mit Inhalt als WARNUNG (Befundliste unvollständig). Dazu kommt eine Zeile `Verbrauch:` mit Eingabe-, Ausgabe- und Denk-Tokens und dem Budget, nur Zahlen und nie Antworttext. Sie zeigt, ob das Denken das Budget aufgebraucht hat oder der Anbieter vorher kappt (#36). |
| fest | Fehlermeldungen enthalten nur feste Texte und Zahlen: HTTP-Status, Exit-Code des git-Befehls, Endegrund aus einer festen Liste, Anbietername nur aus Buchstaben, Ziffern, Leerzeichen, Punkt und Bindestrich (sonst `?`). Rohtext aus git oder aus der API-Antwort erscheint nie, denn er kann eingesandten Code enthalten (#35). Die Erfolgszeile mit angefragtem und gemeldetem Modell bleibt unverändert. |

**Familienregel:** Ein Lauf zählt als Fremdprüfung nur, wenn die Modellfamilie des Critics eine andere ist als die des
Urhebers (AGENTS.md, „Oberstes Prüfgebot"). DeepSeek prüft also Code von Claude, Codex oder Antigravity. Hat DeepSeek
selbst gebaut (Hermes, Cline), braucht es `--modell` mit einem Modell einer anderen Familie aus der Kaskaden-Matrix —
keine stille Wahl. Beleg ist die letzte Zeile auf `stderr`: Sie nennt das angefragte Modell, das Modell, mit dem
OpenRouter geantwortet hat, und den Anbieter.

**Codex ist kein Sonderfall des critic mehr** (seit #266): Codex prüft als regulärer Weg des Prüfkreises,
über die Anmeldung der Codex-App (ChatGPT-Abo), flüchtig und nur lesend:

```bash
python 02_Softwareentwicklung_IT/personal_ai_agent/tools/pruefkreis/pruefkreis.py pruefen --vorlage <datei> --thema <thema> --pruefer codex --master <master>
```

Bei einem Codex-Master lehnt das Werkzeug ein ausdrückliches `--pruefer codex` ab; ohne `--pruefer` wählt es dann Hermes. Ausnahme: Eine im Thema gespeicherte Prüferwahl gilt frei, auch über die Familienregel hinweg. Das Protokoll vermerkt die Abweichung dann ausdrücklich.

### Datenschutz — vor jedem Lauf mitdenken

Jede Anfrage trägt den Wächter `provider: {zdr: true, data_collection: "deny"}`: OpenRouter leitet nur an Anbieter
weiter, die Eingaben weder speichern noch zum Training nutzen. Gibt es für das Modell keinen solchen Endpunkt, endet der
Lauf mit HTTP 404 und der Meldung „keinen Endpunkt ohne Datenspeicherung (ZDR)“ — das Skript weicht nicht aus.
Zusätzlich steht das OpenRouter-Konto selbst auf ZDR-only.

**Nicht** über den Critic schicken: verfahrenstechnisches Prozess-Know-how, kundenspezifische Anlagenlogik, produktive SPSen, Kundendaten, Zugangsdaten, alles unter NDA sowie persönliche Inhalte (die bleiben bei Hermes). Eigener öffentlicher Lern-/Demo-Code (inkl. `01_IT-OT_Integration`) darf regulär über den Critic (ZDR, andere Modellfamilie als der Urheber) geprüft werden. Im Zweifel Sebastian fragen, nicht selbst entscheiden.

## Wann einsetzen

**Rolle seit 07.12.2026 (Sebastian, #266):** Die Fremdprüfung läuft regulär über den Prüfkreis — Hermes (`pruefkreis.py`), Codex oder Antigravity nach der Matrix in `AGENTS.md`. Der critic ist nur noch:

- **Ersatzweg**, wenn keiner dieser Wege erreichbar ist (z. B. Gateway-Ausfall, Limit). Den Ausfall und den Ersatzweg im Prüfprotokoll vermerken.
- **auf Zuruf**, wenn Sebastian „critic“ sagt.

Für OT-Code gilt die OT-Regel in `CLAUDE.md` unverändert.

Wofür er sich dann eignet:

- **Planung — höchster Wert.** `plan.md` gegen `alignment.md` prüfen lassen: fehlende Voraussetzungen, unbelegte Annahmen, Widersprüche, Tests für Features aus einem anderen Durchgang. Ein gefundener Planungsmangel spart einen ganzen Durchgang; ein gefundener Codefehler nur einen Fix.
- **Nach dem Bauen** — nachdem der Slice läuft, als Gegenprobe vor dem Commit
- Bei allem mit Nebenläufigkeit, Fremdeingaben, Dateisystem oder Netzwerk

## Wann NICHT

- **Nie in Phase 4.** Kritik während des Bauens zerfasert die Implementierung.
- **Nicht in Phase 2.** Dort ist Sebastian die prüfende Instanz — was er *will*, kann kein Modell beurteilen. Dafür ist `grill-me` da.
- Nicht bei **Prosa**-Markdown (README, Doku) oder reinen Umbenennungen. **Wohl aber** bei `plan.md` und `alignment.md` — ein Plan ist Spezifikation, kein Text.
- Nicht als Ersatz für Tests. Der Critic findet andere Dinge als ein Testlauf, nicht dieselben.

## Ablauf

### Schritt 1 · Umfang festlegen

Nur den aktuellen Slice prüfen, nicht das Repo. Bei Unklarheit fragen, welche Dateien gemeint sind — nie „alles" schicken.

> [!IMPORTANT]
> **Großer Umfang kostet Befunde.** Am 29.07.2026 gemessen: Bei 27k Tokens meldete das Modell einen HOCH-Befund (`hotkey['key']` bei `None`). Beim Wiederholungslauf mit 62k Tokens — gleicher Code, gleiches Modell — **fehlte genau dieser Befund**.
>
> Lieber drei gezielte Läufe über einzelne Dateien als einer über alles. Kontingent ist reichlich; Gründlichkeit ist der Engpass.
>
> **Ein sauberer Lauf ist kein Beweis für fehlerfreien Code.** Ein leeres Protokoll nie als Freigabe darstellen.

### Schritt 2 · Aufruf

`pruefe.mjs` bringt Prompt und Format mit — nichts selbst formulieren. Der Schlüssel wird per Header übertragen, nie über die URL; fehlt er in der Session, holt das Skript ihn aus der Windows-Benutzerumgebung.

**Fehlerausgabe niemals nach `/dev/null` schicken.** Sonst ist ein Kontingent- oder Auth-Fehler nicht von einem leeren Ergebnis zu unterscheiden — daran ist der Aufbau am 29.07.2026 dreimal hintereinander gescheitert.

### Schritt 3 · Aufbereiten, nicht durchreichen

1. **Schweregrade nachprüfen.** Die Modelle stufen unzuverlässig und uneinheitlich ein — dieselbe SQL-Injection kam je nach Modell als KRITISCH oder HOCH zurück, ein sicherer Absturz als MITTEL. Falsch Eingestuftes korrigieren und die Korrektur kenntlich machen.
2. **Falsche Befunde streichen** und benennen: *„Punkt 3 hat der Critic falsch gesehen, weil …"*
3. **Nach Schweregrad sortieren**, durchnummerieren.

### Schritt 4 · Sebastian entscheidet

| Sebastian schreibt | Ich mache |
|---|---|
| `1,3,5` | Nur diese Punkte werden behoben |
| `alle` | Alle Punkte werden behoben |
| `keins` | Nichts wird geändert, Protokoll verworfen |
| `später` + Nummern | Wandern in **Offene Punkte** des Slice |

Erst nach dieser Entscheidung wird Code angefasst.

## Rote Flaggen

| Ausrede | Realität |
|---|---|
| „Das andere Modell wird schon recht haben" | Andere Familie heißt anderer blinder Fleck, nicht Allwissenheit. Jeden Befund selbst prüfen. |
| „Ich behebe das schnell, ist ja offensichtlich" | Auch offensichtliche Befunde gehen durch Schritt 4. |
| „Ich schicke einfach das ganze Repo" | Verbrennt Kontingent und ertränkt echte Befunde. |
| „Kritik kam zurück, also war der Code schlecht" | Fremdmodelle finden fast immer *etwas*. Menge ≠ Qualitätsurteil. |
| „Kontingent leer, ich nehme still den anderen Motor" | Motorwechsel ist eine Entscheidung. Melden, nicht schlucken. |
| „Ich lasse Phase 5 weg, der Critic hat ja geprüft" | Der Critic ersetzt keine Tests. Beides. |
| „Der Aufruf klappt nicht, der Skill ist kaputt" | Erst prüfen, ob überhaupt `pruefe.mjs` aufgerufen wurde. Zweimal war das die Ursache. |

## Verhältnis zu anderen Skills

`grill-me` ist der Grill **vor** dem Bauen (Phase 2, Sebastian grillt die Idee). `critic` ist der Ersatz-Grill **nach** dem Bauen (ein fremdes Modell grillt den Code, wenn der Prüfkreis nicht erreichbar ist). Sie ersetzen einander nicht.

Vorrang vor `superpowers:requesting-code-review` in diesem Workspace.

## Dateien

- `pruefe.mjs` — der einzige Einstiegspunkt. Enthält Prompt, Formatvorgabe, den OpenRouter-Aufruf mit ZDR-Wächter und die Fehlerbehandlung.
- `protokoll-schema.json` — JSON-Schema für Codex' `--output-schema`
