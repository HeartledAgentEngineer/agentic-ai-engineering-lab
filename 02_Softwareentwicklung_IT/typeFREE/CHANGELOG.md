# Änderungsprotokoll — typeFREE

Dieses Protokoll hält fest, was sich an typeFREE geändert hat, und ordnet jede
Änderung ihrem Beleg (Pull Request oder Commit) zu. Ein Versions-Tag
`typefree-vX.Y.Z` löst einen Release-Entwurf aus; bis zum ersten solchen Tag steht
alles unter „Unveröffentlicht". Aufbau nach „Keep a Changelog".

## [Unveröffentlicht]

- #617: Die Tests der 30-Sekunden-Grenze tolerieren eine Nanosekunde Rundungsrest. Eine zweite simulierte Uhrzeit hält den früheren Fehler aus #147 erkennbar.

Änderungen ab dem 01.11.2026.

### Hinzugefügt

- Die Tests laufen jetzt bei jedem Push und Pull Request; ein Tag `typefree-vX.Y.Z` legt automatisch einen Release-Entwurf an. (7a00adab)
- Fällt das Hauptmodell der Transkription dreimal in Folge aus, erscheint einmalig ein Windows-Hinweis. (#441)
- Ein Sammel-Check „typeFREE ok" bündelt Tests, Testbericht und einen Wächter gegen liegengebliebene Dateien. (#130)

### Geändert

- Die Textglättung nutzt vorn jetzt `deepseek/deepseek-v4.1-flash-1214` (gemessen 28.12.2026 an 4 erfundenen Rohtexten × 2 Runden mit ZDR an und Reasoning aus: Median 0,52 s statt 0,58 s, warm 0,49 s statt 0,52 s, 8/8 zeichengleich sauber); ZDR-Pflicht und Ausweichmodelle unverändert. (#710)
- Die Transkription läuft über `mai-transcribe-2.5` (Ausweich Whisper turbo), weil OpenRouter `mai-transcribe-1.5` abgeschaltet hat; 0,10 $/h statt 0,36 $/h. (#441)
- Das Referenzaudio `de_referenz.wav` liegt nicht mehr im Repo. Es wird nach der Anleitung im README lokal erzeugt und von `.gitignore` ausgeschlossen. (#335)
- Die Textglättung läuft über eine Modellkette aus drei Herstellern (`deepseek/deepseek-v4.1-flash` vorn); jede Anfrage fordert ZDR an. (eab52991)
- Testbetrieb stabilisiert: fester Testpfad in `pytest.ini`, `tiktoken` als Testabhängigkeit, und der Zweitanfrage-Test zahlt die Kaltstartkosten vor der Zeitmessung. (194ca802, 078eef55, 3dddd2be)

### Behoben

- Wurde die Taste während „neu verbinden“ losgelassen, blieb eine zweite Mikrofon-Verbindung offen: Jede Tonpassage kam danach doppelt an, und typeFREE konnte abstürzen. Jetzt gibt es höchstens eine Verbindung, und eine, die nicht anhält, wird nicht freigegeben. (#442)
- Die Restzeit der Zweitanfrage wird aus der verstrichenen Zeit berechnet und liegt dadurch nie über der Höchstdauer. (#239)
- Abhängigkeiten korrigiert: `httpx` und `certifi` in `requirements` aufgenommen, `openai` auf `<3` begrenzt. (a6483d68)

### Sicherheit

- Liegengebliebene Logdatei entfernt, `.gitignore` und technische Pfade neutralisiert. (#211)

## Entwicklung vor November 2026

### Oktober 2026

- Live-Diktat fertiggestellt: Der Text erscheint blockweise schon während des Sprechens, wird vor dem Tippen geglättet und Zeichen für Zeichen eingefügt (kein Ruckeln); nichts wird mehr nachträglich ersetzt. (13eacbef, 0ae7e093, 9eb3f439, a79bf895, 703d78c0)
- Live-Tempo und -Stabilität: Vorwärmung des ersten Modells, kein Punkt mitten im Satz an Blockgrenzen, leere Antwort bedeutet Stille statt Ausweichen. (081491fc, db042c99, 989f769b, 0920b770)
- Tray-Schalter „Ausgabe": Wahl zwischen „alles auf einmal" und „live satzweise". (148f5d5e)
- Umschalt-Modus (Hotkey einmal tippen zum Starten und Beenden), Ä-Sperre gegen einlaufende Hotkey-Zeichen und ein Fix, damit Strg+V nicht als Strg+Alt+V ankommt. (950e8b34, 3e925ca4, 0d32972a, a13cd3db)
- Zweitanfrage bei hängender Transkription, später mit harter Gesamtfrist. (d2014c81, 17c202ba)
- Vier Blitztext-Scheiben: Halluzinationsfilter mit Mindestdauer, geschützte Zwischenablage mit Wiederherstellung, feste Ersetzungen aus `ersetzungen.txt` und automatische Absätze bei langen Diktaten. (b2b734da, 996a7b37, a72fcda3, f4252658)
- Ton aus beim Diktat: Das Wiedergabegerät wird beim Aufnahmestart stummgeschaltet; nach der Aufnahme wird der vorherige Tonzustand wiederhergestellt. (39726f2a)
- Betrieb und Build: Transkriptionskette umgebaut (`whisper-large-v3-turbo` kurzzeitig vorn, dann zurück auf `mai-transcribe-1.5` → `turbo`), Glättung zwischenzeitlich auf `gemini-2.5-flash-lite`, Version und Commit in jeder EXE, App-Name im OpenRouter-Dashboard, und die eigene `.env` schlägt die Benutzer-Umgebungsvariable. (85b072b8, da30e700, 05be9026, 37d26ca6, 87373abb, 078883b1)

### September 2026

- Drei wählbare Transkriptionswege (`eu`/`beste`/`schnell`), im Tray und in der `config.json` umschaltbar, mit Messstand je Weg. (290db9a8, dc158a09, 5141d0a4)
- Regelweg nur noch über OpenRouter, `mai-transcribe-1.5` als bestes ZDR-Modell; lange Diktate werden nicht mehr rot. (8c4b6617)
- Live-Modus Grundgerüst: Happen werden an Sprechpausen als reine Funktionen geschnitten (Schritt 1 und 2). (75656cae, 575cd51b)
- Kein Diktat mehr verlieren: Die Aufnahme bleibt im Arbeitsspeicher, das Tray bietet „Letztes Diktat erneut versuchen". (c023da26)
- Pegel im Log und messbare Wortfehlerquote statt Vermutung. (553ef7f8)
- Glättung hält Anrede und Sprechakt fest; Fachvokabular für Denglisch und Azure-Begriffe. (12c0c447, 6d3b3c72)
- Kostenzählung anbietergenau; Drosselung und Prompt-Rückgabe dürfen kein Diktat kosten. (656407df, 077e4d9c)
- Der Filter lief wieder (war zuvor tot) und die Transkription wurde rund 5× schneller; das Update-Skript startet die Anlage zuverlässig neu. (332d04ce, cd6c5995)

### August 2026

- Installer-Paket mit Deinstallation und Admin-Autostart, dazu Ergänzungen zum Datenschutz (DSGVO). (a41a7296, b3041c2a)
- EXE-Build mit schlanker Spec und Admin-Manifest; die EXE wird fensterlos gebaut (`console=False`). (81d301ff, 651a8892)
- Glättung auf Gemini 2.5 Flash umgestellt. (7420311e)
- Workspace aufgeräumt: obsolete Zwischendateien gelöscht, READMEs aktualisiert. (0096e9f4, 105e54bf, 66b4bf28)
- Skill grillAnAgent eingeführt (Kritiker vor dem Bauen) und überholte Planungsdateien entfernt. (a50dde33)
- Win+H gegenüber typeFREE abgewogen („Warum nicht Win+H") und der Schnellstart neu geordnet, samt Sonderzeichen-Fix. (b3041c2a, 651a8892)

### Juli 2026

- Grundgerüst typeFREE angelegt: Hotkey, Aufnahme im RAM, Transkription und Glättung in einer Datei (`typefree.py`). (36df4c6a)
- Durchgang 1 „Stabilität und Mikrofon": Logging, Mikrofon-Handling, 53 Prüfungen. (4296db4b)
- Kostenrechnung: Whisper-Kosten mitrechnen und im Tray anzeigen. (0f87ff5e)
- Phase 7 (Refactor) nachgeholt, 67 Prüfungen grün. (295499cd)
- Slice „Immer einsatzbereit" (Phase 2) ausgerichtet; Geschwindigkeit und Sprachmischung als nächsten Slice vorgemerkt. (7d73c0d0, 52749ca3)
