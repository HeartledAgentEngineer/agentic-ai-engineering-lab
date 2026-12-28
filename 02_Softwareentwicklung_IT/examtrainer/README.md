# ExamTrainer — Lokaler Prüfungstrainer für AI-103 · AI-200 · AI-300

Eigenständige, deutschsprachige (jederzeit auf Englisch umschaltbare), responsive Browser-Lernanwendung ohne Backend- oder Cloud-Abhängigkeit. Entwickelt für Microsoft **AI-103** mit erweiterbarem, schema-validiertem JSON-Fragenpaket-Vertrag für **AI-200** und **AI-300**.

## Funktionen

- **Zertifizierungsprofile (strikt isoliert):** `AI-103` direkt nutzbar mit KI-erstelltem, zweisprachigem Starterpaket über alle 5 offiziellen AI-103-Bereiche; `AI-200` und `AI-300` als leere, importierbare Profile ohne gefälschte Beispielstatistiken.
- **Vier getrennte Übungsmodi (inkl. Pausieren/Fortsetzen & Reihenfolge-Wahl):**
  - **Farbige Fallstudien:** Nach dem Auflösen sind die Zeilen automatisch nach Projekt sortiert (🔵 erstes, 🟠 zweites, ⚪ kein Projekt genannt), die Signalwörter der Frage tragen ⭐. In der Simulation bleibt der Text wie im Testcenter ohne Markierung.
  - **Sitzungs-Persistenz:** Laufende Lern-, Schwächen- und Prüfungssitzungen werden pro Zertifizierungsprofil automatisch gespeichert. Beim Wechsel auf die Startseite, auf einen anderen Kurs (`AI-103`/`AI-200`/`AI-300`) oder beim Browser-Reload pausiert der Timer und die Sitzung lässt sich jederzeit an der exakten Frage fortsetzen. Beim Fortsetzen wartet die App auf die lokalen Fragenpakete. Fehlt eines wegen eines Ladefehlers, bleibt der Durchlauf unverändert gespeichert.
  - **Reihenfolge & Umfang:** Lernmodus und Prüfungssimulation bieten die Auswahl zwischen *Reihenfolge der Sammlung*, *Zufällig (Random)* und *Ungeübte zuerst* sowie eine frei wählbare Fragenanzahl.
  - **Prüfungssimulation:** Konfigurierbare Dauer und Fragenanzahl, laufender Countdown-Timer, automatischer Abschluss & Eingabesperre bei Zeitablauf, keine vorzeitige Auflösung, Fragenmarkierung (`⚑`), Überprüfungsseite, Microsoft-Learn-Nachschlagepanel mit eigener Zeitmessung, Ja/Nein-Serien ohne Rücknavigation nach Bestätigung sowie Fallstudien mit Reitern (`Übersicht`, `Bestehende Umgebung`, `Anforderungen`). Fallstudien bilden wie im Testcenter einen eigenen Abschnitt (zufällig vor oder nach den Einzelfragen) mit Abschnittsleiste, eigener Überprüfungsseite und „Abschnitt abschließen – kein Zurück“; im Lernmodus stehen sie als Block nach den Einzelfragen und bleiben frei navigierbar.
  - **Prüfungsblöcke:** Fallstudie und Ja/Nein-Fälle („gleicher Fall, andere Lösung“) kommen in der Simulation nur vollständig und jeweils am Stück vor. In den Ja/Nein-Fällen gibt es nach dem Bestätigen kein Zurück und keine Überprüfungsseite. Voreinstellung: 100 Minuten, je Prüfung zufällig 40 bis 60 Fragen, zufällige Reihenfolge. Eine eingetragene Fragenzahl gilt genau.
  - **Lernmodus:** Sofortige Auflösung nach jeder Frage, hervorgehobene Signalwörter im Szenario, Anforderung → Option-Zuordnung, Begründung für jede Option/jeden Köder, Merksatz, offizielle Microsoft-Learn-Quellen mit Abrufdatum sowie „Frage melden“.
  - **Schwächen-Training:** „Falsche Fragen trainieren“ wiederholt alle Fragen, die in den letzten drei Durchläufen (Simulation oder Lernlauf ab 20 Fragen) zuletzt falsch oder teilweise richtig waren, neueste zuerst und auch aus ausgeschalteten Sammlungen. Richtig Beantwortetes fällt heraus.
  - **Trainer-Stufe:** Eigene Erklärungen zu Teilzielen erfassen, gegen Kernpunkte abgleichen, lokal speichern und in den Hermes-Rückkanal exportieren.
- **Alle 8 Aufgabenformen (Desktop & Smartphone):** `einzel`, `mehrfach` (inkl. Teil-Treffer-Erkennung), `raster` (Ja/Nein-Matrix), `serie` (Ja/Nein-Serie ohne Zurück), `dropdown` (Code-/Konfigurationslücken), `zuordnung` (Drag & Drop am PC + Tippen-und-Zuordnen am Smartphone), `reihenfolge` (inkl. exaktem Kipppunkt in der Auflösung) und `fallstudie`.
- **Auswertung & ehrliche Prüfungsreife:** Getrennte Auswertung von Lernmodus und Prüfungssimulation, Rohpunkte + Prozent + ausdrücklich als **interne Näherung (nicht offizielle Microsoft-Skala)** gekennzeichnete 0–1.000-Anzeige, Trennung neuer vs. bereits geübter Fragen (für die Prüfungsreife `2 × ≥ 850` zählen auch geübte Fragen, der Anteil neuer Fragen wird angezeigt), Knopf zum Üben der falschen Fragen eines Versuchs im Lernmodus, Bereichs- und Aufgabenform-Zeitstatistik sowie Fehlermuster.
- **Prüfungsverlauf und Nachbesprechung:** Unter **Auswertung → Prüfungssimulationen → Ansehen** stehen alle lokal gespeicherten Versuche des aktiven Profils. Neue Versuche speichern Aufgabenreihenfolge, damalige Auswahl und Punkte pro Aufgabe. Öffne eine Problemfrage oder eine beliebige Aufgabe für die Lösung aus dem aktuellen Fragenpaket und KI-Rückfragen. **Prüfung wiederholen** startet mit denselben verfügbaren Aufgaben und dem damaligen Zeitlimit einen neuen Versuch. Ältere Läufe behalten ihre gespeicherten Gesamtwerte. Einzelantworten aus älteren Läufen sind nur vorhanden, wenn sie damals gespeichert wurden. Die Startseite zeigt die Zahl abgeschlossener Prüfungs- und Lernläufe und weist Fragen ohne Prüfungsbereich samt Fortschritt separat aus. Der Verlauf gehört zum Browser-Speicher und ist im JSON-Backup enthalten.
- **Microsoft Learn nachschlagen:** Über **Microsoft Learn** an einer Frage öffnet sich die Suchleiste. Sie sendet den selbst eingegebenen Suchbegriff an die offizielle Microsoft-Learn-Suche im Nebenfenster oder alternativ im Tab. In der Simulation läuft die Prüfungszeit weiter. Die Auswertung zählt die Zeit, in der die Suchleiste geöffnet war. Markierte Aufgaben findest du über **Überprüfen → Markiert**, solange ihr Prüfungsabschnitt offen ist.
- **Screenshots in Erklärungen:** Direkte HTTPS-Bildlinks aus `learn.microsoft.com/.../media/...` erscheinen in Standard-Erklärungen, Tutor-Feedback und Traineransicht direkt am jeweiligen Schritt als anklickbare Vorschau. Optional gibt `[Bildbeschreibung](Bild-URL)` dem Screenshot einen Titel. Die Vorschau wird aus der offiziellen Quelle geladen, die Erklärung enthält weiterhin den Link. Für gemeinsam genutzte Fragenpakete kann dieselbe Bild-URL in der Erklärung stehen. Die App speichert keine Kopie des Bildes. Laufende Prüfungssimulationen zeigen weiterhin keine Erklärungen.
- **Lokale KI-Agenten-API (ohne eigenes Chatfenster):** Der lokale Server (`127.0.0.1:4173`) spiegelt die gerade geöffnete Frage live über `GET /api/current` (JSON), `GET /api/current.md` (Markdown) und `GET /api/status`. Jeder KI-Agent (Antigravity, Claude Code, Codex, Hermes) kann die aktuelle Frage direkt abrufen und erklären. Im Prüfungsmodus werden Lösungen automatisch ausgeblendet (kein Spoiler). Im Lernmodus steht zusätzlich *„KI-Agent-Kontext kopieren“* bereit.
- **Lokale Paket-Verwaltung & Portfolio-Auswahl:** Neben dem v1.0-Schema unterstützt der lokale Server den Import lokaler Hermes-v2-Paketordner (`fragen_paket.json` + `images/` + SHA-256-Prüfung gegen `uebergabe.json`). Importierte Pakete liegen ausschließlich lokal außerhalb des Git-Repositories (`~/.examtrainer/packs/`), lassen sich einzeln **löschen** und auf der Startseite per **Portfolio-Auswahl** gezielt zu- oder abwählen.
- **Alte Hermes-v2-Fallstudien:** Nummerierte Fallstudienblöcke aus älteren Paketen werden beim Neuimport oder beim Lesen eines vorhandenen Caches im Arbeitsspeicher in die bestehenden drei Fallstudien-Tabs aufgeteilt. Hotspot-Fragen behalten ihren Aufgabenabschnitt; mehrdeutige Blöcke und persönliche Anpassungen bleiben unverändert, bestehende Cache-Dateien werden beim Lesen nicht neu geschrieben.
- **Lokale Persistenz & Hermes-Schnittstelle:** Speicherung in `localStorage`, atomarer JSON-Export/Import des Lernstands, validierter Fragenpaket-Import nach [`schema/fragenpaket.schema.json`](schema/fragenpaket.schema.json) (Duplikat-Schutz, Quellenpflicht, Herkunftsprüfung) und lokaler JSON-Rückkanal (`docs/hermes-schnittstelle.md`). Keine Telemetrie, kein Netzaufruf.
- **„Frage an KI“ (eigenständig, #426):** Schickt die aktuelle Frage spoilerfrei an den Weiterbildungs-Chat, der oben gewählt ist. Codex wird über `codex queue --resume` angesprochen, Hermes über `hermes chat --resume`, Claude über ein eigenes Postfach in `~/.examtrainer/chat/claude/<sitzung>/` plus eigenen Hook `src/server/claude_hook.py`. Die Mechanik ist aus OrbitDesk kopiert, nicht importiert (`src/server/chat_bruecke.py`, nur Standardbibliothek). Standardmäßig liest der Trainer die vorhandene Chat-Zuordnung (`~/.master-schalter/zuordnung.json`, `paare.json`). Eine Claude-Nachricht gilt erst als erledigt, wenn der Hook sie als `additionalContext` oder als Stop-`reason` ausgegeben hat; das Wecksignal (`FileChanged`) weckt nur. AGY verwendet ohne eigene Konfiguration den lokalen OrbitDesk-Adapter.
  - Hook einrichten (einmalig, `.claude/settings.local.json`): Den Befehl `python "<repo>/02_Softwareentwicklung_IT/examtrainer/src/server/claude_hook.py"` für die Ereignisse `SessionStart`, `CwdChanged`, `UserPromptSubmit`, `PostToolUse` und `Stop` eintragen, außerdem für `FileChanged` mit `"asyncRewake": true`. Ohne `CwdChanged` weckt eine Nachricht den ruhenden Chat nach dem ersten Verzeichniswechsel nicht mehr.
- **Lösungsweg erklären und bewerten lassen (#9):** Unter jeder Frage (nicht in der Prüfungssimulation) gibt es das Feld „Dein Lösungsweg“. Du tippst oder diktierst deine Begründung **vor** dem Auflösen und reichst sie bei der oben gewählten KI ein (AGY, Claude, Codex oder Hermes). Die Nachricht enthält Frage, deine Auswahl, deinen Lösungsweg und die Musterlösung laut Paket. Die KI schreibt ihre Bewertung lokal per `POST http://127.0.0.1:4173/api/bewertung` zurück: `urteil` (richtig/teilweise/falsch), `tiefe` 0–4, `thema` und `feedback`, dazu optional `luecken`. Die Oberfläche fragt alle 4 Sekunden nach, solange eine Bewertung offen ist. Gespeichert wird in `~/.examtrainer/bewertungen.json`. Die **Erklär-Bilanz** im Reiter „Auswertung“ zeigt je Thema Treffer und durchschnittliche Tiefe, schwächste Themen zuerst, dazu eine Liste „Gezielt nacharbeiten“. Die Themen sind eine eigene Gruppierung, keine offizielle Microsoft-Gliederung. Beim Einsprechen wandelt die Seite die Aufnahme in WAV um, sie geht über OpenRouter an `microsoft/mai-transcribe-2.5`, bei einem Fehler an Whisper turbo. Es können Kosten entstehen.
  - **Einreichen = Auflösen (#83):** „Einreichen & auflösen“ kreuzt die im Lösungsweg genannte Antwort an und löst die Frage auf, sobald die Nachricht zugestellt ist. Erkannt werden Buchstaben („Antwort B“, „b und d“, „B, weil …“), ein eindeutig genannter Optionstext und bei Ja/Nein-Rastern die Folge („Ja, Nein, Ja“). Ein Hinweis unter dem Feld zeigt beim Tippen, was erkannt wird. Nennt der Text nichts Eindeutiges, gilt die angeklickte Antwort. Gibt es keine, wird nicht eingereicht. Bei Dropdown, Zuordnung und Reihenfolge zählt immer die angeklickte Antwort. Erkennung: `src/domain/antwort-erkennung.js`.
  - **Frühere Erklärungen:** Solange eine Frage offen ist, auch nach „Neu versuchen“, bleiben frühere Lösungswege und Bewertungen verborgen. Nach dem Auflösen steht die neueste Erklärung offen, ältere stehen eingeklappt unter „Frühere Erklärungen“. Wer nur ankreuzt und auflöst, sieht so seine letzte Erklärung.
  - Wissenstiefe: 0 keine tragfähige Begründung · 1 Ergebnis genannt · 2 Signalwort/Kernbegriff begründet · 3 Köder begründet ausgeschlossen · 4 Konzept erklärt und übertragbar.
  - Die KI braucht Zugriff auf `127.0.0.1`. Eine Sandbox ohne lokales Netz kann die Bewertung nur im Chat geben, nicht zurückschreiben.
- **Responsive + Hell-/Dunkelmodus + PWA-Manifest:** Kein horizontales Scrollen im Desktop- (1280×800) und Smartphone-Viewport (390×844).

## Schutzgrenze

- Alle Aufgaben sind mit KI aus Lernmaterial erstellt und in der App als „KI-erstellt“ gekennzeichnet (`pruefstand.herkunft === "ki-erstellt"`, Altwert `"eigenformulierung"` wird angenommen), mit offiziellen Microsoft-Learn-/Docs-/Azure-Quellen. Keine echten Prüfungsfragen, keine Dumps.
- Keine Originalprüfungsfragen, keine Brain Dumps, keine persönlichen Unterlagen oder Zugangsdaten.

## Lokal starten

Voraussetzung: Node.js ≥ 20 (keine externen `npm`-Pakete erforderlich).

```bash
cd 02_Softwareentwicklung_IT/examtrainer
npm start
```

Danach im Browser öffnen: `http://127.0.0.1:4173/` (unter Windows alternativ Doppelklick auf `start.bat`).

## Prüfbefehl (Verifier-Gate)

Aus dem Projektverzeichnis `02_Softwareentwicklung_IT/examtrainer`:

```bash
npm test
```

Führt `node --test tests/*.test.mjs tests/abnahme/*.test.mjs` ohne externe Abhängigkeiten aus und prüft:

1. Schema-Validierung, Schutzgrenze, atomaren Import, Duplikatschutz und Profilisolation (`tests/schema.test.mjs`)
2. Bewertungs-Engine für alle 8 Aufgabenformen inkl. Teil-Treffer, Kipppunkt, interner Skalen-Kennzeichnung und Prüfungsreife-Regel (`tests/scoring.test.mjs`)
3. Sitzungs-State-Machine, Prüfungs-Timer mit automatischer Eingabesperre, Ja/Nein-Serien-Sperre, Schwächen-Varianten, Reload-Persistenz und lokale Meldungen (`tests/session_and_storage.test.mjs`)
4. Härtung: Backup-Import mit Schemaprüfung, nur `https://`-Links, Zahlen-Normalisierung, robuste Darstellung, Symlink-Schutz des Servers (`tests/haertung.test.mjs`)
5. Abnahmetests für den lokalen HTTP-Server, Path-Traversal-Schutz, leere Profile `AI-200`/`AI-300` und Startseiten-Rendering (`tests/abnahme/test_abnahme_examtrainer.test.mjs`)
6. Lokale KI-Agenten-API (`/api/current`, `/api/current.md`, `/api/status`, Spoiler-Schutz im Prüfungsmodus), lokaler Paket-Store (Ordner-Import mit SHA-256-Prüfung, Bild-Auslieferung, Traversal-Schutz, Löschen) und Portfolio-Auswahl (`tests/hermes_v2_and_api.test.mjs`)
7. Eigenständige Chat-Brücke und Claude-Hook: Bindung, Wecken ohne Abhaken, Abhaken erst nach Ausgabe, kein OrbitDesk-Import (`tests/py/test_chat_bruecke.py`, läuft über `tests/chat_bruecke_py.test.mjs` mit; braucht Python ≥ 3.11)
8. Lösungsweg-Einreichung, Bewertungs-Rückweg, Erklär-Bilanz und Reiter „Fragen & Daten“ (`tests/loesungsweg.test.mjs`)
9. Antworterkennung aus dem Lösungsweg (`tests/antwort-erkennung.test.mjs`)

## Projektstruktur

- `index.html`, `manifest.webmanifest`, `server.mjs`, `start.bat` — App-Einstieg, PWA-Manifest und lokaler Server
- `src/data/profiles.js` — Zertifizierungsprofile (`AI-103`, `AI-200`, `AI-300`), Bereiche, Formen & Fehlermuster
- `src/data/ai103-starter.js` — KI-erstelltes, zweisprachiges AI-103-Starterpaket
- `src/domain/schema.js` — Atomare JSON-Fragenpaket-Validierung & Schutzgrenzenprüfung
- `src/domain/scoring.js` — Bewertungs- und Auswertungslogik für alle 8 Aufgabenformen
- `src/domain/session.js` — Lern-, Schwächen- und Prüfungssitzung, Timer, Serien-Sperre & Review
- `src/domain/pruefungsbloecke.js` — Erkennung der Ja/Nein-Fälle und Fragenauswahl der Simulation
- `src/domain/storage.js` — Profilisolierte `localStorage`-Persistenz, Backup & Hermes-Rückkanal
- `src/ui/render.js`, `src/ui/app.js`, `src/styles.css` — Responsive 6-Ansichten-Oberfläche (Hell/Dunkel)
- `schema/fragenpaket.schema.json`, `docs/hermes-schnittstelle.md` — Dokumentierter Hermes-Dateivertrag
- `tests/` & `tests/abnahme/` — Automatisierte Testsuite

### Bereichsfortschritt (1.4.0)
Die Startseite zeigt die letzten vier Gesamtergebnisse sowie den Fragenverlauf über alle Pakete. Ein deaktiviertes Paket bleibt in der Statistik, ohne neue Übungen zu beeinflussen. Die Balken zählen vollständig richtige Versuche je Bereich einschließlich Wiederholungen. Laufpunkte können Teilpunkte enthalten. Für alte Läufe ohne Einzelantworten gibt es keine nachträgliche Aufteilung eines einzelnen Laufs.

Für bekannte deutsche AI-103-Importgruppen und Sammelkategorien schätzt die App den Bereich aus Kompetenz, Signalwörtern, Text und Quellen. Nicht zuordenbare Einträge bleiben separat. Die Gewichte folgen dem [AI-103 Study Guide](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/ai-103). Fehlende Markierungen werden aus dem Aufgabentext abgeleitet. Nach der Auflösung erscheinen vorhandene Learn-Quellen und bei fehlendem Erklärungstext die Begründungen richtiger Optionen oder Lücken. Die App verändert keine Paketdateien.

### Vorlesen im Lern- und Schwächenmodus (1.5.0)

Über der Aufgabe wählst du Klaus (MAI), Sadaltager oder Erinome (Gemini). Der Browser merkt sich die Stimme lokal. „Aufgabe vorlesen“ liest den Fragetext, die Aufgabenstellung und bei Einzel- und Mehrfachauswahl die Antworttexte. Bilder und interaktive Bedienelemente werden nicht beschrieben. Eigener Entwurf, eingereichte Erklärung, Tutor-Feedback und aufgelöste Lösung haben eigene Knöpfe. Pause, Fortsetzen und Stopp erscheinen während der Wiedergabe. Ein Fragenwechsel beendet die Wiedergabe. In der Simulation sind die Knöpfe ausgeblendet.

Erst beim Klick sendet der Browser Text abschnittsweise an POST /api/vorlesen. Der lokale Server erwartet denselben geprüften Ursprung wie die Diktierfunktion. Die Python-Brücke importiert aus dem benachbarten Projekt readfree die Textbereinigung und echtes_tts. Benötigt werden Python, die lokale readFREE-Einrichtung mit dem Klaus-Client und der vorhandene Vorleseschlüssel. Das readFREE-Fenster muss nicht laufen. Es gibt keinen automatischen Stimmenwechsel. Audio kommt als MP3 oder WAV zurück und wird im Browser abgespielt. Unterwegs gelten die Audiofreigaben des jeweiligen Browsers.

Der ausgewählte Text geht über OpenRouter an den Sprachanbieter. Es können Kosten entstehen. Keine vertraulichen Angaben vorlesen lassen. Zur Speicherung bei den Anbietern siehe [readFREE](../readfree/README.md). Der Trainer legt keine Audiodateien ab. Der Mikrofonknopf verwendet weiterhin die eigene Browseraufnahme und serverseitige Transkription mit der typeFREE-Konfiguration.

### Meldungen beim Knopf (1.5.3)
Fehler und Bestätigungen zum Senden, Einsprechen und Auflösen stehen im Lernmodus direkt beim auslösenden Knopf der jeweiligen Frage. Liegt eine neue Meldung außerhalb des sichtbaren Bereichs, scrollt die Seite so weit wie nötig. Die Meldungen zu „Frage an KI“ in der oberen Leiste, zum Import und zum Backup bleiben oben.

### Mitlesen und Tempo (1.5.2)
Während der Wiedergabe ist das aktuelle Wort direkt im Originaltext orange markiert, die Seite scrollt bei Bedarf mit. Das braucht einen Browser mit CSS Custom Highlight API. Beim Vorlesen des eigenen Entwurfs im Eingabefeld gibt es keine Markierung. Wie readFREE schätzt die App die Wortzeiten je Abschnitt aus der aktuellen Audiozeit, Wortlänge und Satzzeichen. Bei Abkürzungen und Zahlen kann die Anzeige abweichen. Pause hält die Position, Stopp und Fragenwechsel entfernen die Markierung.

Der Regler „Tempo“ neben Pause und Stopp stellt 0,6- bis 2-fache Geschwindigkeit ein. Er wirkt sofort, der Browser merkt sich den Wert lokal. Eine laufende Prüfungssimulation hat keine Vorlesefunktion.

### Auftragsstatus der Erklärsession (1.6.0)

Einreichungen und Rückfragen zeigen den Versandstand und die bisherige Wartezeit oben an der Frage und im Erklärbereich. Der Trainer aktualisiert offene Aufträge bis zu einer Stunde alle vier Sekunden. Nach 90 Sekunden ohne neuen Impuls zeigt er die letzte gemeldete Tätigkeit als veraltet. Ein fehlender Impuls beweist weder einen Fehler noch einen laufenden Auftrag. Bei einer offenen Frage ohne erneute Meldung bleibt der Arbeitsbeginn unbestätigt. Der separate Knopf „Frage an KI“ ohne Bewertungsauftrag hat nur den Versandstatus.

Der lokale Claude-Hook meldet nach Ausgabe der Nachricht die Abholung. Alle vier Ziele erhalten die Aufforderung, den Start und längere Aktivitäten über POST /api/fortschritt/{auftrag}/{phase} zu melden. Zulässig sind abgeholt, arbeitet, recherchiert, ausfuehrung, wartet, limit und fehler. Die Route nimmt nur lokale Aufrufe ohne Browser-Origin an. Die fertige Bewertung ist abschließend. Keine Chatprotokolle, Gedankengänge oder fremden Aktivitäten werden ausgewertet. Zwischenmeldungen hängen davon ab, ob das Ziel die Anweisung ausführt.

OrbitDesk muss nicht geöffnet sein. Für den vollständig getrennten Betrieb kann eine lokale Datei ~/.examtrainer/chat/bindungen.json (alternativ im EXAMTRAINER_CHAT_DATEN-Ordner) angelegt werden. Schema für das feste Thema weiterbildung, Platzhalter durch eigene gültige Sitzungskennungen ersetzen und unbenutzte Ziele weglassen:

    {"sensibel":false,"codex":"THREAD_ID","claude":"SESSION_ID","hermes":"SESSION_ID","agy":"CONVERSATION_ID"}

Nur für nicht sensible technische Lernaufträge. Die Datei ersetzt die gesamte Zuordnung. Ohne explizites sensibel=false oder bei ungültiger Datei wird keine Sitzung gewählt. Für Claude benötigt auch der Hook Zugriff auf denselben Ordner. Direkter Antigravity-Versand setzt EXAMTRAINER_AGY_SERVER als absoluten Pfad zu language_server.exe und eine bereits für agentapi send-message konfigurierte Prozessumgebung voraus. Der Trainer startet keine KI-Anwendung und kopiert keine Tokens. Ohne diese Datei bleiben die bisherigen lokalen Zuordnungen und der AGY-Adapter erhalten.

### Windows-Start und Beenden (#47)

Für das Tray-Symbol benötigt Windows Node.js ab 20 und Python ab 3.9 mit
pystray und Pillow. Der Starter verwendet pythonw.exe aus dem Suchpfad.
Prüfe die Installation mit `python -c "import pystray, PIL"`.
Bei Bedarf im selben Python mit `python -m pip install pystray Pillow` einrichten.
pystray stellt das Windows-Menü bereit, Pillow lädt das vorhandene PNG.
Eine laufende OrbitDesk-Instanz ist dafür nicht erforderlich.

1. Beende einen alten manuell gestarteten Server vor dem ersten Start.
2. Erstelle eine Verknüpfung zu start.bat im Projektordner. Wähle bei Bedarf
   assets/favicon.ico als Symbol und lege die Verknüpfung über Win+R → shell:programs
   ins Startmenü. Die Verknüpfung ersetzt den bisherigen lokalen Startweg.
3. Der Starter öffnet Chrome oder Edge im App-Fenster nach dem Serverstart.
   Für denselben Lernstand denselben Browser und dasselbe Profil nutzen.
   Erneuter Start oder „Öffnen“ öffnet ein Fenster. „Beenden“ stoppt den
   eigenen Server und das Tray. Ein fremder Prozess am Port wird nicht beendet.

Die Seite meldet sich alle 30 Sekunden unter /api/heartbeat. Bei pagehide
sendet sie /api/bye. Zum Neuladen bleiben mindestens 15 Sekunden.
Ohne Meldung endet der direkt gestartete Server nach etwa zwei Minuten,
auch bei npm start. Weitere aktive Fenster halten ihn am Leben.
Eingefrorene Tabs oder Ruhezustand können Meldungen unterbrechen.
Nach einem automatischen Stopp start.bat erneut öffnen.

Tests im Projektordner: `npm test` und `python -B -m unittest test_launcher`.
