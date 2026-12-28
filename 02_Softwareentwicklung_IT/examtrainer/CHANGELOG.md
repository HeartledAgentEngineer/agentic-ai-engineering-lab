# Changelog — ExamTrainer

## [Unreleased]

### Neu
- **Tray-Symbol und Auto-Stopp (#47, 1.9.0):** `start.bat` startet den Server ohne Konsolenfenster über `launcher.py`, zeigt ein Symbol neben der Uhr („Öffnen“, „Beenden“) und öffnet Chrome oder Edge als App-Fenster. Jede offene Seite meldet sich alle 30 Sekunden unter `/api/heartbeat`. Ohne Meldung endet der Server nach etwa zwei Minuten, auch bei `npm start`. Das Tray braucht Python mit `pystray` und `Pillow`. Neue Dateien: `launcher.py`, `src/server/lifetime.mjs`, `src/ui/heartbeat.js`, Tests: `test_launcher.py`, `tests/lifetime.test.mjs`. Versionsnummer und dieser Eintrag sind mit #678 nachgetragen.
- **Spracheingabe mit aktuellem Modell (#447, 1.8.3):** „Einsprechen“ fragt zuerst `microsoft/mai-transcribe-2.5` an, danach wie bisher Whisper turbo. OpenRouter hat `mai-transcribe-1.5` am 22.12.2026 abgeschaltet, deshalb lief vorher jede Aufnahme erst in einen Fehler und dann in den Ausweich. Weil das neue Modell das WebM-Format des Browsers ablehnt, wandelt die Seite die Aufnahme vor dem Senden in WAV um (16 kHz, mono). Gelingt das nicht oder ist die Aufnahme länger als gut 5 Minuten, geht das Original an den Ausweich. Lehnt ein Dienst ab, steht der Grund jetzt im Server-Log. Neue Datei: `src/ui/aufnahme-wav.js`, Tests: `tests/stt-kette.test.mjs`, `tests/aufnahme-wav.test.mjs`.
- **Prüfungsreife mit geübten Fragen, falsche Fragen direkt üben (#379, 1.8.2):**
  - Für „2 × hintereinander ≥ 850“ zählt jede Simulation ab 850 internen Punkten. Die Bedingung „mindestens 60 % neue Fragen“ entfällt, weil der Fragenvorrat begrenzt ist. Frühere Läufe zählen nach ihrer Punktzahl mit. Der Hinweis nennt weiterhin den Anteil neuer Fragen.
  - Die Auswertung eines Versuchs hat den Knopf „… falsche Fragen im Lernmodus üben“. Er startet genau diese Fragen neu, mit Auflösung, Lösungsweg und Rückfragen an die KI.
- **Simulation in Microsoft-Prüfungslänge (#376, 1.8.1):** Voreinstellung sind 100 Minuten. Bleibt das Feld „Fragen“ leer, hat jede Prüfung zufällig 40 bis 60 Fragen. Eine eingetragene Zahl gilt genau. Ersetzt die Voreinstellung von 120 Minuten und 64 Fragen aus 1.8.0.
- **Ja/Nein-Fälle als Prüfungsblock, Simulation in Prüfungslänge (#366, 1.8.0):**
  - Fragen nach dem Muster „gleicher Fall, andere Lösung – erfüllt das das Ziel?“ werden beim Laden lokaler Pakete als Serie erkannt und stehen in jeder Sitzung je Fall direkt hintereinander. Die gespeicherten Pakete bleiben unverändert.
  - In der Simulation bilden sie einen eigenen Abschnitt: nach dem Bestätigen kein Zurück, kein Markieren, keine Überprüfungsseite. Die Sperre wird sofort gesichert und übersteht das Neuladen.
  - Die Auswahl für die Simulation nimmt Fallstudien und Ja/Nein-Fälle nur vollständig (eine Fallstudie, ab 40 Fragen bis zu zwei; bis zu drei Ja/Nein-Fälle). Dieselbe Frage aus zwei Quellen kommt nur vor, wenn der Vorrat sonst nicht reicht.
  - Voreinstellung für AI-103: 120 Minuten, 64 Fragen, zufällig. Andere Profile nutzen jetzt ihre eigene Voreinstellung statt fest 35 Minuten und 15 Fragen.
  - Neue Datei: `src/domain/pruefungsbloecke.js`, Test: `tests/pruefungsbloecke.test.mjs`.
- **Fallstudien farbig sortiert (#362, 1.7.0):** Nach dem Auflösen zeigt der Fallstudientext, welche Zeile zu welchem Projekt gehört (🔵 🟠 ⚪), und hebt die Signalwörter der Frage mit ⭐ hervor. Die Reiter nennen die Zahl dieser Stellen. Die Zuordnung ist automatisch und stützt sich nur auf Namen und Überschriften im Text. Vor dem Auflösen und in der Simulation bleibt der Text unmarkiert. Neue Datei: `src/domain/fallstudien-farben.js`, Test: `tests/fallstudien-farben.test.mjs`.
- **Fortsetzen verliert keine Fragen mehr (#358, 1.6.1):** „Fortsetzen“ wartet nach dem Neuladen auf die lokalen Fragenpakete. Vorher fielen noch nicht geladene Fragen aus der Liste, und die gekürzte Liste wurde gespeichert. Lässt sich ein Paket nicht laden, bleibt der Durchlauf unverändert gespeichert. Test: `tests/fortsetzen.test.mjs`.
- **Schwächen-Training mit nur einem Knopf (#335, 1.5.5):** Die frühere Auswahl von bis zu 12 Varianten je Kompetenz ist nicht mehr erreichbar. Fast alle Fragen sind geübt, sie brachte deshalb kaum Neues.
- **Falsche Fragen der letzten Durchläufe trainieren (#333, 1.5.4):** Die Karte „Schwächen-Training“ startet alle Fragen, die in den letzten drei Durchläufen (Simulation oder Lernlauf ab 20 Fragen) zuletzt falsch oder teilweise richtig waren, ohne Obergrenze und auch aus ausgeschalteten Sammlungen. Richtig Beantwortetes fällt heraus.
- **Meldungen direkt beim Knopf (#328, 1.5.3):** Fehler und Bestätigungen zu „Rückfrage senden“, „Einreichen & auflösen“, „Einsprechen“ und „Auflösen“ stehen direkt bei diesen Knöpfen statt oben auf der Seite. Liegt die Meldung außerhalb des Bildes, scrollt die Seite nur so weit wie nötig. Das Rückfragefeld behält beim Neuzeichnen den Cursor.
- **Vorlesetempo per Schieberegler (#326, 1.5.2):** 0,6- bis 2-fach, wirkt sofort und bleibt gespeichert. Das Mitlesefenster über Pause und Stopp entfällt, markiert wird nur noch direkt im Originaltext. Beim Mitscrollen verdeckt die Kopfleiste das gelesene Wort auf schmalen Bildschirmen nicht mehr.
- **Mitlesen beim Vorlesen (#322, 1.5.1):**
  - Das gerade gelesene Wort ist im Originaltext orange markiert, die Seite scrollt bei Bedarf mit. Ein Mitlesefenster unten rechts zeigt den Text zusätzlich, auch bei Browsern ohne CSS Custom Highlight API.
  - Pause hält die Position. Stopp und Fragenwechsel entfernen die Anzeige. In der Prüfungssimulation gibt es kein Vorlesen.
  - Die Wortzeiten sind geschätzt, weil die Sprachanbieter keine liefern.
  - Behoben: Beim Vorlesen der Lösung klebten Überschrift und Listenpunkt zu einem Wort zusammen.
- **Einreichen des Lösungswegs löst auf und kreuzt die erkannte Antwort an (#83):**
  - Der Knopf heißt „Einreichen & auflösen“. Die im Text genannte Antwort wird angekreuzt (Buchstaben, eindeutiger Optionstext, Ja/Nein-Folge im Raster). Nach bestätigter Zustellung wird die Frage aufgelöst und als Übungsergebnis gezählt.
  - Ein Live-Hinweis unter dem Feld zeigt die erkannte Antwort. Ohne erkannte oder angeklickte Antwort wird nicht eingereicht.
  - „Neu versuchen“ leert den Entwurf und blendet frühere Bewertungen aus, bis wieder aufgelöst ist. Danach steht die neueste Erklärung offen, ältere stehen unter „Frühere Erklärungen“.
  - Neue Datei: `src/domain/antwort-erkennung.js`. Tests: `tests/antwort-erkennung.test.mjs` (8 Tests), Oberflächentest in `tests/loesungsweg.test.mjs` erweitert.
- **Lösungsweg erklären, KI bewertet, Erklär-Bilanz (#9):**
  - Neues Feld „Dein Lösungsweg“ unter jeder Frage (nicht in der Simulation). Die Begründung geht vor dem Auflösen an die oben gewählte KI.
  - Die KI schreibt Urteil, Wissenstiefe 0–4, Thema und Feedback per `POST /api/bewertung` zurück. Abruf über `GET /api/bewertungen`, Speicher `bewertungen.json`.
  - Neue Erklär-Bilanz je Thema im Reiter „Auswertung“.
  - Neue Dateien: `src/server/bewertungen.mjs`, `src/domain/erklaerbilanz.js`. Tests: `tests/loesungsweg.test.mjs` (4 Tests).
- **Reiter „Fragen & Daten“ (#9):** Der Reiter hieß bisher „Hermes & Daten“. Der Hermes-Rückkanal (JSON-Export „für Hermes“) ist aus der Oberfläche entfernt, Bewertungen kommen jetzt von der jeweils gewählten KI. Gemeldete Fragen lassen sich weiter entsperren.
- **„Frage an KI“ eigenständig, ohne OrbitDesk-Code (#426):** `src/server/chat_bruecke.py` bringt die Zuordnung (nur lesend) und die Sender für Codex, Hermes und Claude als Kopie mit. Claude hat ein eigenes Postfach (`~/.examtrainer/chat/claude/`) und einen eigenen Hook (`src/server/claude_hook.py`). Eine Nachricht wird erst nach der Ausgabe (`additionalContext` bzw. Stop-`reason`) abgehakt; `FileChanged` weckt nur. Das behebt, dass Fragen als „erledigt“ galten, ohne im Chat anzukommen. AGY nutzt übergangsweise noch den OrbitDesk-Sender. Tests: `tests/py/test_chat_bruecke.py` (10 Tests).
- **Fallstudien als zusammenhängende Prüfungsabschnitte (#403):** Fragen mit derselben `fallstudieId` stehen in jeder neuen Sitzung direkt hintereinander (Reihenfolge nach erstem Vorkommen), statt im Paket verstreut zu liegen. Eine Abschnittsleiste zeigt „Eigenständige Fragen (x/n) › Fallstudie … (x/n) › Überprüfen“, die Fragekarte „Fallstudie … · Frage x von y“. In der **Prüfungssimulation** liegt die Fallstudie zufällig vor oder nach den Einzelfragen; jeder Abschnitt endet mit seiner eigenen Überprüfungsseite und „Abschnitt abschließen – kein Zurück“, danach ist der Abschnitt gesperrt (auch nach Neuladen, `closedSections` im Sitzungs-Snapshot). Eine Ja/Nein-Serie am Abschnittsende springt nicht mehr in den nächsten Abschnitt. Lernmodus und Schwächen-Training: Fallstudie als Block nach den Einzelfragen, frei navigierbar. Die Fallstudien-Zeit zählt jetzt auch für Fallstudienfragen, deren Form nicht `fallstudie` ist.
- **Fortgesetzte Sitzungen ordnen Fallstudien nach (#423):** Eine vor #403 gespeicherte Sitzung (oder eine mit nachträglich verknüpften Fallstudienfragen) wird beim Fortsetzen in Fallstudien-Blöcke geordnet; die aktuelle Frage, Antworten und Markierungen bleiben. Sitzungen mit bereits abgeschlossenen Abschnitten werden nicht umgeordnet.
- **Tests:** `tests/fallstudien_abschnitte.test.mjs` (11 synthetische Tests).

### Behoben
- **Claude wachte nach einem Ordnerwechsel nicht mehr auf (#308):** Claude Code verwirft die Beobachtung von `wake.json`, sobald ein Shell-Befehl das Verzeichnis wechselt. `claude_hook.py` meldet sie jetzt auch bei `CwdChanged` neu an. Dafür muss das Ereignis `CwdChanged` in den Claude-Einstellungen eingetragen sein (siehe README).
- **Punktabzug bei Mehrfachauswahl entfernt, Auswahl begrenzt:** Jede richtige Auswahl zählt einen Punkt; falsche Zusatzauswahl zieht keinen Punkt mehr ab. Damit „alles ankreuzen“ trotzdem nicht die volle Punktzahl bringt, ist die Zahl der Ankreuzungen jetzt auf die geforderte Anzahl begrenzt (wie im Testcenter, „Wählen Sie zwei“). Der Hinweistext unter den Optionen nennt nur noch die Formulierung der Prüfung; der selbst erfundene Zusatz „falsche Zusatzauswahl mindert die Punktzahl“ ist entfernt. Tests: `tests/scoring.test.mjs` angepasst und um den Fall „zwei richtig, einer falsch“ erweitert.
- **Aufblitzende Konsolenfenster beim Senden behoben:** Der Hermes-Auftrag wurde mit `DETACHED_PROCESS | CREATE_NO_WINDOW` gestartet. `DETACHED_PROCESS` hebt `CREATE_NO_WINDOW` auf, deshalb öffnete Windows für das Konsolenprogramm jedes Mal ein sichtbares Fenster. Jetzt wird nur `CREATE_NO_WINDOW` (plus eigene Prozessgruppe) gesetzt; das Kind bekommt eine versteckte Konsole. Tests: `tests/py/test_chat_bruecke.py` (10 grün).
- **„Frage an KI“ meldete fälschlich einen fehlenden Python-Interpreter:** Die Brücke wurde mit dem Arbeitsordner `../master-schalter` gestartet. Existiert der Ordner nicht, scheitert der Start mit `ENOENT`, was als „Interpreter nicht gefunden“ angezeigt wurde. Der Arbeitsordner fällt jetzt auf den Projektordner zurück, und die Meldung prüft zusätzlich, ob der Interpreter wirklich fehlt.
- **„Frage an KI“ sperrte dauerhaft:** Nach einer nicht bestätigten Zustellung blieb der Knopf bis zum Serverneustart gesperrt. Eine erfolgreiche Zustellung hebt die Sperre jetzt selbst auf; zusätzlich gibt es `POST /api/an-chat/freigeben`, das die Oberfläche beim Schließen der Fehlermeldung aufruft (nur vom lokalen Origin). Tests: `tests/an_chat_freigabe.test.mjs`.

### Verbessert
- **Zustellung läuft als Auftrag:** Die Brücke ruft OrbitDesk im Auftragsmodus auf (`senden(..., hintergrund=True)`, neue CLI `masterwechsel nachricht`). Hermes wird dadurch abgekoppelt gestartet und meldet sofort `eingereiht`, statt nach 60 Sekunden in einen Timeout zu laufen. Ältere OrbitDesk-Fassungen ohne diesen Parameter werden weiterhin synchron bedient.
- **Legacy-Fallstudien aus Hermes-v2:** Nummerierte Fallstudienblöcke werden beim Neuimport und beim Lesen älterer lokaler Cache-Dateien im Arbeitsspeicher in die drei vorhandenen Tabs aufgeteilt. Die Frage beginnt ab der eigenständigen Hotspot-Frage; unklare oder widersprüchliche Gruppen bleiben unberührt, der Cache wird beim Lesen nicht zurückgeschrieben.
- **Sichere Fallstudien-Überschriften:** `#`, `##` und `###` werden im bestehenden Panel als Überschriften dargestellt; Code-Fences, `####` und Hash-Zeilen ohne folgenden Abstand bleiben wörtlicher Text. Exakte alte Standardanweisungen werden an die Aufgabenform angepasst; individuelle und bereits gepatchte Texte bleiben erhalten.

## [1.1.0] — 2026-12-08 (#263)

### Neu
- **Fallstudienkontext aus Hermes-v2-Paketen:** `fallstudien`/`case_studies` und die Verknüpfung über `fallstudieId` werden normalisiert, im lokalen Paket-Store mitgeführt und in der Fragekarte angezeigt.
- **Lokale KI-Agenten-API (`server.mjs`):** Live-Synchronisation der aktuell angezeigten Frage über `POST /api/current` sowie Abruf für beliebige KI-Agenten (Antigravity, Claude Code, Codex, Hermes) per `GET /api/current` (JSON), `GET /api/current.md` (Markdown) und `GET /api/status`. Im Prüfungsmodus werden Lösungen bis zur Auflösung automatisch ausgeblendet. Button *„KI-Agent-Kontext kopieren“* im Lernmodus.
- **Lokaler Paket-Store außerhalb von Git (`src/server/pack-store.mjs`, `src/domain/hermes-v2.js`):** Import lokaler Hermes-v2-Ordner (`fragen_paket.json` + `images/` + SHA-256-Prüfung gegen `uebergabe.json`) unter `~/.examtrainer/packs/`, Bild-Auslieferung mit Traversal-/Symlink-Schutz (`/api/packs/:id/assets/*`) sowie vollständiges Löschen einzelner Pakete (`DELETE /api/packs/:id` und v1-Löschung).
- **Portfolio-Auswahl & Selbsttest-Form:** Auf der Startseite und unter *Hermes & Daten* lassen sich einzelne Pakete gezielt für das Training aktivieren/deaktivieren; Hotspot-/DragDrop-/Ranking-Aufgaben mit Lösungsbild laufen im Selbsttest-Modus (`selbsttest`) mit *Gewusst*/*Nicht gewusst*-Bewertung.
- **Sitzungs-Persistenz & Reihenfolge-Auswahl:** Laufende Sitzungen (Lernmodus, Schwächen-Training, Prüfungssimulation) werden pro Profil automatisch gespeichert, beim Navigieren/Kurswechsel/Reload pausiert und lassen sich über die Startseite nahtlos fortsetzen. Lernmodus und Simulation unterstützen *Sammlung*, *Zufällig (Random)* und *Ungeübte zuerst* sowie wählbare Fragenanzahl im Lernmodus.
- **Skill `examtrainer-tutor`:** Vorlage unter `docs/skills/examtrainer-tutor/SKILL.md` für werkzeugübergreifende Abfrage der lokalen KI-Agenten-API.
- **Tests:** `tests/hermes_v2_and_api.test.mjs` sowie Reihenfolge- und Sitzungs-Persistenztests ergänzt (`npm test`: 36 Tests grün).

## [1.0.1] — 2026-12-07 (#263, Korrekturen nach Gegenprüfung)

### Oberfläche
- Fragekarten im Lernmodus, Schwächen-Training und in der Simulation beginnen direkt mit der Fallstudie bzw. dem Fragetext; redundante Themen-, Teilziel-, ID- und Schwierigkeitszeilen sowie der Inline-Sprachknopf entfallen. Der DE/EN-Hauptschalter bleibt erhalten.
- Ehrliche Kennzeichnung: Aufgaben heißen jetzt „KI-erstellt“ statt „Eigenformulierung“ (Badge, Startseite, Fußzeile, Profiltext). Neuer Herkunftswert `ki-erstellt` in Schema, Starterpaket und Beispielpaket; der Altwert `eigenformulierung` wird weiter importiert.
- Seite „Hermes & Daten“: Die drei Hinweiskarten (Quellen, Gegenprüfung, Rückkanal) sind entfernt; die Importregeln stehen weiter in `docs/hermes-schnittstelle.md` und gelten unverändert.

### Behoben (Sicherheit)
- Backup-Import und Laden des Lernstands (`normalizeState`) prüfen importierte Fragen und Fallstudien mit derselben Schemaprüfung wie der Fragenpaket-Import (`filterValidImportedContent` in `src/domain/schema.js`); ungültige Einträge (z. B. `javascript:`-Quellen-URLs) werden verworfen. Lernläufe, Simulationsläufe, Fehlermuster-Zähler, eigene Bereiche, Paket-Metadaten und Meldungen werden auf Felder und Typen normalisiert (Zahlen über `Number`, Texte als String).
- Oberfläche (`src/ui/render.js`): Quellenlinks nur mit `https://` (`safeUrl`, sonst `#`); Zahlenfelder (Läufe, Fehlermuster-Zähler, Simulationswerte) werden vor dem Einsetzen in Zahlen gewandelt.
- `server.mjs`: Symlinks/Junctions, die aus dem Projektordner herausführen, liefern 403 (`fs.realpath`-Prüfung); Status 200 wird erst gesendet, wenn die Datei geöffnet ist.

### Robustheit
- Oberfläche fällt bei fehlender Frage, fehlenden Sitzungsfeldern (`revealed`, `flagged`, `orderLayouts`), fehlenden `trainerNotes`/`flaggedForHermes` oder unbekanntem aktivem Profil auf sichere Standardwerte zurück statt abzustürzen.

### Offen
- Das gemeldete Einfrieren beim Klick auf „Lernmodus starten“ in Chrome ließ sich nicht reproduzieren (Node und eingebetteter Browser: Klick, alle 22 Fragen mit Auflösen/Weiter in je unter 60 ms). Keine Änderung dazu; Ursache ungeklärt.

### Tests
- Neu: `tests/haertung.test.mjs` (7 Tests: Backup-Import, Normalisierung, `safeUrl`, Render-Sicherheit, Render-Robustheit, Symlink-Schutz).

## [1.0.0] — 2026-12-07 (#263)

### Neu
- Eigenständige, lokale, responsive Browser-Web-App (`index.html`, `manifest.webmanifest`, `server.mjs`, `start.bat`) ohne Backend- oder externe Paketabhängigkeit.
- Zertifizierungsprofile `AI-103` (aktiv) sowie `AI-200` und `AI-300` (leere, importierbare Profile ohne gefälschte Beispielwerte), strikt profilisoliert in `localStorage`.
- Formales JSON-Fragenpaket-Schema (`schema/fragenpaket.schema.json`) und dokumentierte lokale Hermes-Schnittstelle (`docs/hermes-schnittstelle.md`) inkl. atomarer Importvalidierung, Duplikat-Schutz, Quellenpflicht (`learn.microsoft.com` / `docs.microsoft.com` / `azure.microsoft.com`) und Herkunftsprüfung (`eigenformulierung`).
- Vollständige Bewertungs- und UI-Unterstützung für alle 8 Aufgabenformen (`einzel`, `mehrfach` mit Teil-Treffer-Erkennung, `raster`, `serie` mit Rücknavigationssperre, `dropdown`, `zuordnung` per Drag & Drop und Smartphone-Tippen, `reihenfolge` mit Kipppunkt-Erkennung, `fallstudie` mit 3 Reitern und eigener Zeitmessung).
- Vier Übungsmodi: Prüfungssimulation (Countdown-Timer mit automatischem Abschluss und Eingabesperre, Überprüfungsseite, Microsoft-Learn-Nachschlagezeit), Lernmodus (sofortige Auflösung, Signalwörter, Anforderung → Option, Köder-Erklärungen, Merksatz, Frage melden), Schwächen-Training (bevorzugt neue Varianten derselben Kompetenz) und Trainer-Stufe.
- Auswertung mit getrennter Erfassung von Lernmodus und Prüfungssimulation, ausdrücklich als nicht offiziell gekennzeichneter 0–1.000-Näherung, Trennung neuer vs. wiederholter Fragen für die Prüfungsreife sowie lokalem JSON-Backup und Hermes-Rückkanal-Export.
- Eigenständig formuliertes, zweisprachiges (DE/EN) AI-103-Starterpaket über alle 5 offiziellen AI-103-Prüfungsbereiche und alle 8 Aufgabenformen.
- Automatisierte Testsuite (`npm test` / `node --test`, 21 Tests) und GitHub-Actions-Workflow (`.github/workflows/examtrainer.yml`).
