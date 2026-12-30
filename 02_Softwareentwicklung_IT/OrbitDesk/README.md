# OrbitDesk – Steuerzentrale

OrbitDesk ist die verlässliche Steuerzentrale für mehrere parallele Coding-Projekte in der Windows-Taskleiste und auf dem Desktop. Sie verwaltet Multi-Agenten-Workflows über **Antigravity**, **Codex**, **Claude Code** und **Hermes** hinweg:
- **Cockpit & Orbi Sprachsteuerung (Ebene 1):** 4-Queue Voll-Duplex Voice Engine mit Orbi (vormals Jarvis, voll abwärtskompatibel, unter Nutzung der MAI-Voice-2-Flash Klaus-Stimme `de-DE-Klaus:MAI-Voice-2` via OpenRouter) und Fast-Brain (`deepseek/deepseek-v4.1-flash-1214` via SSE-Streaming inkl. `EVERLAST_SPEECH_STYLE`, Live-Cockpit-Kontext und deaktiviertem Reasoning für sofortige Antworten). Bietet fensterlose Hintergrundausführung (`CREATE_NO_WINDOW`), Mikrofon-Aufnahme über `sd.RawInputStream` (Zero-Dependency), Zero-CPU VAD mit adaptivem Ruhepegel (siehe „Orbi Sprachfluss (v0.7.1)“), Live-Pegelanzeige (VU-Meter 0–100 % in der GUI), sofortiges lokales Barge-In (< 10 ms Unterbrechung) mit Puffer-Übernahme, zahlenfestes Satz-Chunking und Anti-Deadlock-Absicherung.
- **Orbi-Brain (`orbi_brain.py`, `orbi_harness.py`):** Im Modus `auto` nimmt Orbi das erste freie Programm in der Reihenfolge Claude, Codex, Antigravity, Hermes. Die ersten drei laufen als offener Prozess über die Abo-Anmeldung, Schlüsselvariablen werden aus ihrer Umgebung entfernt; Hermes läuft über OpenRouter mit `data_collection: deny`. Die frühere Einstellung `gemini_fast` gilt weiter: Sie nutzt das kostenlose Kontingent der Gemini-API (`GEMINI_API_KEY`). Bei einem `429` (Tages- oder Minutenlimit) oder `402` (Prepay-Guthaben leer) wechselt derselbe Aufruf sofort auf die nächste Route, ohne `OPENAI_API_KEY` ist das OpenRouter mit `data_collection: deny`. Die Sperre liegt in `orbi_gemini_sperre.json` im Datenordner: beim Tageslimit bis Mitternacht Pacific Time (dann setzt Google die Tageslimits zurück), beim Minutenlimit für Googles `retryDelay` bzw. 60 s. Die Antigravity-Abo-Anzeige ist ein anderes Kontingent und spielt für `gemini_fast` keine Rolle. Das Free Tier kennt laut Google kein Monatslimit, nur Minuten- und Tageslimits.
- **Orbi Live-Aktivitätswächter & Chat-Inspektion:** Sekundengenaue Erkennung, welche Agenten (`Antigravity`, `Hermes`, `Codex`, `Claude Code`) gerade im Moment aktiv rechnen oder Befehle ausführen (*„Wer rechnet gerade?“*) und präzise Inhaltszusammenfassung der aktuellen Chats (*„Inhalt dieses Chats“*).
- **Atomare Themen-Umbenennung (15 Speicherbereiche):** Vollständige, rückstandslose Umbenennung von Projekten und Themen (*„Benenne das Thema master-schalter auf orbitdesk um“*) über `paare.json`, `themenmodi.json`, `ziele/`, `projekte.json`, `zuordnung.json`, `arbeitsweise.json`, `pruefer.json`, `wartet/`, `kosten/`, `matrix-konfiguration.json`, `alle-vorher.json`, `auftraege/`, `postfach/`, offene Vorgänge und Übergabe-Dateien inkl. Audit-Trail in `protokoll.jsonl`.
- **Autonome Themen-Delegation & Hermes-Schutzschalter:** Orbi legt bei großen Aufgaben autonom neue Themen an und wählt den besten freien Master nach Kaskade (Claude vor Codex vor Antigravity mit Modellrotation `gemini-3.8-flash`). Sind alle 3 Primär-Harnesse an der 95%-Schwelle, stoppt Orbi und fragt Sebastian ausdrücklich (Human-in-the-Loop; Hermes wird nie ohne Okay Master).
- **Multi-Monitor-Cockpit & Windows Terminal Kachelung:** Win32-Erkennung von Monitor 1 ($1536 \times 864$) und Monitor 2 ($2048 \times 1152$), gezieltes Holen von Fenstern (Antigravity, Hermes, ChatGPT, Claude) in den Vordergrund (`fenster_nach_vorne`) und Kacheln von bis zu 4 Quadranten via `wt.exe` mit automatischem Session-Resume (`agy --conversation`, `hermes --resume`, `claude --resume`, `codex resume`).
- **Limit-Auskunft:** Kennt die Reset-Uhrzeiten aller Kontingente (Claude, Codex, Antigravity), berechnet verbleibende Restzeiten per Sprache (*„Wann ist das Limit wieder frei?“*) und nennt sie bei den Kontingenten im Hauptfenster. Soll ein Projekt auf sein Programm warten, übernimmt das „Weiter, sobald frei“ (#279): nur auf Klick und nach frischer Frei-Messung.
- **Multi-Harness-Synchronisation („Sammel der Stände“):** Ein-Klick-Button `[ 🔄 Stände synchronisieren ]` und Jarvis-Sprachbefehl (*„Synchronisiere alle Stände“*), der Quoten, Git-Stände (Branch, HEAD, uncommitted), Themen-Rollen und neu erkannte Chats über Codex, Claude, Antigravity und Hermes live aggregiert.
- **Vollständige Themen-Entfernung:** Dialog `[ 🗑 Thema löschen … ]` und Jarvis-Sprachbefehl (*„Lösche Thema <name>“*), der Themen rückstandslos und atomar aus `paare.json`, `profile.json`, Besitzdatei (`.master`) und Goals entfernt.
- **Versionierte Goals pro Thema (vCAS):** Jedes Coding-Projekt besitzt ein versioniertes `Goal` mit Abnahmekriterien, Entscheidungsjournal, offenem Fortschritt, Löschfunktion (`[ 🗑 Goal löschen ]`) und direktem Editor aus der Thementabelle sowie per Sprachbefehl.
- **Google Antigravity & Gemini Quotenüberwachung (#141):** Liest echte Kontingente (`remainingFraction`, `resetTime`) ausschließlich lesend über `127.0.0.1` vom laufenden Antigravity-Language-Server (`GetUserStatus`, entdeckt via `ANTIGRAVITY_LS_ADDRESS`/`agy-server.json`/`hub_*.json`). Läuft kein Server, zeigt OrbitDesk ehrlich „unbekannt“ sowie ggf. den letzten echten Messwert mit Zeitstempel — ohne Schätzformel und ohne Ersatzwerte; CSRF-Token und Kontodaten werden nie gespeichert oder protokolliert.
- **Harness-Chat-Erkennung & -Übernahme:** Findet neue Sitzungen autonom über alle 4 Harnesses (Antigravity SQLite, Codex JSON, Claude Code Sessions, Hermes SQLite `state.db`) und übernimmt sie mit einem Klick oder Sprachbefehl verbindlich in `paare.json`, `modi.json` und `ziele.py`.
- **Kostenmanagement, Budgets & Limits vereint:** Zentrale Dialog-Überwachung für Kontingente aller 4 Plattformen und Inferenzkosten für Azure Foundry (`gpt-6-luna`) und OpenRouter (`deepseek-v4.1-flash-1214`) mit Delegations-Schutzschalter (> 15k Tokens).
- **Entscheidungskarten-Speicher, sichere CLI & MCP-Tools (M3a/M3b):** `entscheidungen.py` speichert offene und entschiedene Karten (`Was`, `Warum`, `Unverändert`, `Risiko`, `Vorschlag`) atomar unter `zustand.sperre()` in `<daten_ordner>/entscheidungen.json` — ohne Chat-Kennungen, mit gehashtem 256-Bit-Abruf-Token, Geheimnis-Filter, strenger GitHub-Link-Whitelist (`https://github.com/...`) und fail-closed Sensibilitätssperre. Über `masterwechsel entscheidung liste|einreichen|antworten|spaeter` lassen sich Karten abfragen und einreichen (`antworten`/`spaeter` erfordern interaktives TTY + Bestätigung). Externe Agenten nutzen die beiden MCP-Tools `orbitdesk_entscheidung_einreichen` (immer `erlaube_sensibel=False`) und `orbitdesk_entscheidung_status` (per einmaligem `abruf_token`; ein `antworten`-Tool gibt es im MCP ausdrücklich nicht).
- **Einheitliches Herkunfts-Präfix & Hop-Kette bei Chat-Delegationen (#324):** `chat_nachricht.py` versieht Delegationen über alle 4 Harnesses mit `:<Quelle>` (`:OrbitDesk`, `:Übergabe`, `:ExamTrainer`), gekürzter 4-Zeichen-ID, Ziel-Harness, Zeitstempel und einer lückenlos weitergereichten Sprungkette (`Kette: ExamTrainer → Codex → Antigravity`), ohne sensible Inhalte oder Tokens zu schreiben. `agy_senden.nachricht_senden` nutzt bei `als_user=True` den offiziellen `--as-user`-Parameter von `language_server.exe agentapi send-message` (offiziell auf Sidecars beschränkt) mit automatischem Fallback auf die Standard-Zustellung sowie sichtbarer Herkunfts-Spiegelung in der Antwort-Kopfzeile.
- **Orbi Sprach-Sortierer, Multi-Harness-Verteiler & MCP-/HTTP-Brücke (M5a/M5b):** `orbi_sortierer.py` zerlegt freie gemischte Sprachansagen (max. 4000 Zeichen, max. 10 Vorschläge) streng validiert in `goal_setzen`, `auftrag_an_chat` oder `unklar`, legt Vorschläge über `als_entscheidungskarten` ins Decision Deck (Desktop & Handy) und führt Goals (`ziele.py`) bzw. Zielchat-Aufträge (`chat_nachricht.senden`) ausschließlich nach ausdrücklicher Bestätigung (`bestaetigt=True`) aus; sensible Themen bleiben hart auf Hermes begrenzt. Über MCP (`orbitdesk_ansage_sortieren`) und HTTP (`POST /api/ansage/sortieren`) können Orbi oder der Personal AI Agent Ansagen direkt ins Decision Deck sortieren (rein einreichend, ohne Bestätigungs-Bypass).
- **Lokaler geschützter Mobile-/Web-Server & Touch-Wisch-UI (M4a/M4b):** `masterwechsel web [--host 127.0.0.1] [--port 8765] [--token-anzeigen]` startet `mobile_server.py` + `mobile_ui.py` (nur Loopback oder privates VPN wie Tailscale, nie `0.0.0.0`, kein Dateisystem-Serving, 256-Bit-Bearer-Token, `Host`-/`Origin`-Schutz, CSP `script-src 'self'`, null externe CDNs, sensible Themen strikt ausgeblendet). Im Browser am PC oder Handy bietet die Web-App zwei Tabs (**Karten (N)** & **Übersicht**) mit echtem Touch-/Pointer-Wischen (`✓ JA` rechts, `✗ NEIN` links, `✎ ANDERS` hoch, `⏭ SPÄTER` runter), Tap-Knöpfen und Tastenkürzeln (`J/N/A/S`). Für die kommende Web-Leitwarte (#383) liefert `/api/board` (Bearer-Token) Themen, Worktrees, offene PRs/Issues und die Harness-Wechsel je Thema in einem Datensatz (`leitwarte_daten.py`); sensible Projekte nur als Anzahl. `/leitwarte` zeigt das als Hangar-Ansicht (siehe „Hangar-Ansicht“ oben; bis v0.9.1 ein 3D-Kosmos) mit Orbi-Bordcomputer rechts (`/api/orbi/frage`). MCP-Clients (z. B. der Personal AI Agent am Handy über Tailscale) erreichen denselben Stand über `POST /api/mcp` mit Bearer-Token; über HTTP gibt es nur Lese-Werkzeuge, Orbi und `orbitdesk_auftrag_starten` (Issue des Boards an einen Harness; Aufträge immer erst nach „ja“ über `orbitdesk_orbi`). Orbi meldet sich außerdem von selbst (#421): Limit, fehlende Claude-Messung, wartende Chats und offene PRs erscheinen alle 60 s als gelb markierte Blasen, der 💬-Knopf zählt Ungelesenes; am Handy liefert `orbitdesk_hinweise` dasselbe. Er zeigt je Antwort den Weg und die Werkzeugschritte, der Reiter „Log“ die letzten Orbi-Traces aller Wege (`/api/orbi/verlauf`). Sagst du Orbi „lass orbitdesk die Tests laufen“, ohne einen Harness zu nennen, gibt er den Auftrag an den Harness mit freier Kapazität (`auftrag_delegieren`, #420): Master zuerst, dann die Kaskadenkette, nur mit frischer Messung und gebundenem Chat; „wohin ginge ein Auftrag zu X?“ fragt das nur ab. Er zeigt je Antwort den Weg und die Werkzeugschritte, der Reiter „Log“ die letzten Orbi-Traces aller Wege (`/api/orbi/verlauf`).
  Die geschützte Statusroute verwendet dieselbe Aufnahme wie die Einstellungen im Hauptfenster. Sie liefert technische Themenaktivitäten und Kontingente an die Webansicht und die PC-Brücke des Personal AI Agent. Geschützte Themen werden nur gezählt.
- **Hermes Web & Context-Tank:** Schneller Absprung und Überwachung des Hermes Web-Frontends (`http://127.0.0.1:8080/hermes_status.html`).

- **Idee per Orbi anlegen (#392):** „Mir ist zu OrbitDesk etwas eingefallen: …“ oder „neue Aufgabe für typeFREE: …“, am
  Telefon oder im Textfeld. Orbi liest den Entwurf vor und legt die Aufgabe erst nach „ja“ öffentlich auf GitHub an, mit
  Projekt-Label und nächster Version. Es zählt das Projekt, das du nennst, auch ohne eigenen Chat. Fehlt auf GitHub das
  Projekt-Label, sagt Orbi das schon vor der Rückfrage. Persönliche Daten und sensible Projekte lehnt Orbi ab
  (`issue_anlegen.py`).
- **Neues Issue ohne Warten (#857):** „Neues Issue für OrbitDesk: …“ oder „… Leg dafür ein Issue an“ erkennt Orbi ohne Sprachmodell
  (`orbi_wunsch.py`) und zeigt sofort Projekt und Titel. Eine lange Fehlermeldung mit genau einem Projektnamen gilt als Beschreibung.
  Label und ähnliche Issues prüft Orbi nebenher und ergänzt den Vorschlag. „Ja“ wird sofort beantwortet, angelegt wird im
  Hintergrund (`orbi_auftrag.py`), und das Ergebnis steht als Zeile im Orbi-Chat. „Neues ansagen“ liest sie vor. Vor dem Senden steht der
  Auftrag in `orbi-auftraege.sqlite`, deshalb entsteht auch bei doppeltem „Ja“ oder Neustart nur ein Issue. Antwortet GitHub nicht, sucht
  Orbi das Issue an einer unsichtbaren Kennung und sendet nie ein zweites Mal. Vom Handy-Agenten aus wartet die Antwort weiter auf das
  Ergebnis. Dauern stehen als `issue_vorschlag`, `issue_suche`, `issue_bestaetigt`, `issue_angelegt` und `issue_gescheitert` in `orbi.log`.
- **Auftrag starten:** Links unter „Was noch kommt“ hat jedes Projekt genau einen Start. Dort steht die nächste Aufgabe, du
  wählst ein Programm (oder automatisch nach Kapazität) und tippst „🚀 Starten“. Orbi sagt an, was passiert, und startet erst nach
  „✅ Ja, starten“: Das Programm wird zuständig und sein Chat geweckt. Gibt es noch keinen, legt OrbitDesk ihn an. Eine andere Aufgabe
  ziehst du nach oben. „↻ Auto“ in der Titelzeile startet die oberste Aufgabe von allein, nach jedem Merge und wenn das Projekt ruht, „Kanban“ öffnet das Projekt
- **Live-Anruf in OrbitDesk Web:** „📞 Anruf“ im Orbi-Bordcomputer schaltet den Sprachanruf über Mikrofon und Lautsprecher des PCs (Telefonmodus: Orbi hört sich nicht selbst); Zustand und gesprochene Sätze erscheinen im Chat. Die Route `/api/orbi/anruf` antwortet nur dem PC selbst.
- **Hangar-Ansicht:** OrbitDesk Web zeigt oben den Orbit mit einem Shuttle je Worktree (Farbe = Master-Harness, Bahn je Projekt; PR = am CI-Schild, gemergt = Landedeck, Limit = steht und blinkt rot), unten Mitte die Glasscheibe mit Aufträgen (nach Projekt), Im Flug, Schildcheck (CI-Stand) und Gelandet, oben die Energieleiste mit den Kontingenten, rechts Orbi mit Zeitstempeln und Schnellknöpfen. Der Desktop-Start (`orbitdesk.cmd`) öffnet nur noch diese Oberfläche.
- **Harness-Wechsel sichtbar (#124):** Wechselt ein Thema den Harness, fährt sein Shuttle den Antrieb herunter,
  nimmt die neue Harness-Farbe an und fährt wieder hoch; ein Ticker oben meldet „Batterie leer → Übergabe an …“.
  Triebwerke und Lichter tragen die Farbe des Programms, das arbeitet oder zuletzt daran war, auch beim Warten und im Limit.
  Laufende Übergaben lassen das Shuttle pulsieren.
- **Landereihe (#121, #427):** Weil `main` strikt geschützt ist, landet immer nur ein PR. Entwürfe, Konflikte und fehlende
  Prüfungen oder Freigaben stehen darunter mit dem nächsten Schritt. OrbitDesk führt nie selbst zusammen. Das Pult reiht PRs auf, die landen dürfen
  („🛬 Landereihe: 1. #… darf landen, der zuständige Chat führt zusammen → 2. #… wartet auf Platz 1; danach main nachziehen“), zeigt `LANDEN n` an
  der Karte und stellt die Shuttles hintereinander vor die Landebucht.
- **Commits am Shuttle (#451):** Die Kurzinfo beim Überfahren zeigt die Kurzbeschreibung der Aufgabe, die letzten drei Commits
  mit Uhrzeit und wie viele Dateien seitdem geändert sind. Ein Klick zeigt bis zu 60 Commits der Aufgabe, aufklappbar mit ihren
  Dateien (`/api/commits`). Gelesen wird der Arbeitsordner auf dem PC, ohne GitHub. Sensible Projekte bleiben ausgenommen.
- **Tätigkeit je Shuttle (#120):** Am Shuttle und in Worktree- und Issue-Karte steht, was der
  Chat des Themas gerade tut (🔎 durchsucht Dateien, 🗺 plant, ⌨ schreibt Code, 🧪 testet, ▶ führt Befehl aus,
  🌐 recherchiert, 🤝 delegiert, 📥 wertet aus, ⏸ wartet auf dich). Gelesen wird nur der Werkzeugname am Ende
  des Sitzungsprotokolls, nie Inhalte; sensible Themen erscheinen nicht. Am Shuttle erscheint sie nur, wenn der Chat
  in genau diesem Worktree arbeitet (Abgleich über den Arbeitsordner, der Pfad selbst bleibt auf dem PC).
- **Was fliegt (#369):** Alles Angefangene, das noch nicht gemergt ist: Branch mit offenem Issue, geänderte Dateien, eigene
  Commits. Leere und gemergte Branches fliegen nicht. Links steht nur, was noch kommt.
- **Ein Shuttle je Projekt (#424):** Es fliegt der Auftrag, an dem ein Chat arbeitet, sonst der im Arbeitsordner. Ein Pull
  Request ohne Ordner auf diesem PC (Cloud, Handy) fliegt nur, wenn er in den letzten 12 Stunden geändert wurde und weder
  Entwurf noch Konflikt noch automatisches Update ist. Alle anderen stehen in „In Arbeit“ unter „Wartende Pull Requests“ mit
  Grund und Link. Eine Landung ist zusätzlich zu sehen, bis sie zu Ende ist.
- **Plakette am Shuttle (#343, #369):** Erste Zeile Issue, Projekt und der gerade arbeitende Agent. Darunter die Lage: die
  Tätigkeit, „im Limit“ oder „treibt“ mit dem letzten Chat, jeweils mit Alter. Dann der Pull Request, sobald es ihn gibt,
  und die geänderten Dateien und Commits. Ein gestrichelter Rand heißt: Der letzte Chat arbeitet nicht mehr.
- **Chat erkennen (#444):** Alle 10 Sekunden sieht OrbitDesk am Ende der jüngsten Protokolle von Claude Code und Codex nach,
  in welchen Arbeitsordner ein Chat zuletzt geschrieben hat, und zeigt ihn am Shuttle. Antigravity und Hermes erkennt es so
  nicht. Der Chat ist damit nur sichtbar. Verbunden wird er erst mit „Diesen Chat verbinden …“ in der Karte.
- **Shuttle versetzen (#342, #368):** Klick in die freie Flugfläche setzt das gewählte Schiff genau an diesen Punkt, ohne
  Auswahl fliegt nichts (#423). Mit Finger oder Maus lässt es sich auch greifen und ziehen: Eine Linie
  zeigt das Ziel, nach dem Loslassen fliegt es dorthin und steht am Ende waagerecht (#602). Die Infokarte schließt beim
  Losfliegen; auf ihr führt „Kanban + Chat“ direkt zum Projekt. Seine Flugbahn verschiebt sich parallel mit. Der
  Platz bleibt auch nach dem Neuladen, bis ein Pull Request den Anflug übernimmt. Nach links fliegt es eine waagerechte Kehre
  in die Tiefe und unter den anderen Bahnen zurück, das Dach bleibt oben. Wer wartet, bewegt sich nicht von der Stelle. Eine
  Runde fliegt es nur über „↻ Runde drehen“ in
  seiner Karte. Das ist reine Darstellung und ändert nichts an Git, Chats oder Status.
- **Pultbreite (#348):** Am linken oder rechten Rand ziehen ändert die Breite des ganzen Pults, Doppelklick setzt sie
  zurück. Das Spaltenverhältnis ändern die Trennlinien.
- **GitHub langsam (#357):** Die Leitwarte zeigt dann die zuletzt gelesenen offenen Issues mit „Stand von …“. Die
  Sicherung liegt nur lokal im Datenordner (`leitwarte_gh_*.json`). Starten geht auch
  dann (#367): Der Agent prüft zuerst, was am Issue noch offen ist. Automatische Folgeaufträge warten auf eine frische Liste.
- **Pulthöhe (#352):** Am oberen Griff ziehen. Ganz nach unten gezogen oder mit „Minimieren“ bleiben nur die
  Überschriften, der Hangar ist frei. Das Symbol mit zwei Quadraten setzt Höhe und Breite zurück.
- **Ankunft einer Nachricht (#847):** Bei Claude zählt eine Nachricht erst als angekommen, wenn sie im Protokoll des Chats steht. Fehlt sie dort nach einer Minute,
  stellt OrbitDesk sie erneut zu, insgesamt höchstens dreimal. Danach steht über dem Chat „Nicht angekommen“.
- **DeepSeek-Fassung (#703):** Hermes und Orbi nutzen V4.1 Flash 1214. Zurück geht es ohne neue Version: Umgebungsvariable `ORBITDESK_DEEPSEEK` auf
  `deepseek/deepseek-v4.1-flash-1017` oder `deepseek/deepseek-v4.1-flash` setzen und OrbitDesk neu starten.
- **Orbi versteht den Bezug (#857):** Sagst du „dazu noch“ oder nennst kein Projekt, bezieht Orbi das auf das zuletzt genannte Projekt und die
  zuletzt genannte Aufgabe. Er bekommt dafür deren offene Aufgaben mit und schlägt eine Ergänzung vor, wenn dein Wunsch dieselbe Sache betrifft.
  Aus dem Gespräch gehen dabei nur Projektnamen und Nummern ein, keine sensiblen Projekte. Findet die Suche zu einem neuen Vorschlag etwas
  Ähnliches, steht „Bei <Nummer> ergänzen“ auf der Karte. Schon vor dem „Ja“ zeigt Orbi für jedes neue Issue die Prüfspur und den Platz
  nach festen Prioritäten, Version und Nummer. Fehlen Prüfpunkte, schlägt Orbi ohne weitere Modellanfrage zwei vor, etwa für die Lesbarkeit
  im schmalen Fenster und die Erreichbarkeit der Knöpfe. Nach dem „Ja“ stehen sie als Checkliste im neuen Issue. Sagst du,
  dass es drängt, schlägt Orbi den ersten Platz in der Warteschlange vor. Mehrere Wünsche in einer Nachricht stehen einzeln auf der Karte und
  gehen mit einem „Ja“ los. Einzelne streichst du mit „Weglassen“ oder „ohne das zweite“. Geschrieben wird weiter erst nach „Ja“.
- **Bilder anhängen (#839):** Die Büroklammer bei Orbi und im Projektchat hängt ein Bild an, Einfügen mit Strg+V geht auch. Am Tablet und Handy
  öffnet sie die Bildauswahl. Der Browser verkleinert es auf höchstens 1.600 Pixel und schickt ein PNG ohne Aufnahmeort und andere Zusatzdaten.
  Orbi zeigt es Codex, ersatzweise Claude, über das vorhandene Abo, beantwortet nur die Frage dazu und löscht es danach. Er führt mit einem Bild
  nichts aus. Der Projektchat bekommt den Pfad der Datei; sie liegt im Datenordner dieses PCs und wird nach einem Tag gelöscht. Das geht bei
  Claude Code und Codex, bei Antigravity und Hermes ist der Knopf ausgegraut. Bilder gehen an den Anbieter
  des Programms, also keine privaten Fotos. Darauf weist OrbitDesk je Gerät beim ersten Bild hin, und du bestätigst es einmal. Vorlesen darf Orbis
  Antwort zu einem Bild nur Klaus. Wechselst du das Projekt oder misslingt das Senden, bleibt das Bild erhalten.
- **Sofort in den Lauf oder danach (#843):** Unter dem Schreibfeld wählst du, wann ein arbeitender Chat die Nachricht liest. „Sofort“ ist
  voreingestellt und bricht den laufenden Schritt nicht ab. Claude Code liest sie nach dem nächsten Werkzeugaufruf, Codex bekommt sie über
  `turn/steer` in den laufenden Schritt. Nimmt Codex sie dort nicht an, wird sie eingereiht. Bricht die Verbindung nach dem Absenden ab, steht
  „Zustellung unklar“ da, und OrbitDesk sendet nicht noch einmal. „Danach“ wartet bis zum Ende des Laufs, bei Claude mit dem Knopf „Doch sofort“.
  Bei Codex lässt sich eine schon eingereihte Nachricht nicht mehr vorziehen. Bei Antigravity und Hermes gibt es die Wahl nicht.
- **Stand einer Nachricht (#425):** Über dem Chat steht bei Claude, wie weit die letzte Nachricht ist: eingereiht, abgeholt,
  begonnen (nach dem Eingang steht eine Antwort im Protokoll) oder nach 60 Sekunden „Wartet auf Weckung“ mit Grund.
- **Schlafende Claude-Chats (#597):** Ist der Claude-Prozess eines zugeordneten Chats beendet, setzt OrbitDesk ihn mit
  `claude --bg --resume` unter derselben Kennung im Hintergrund fort, je Auftrag höchstens einmal. Den Auftrag holt der Chat aus dem
  Postfach. Läuft er noch oder ist die Chatliste von Claude Code nicht lesbar, wird nicht geweckt. Es gelten die Freigaben aus den
  Claude-Einstellungen des Nutzers. Nach zehn Minuten Ruhe beendet OrbitDesk den geweckten Chat wieder. Wartet ein Chat auf eine
  Freigabe oder Antwort, steht das am Projektkopf. Der Arbeitsordner muss in Claude Code freigegeben sein.
  Dasselbe gilt für Übergaben nach einem Limit (#630). Ist der Chat offen und ruht, wiederholt OrbitDesk den Weckruf alle fünf Minuten.
- **Folgeauftrag ohne Stillstand (#630):** Bricht der Start vor dem Senden ab, bleibt der Auftrag offen und wird später erneut
  versucht. Hat ein Chat angenommen und arbeitet nach zehn Minuten nicht, steht am Projekt, dass er vermutlich auf dich wartet.
- **Zitate (#724):** Steht eine Frage nur als Zitat in einem Satz, ist sie keine Frage an den Nutzer. Am Satzanfang, nach einem Doppelpunkt
  oder nach „ich frage dich“ zählt sie weiter, außer der Satz nennt sie ein Beispiel. Solange der eigene Pull Request auf Prüfung oder Merge wartet, wird nicht geparkt.
- **Welche Aufgabe die Frage meint (#720):** Vor dem Parken prüft Orbi die Nummer in der Frage, dann in der Nachricht. Ohne Nummer muss
  die Nachricht jünger sein als der Wechsel auf den Branch. Sonst wird nicht geparkt, die Frage steht ohne Aufgabennummer am Projekt.
  Nennt die Nachricht noch andere Aufgaben oder arbeitet der Chat weiter, fragt OrbitDesk ihn einmal, wozu die Frage gehört (#896). Solange
  sich im Arbeitsordner Dateien ändern, wartet das Parken.
- **Ein Programm kommt nicht weiter (#717):** Schweigt ein Chat eine Viertelstunde nach Orbis Anstoß oder steht er nach zwei Anstößen
  weiter ohne Fortschritt, übernimmt der erste freie, schon verbundene Chat eines anderen Programms denselben Zweig, je Aufgabe höchstens einmal. Ein fest gewählter Master bleibt, Hermes startet
  nie von allein. Ein abgebrochener Lauf bekommt keinen Anstoß, steht aber am Projekt mit „Fortsetzen …“ (erst Vorschau, dann „ja“).
- **Orbi hält Chats in Gang (#632):** Bleibt ein Chat in einem Projekt mit automatischer nächster Aufgabe eine Minute lang mitten in der
  Arbeit stehen, antwortet Orbi an Stelle des Nutzers oder stößt ihn an. Der Chattext geht dabei nur an das Programm, aus dem der Chat stammt.
  Was der Nutzer entscheiden muss, prüfen erst eine feste Wortliste, dann das Modell. Ein selbst abgebrochener Claude- oder Codex-Chat bleibt
  liegen. Bei Antigravity ist ein Abbruch nicht erkennbar. Abschaltbar in den Einstellungen des Projekts.
- **Alle offenen Fragen an einer Stelle (#649):** Über dem Gespräch mit Orbi steht „Das brauchen die Chats von dir“, die älteste Frage zuerst.
  Beantworten geht im Feld oder gesprochen. `orbi_fragen.py` sendet genau einmal und nur, wenn noch dieselbe Frage offen ist.
- **Orbi schlägt selbst nach (#673):** Bei freien Fragen und bei Aufträgen für mehrere Projekte fordert das Modell per JSON an, was es wissen
  will, `orbi_nachsehen.py` liest es nach: Verlauf, Issues, Pull Requests, Dateien aus `origin/main`, Chats technischer Projekte. Höchstens
  fünf Runden, nur über ein Abo-Programm mit freiem Kontingent. Ändern geht weiter nur über den vorgelesenen Plan und das Ja.
- **Aufgabe parken (#634):** Muss der Nutzer entscheiden, bittet Orbi den Chat, den Stand zu committen, zu pushen und zu parken
  (`python -m orbitdesk.geparkt parken <projekt> <nr>`). Der Arbeitsordner wird frei, das nächste Issue startet von `main`. Lässt sich der
  Stand nicht sauber sichern, wird nicht geparkt und nichts verworfen. Nach der Antwort holt `geparkt holen` den Branch zurück und fügt
  `main` ein. Ohne Antwort des Modells wird nur gefragt, nicht geparkt. Arbeitet der Chat stattdessen weiter oder ist die Aufgabe
  gemergt, endet die Bitte. Im Hangar liegt nur, was wirklich geparkt ist.
- **Starten bei blockiertem Chat (#694):** Wartet der Claude-Chat auf eine Antwort oder holt er seinen letzten Auftrag zwei Minuten
  lang nicht ab, nimmt „Starten“ das nächste freie Programm und sagt das vor dem „ja“. Der liegen gebliebene Auftrag wird vorher
  zurückgezogen. Hat Claude ihn geholt, startet kein zweiter Chat. Die Frage im Claude-Chat beantwortet weiterhin nur der Nutzer.
- **Geänderte Regeln (#599):** OrbitDesk merkt sich je Chat, welcher Stand von `AGENTS.md` ihm zuletzt mitgegeben wurde (`regelstand.py`). Hat er sich
  auf `origin/main` geändert, hängt am nächsten Auftrag ein Satz mit den betroffenen Abschnitten, gleich für Claude, Codex, Antigravity und Hermes.
  Beim ersten Auftrag an einen Chat nennt der Satz nur das Datum der letzten Änderung. Selbst getippte Nachrichten, Haltbefehle und die festen Texte
  einer Übergabe bleiben unverändert.
- **Projektverlauf (#600):** „Kanban + Chat“ mischt die Chats von Claude, Codex, Antigravity und Hermes nach Uhrzeit. Vorgabe ist „Alle“, die
  Filterwahl bleibt im Browser gespeichert. Geschrieben wird an das Programm, das das Projekt laut Besitzdatei führt, bei einem Filter an dessen Chat;
  der Empfänger steht am Schreibfeld. Gelesen wird stückweise vom Dateiende her, nur lokal. Der Verlauf geht an kein Programm.
  Frühere Chats aus Übergaben und aus dem Codex-Arbeitsordner `wt-<projekt>` stehen zum Lesen mit darin, höchstens die 20 neuesten (#854).
  Fehlt einer oder ist er gesperrt, steht der Grund über dem Verlauf. Geschrieben wird nur an verbundene Chats.
- **Projektziel geht mit (#648):** Mit „Am Projektziel arbeiten, bis es erreicht ist“ (Einstellungen beim Projekt, ab Werk aus) setzt OrbitDesk das
  gespeicherte Ziel als `/goal` im Chat, der das Projekt laut Besitzdatei führt. Wechselt das Programm, hält es das Ziel im alten Chat an und setzt es im
  neuen, sobald der alte nicht mehr daran arbeitet. Codex geht über den App-Server, Claude Code über `claude --bg --resume`, solange der Chat geschlossen ist. Ein offener Claude-Chat und Antigravity
  bekommen das Ziel einmal als Nachricht, Hermes nichts. Ein von Hand gesetztes Ziel im Chat wird nie verändert.
- **Codex-Ziele nach dem Limit (#593):** OrbitDesk liest alle fünf Minuten den Zustand der Codex-Ziele (`/goal`). Steht eines wegen des
  Limits, setzt es das Ziel wieder aktiv und weckt den Chat, sobald Codex frei ist, das Projekt führt und ruht. Pausierte, blockierte und
  fertige Ziele bleiben unberührt, ältere als sieben Tage setzt nur der Knopf fort. Wacht der Chat nicht auf, bleibt der Knopf stehen.
  Der Zieltext wird weder gespeichert noch geändert.
- **Projektansicht (#438):** „Kanban + Chat öffnen“ zeigt „Was noch kommt“ (mit Maus oder ↑ ↓ sortierbar, dieselbe
  Reihenfolge wie Warteschlange und Orbi), „In Arbeit“, Pull Requests nach Stufe und „Abgeschlossen“ mit dem Neuesten oben.
  „Abgeschlossen“ liest die geschlossenen Issues des Projekts selbst von GitHub, 15 auf einmal und höchstens 500 (#854).
  Das X oben rechts oder Esc führt zurück. Die Einstellungen des Projekts sind eine Zeile und klappen auf Klick auf (#848).
- **Im Projektchat springen (#848):** Wer hochgescrollt hat, sieht den Knopf „Zur letzten Nachricht“. Mit ↑ und ↓ springst du zur vorigen und
  nächsten Übergabe zwischen den Programmen. Liegt die vorige weiter oben, lädt ↑ ein Stück älteren Verlauf nach.
- **Durch Projekte blättern (#853):** ‹ und › in der Projektansicht führen zum vorigen und nächsten laufenden Projekt, am PC auch die Pfeiltasten
  links und rechts, solange du nicht in einem Feld schreibst. Ein begonnener Text bleibt bei seinem Projekt, bis du die Seite schließt, und wird
  nirgends gespeichert. Unter „Erledigt“ öffnet „Ansehen“ die Projektansicht.
- **Beschreibung lesen und ändern (#437):** Ein Klick auf eine Karte oder ein Shuttle zeigt den Text des Issues oder Pull
  Requests mit Häkchenliste. „Bearbeiten“ ändert Titel und Text, geschrieben wird erst mit „Auf GitHub speichern“. Hat sich
  der Text dort inzwischen geändert, bleibt er stehen und beide Fassungen erscheinen. Ein Entwurf übersteht das Schließen
  der Karte, nicht das Neuladen der Seite.
- **Aktualisieren (#434):** „↻ Stand 08:31“ über dem Pult zeigt die Uhrzeit des Stands. Ein Klick liest GitHub, Arbeitsordner,
  Branches und Chats neu; Spalten und Shuttles zeigen danach denselben Stand. Antwortet GitHub nicht, steht das am Pult, der
  lokale Teil ist trotzdem neu. Von allein bleibt der Stand unter einer Minute alt, solange der Abruf klappt.
- **Aufgeräumtes Pult (#426):** Die Symbole über dem Pult zeigen, was der Klick bewirkt: Strich minimiert, ein Quadrat
  vergrößert, zwei Quadrate stellen die Originalgröße her. Der Pfeil ganz rechts klappt die Spalte „Angekommen“ ein und aus,
  die beiden übrigen teilen sich den Platz. „Angekommen“ trennt „Aufräumen“ (Arbeitsordner oder Branch liegt noch
  auf diesem PC) von „Erledigt“. Hinweiszeilen lassen sich mit × schließen und kommen erst bei neuer Lage wieder.
- **Erledigt nach Projekten (#756):** „Erledigt“ zeigt die letzten 300 gemergten Pull Requests je Projekt zum Aufklappen, auch für
  ein einzelnes Projekt. „Neu seit dem Schaufenster“ nennt die Aufgaben seit der letzten Übernahme ins Schaufensterrepo. Ohne
  belegte Übernahme steht dort „Stand unbekannt“, reicht die Liste nicht so weit zurück, „mindestens“.
- **Kurzfassung je Aufgabe (#395):** Ein Klick auf Aufgabe, Shuttle oder Pull Request zeigt „Worum geht es?“, „Was hast
  du davon?“, „Plan“, „Jetzt gerade“ und „Danach“. Die ersten drei stehen in der GitHub-Aufgabe und werden vom
  arbeitenden Agenten gepflegt, der Rest kommt aus Git, Chat-Signal und Reihenfolge. Aufbau in der Aufgabe:

  ```markdown
  ## Kurzfassung
  **Worum geht es?** Ein Satz ohne Fachwörter.

  **Was hast du davon?** Was danach anders ist.

  **Wie funktioniert es?** Der Weg zum Ziel in ein, zwei Sätzen.

  **Plan**
  - [x] erledigter Schritt
  - [ ] offener Schritt

  **Testkriterien**
  - [ ] woran man sieht, dass das Ziel erreicht ist
  ```

  Ohne diesen Abschnitt zeigt die Karte `**Ziel:**` und die Haken aus der Aufgabe. Darunter steht immer die ganze Beschreibung.
- **Schlanker Codex-Start für Orbi (#522):** Orbis Codex-Prozess läuft ohne Hooks, Plugins, Kommandozeile, Browser und Websuche
  (`orbi_harness.CODEX_AUS`). Das spart je Frage rund 10.000 Token und die Wartezeit auf Zusatzserver. Die eigenen Codex-Einstellungen bleiben unverändert.
- **Orbi-Programme (#391):** Im Orbi-Feld wählst du Claude, Codex, Antigravity, Hermes oder die Automatik (erstes freies).
  Die ersten drei nutzen das Abo, Hermes kostet wenige Cent. Frag zum Beispiel „Wie weit ist der Plan?“ oder „Was kommt
  danach?“. Sensible Themen gehen an keines der drei Programme.
- **Start (#370):** Das Shuttle fliegt in 2,8 Sekunden in einer Kurve vom Dock in den Orbit, danach schwebt in 2,6 Sekunden
  das nächste von links hinten an uns vorbei nach vorn auf den Startplatz (#435). Mehrere Starts laufen nacheinander.
- **Sparmodus und Bewegung (#345):** Beides steht in den Einstellungen unter „Darstellung“. „automatisch“ zeichnet in Ruhe 20 Bilder je Sekunde
  und nur 10, solange ein anderes Programm vorn ist. Start, Flug, Landung, Maus und Anruf laufen mit voller Bildrate, bei
  „an“ mit der halben.
- **Liegende Pull Requests (#804):** Was länger als einen Tag liegt, meldet Orbi einmal am Tag gesammelt, mit Alter, Art,
  Projekten und nächstem Schritt. Er nennt auch, für welche Projekte „Pull Requests zu Ende bringen“ aus ist. Am Knopf „In
  Arbeit“ steht die Zahl, die Liste trennt eigene Arbeit, automatische Updates und Entwürfe.
- **In Arbeit (#344, #369):** „In Arbeit“ in der Orbi-Kopfzeile öffnet ein
  großes Fenster mit „Angefangen“ und „Vor der Landung“ (Pull Request offen) in zwei getrennt scrollbaren Spalten mit ziehbarer
  Trennlinie, bei schmaler Fläche als Reiter; Maximieren, Schließen, Escape schließt nur die oberste Ebene.
- **Projekte ordnen (#200):** In „Was noch kommt“ ziehst du Projekte und die Aufgaben eines Projekts an die gewünschte
  Stelle. Ein Klick auf den Projektnamen klappt es ein. Beides ist gespeichert und startet oder stoppt nichts. In den
  Einstellungen legt „Projekte gleichzeitig“ fest, wie viele höchstens nebeneinander arbeiten (Vorgabe 3); ist die
  Grenze erreicht, sperrt OrbitDesk weitere Starts und nennt den Grund. `POST /api/projekt/folge` speichert
  (`projekt_folge.py`), `POST /api/issue/folge` verschiebt Aufgaben (`issue_reihenfolge.py`).
- **Von allein weiterarbeiten (#200):** Beim Projekt steht „Nach einer Aufgabe die nächste starten“ (Vorgabe nein) und die
  Reihenfolge, in der die Programme bei Limit einspringen. Ablauf und Grenzen: `docs/folgestart.md`.
- **Aus den alten Fenstern übernommen (#402):** In den Einstellungen gibt es „Übergabe von Hand“ (Projekt, Ziel, alter und
  neuer Chat, Zeitpunkt; darunter laufende Übergaben zum Weiterführen, Abbrechen oder Kopieren der Nachricht), je Projekt
  „Ziel bearbeiten“ und „Projekt löschen“, „Projekt aus einem Chat“ sowie Orbis Stimme und Hinweise (aus, anzeigen, anzeigen
  und vorlesen). Fragen von Agenten zeigt der Knopf unter dem Zahnrad mit ihrer Anzahl. Die Inhalte liefert
  `/api/verwaltung` nur an den PC selbst; sensible Projekte fehlen darin.
- **Verlauf (#421):** Einstellungen → „Verlauf“ zeigt die 60 zuletzt erledigten Aufgaben und geschlossenen Pull Requests, alle
  Branches (auf dem PC, auf GitHub, mit Arbeitsbaum) und was wann aufgeräumt wurde. Dafür vergleicht der Webserver alle zehn
  Minuten Branches und Arbeitsbäume mit dem letzten Stand (`leitwarte_verlauf.py`); die Uhrzeit sagt also, wann es bemerkt
  wurde. Die Datei liegt unter `github-workflow/` im Datenordner. Sensible Projekte und Ordnerpfade zeigt die Seite nicht.
- **Fertige Branches löschen (#861):** Alle fünf Minuten sieht OrbitDesk nach übrig gebliebenen Branches (`branch_aufraeumen.py`) und
  löscht höchstens zwei, erst auf dem PC, dann auf GitHub. Bedingungen: Name nach dem Muster `<typ>/<projekt>-<kurz>-<nr>`, Pull Request
  nach main gemergt, letzter Commit in `origin/main`, nirgends ausgecheckt, kein offener Pull Request, kein rechnender Agent im Projekt
  und zehn Minuten Ruhe im Arbeitsordner. So kommt es auch `auftrag.py fertig` nicht in die Quere. Nach einem Squash-Merge fehlt der
  Beleg, der Branch bleibt. Den Grund zeigt „Branch übrig“ auf der Karte. Auf dem PC löscht
  `git update-ref -d <ref> <commit>` nur genau den geprüften Commit. Sind nicht alle Chats der letzten Stunde lesbar, wartet das Aufräumen. Es läuft
  neben dem Folgedienst her und hält keine Landung auf. Auf GitHub gilt
  `--force-with-lease=<ref>:<commit>`: Steht der Branch dort nicht genau auf dem geprüften Commit, wird nichts gelöscht. Vor jeder
  Löschung steht der Commit in `branch-aufraeumen.jsonl` im Datenordner, danach ein Satz im Orbi-Chat. Zurückholen:
  `git branch <name> <commit>` und `git push origin <commit>:refs/heads/<name>`.
- **Einstellungen (#111, #393):** Das Zahnrad oben rechts öffnet sie. Oben steht, was bei einem vollen Abo passiert
  (automatisch wechseln, zurückwechseln, ab wie viel Prozent, wohin, Übergabe von Hand), darunter je Projekt, wer
  zuständig ist, umsetzt und prüft, dann Darstellung, Anmelden bei Claude, Modelle abgleichen und Beenden. Jede Änderung an
  der Arbeit fragt zuerst nach. Dieselben Felder stehen in der Projektansicht. Themen mit laufender Übergabe sind gesperrt.
  Ist ein Abo im Limit und der Wechsel aus, fragt eine Zeile oben im Pult nach. `GET /api/steuerung` liest,
  `POST /api/steuerung` schaltet und antwortet nur dem PC selbst (`leitwarte_steuerung.py`). Anmelden, Abgleichen und
  Beenden führt das Taskleistensymbol aus (`leiste_auftrag.py`).
- **Board ohne Wartezeit:** Der Webserver hält die Board-Daten vor und erneuert sie im Hintergrund (älter als 20 s); `/api/board` antwortet sofort und nennt das Alter des Stands (`stand_alter_s`).
- **OrbitDesk Web per Klick:** Linksklick aufs Tray-Symbol startet bei Bedarf den Webserver und öffnet OrbitDesk Web im eigenen App-Fenster (Edge/Chrome `--app=`), angemeldet über einen Einmal-Code (60 s, einmal einlösbar, nur vom PC selbst). Auch `masterwechsel fenster` und die EXE öffnen es. Die früheren Tk-Fenster (Übersicht, Wechselfenster, GitHub-Tafel) gibt es seit v0.10.83 nicht mehr (#402).

Stand: **v0.9.11** (Harness-Wechsel sichtbar: Antrieb runter/hoch, Farbwechsel, Ticker; v0.9.10: Einmal-Code-Anmeldung unter Gleichzeitigkeit exklusiv; v0.9.9: Landereihe: PRs landen nacheinander, Plakette LANDEN n; v0.9.8: Tätigkeit je Shuttle: durchsucht Dateien, plant, schreibt Code, testet …; v0.9.7: Steuerung & Harness-Rotation im Glaspult: Automatik, Schwelle, Rückweg, Master/Ausführer/Prüfer je Thema, Limit-Frage „Automatisch wechseln?“; v0.9.6: Glaspult in GitHub-Sprache: alle 5h-/Wochen-Kontingente, Hermes-Kosten je Projekt, Orbi mittig, Detailkarte und Kondensstreifen; v0.9.5: Auftrag vom Handy starten per MCP `orbitdesk_auftrag_starten`; v0.9.4: Auftrag aus der Karte starten mit Treibstoffwahl, Orbi bestätigt; v0.9.3: Live-Anruf mit Orbi in der Weboberfläche, Telefonmodus; v0.9.2: Hangar-Ansicht: Shuttles = Worktrees, Energieleiste, CI-Schild, Orbi-Bordcomputer, Start nur Web; v0.9.1: Board ohne Wartezeit; v0.9.0: OrbitDesk Web per Tray-Linksklick im eigenen App-Fenster, angemeldet per Einmal-Code; davor v0.8.0: Multi-Agent-Leitwarte M2–M5 komplett: aufgeräumte Grundansicht mit kompakten Karten, `⚙ Werkzeuge ▾`-Menü, „Jetzt zu tun“-Aktionsstreifen & eingebettetem `GitHub & Worktrees`-Reiter; Decision Deck `Entscheidungen (N)` nach Tinder-Prinzip inkl. sicherer CLI & MCP-Tools `orbitdesk_entscheidung_einreichen`/`status`; lokaler geschützter Mobile-Web-Server `masterwechsel web` mit Touch-Wisch-Oberfläche `mobile_ui.py`; Orbi Sprach-Sortierer & Multi-Harness-Verteiler `orbi_sortierer.py` inkl. MCP-/HTTP-Sortier-Brücke; 4-Harness-Kaskade inkl. Codex-Daemon; zuvor v0.7.16: Orbi 2.0 Proaktiver Voice-Co-Pilot & AI-300 Leitwarte; Details in CHANGELOG.md); Desktop-Starter `OrbitDesk.lnk`, `orbitdesk.cmd`, `orbitdesk.ps1` vorhanden.

## Wenn ein Update ausbleibt

OrbitDesk fragt alle zehn Minuten die Version auf GitHub ab. Besteht ein Rückstand seit zehn Minuten, zeigen die Einstellungen und das Projekt OrbitDesk, ob die Dateien noch fehlen oder der laufende Dienst einen Neustart braucht. Nach einer Stunde ohne erfolgreiche Abfrage zählt der alte GitHub-Stand nicht mehr.

Bei einer mindestens zehn Minuten alten Git-Sperre im Hauptordner zeigt OrbitDesk deren Alter. „Sperre lösen“ prüft unter Windows vor und nach der Bestätigung, ob Git läuft. Die bestätigte Datei muss unverändert sein. Sie bleibt im selben Ordner als `index.lock.beiseite-<Zeitstempel>` erhalten. Der Knopf holt keine Änderungen ab und startet keinen Dienst neu.

## Themen

Je Thema zeigen Shuttle, Projektansicht und Einstellungen Aktivität, bestätigten Besitz, Prüfer und Ausführer samt
aufgelöster Modellvorgabe und wirksame Automatik. Die Bestätigung für den Besitz und der zuletzt empfangene
Aktivitätsstand sind getrennte Angaben. Die Regel „Nach Kontingent“ steht bei den Einstellungen des Themas.

Je bestätigtem Chat kennt OrbitDesk den Zustand (`arbeitet`, `ruht`,
`unbekannt`) mit Uhrzeit. Claude und Antigravity liefern ihn über ihr Hook-Register; für Codex liest
OrbitDesk die technischen Lebenszyklus-Ereignisse im Rollout des bestätigten Paars (`task_started`,
`task_complete`, `turn_aborted`, nur die letzten 2 MiB). Ein Arbeitsbeginn gilt fünf Minuten nach der
letzten Dateiänderung; ein fehlendes Stop-Ereignis bleibt „unbekannt“. Chattexte werden dabei nicht gelesen.

„Master folgt Sitzung“ (Orbi-Einstellungen, Standard aus) schaltet den Master eines Themas automatisch auf den
Harness der jüngsten bestätigten „arbeitet“-Sitzung — nur Register-Belege binnen fünf Minuten, unklare oder
gemischte Belege schalten nicht, sensible Themen bleiben bei Hermes, offene Wechselvorgänge blockieren. Jeder
Automatikwechsel steht im Protokoll und lässt sich über „Letzten Automatikwechsel rückgängig“ zurücknehmen,
solange das Profil unverändert ist.

## Bedienung

Die vollständige Sprachkommando-Liste für Orbi steht in [`docs/sprachkommandos.md`](docs/sprachkommandos.md).

| Bedienung | Ergebnis |
|---|---|
| Mauszeiger auf das Symbol | eine Zeile „Lage 1 · Claude 62 % · Codex 1 % verbraucht" (5-Stunden-Fenster; unbekannt = „?“, zurückgesetzt = „neu“) |
| Linksklick | öffnet OrbitDesk Web |
| Rechtsklick | nichts; das Menü ist seit v0.10.75 entfallen. Alles steht in OrbitDesk hinter dem Zahnrad |

Das Symbol besteht aus drei Balken (links Claude Code, Mitte Codex, rechts Antigravity). Jeder Balken ist
eine Oder-Anzeige seines Abos (`symbol.anzeige_wert`): Hat das Wochenfenster die Schwelle erreicht, steht der Balken
voll und rot; sonst zeigt die Füllhöhe den 5-Stunden-Verbrauch: Grundfarbe bis 79 %, gelb ab 80 %, rot ab der
Schwelle (Standard 97 %). Ohne Messwert bleibt ein Balken leer. Der Gemini-Balken nimmt den gemessenen Verbrauch aus `gemini_lesen` (über den lokalen Antigravity-Language-Server `GetUserStatus`, #141); läuft Antigravity nicht, bleibt der Balken ehrlich leer.
Einen globalen Master zeigt das Symbol nicht mehr. `masterwechsel status`/`master` und `master.json` bleiben unverändert.
Die Anzeige wird standardmäßig jede Minute aktualisiert. Die Claude-Messung läuft beim
Start, nach einer Anmeldung und anschließend im eingestellten Takt; dabei werden offene Übergaben
abgehakt (auch wenn die Automatik aus ist). Codex wird im selben Messtakt aktiv gemessen (höchstens alle
5 Minuten, kein Tokenverbrauch; siehe „Woher die Zahlen kommen“).

In den Einstellungen legt „Standard für alle anderen Projekte“ Claude, Codex oder Hermes fest (Hermes = Lage 3 der
Kaskaden-Matrix; kein eigenes Abo-Kontingent, deshalb kein Balken). Jeder Wechsel
fragt vorher nach; beim Ziel **Codex** werden danach zusätzlich alle aktiven
Themen an ihre Codex-Chats zurückgegeben (siehe „Rückgabe an Codex"). Der Wechsel legt ein Markdown-Paket
unter .hermes/uebergabe/ ab und zeigt den Paketnamen an. Themen mit Hermes-Schutz bleiben beim globalen Standardwechsel unberührt. Die Schwelle lässt sich in den Einstellungen („Ein Abo gilt als voll ab“)
auf 80, 90, 95, 97 oder 100 % setzen; sie steuert Lage und rote Anzeige. Die unbemannte Automatik
(Claude im Limit → Übergabe) läuft nur, wenn sie ausdrücklich eingeschaltet ist — in den
Einstellungen („Automatisch wechseln“) oder per `masterwechsel automatik an`.

## Lesen und Schreiben der Einstellungen

Windows sperrt `einstellungen.json` für einen Augenblick, während sie ausgetauscht wird. OrbitDesk versucht Lesen und Austausch dann gut eine Viertelsekunde lang
erneut (#551). Bleibt die Datei unlesbar, gelten beim Lesen die Vorgaben (Tablet: „aus“), und das Speichern bricht ab, statt andere Einstellungen zu verlieren.

Die Einstellungen im Hauptfenster lesen mit `uebersicht_modell.aufnehmen` (dieselben Bausteine wie `masterwechsel status`)
und messen selbst nichts. Oben stehen Warnungen, die sonst unbemerkt blieben: unlesbare Dateien im Klartext und
„Datenschutz: n sensible Projekte stehen nicht auf Hermes“ nur als Anzahl, ohne Namen.

**Ein Repo-Ort für Lesen und Schreiben:** Je Aktualisierung wird genau einmal
`uebergabe.haupt_wurzel(uebergabe.repo_wurzel())` bestimmt; mit genau diesem `repo` werden Besitz gelesen und alle
Änderungen geschrieben (`modi.master_setzen(..., repo=repo)`, `alle.auf_kontingent(repo=repo)`, `alle.zurueck(repo=repo)`).
Aus einem Git-Worktree gestartet, treffen Anzeige und Änderung also den Hauptarbeitsbaum. Geschrieben wird nur, wenn
`repo/.git` ein **Ordner** ist (die Prüfung läuft bei der Aufnahme und unmittelbar vor dem Schreiben). Ist das Repo
nicht bestimmbar oder die Auflösung über `commondir` gescheitert (dann ist `.git` eine Datei), sind Änderungen
gesperrt und es steht „Hauptarbeitsbaum nicht gefunden – nur Anzeige“ da. Der Automatik-Schalter schreibt nur
`einstellungen.json` im Datenordner und ist davon nicht betroffen.

## Bedienung (v0.5.0)

Der Wechsel „Thema X: alter Chat → neuer Chat" läuft über **die Einstellungen im Hauptfenster und einen Takt in der Leiste**.

**Menü.** Das Rechtsklick-Menü gibt es seit v0.10.75 nicht mehr (#393). Alle Punkte stehen in den Einstellungen.

**Übergabe von Hand** (Zahnrad → „Übergabe von Hand …“; `masterwechsel fenster` öffnet das Hauptfenster):

1. **Übergeben:** Projekt, Ziel, **bisheriger Chat** und **neuer Chat**, dazu „ohne alten Chat“ und „ohne neuen Chat, nur
   die Zuständigkeit wechselt“. Vorbelegt wird der jüngste Chat, dessen Vorschlag (`chat_zuordnung`) auf das Projekt
   lautet. **Ohne Vorschlag bleibt das Feld bewusst leer** und verlangt eine Wahl, damit die Abgabe nicht versehentlich
   übersprungen wird. Erst nach „Ja“ läuft `assistent.uebergeben`. Ein gewählter **Codex-Chat**, der vom Vorschlag
   abweicht, wird als Paar des Themas gemerkt (`chat_zuordnung.bestaetigen`).
2. **Übergaben:** offene und zuletzt abgeschlossene mit einem **ehrlichen Zustellhinweis (E8)** – nie „zugestellt“ ohne
   Beleg. Liegt eine Nachricht für Hermes bereit, lässt sie sich kopieren. **Abbrechen** geht nur **vor**
   `rolle_gesetzt` und mit Rückfrage; Rolle und Marke bleiben unberührt, liegende Postfachdateien werden ungültig (G5).

Das Entscheidungsprotokoll liegt in `protokoll.jsonl` im Datenordner. Chat-Titel erscheinen **nur auf diesem PC** (G9), nie
in Nachrichten, im Protokoll, in Logs oder Windows-Hinweisen; Sitzungskennungen verlassen den Server nicht.

**Takt in der Leiste.** Ein eigener leichter Faden (alle 10 Sekunden, `leiste.ASSISTENT_TAKT_SEKUNDEN`), unabhängig
vom 60-Sekunden-Messtakt, ruft `assistent.fortsetzen` für jeden nicht endgültigen Vorgang (Frist, Rolle setzen,
zustellen; mehrfaches Aufrufen sendet nie doppelt). Fehler stehen nur mit ihrer Klasse im Log und beenden nichts.
Beim Start der Leiste ordnet
`assistent_vorgaenge.wiederaufnehmen()` Absturzreste einmal ein; im Log stehen nur Zähler je Status.

**Windows-Hinweise** (je Vorgang und Ereignis genau einmal; der Merker liegt nur im Speicher, nach einem Neustart
der Leiste kann ein Hinweis also noch einmal kommen – Vorgänge, deren letzte Änderung länger als 15 Minuten
zurückliegt, melden nichts mehr): „<thema>: alter Chat hat noch nicht abgegeben – bitte kurz anstoßen (Frist bis
hh:mm)" (Abgabe länger als 2 Minuten offen), „<thema>: Rolle jetzt bei <Ziel>", „<thema>: <Ziel> hat übernommen ✓"
und „<thema>: Wechsel braucht Blick ins Fenster" bei `fehler`, `unklar` oder `verworfen` (ein von Hand
abgebrochener Vorgang meldet nichts). Ein „übernommen" macht das „Rolle jetzt bei …" desselben Vorgangs überflüssig.

**Was heute noch nicht geht (ehrlich):**
- **Hermes** hat noch **keinen automatischen Empfang** (P6): Nachrichten an Hermes liegen im Postfach und müssen
  über „Text kopieren" von Hand in den Hermes-Chat eingefügt werden; die Quittung (`masterwechsel quittieren`)
  macht der Hermes-Chat selbst.
- **Neue Sitzungen werden nicht gestartet.** Der Assistent übergibt nur an **vorhandene** Chats; das Anlegen neuer
  Claude-/Codex-/Hermes-Sitzungen (S0b/S0c/P5) ist offen.
- Der Claude-Hook ist nur auf Sebastians PC in `.claude/settings.local.json` des Workspaces eingetragen (gitignored,
  siehe „Claude-Empfang"); andere Rechner und Claude-Chats außerhalb des Workspaces holen das Postfach nicht ab.
  Ein echter Empfang Ende-zu-Ende ist noch nicht nachgewiesen.
- Der Ruhenachweis (G8b) ist noch nicht gebaut: der „Status" der Chats (`arbeitet`/`ruht`/`unbekannt`) ist nur eine
  Anzeige und steuert keine Entscheidung; ohne Statusdatei steht „unbekannt", nie „ruht".

## Automatische Übergabe Claude → Codex (v0.3.0)

Die Automatik ist **standardmäßig aus** (`einstellungen.json`, Feld `automatik`). Eingeschaltet
wird sie per `masterwechsel automatik an` (bis v0.3.0 ein Menühaken; in v0.3.2 entfallen, weil die
Rückgabe das Bedürfnis abdeckt; seit v0.10.75 steht der **Hauptschalter** als „Automatisch wechseln“ in den Einstellungen) oder in der Datei selbst. Sie greift
nur für **eingeschaltete Paare** und nur, wenn Claude im Limit **und** Codex frisch gemessen frei
ist.

**Paare anlegen** (Thema ↔ Codex-Chat ↔ laufende Übergabedatei):

```powershell
.\.venv\Scripts\\masterwechsel.exe paar-setzen engineering <UUID-des-Codex-Chats> .hermes/uebergabe/laufend/engineering.md
.\.venv\Scripts\\masterwechsel.exe paar-aktiv engineering an
.\.venv\Scripts\\masterwechsel.exe paare
```

Das **Thema** wird streng geprüft (`^[a-z0-9][a-z0-9-]{0,79}$`, keine Großbuchstaben, kein
Zeilenende). Aus ihm entsteht der laufende Pfad: er muss exakt
`.hermes/uebergabe/laufend/<thema>.md` sein — ein anderer Dateiname wird abgelehnt. Die
Chat-Kennung ist eine geprüfte, eindeutige UUID; je Chat genau ein Paar.

**Sicherer Übergabepunkt:** Die laufende Übergabedatei schreibt der jeweilige Claude-Master-Chat
selbst. Gelesen wird vom Programm **nur die erste Zeile**:

```
Übergabebereit: ja|nein · <ISO-Zeit> · <HEAD-Kurzform>
```

Gesendet wird nur, wenn dort `ja` steht, die Zeit höchstens 2 h alt ist (Ausnahme „toter Vorbesitzer“ in der
Kaskade, #285: ist der Besitzer laut frischer Messung im Limit, darf die Zeit älter sein, wenn sie **nach** dem
Besitzbeginn liegt und die Themenpfade auch beim exakten Treffer sauber sind; der Vorgang trägt dann
`ausnahme_alter` und `besitz_zeit`) **und** die genannte
HEAD-Kurzform (7–12 Hexzeichen) über `automatik.kopf_commit_passt` zum aktuellen `git rev-parse HEAD`
passt: entweder als exakter Präfix von `HEAD` **oder** im Monorepo-Fallback (fail-closed) als
eindeutiger Vorfahre (`git merge-base`), sofern das Thema in `.githooks/branch-projekte.txt` genau
eine Projektzeile besitzt und weder zwischen dem Übergabe-Commit und `HEAD` noch im getrackten
Arbeitsbaum (`git status --porcelain --untracked-files=no`) eine Datei der zugeordneten Projekt-
oder `@immer`-Pfade verändert wurde. Der HEAD wird dabei **frisch ermittelt** — sowohl vor der
Reservierung als auch noch einmal **nach** der 30-Sekunden-Wartezeit, unmittelbar vor dem Versand.
Ein Commit oder eine uncommittete Änderung am eigenen Projekt oder an `@immer`-Regeldateien blockiert
den Versand sofort; fremde Projekt-Commits in demselben Monorepo machen andere Themen jedoch nicht
mehr künstlich veraltet (#281).

**Handschlag (verhindert gleichzeitiges Arbeiten):** Je Thema gibt es eine Besitzdatei
`.hermes/uebergabe/laufend/<thema>.master`. Der Claude-Chat schreibt vor jedem neuen Schritt
zuerst `Übergabebereit: nein`, die Automatik reserviert mit `reserviert <lauf-id> <Zeit>`, wartet
30 s und prüft **danach** Kopfzeile und HEAD erneut; nur dann wird gesendet. Alle Läufe eines
Themas laufen unter einer Betriebssystem-Sperre je Thema
(`~/.master-schalter/automatik-<thema>.lock`); ein belegtes Thema wird übersprungen.

**Ein Vorgang je Limitfenster:** Die Kennung ist `<thema>@<Rücksetzzeit>`. Eine bereits
vorhandene Kennung — in welcher Phase auch immer — wird nie erneut gesendet. Der Eintrag steht
**dauerhaft auf der Platte** (`vorgaenge.json`, Phase `sende`), bevor irgendetwas gesendet wird;
ein Absturz danach führt zu keinem zweiten Versand. Nur ein belegtes **Nicht-Starten** des
Transportprozesses gibt den Besitz zurück; alles nach dem Start gilt konservativ als **unklar**
(Codex-Besitz und Kennung bleiben, Menü zeigt „Zustellung unklar"), weil der Auftrag schon
zugestellt sein kann.

**Versand und Bestätigung:** Der Transport ruft die neueste `codex.exe` der Codex-App
(`%LOCALAPPDATA%\OpenAI\Codex\bin\*\codex.exe`; `ORBITDESK_CODEX` hat Vorrang) mit
`queue --thread <UUID> --message <Prompt> --resume` auf (Argumentliste, keine Shell, Zeitgrenze 60 s; Exit 0 heißt nur
„Queue hat angenommen“). Vorher stellt `codex_daemon.sicherstellen()` den lokalen Codex-Daemon sicher
(`codex app-server daemon version`, bei Bedarf `… daemon start`; ein Fehlschlag blockiert den Versand nicht, die Leiste
hält ihn beim Start und im Codex-Takt am Leben). Bestätigt wird nur eine **Assistentenantwort des Zielchats** nach dem Sendezeitpunkt, die mit
`ACK <kennung>` beginnt (Rollout-Dateien `rollout-*-<UUID>.jsonl` unter dem Codex-Sitzungsordner).
Vor dem Schreiben prüft der Schalter **unter derselben Themensperre** erneut, dass die Besitzdatei
weiterhin genau `codex <kennung>` enthält und der Vorgang noch `gesendet`/`unklar` ist — auch der
**globale Master** wird in genau diesem gesperrten Abschnitt gesetzt. Ohne prüfbaren Besitz gibt es
keine Bestätigung (fail-closed). Ein Rückwechsel kann eine Bestätigung also weder überholen noch
danach überschrieben werden: er läuft entweder komplett davor oder komplett danach.
Ohne Bestätigung nach 15 Minuten zeigt das Menü „keine Bestätigung"; erneut gesendet wird nicht.
Der **Rückweg bleibt manuell** (Einstellungen: „Standard für alle anderen Projekte“ → Claude): er entwertet offene Vorgänge
(`claude <Zeit> entwertet <ID>`), gibt die Besitzmarke jedes Themas wieder an Claude zurück und
stellt den globalen Master um; ein danach eintreffendes ACK ändert nichts mehr.

**Datenschutz:** Das Automatikpaket enthält **keinen** Repo-Freitext — keine Commit-Betreffzeilen,
keine Dateinamen, keine repo-weite Planliste —, sondern nur Zeitpunkt, HEAD, Anzahl Commits, die
**Anzahl** uncommitteter Pfade und den Pfad der laufenden Übergabe. Der Prompt enthält nur Pfade,
Kennung und Zahlen, keinen Dateiinhalt.

```powershell
# Automatik prüfen, ohne etwas zu senden
.\.venv\Scripts\\masterwechsel.exe automatik-pruefen --trocken
```

### Zwei Wege für den Versand (v0.5.0, K7)

Entscheidung (`faellige`: Automatik an, Claude frisch im Limit, Codex gemessen frei, Paar aktiv, feste Masterrolle
ausgenommen) und alle Schutzschritte (Modus `kontingent`, Kopfzeile `ja` mit passendem HEAD, Reservierung, 30 s
Wartezeit, erneute Prüfung, Reservierung noch die eigene) sind für beide Wege **gleich**. Nur der letzte Schritt
unterscheidet sich; gewählt wird er mit der Einstellung `automatik_weg` in `einstellungen.json`:

| Weg | Wirkung |
|---|---|
| `alt` (**Standard**; auch bei unbekanntem oder kaputtem Wert) | wie bisher: `codex_senden.senden` schreibt den Vorgang in `vorgaenge.json`, stellt per `codex.exe queue` zu, Bestätigung über `ACK <kennung>` |
| `assistent` | der Tray-Takt (`leiste.py`) ruft einheitlich die gemeinsame 4-Harness-Kaskade (`kaskade.lauf()`) auf (ohne paralleles `automatik.lauf()` oder `agy_automatik.lauf()`); je fälligem Thema wird ein fortsetzbarer Wechselvorgang (Phase `abgabe_uebersprungen`, Feld `automatik_id`) in **einem** Austausch von `assistent.json` angelegt und von `assistent.fortsetzen` bzw. dem Takt der Leiste weitergeführt (Fenster, Protokoll, Windows-Hinweise, Quittung) |

Beim Weg `assistent` gilt zusätzlich: Die Kennung `<thema>@<Rücksetzzeit>` steht **im Vorgang selbst** in
`assistent.json` (kein separater Merker mehr; ein vorhandener `automatik_ausgeloest.json` bleibt gesperrt). Es gibt
höchstens einen Vorgang je Paar und Limitfenster – die Anlage prüft Kennung und blockierende Vorgänge desselben Themas
unter der Dateisperre (`faellige` behandelt die Kennung auch in jeder späteren Phase als vergeben). Die Reservierung
geht **vor** der Anlage zurück auf `claude <Zeit>`: Ein Prozessende davor lässt Kandidat und Fenster unberührt, danach
setzt der Takt den gespeicherten Vorgang fort. Der Vorgang trägt den Fingerabdruck des gesicherten Übergabepunkts
(HEAD, Kopfzeit, Datei-SHA-256); vor Rollenwechsel und vor `sende` wird er unter der Themensperre erneut geprüft
(≤ 2 h, aktueller HEAD, erwarteter Besitz) – sonst bleibt der Transport mit sichtbarem Grund aus. Der Transport nutzt
`--resume`; Exit 0 gilt als „In Warteschlange · Bestätigung offen“, bestätigt wird nur per qualifizierter Quittung, und
nach `sende` gibt es keinen zweiten Versand. Es gibt keinen alten Chat, weil Claude im
Limit nicht antworten kann; der Übergabepunkt ist die geprüfte Kopfzeile. Fehler des Assistenten erscheinen mit
festem Text („Wechsel nicht gestartet (<Fehlerklasse>)"), nie mit fremdem Text; das Protokoll erhält „Automatik
ausgelöst" bzw. „Automatik: Wechsel nicht gestartet" (ohne Kennungen außer der Vorgangs-ID). Menü und Statuszeile
nennen den Weg („bereit · über Wechselassistent"). Offene Vorgänge des alten Weges prüft weiter
`bestaetigungen_pruefen`; neue Wechselvorgänge sind davon nicht betroffen.

```powershell
# Weg anzeigen oder setzen (ohne Argument: anzeigen)
.\.venv\Scripts\masterwechsel.exe automatik-weg
.\.venv\Scripts\masterwechsel.exe automatik-weg assistent
.\.venv\Scripts\masterwechsel.exe automatik-weg alt
```

In den Einstellungen: „Wohin gewechselt wird“. Der Weg wechselt nur per Klick bzw. Befehl.

## Arbeitsmodus je Thema (v0.4.0)

Jedes vorhandene Themenpaar hat ein Rollenprofil (Version 2, `~/.master-schalter/themenmodi.json`):
**Master** (`kontingent`, `claude`, `codex`, `hermes`), **Ausführer** (`workflow`, `claude`,
`codex`, `hermes`) und **Ausführermodell** (Kennung oder `Standard des Werkzeugs`; „Nach
Workflow“ erlaubt kein festes Modell, Hermes genau `deepseek/deepseek-v4.1-flash-1214`). In den
Einstellungen stehen dafür je Projekt **Zuständig**, **Setzt um** und **Modell**; „automatisch“ steht für
`kontingent` bzw. `workflow`. Damit sind
alle neun ausdrücklich gewählten Master-/Ausführer-Kombinationen möglich; `kontingent`/`workflow`
ist die Automatik. Alte v1-Dateien werden nur lesend als v2-Profil gedeutet (Migration erst beim
ersten ausdrücklichen Schreibvorgang); eine kaputte Datei fällt **nicht** still auf Automatik zurück.

Die Herkunft der Programme: Claude Code aus dem Claude-Abo, Codex aus dem
ChatGPT-Abo, **Hermes über OpenRouter – kostenpflichtig**. Ein Providerwechsel des Ausführers
setzt das Modell ausdrücklich auf den Standard des Werkzeugs zurück und meldet das; ein
gespeichertes Modell wird nie still ersetzt.

Die Wahl ist eine **Rollen-/Ausführervorgabe**: Sie startet keine Sitzung, versendet keinen
Auftrag und erzeugt kein Empfangs-ACK. Rollenänderungen
laufen mit nichtblockierender Themensperre; Fehler werden gemeldet, blockieren aber keine anderen Themen.

### Ausführermodell und Modellkataloge

Das Ausführermodell wird aus dem regulären Modellangebot der installierten Werkzeuge ermittelt
(Metadatencache `~/.master-schalter/modelle.json`, TTL 24 h, Hintergrundabgleich bei Leistenstart
und bei abgelaufenem Katalog, zusätzlich „Modelle abgleichen“ in den Einstellungen, Single-Flight):

- **Codex** meldet `models` (`slug`/`display_name`/`visibility`) über den reinen
  App-CLI-Metadatenaufruf `codex … debug models` (ohne Prompt, ohne Inferenz); übernommen werden
  nur Einträge mit `visibility=list`. Offizielle Quellen:
  <https://learn.chatgpt.com/docs/cli/reference> und <https://learn.chatgpt.com/docs/app-server>.
  Codex-Modelle laufen über das vorhandene ChatGPT-Abo.
- **Claude Code** meldet die Modelle über die lokale Control-Initialisierung **ohne Anmeldung und
  ohne Benutzerprompt**; übernommen werden ausschließlich `value`/`displayName` der eigenen
  passenden `control_response` (leerer `CLAUDE_CONFIG_DIR`, keine Sitzungs-, Konto- oder
  Rohantwortdaten im Cache). Aufgerufen wird direkt `node cli.js` (ältere npm-Pakete) oder das native
  `bin/claude.exe` (npm ab 2.1.3xx, auch `~/.local/bin/claude.exe`), nie ein `.cmd`-Wrapper.
  Claude-Modelle laufen über das Claude-Abo.
- **Hermes** nutzt fest `DeepSeek V4.1 Flash` über OpenRouter – **kostenpflichtig** (API-Kosten
  stehen im Prüfprotokoll); es gibt keinen automatischen Modellwechsel.

Grenzen (ehrlich, ohne Kontokatalog-Versprechen): Beide Kataloge sind **Werkzeugkataloge**, keine
Garantie einer freien Quote oder Kontoberechtigung. Der Claude-Katalog ist die begrenzte lokale
Werkzeugliste; die Grenze gegenüber personalisierten Bootstrap-/Cache-Erweiterungen bleibt offen.
Jede Abfrage ist zeitbegrenzt (30 s je Werkzeug, 65 s gesamt) mit festen Byte-/Zeilen-/
Modellgrenzen; eine Überschreitung ist ein Fehler statt einer abgeschnittenen Erfolgsliste.
Kindprozesse laufen ohne API-/Fremdprovider-Schlüssel, und bei Zeitüberschreitung/Abbruch wird nur
der selbst gestartete Prozessbaum beendet (`taskkill /PID <eigene PID> /T /F`, keine Suche nach
Programmnamen).

Fehler blockieren nichts: Ein fehlender, veralteter oder fehlerhafter Katalog wird in den Einstellungen
benannt; **neue** Modellwahlen daraus werden abgelehnt (CLI: `Modell nicht gesetzt`, Exit 1), die
gespeicherte Auswahl bleibt als „gespeichert, nicht bestätigt“ sichtbar und unverändert.
`Standard des Werkzeugs` bleibt bewusst wählbar. Nach einem erfolgreichen Abgleich gelingt
dieselbe Auswahl wieder.

### Abfrage vor jedem neuen Workerauftrag (verbindlich)

Vor jedem **neuen** bereinigten Workerauftrag liest der Master die verbindliche Vorgabe exakt so:

```powershell
.\.venv\Scripts\masterwechsel.exe profil <thema> --json
```

und startet den Worker mit dem dort genannten Anbieter samt Modell (Feld `worker` + `modell`;
Beispiel Codex: `-m <modell>`; heißt es `modell_standard: true`, gilt der Standard des
Werkzeugs). Die Profilwahl allein behauptet keinen gestarteten Worker; es gibt keinen
API-/OpenRouter-Fallback für den Codex-Worker.

Die Befehle im Überblick:

```powershell
.\.venv\Scripts\masterwechsel.exe profil THEMA [--json]
.\.venv\Scripts\masterwechsel.exe master-setzen THEMA kontingent|claude|codex|hermes|agy
.\.venv\Scripts\masterwechsel.exe worker-setzen THEMA workflow|claude|codex|hermes|agy
.\.venv\Scripts\masterwechsel.exe modell-setzen THEMA MODELL|standard
.\.venv\Scripts\masterwechsel.exe vibe THEMA an|aus
.\.venv\Scripts\masterwechsel.exe thema-anlegen THEMA [--master claude|codex|hermes|agy|kontingent]
.\.venv\Scripts\masterwechsel.exe modelle [claude|codex] [--aktualisieren] [--json]
```

`profil` (Textform) und `master-setzen` zeigen zusätzlich den **Prüfer** nach der Regel von `pruefkreis.py`
(siehe Master-Status): „Jetzt: Prüfer …“ aus dem Besitz (`<thema>.master` im Hauptarbeitsbaum). Ein fester Master
schreibt die Marke mit, der Prüfer wechselt also sofort (Master Codex ⇒ „Prüfer Hermes (Master Codex)“). Bei
„Nach Kontingent“ folgt der Prüfer dem jeweiligen Besitzer; weicht eine feste Vorgabe vom Besitz ab, nennt eine
zweite Zeile den Prüfer nach der Übergabe. `profil --json` behält alle bisherigen Felder unverändert; neu kommen die
Felder der Arbeitsweise dazu (siehe unten). **Grenze:** Der Sofortwechsel gilt
für Aufrufe aus dem Hauptarbeitsbaum (so läuft die Leiste). Aus einem Git-Worktree schreibt `master-setzen` bei
Themen **mit** Codex-Paar die Marke in den Worktree, die Vorschau und `pruefkreis` lesen aber den Hauptbaum – die Ausgabe
sagt das dann mit „Hinweis: Aufruf aus einem Git-Worktree …“. Themen **ohne** Paar schreiben immer im Hauptbaum (siehe
`thema-anlegen`); dort entfällt der Hinweis.

`modelle` zeigt ohne `--aktualisieren` nur den lokalen Cache (Exit 0, Fehlerkategorien stehen
in der Ausgabe); mit `--aktualisieren` wird frisch abgeglichen und ein nicht erfolgreich
ermittelter Katalog liefert Exit 1 mit klarer Diagnose. Alle Fehlertexte sind einfache eigene
Kategorien – niemals rohe Antworten der Werkzeuge.

Der frühere Hermes-Modus ist als Profil enthalten: `master=hermes`, `worker=codex`,
`modell=gpt-6-luna` (Legacy-Migration). Er bleibt eine Rollen- und Schutzregel: Hermes bleibt
Master und liest Sensibles; Codex erhält nur von Hermes bereinigte Code-, Test- und
Architekturaufträge. Status und tatsächliche Zustellung/Bestätigung werden getrennt angezeigt.

Beim Rückstellen auf `kontingent` werden offene alte Vorgänge entwertet. Die Besitzdatei erhält
`claude … modus-reset …` nur als Quelle des bestehenden Kontingentwegs; damit wird kein Claude-Chat
als gestartet behauptet. Der Status lautet **Kontingentbetrieb – Übernahme offen**. Ein Schreibfehler
zwischen den Teilschritten bleibt geschützt und lässt sich durch erneute Moduswahl vervollständigen.

### Arbeitsweise je Thema: `protokoll` oder `vibe` (unveröffentlicht)

Jedes Thema hat eine Arbeitsweise. Standard ist `protokoll` (der bisherige Ablauf mit Gegenprüfung). `vibe` schaltet
Sebastian für ein Thema **von Hand** ein; die Regel dazu gehört in den Schalter, nicht in `AGENTS.md`.

- **Datei:** `<datenordner>/arbeitsweise.json` = `{"version": 1, "themen": {"<thema>": "vibe"}}`. Ein fehlendes Thema (oder
  eine fehlende Datei) heißt `protokoll`. Die Datei gehört bewusst **nicht** zum strengen Profilformat `themenmodi.json`;
  Profil-Leser und -Sperren bleiben unberührt. Gelesen wird streng: kaputtes JSON, unbekannte Version, Schlüssel oder
  Werte ergeben einen Fehler beim Setzen und die Anzeige „?“ (nie ein Absturz); eine ungültige Datei wird nie
  überschrieben. Schreiben ist atomar unter der kurzen globalen Sperre. `aus` entfernt den Eintrag.
- **Nur von Hand:** `masterwechsel vibe THEMA an|aus` (und das Feld „Arbeitsweise“ in den Einstellungen, mit
  Rückfrage). Kein Automatikpfad (`automatik`, `alle`, Wechselassistent) schreibt die Datei. Das Thema muss
  existieren (Profil oder Paar); jeder Fehler lässt die Datei unverändert; wiederholtes Setzen ist idempotent.
- **Regel (`vibe_regel`):** Claude-Subagent baut (Modell laut Profil; bei `modell_standard` wählt der Master Sonnet oder
  Haiku); der Master gibt den Auftrag und nimmt per Kurzprüfung ab (Diff lesen, Prüfbefehl selbst ausführen); keine
  Codex-/Hermes-Gegenprüfung; Prüfbefehl Pflicht vor Commit und Push; Sensibles nur Hermes; kein OT/SPS-Code; kein
  force-push, kein Löschen. Ein festes Claude-Modell im Profil gilt; die Regel schreibt kein Modell vor. `vibe an` gibt
  die Regel aus.
- **Prüferangabe bei Vibe:** Master-Status, Einstellungen, `profil` und `master-setzen` nennen dann „Prüfer
  Master-Kurzprüfung (Vibe, keine Codex-/Hermes-Gegenprüfung)“ statt des pruefkreis-Prüfers.
- **`profil THEMA --json`:** bekommt zusätzlich `"arbeitsweise": "protokoll"|"vibe"` (bei ungültiger Datei `"?"`) und bei
  `vibe` `"vibe_regel"`; die bisherigen Felder bleiben unverändert und stehen vorn. `profil THEMA` (Text) zeigt
  „Arbeitsweise: …“ und bei Vibe die Regel. Vor jedem Workerauftrag gilt: `arbeitsweise` aus dem Profil beachten.
- **Vorrang Vibe vor der Workerwahl:** Vibe gibt es nur mit `worker=claude`, damit Profil und Regel nie widersprechen.
  `vibe THEMA an` bei anderem Ausführer ⇒ Fehler „Vibe braucht Ausführer Claude – erst `worker-setzen THEMA claude`“.
  Umgekehrt lehnt jedes Schreiben eines Profils mit anderem Ausführer bei `vibe` ab („erst `vibe THEMA aus`“), ohne
  Profil oder Besitzdatei zu ändern. Die Prüfung sitzt zentral im einzigen Profilschreiber `modi._speichern` und – vor
  der ersten Besitzmarke – in `modi._umschalten_gesperrt`; damit gilt sie für `worker-setzen`, `modell-setzen`,
  `master-setzen`, `modus THEMA hermes-codex|kontingent` (Legacy-Profil mit Ausführer codex/workflow), `alle` und den
  Wechselassistenten. `vibe` selbst läuft unter der Themensperre und liest das Profil dazu frisch. **Grenze
  (fail-closed):** Ist `arbeitsweise.json` nicht lesbar, ist unbekannt, ob Vibe gilt – dann werden Profile mit anderem
  Ausführer als Claude nicht geschrieben (die Meldung nennt den Grund), bis die Datei repariert ist.
- **Anzeige:** Die Themenzeile im Master-Status endet bei Vibe auf „· VIBE“ (bei Protokoll nichts, bei ungültiger Datei
  „· Arbeitsweise ?“ plus Hinweis). In den Einstellungen steht sie je Projekt als
  Umschalter (Protokoll/Vibe, mit Rückfrage; gesperrt in „nur Anzeige“).

### Thema ohne Codex-Paar (`thema-anlegen`, unveröffentlicht)

Nicht jedes Thema braucht einen Codex-Chat. `masterwechsel thema-anlegen THEMA [--master claude|codex|hermes|kontingent]`
(Standard `claude`) legt ein Thema **ohne Paar** an: das Profil (`themenmodi.json`, Master = `--master`, Ausführer
Workflow) und die Besitzdatei `.hermes/uebergabe/laufend/<THEMA>.master` im **Hauptarbeitsbaum** (gleicher Ort wie bei
`pruefkreis`, auch aus einem Git-Worktree heraus). Der Besitz steht bei der Anlage immer auf `claude <ISO-Zeit> modus
<THEMA>` (der anlegende Master); die Vorgabe `--master` steht im Profil. Alles läuft unter der Themensperre:

- Profil und Besitzdatei fehlen ⇒ erst das Profil, dann die Besitzdatei **exklusiv** (`O_EXCL`, nie überschrieben) ⇒
  „angelegt“. Zwei gleichzeitige Anlagen ergeben genau eine Besitzdatei; die andere meldet „existiert schon“.
- Profil da, Besitzdatei fehlt, kein Paar (halbe Anlage nach einem Abbruch, auch ältere Themen wie `weiterbildung`) ⇒ die
  Besitzdatei wird ergänzt („Besitzdatei ergänzt“); weicht `--master` vom gespeicherten Master ab, Fehler und nichts geändert.
- Besitzdatei da (auch leer) ohne Profil und ohne Paar ⇒ Fehler „existiert ohne Profil“; fremder oder alter Stand wird nie
  überschrieben. Profil **und** Besitzdatei da, oder ein Paar vorhanden ⇒ Fehler „existiert schon“.
- Ist der Hauptarbeitsbaum nicht auffindbar (`.git` ist eine Datei und die `commondir`-Auflösung scheitert), lehnt der
  Befehl vor jeder Nebenwirkung ab („Hauptarbeitsbaum nicht gefunden“).

**Themen ohne Paar in den Schreibwegen:** `modi._paar_pruefen(..., ohne_paar=True)` lässt ein Thema ohne Paar gelten, wenn es
ein Profil hat (frisch gelesen); der Besitzpfad ist dann immer der im Hauptarbeitsbaum, nie eine Worktree-Kopie. Das gilt
für `master-setzen` (auch über `master_setzen_wenn`, also `alle`), `worker-setzen`, `modell-setzen` sowie die
Schutzprüfung (`fuehrt`/`geschuetzt`) und `snapshot`. `worker-setzen` und `modell-setzen` prüfen nur den Besitzpfad und
lassen alle Besitzdateien bytegleich. Ohne Profil und ohne Paar bleibt es bei „Thema unbekannt“ (Tippfehlerschutz). **Weiter
ein Paar verlangen:** Wechselassistent, Postfach, Automatik, `master_uebergeben_gesperrt` und der Legacy-Setter
`modus THEMA …`. Themen **mit** Paar behalten Verhalten und Besitzpfad (bewusst unverändert, eigener Schritt). Der
Master-Status zeigt solche Themen mit „· ohne Codex-Paar“ (statt früher „kein Paar“) und liest ihren Besitz im Hauptbaum.

### Bereinigter Codex-Code-Worker

Für das Personal-AI-Thema führt Hermes weiter. Nur ein geprüft bereinigter technischer Auftrag
geht an die installierte Codex-App-CLI mit dem **im Profil gewählten Modell** (Vorgabe:
`gpt-6-luna`) und der vorhandenen ChatGPT-Anmeldung. Hermes prüft vorher lokal `codex login
status`, behält davon nur die Anmeldeart `chatgpt` und gibt niemals die rohe Statusausgabe aus.
Bei fehlender ChatGPT-Anmeldung, Abo-Limit oder Fehler bleibt der Auftrag bei Hermes; es gibt
keinen API-/OpenRouter-Fallback, keine zusätzliche Abrechnung und keinen Masterwechsel.

```powershell
# Der Ordnername unter bin\ kann bei App-Updates wechseln: die zuletzt geänderte codex.exe nehmen
$CodexExe = (Get-ChildItem "$env:LOCALAPPDATA\OpenAI\Codex\bin\*\codex.exe" |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
if (-not $CodexExe) { throw 'codex.exe nicht gefunden' }
$WorkerWorktree = '<von Hermes bereitgestellter isolierter technischer Worktree>'
$PromptFile = '<bereinigter technischer Auftrag.md>'
$ResultFile = '<technisches Ergebnis.md>'
# Modell aus `masterwechsel profil <thema> --json` (Feld „modell“; bei modell_standard: true gilt der Werkzeugstandard)
$Modell = 'gpt-6-luna'
Get-Content -Raw -LiteralPath $PromptFile | & $CodexExe exec --json --ignore-user-config `
  -c model_provider=openai -c forced_login_method=chatgpt -c windows.sandbox=elevated -m $Modell `
  --sandbox workspace-write -C $WorkerWorktree --output-last-message $ResultFile -
```

`-c windows.sandbox=elevated` ist Pflicht: `--ignore-user-config` lässt auch diese Einstellung aus
der Codex-Nutzerkonfiguration weg, und ohne sie bleibt die Sandbox unter Windows trotz
`workspace-write` schreibgeschützt; Codex wies dann schon `git status` ab (belegt 06.12.2026, #247).
Der Zusatz wählt nur die Windows-Sandbox-Umsetzung; die Schreibrechte legt weiter
`--sandbox workspace-write` fest. Er umgeht nichts: Schreiben außerhalb des Arbeitsbaums blieb im
Gegenversuch gesperrt (der Temp-Ordner ist bei `workspace-write` wie üblich beschreibbar).

Der Auftrag wird per Standardeingabe übergeben, nicht in die Befehlszeile interpoliert. Hermes
entfernt API-Schlüsselvariablen nur aus der Kindprozess-Umgebung, protokolliert die Sitzungskennung
und die technische Ergebnisdatei und hält den Worker-Chat für Fortsetzungen verfügbar. Echte
Aufträge verwenden **kein** `--ephemeral`. Keine Bilder, Screenshots, Originaltexte, Zugangsdaten
oder privaten Originalpfade in Worktree oder Auftrag legen. Der Worker darf nur bereinigten Code,
Tests und technische Dokumente lesen. Kein Sandbox- oder Freigabe-Bypass.

Der Abo-Verbindungsbeleg war ein synthetischer ACK-only-Auftrag in leerem eigenem Verzeichnis mit
`gpt-6-luna`, bestätigter ChatGPT-Anmeldung, 90-Sekunden-Außenfrist und ohne API-Schlüsselfallback;
er belegt die CLI-Verbindung, nicht die erfolgreiche Ausführung eines echten Worker-Auftrags.

## Rückgabe an Codex (v0.3.2)

Der abgebende Master übergibt einzelne Themen an ihren Codex-Chat — manuell und bestätigt:

- **In den Einstellungen:** „Standard für alle anderen Projekte“ → Codex, dann „Ja“. Nach dem Ja wechselt der Master und jedes aktive Thema bekommt eine Übergabenachricht in
  seinen Codex-Chat (Verweis auf die laufende Übergabedatei, Grenzen-Kurzliste, `ACK`-Bitte).
- **Per CLI:** `masterwechsel rueckgabe` zeigt ohne `--ja` nur, was passieren würde (Trockenlauf);
  mit `--ja` wird gewechselt und gesendet; `--erneut` erzwingt einen neuen Versand, auch wenn
  bereits übergeben wurde.
- **Regeln je Thema (fail-closed):** „Übergabebereit: nein" oder fehlende/ungültige Kopfzeile →
  nichts wird geschrieben oder gesendet. Bei „ja" wird die Kopfzeile beim bestätigten Senden auf
  den aktuellen HEAD und die aktuelle Zeit gezogen (die Nachricht nennt es); die strenge Prüfung
  der Automatik bleibt unverändert.
- **Besitz und ACK:** Die Reservierungszeile merkt den Vorzustand dauerhaft; jeder Abbruch vor dem
  Transportstart stellt ihn exakt wieder her (nie bleibt eine Waise). Eine aktive fremde
  Reservierung wird nie übernommen. Nach dem Versand zeigt das Menü „gesendet"; der Codex-Chat
  bestätigt mit `ACK <Kennung>`; „Aktualisieren" (und jede Messung) hakt das ab → „bestätigt".

## Wechselassistent (v0.5.0, in Arbeit)

Der Klickwechsel „Thema X: alter Chat → neuer Chat“ läuft ohne Tippen. Es gibt den Ablauf als Code und als
Befehle (`uebergeben`, `fortsetzen`, `quittieren`), das Fenster und den Takt in der Leiste (siehe „Bedienung
(v0.5.0)“). Der Empfang im Hermes-Chat (P6) ist noch nicht gebaut; der im Claude-Chat läuft als Hook (Eintrag siehe
„Claude-Empfang“).

- **Reihenfolge (G8):** erst gibt der **alte** Master ab, dann wird die Rolle gesetzt, dann bekommt der
  **neue** Master seine Nachricht. Phasen in `assistent.json` (getrennt von `vorgaenge.json`):
  `vorbereitet` → `abgabe_sende` → `abgabe_angefragt` (`abgabe_unklar` / `abgabe_fehler`) →
  `abgegeben` oder `abgabe_uebersprungen` → `rolle_gesetzt` → `sende` → `gesendet` (Codex) bzw.
  `im_postfach` (Claude/Hermes) bzw. `fehler` / `unklar` → `im_chat` → `bestaetigt`; außerdem
  `verworfen`. Jede Phase, vor der etwas gesendet wird, steht **vorher** auf der Platte
  (Write-ahead); ein Absturz dazwischen gilt als „unklar“, es wird nie automatisch neu gesendet.
- **Chat-Referenz:** `WERKZEUG:KENNUNG` mit Werkzeug `claude`, `codex` oder `hermes` und einer
  Kennung aus `A–Z a–z 0–9 _ -` (1–80 Zeichen). Die Kennungen stehen **nur** in `assistent.json`
  (Felder `von_chat`, `nach_chat`) – nie in Nachrichtentexten, im Protokoll oder in Befehlsausgaben.
  Der alte Chat muss zum aktuellen Besitzer der Marke passen, der neue zur Zielrolle; sonst lehnt
  `uebergeben` ab, ohne etwas zu ändern.
- **Zustellwege:** Codex bekommt die Nachricht über `codex.exe queue --thread <Kennung> --message
  <Text>` (Argumentliste, keine Shell, 60 s). Nur ein belegtes Nicht-Starten (Programm nicht
  gefunden, Startfehler) ist `abgabe_fehler` bzw. `fehler`; Rückgabewert ≠ 0, Zeitüberschreitung oder
  jede andere Ausnahme ist `abgabe_unklar` bzw. `unklar`. Claude und Hermes bekommen eine kleine Datei
  im Postfach (`postfach/<ziel>/<kennung>/<vorgang>_<art>.json`). **Ehrlich:** Ein Claude-Chat kann das
  Postfach über den Hook abholen (siehe „Claude-Empfang“; eingetragen nur auf Sebastians PC); für
  Hermes gibt es noch keinen Weg (kommt mit P6) – die Dateien liegen bis dahin bereit. Transporte laufen nie unter der Themen- oder Dateisperre; so kann Codex
  nach `masterwechsel quittieren <id> abgabe` schon quittieren, bevor der Rückgabewert da ist (die
  Phase bleibt dann `abgegeben`).
- **Frist:** Hat der alte Master nach 10 Minuten (`ABGABE_FRIST`, ab `abgabe_sende`) nicht
  quittiert – auch nach `abgabe_fehler` –, wird die Abgabe übersprungen (`abgabe_uebersprungen`,
  Grund „Frist abgelaufen“). Die Frist setzt nur die Phase und sendet nichts. Die Info „Du führst das
  Thema nicht mehr“ geht an den alten Chat erst, nachdem das Rollensetzen den Wechsel nach
  `rolle_gesetzt` **gewonnen** hat, und nur bei übersprungener Abgabe mit gesetztem alten Chat; ein
  Codex-Transport läuft außerhalb jeder Sperre, die Postfach-Info kurz unter der Themensperre.
  Unmittelbar vor dem Senden wird geprüft, dass der Vorgang nicht `verworfen` ist und die Marke noch
  genau diesen Wechsel trägt (`<Ziel> … assistent <Thema> <Vorgang>`); nach einem schnellen Rückwechsel
  entfällt die Info (Protokoll `info_entfallen`, Codex und Postfach). Der Infotext ergänzt: „Maßgeblich ist
  die Besitzmarke; prüfe im Zweifel `masterwechsel profil <Thema>`.“ (`profil` zeigt die gespeicherte
  Masterrolle des Themas, die zusammen mit der Marke gesetzt wird – nicht den Markentext selbst.)
  Scheitert das Rollensetzen oder ist die Sperre belegt, bleibt die Info aus. Stürzt das Programm
  zwischen `rolle_gesetzt` und der Info ab, geht sie verloren (sie wird nie nachgesendet); ein Fehler
  beim Senden steht nur im Protokoll. Ohne alten Chat wird sofort
  übersprungen („kein alter Chat gewählt“). Der neue Master bekommt dann zusätzlich den Satz, dass
  die Abgabe fehlte und er zuerst `git status` und die Kopfzeile der laufenden Übergabe prüfen soll
  (im Postfach wird er beim Abholen aus dem Vorgang abgeleitet, die Datei bekommt kein neues Feld).
  Das Überspringen per Ruhenachweis (G8b) kommt erst mit dem Statusregister (P3/P6).
- **Stand geändert:** Vor dem Rollensetzen muss der Markentext noch dem Vorzustand des Vorgangs
  entsprechen; hat jemand zwischendurch gewechselt, wird der Vorgang `verworfen` („Stand geändert“),
  ohne zuzustellen. Gleiches gilt, wenn nach dem Rollensetzen ein späterer Wechsel die Marke
  überschreibt. Die Marke des Wechsels lautet `<Rolle> <Zeit> assistent <Thema> <Vorgang-ID>`.
  Markenprüfung und der Gewinn von `sende` laufen gemeinsam unter der Themensperre (blockierend, kurze
  Frist; ist sie belegt, tut der Takt nichts und versucht es später erneut), damit ein zweiter Wechsel
  nicht dazwischen seine Marke schreiben kann und kein veralteter Übernahmeauftrag rausgeht. Der Transport
  läuft danach außerhalb jeder Sperre; direkt davor wird die Marke außerhalb der Sperre **noch einmal**
  geprüft – passt sie nicht mehr, wird nichts gesendet und der Vorgang aus `sende` auf `verworfen` gesetzt
  (Protokoll `neu_entfallen`; ist die Marke nicht lesbar, endet er auf `fehler`).
  **Restfenster, ehrlich:** Ein Transport unter der Sperre bleibt verboten (G8d), und auch nach dem Senden
  kann jemand wechseln. Zwischen dieser letzten Prüfung und dem Start des Transports bleibt deshalb ein
  kleines Fenster; die Gültigkeit erzwingt die Quittung (`masterwechsel quittieren <id> neu` prüft die
  Marke, G5) bzw. die Besitzmarke selbst. Darum sagt der Text an den neuen Master: „Schlägt die Quittung
  fehl, beginne keinen Schritt – die Nachricht gilt dann nicht mehr.“ (Codex und Postfach). Solange ein **anderer** Vorgang desselben Themas in `sende` steht,
  setzt `fortsetzen` die Rolle nicht; die Nachricht des alten Vorgangs geht erst vollständig raus (bleibt er
  nach einem Absturz in `sende` hängen, macht `wiederaufnehmen` daraus `unklar`).
- **Doppelklick-Schutz und „überholt“:** `uebergeben` nimmt die Themensperre nicht blockierend; ist sie
  belegt, meldet es „Thema gerade belegt“. Ein neuer Wechsel desselben Themas wird nur abgelehnt
  („Wechsel läuft bereits“), solange ein Vorgang die Rolle noch nicht gesetzt hat oder gerade sendet
  (`av.WECHSEL_BLOCKIEREND`: `vorbereitet`, `abgabe_sende`, `abgabe_angefragt`, `abgabe_unklar`,
  `abgabe_fehler`, `abgegeben`, `abgabe_uebersprungen`, `sende`). Die Abgabephasen lösen sich nach
  spätestens 10 Minuten über die Frist; ein nach Absturz hängendes `sende` macht `wiederaufnehmen`
  zu `unklar`. Ab `rolle_gesetzt` blockiert ein Vorgang nicht mehr: setzt ein späterer Wechsel
  erfolgreich seine Rolle, werden alle anderen Vorgänge des Themas in `rolle_gesetzt`, `gesendet`,
  `im_postfach`, `im_chat`, `unklar` und `fehler` in einem Schritt unter der Themensperre auf
  `verworfen` mit Grund „überholt“ gesetzt (Protokolleintrag je Vorgang); ihre Postfachdateien liefert
  `postfach.abholen` danach nicht mehr aus.
- **Wiederaufnahme:** `assistent_vorgaenge.wiederaufnehmen` zeigt `abgabe_fehler` als `abgabe_offen`
  (Hinweis: Frist läuft, danach wird übersprungen); es sendet nie.
- **Befehle:**
  - `masterwechsel uebergeben THEMA ZIEL [--von WERKZEUG:KENNUNG] [--nach WERKZEUG:KENNUNG]` – legt
    den Vorgang an, schickt den Abgabe-Auftrag und ruft einmal `fortsetzen` auf; gibt nur Vorgangs-ID
    und Phase aus. Ohne `--von` wird die Abgabe übersprungen, ohne `--nach` nur die Rolle gesetzt.
  - `masterwechsel fortsetzen [VORGANG]` – der idempotente Takt (Frist prüfen, Rolle setzen, zustellen);
    ohne ID für alle nicht endgültigen Vorgänge, je Zeile ID, Thema und Phase. Mehrfaches Aufrufen
    sendet nie doppelt (Vergleich-und-Setzen der Phase; wer verliert, sendet nicht). Die Leiste ruft es alle
    10 Sekunden für jeden offenen Vorgang.
  - `masterwechsel quittieren VORGANG neu|abgabe` – Quittung des Zielchats bzw. des alten Chats.
  - `masterwechsel fenster` – das Hauptfenster öffnen (Übergabe von Hand: Zahnrad).
  - Abbrechen von Hand gibt es als Knopf in „Übergabe von Hand“ (`assistent_vorgaenge.abbrechen`), nicht als Befehl.
- **Protokoll (G10):** `protokoll.jsonl` im Datenordner, je Entscheidung eine Zeile mit Zeit, Vorgang,
  Thema, Entscheidung und Grund: angelegt, Abgabe-Zustellweg und -Ergebnis, Abgabe übersprungen,
  Info gesendet/fehlgeschlagen, Rolle gesetzt, verworfen, Zustellweg und Ergebnis der Nachricht an
  den neuen Master. Keine Kennungen, Titel oder Inhalte; Schreibfehler werden geschluckt. Auch
  Ausnahmetexte kommen nicht hinein (sie können Pfade enthalten): bei Fehlern im Ablauf steht nur die
  Fehlerklasse, und die `AssistentFehler` aus Rollensetzen und Markenprüfung nennen ebenfalls nur die
  Fehlerklasse (die Ursache hängt an `__cause__`). Der Verwerfungsgrund bei überholter Marke ist ein fester Text.
- **Fehlermeldungen ohne Pfade:** Alle `AssistentFehler` in `assistent.py`, die aus einer fremden Ausnahme
  entstehen, laufen über eine Hilfsfunktion. Steckt ein `OSError` in der Ausnahmekette (`__cause__` /
  `__context__`), lautet der Text fest „Besitz- oder Datendatei nicht lesbar (<Fehlerklasse>)“, bei einem
  `SperrFehler` „Sperre gerade belegt (SperrFehler)“. Ohne `OSError`-Ursache steht nur die Fehlerklasse
  (z. B. „Wechsel nicht gestartet (ModusFehler)“) – fremde Ausnahmetexte werden **nie** übernommen. Lesbare
  Prüftexte wie „Thema unbekannt (kein vorhandenes Paar): <thema>“ erzeugt `uebergeben` selbst, bevor fremder Code läuft.
  Ungeprüfte Eingaben (Thema, Vorgangs-ID) werden nie wiederholt: Meldungen nennen nur das erlaubte Muster,
  `fortsetzen` in der CLI zeigt eine ungültige ID als „ungültige Kennung“; ein `OSError` erscheint in der CLI
  nur mit seiner Klasse. Dasselbe gilt für `quittieren` (dessen Ausgabe im quittierenden Chat landet): die
  Ablehnung einer veralteten Quittung nennt nur „Marke gehört nicht mehr zu diesem Vorgang“. `ZIEL` und `ART`
  prüft das Programm selbst (keine argparse-Auswahlliste, die die Eingabe wiederholen würde).
  `modi.py` ist unverändert, seine Texte (mit Pfad) erreichen weder die CLI noch das Protokoll.
  Das gilt für **jede** Ausnahme, die `uebergeben` oder `fortsetzen` verlässt: nach dem Anlegen ist der ganze
  Ablauf (Abgabe-Transport, `abgabe_ergebnis`, Protokoll- und Vorgangsaufrufe) umschlossen und liefert nur
  einen bereinigten `AssistentFehler`. Scheitert dabei `abgabe_ergebnis`, bleibt die Phase `abgabe_sende`
  stehen – richtig so: `wiederaufnehmen` macht daraus `abgabe_unklar`, es wird nie neu gesendet.

## Claude-Vorlauf vor dem Limitsprung

Der Tray verwendet die vorhandenen lokalen Kontingentmessungen. Ab fünf Prozentpunkten vor der
Wechselschwelle kann er für das aktive Kontingent-Thema einen technischen Vorbereitungsauftrag in der
bestätigten Claude-Sitzung ablegen. Bei 100 Prozent in einem der beiden Claude-Fenster gibt es keinen
Weckversuch. Laufende Chats erhalten den Auftrag an normalen Hook-Grenzen. Ein ruhender Chat wird nur
mit einer registrierten Weckdatei signalisiert. Das Dateisignal belegt keine Modellantwort.
Entscheidend für die Übernahme bleiben der geprüfte Fortsetzungspunkt und die Quittung im exakten Codex-Chat.

## Claude-Empfang (Hook, v0.5.0)

`python -m orbitdesk.claude_hook` ist ein Command-Hook für Claude Code. Claude Code gibt das Ereignis als
JSON auf stdin; das Modul liest höchstens 1 MB. Die normalen Postfachereignisse werten nur
`hook_event_name`, `session_id` und `stop_hook_active` aus.

- **`UserPromptSubmit` und `PostToolUse`:** meldet den Status `arbeitet` und holt mit
  `postfach.vormerken("claude", session_id)` die Nachrichten dieser Sitzung vor (Übernahme-Auftrag `neu`,
  Abgabe-Auftrag, Abgabe-Info – mit den Gültigkeitsregeln aus dem Abschnitt Wechselassistent). Gibt es
  Nachrichten, schreibt der Hook genau ein JSON auf stdout:
  `{"hookSpecificOutput": {"hookEventName": "<Ereignis>", "additionalContext": "<Text>"}}`. Der Text besteht
  aus der festen Einleitung „Nachricht von OrbitDesk:“ und den festen Postfachtexten, je Zeile einer.
  Er enthält nur Thema, Vorgangs-ID und den repo-relativen Pfad der laufenden Übergabe – nie die
  Sitzungskennung oder einen absoluten Pfad. Ohne Nachricht gibt es **keine** Ausgabe.
- **`Stop`:** setzt den Status `ruht`; Wechselnachrichten des Postfachs werden bei `Stop` nie zugestellt.
  Ausnahme seit v0.5.1: Liegt ein **Auftrag** vor (Abschnitt „Aufträge an Claude“) und ist `stop_hook_active`
  nicht `true`, gibt der Hook `{"decision": "block", "reason": "<Text>"}` aus – Claude arbeitet dann sofort
  weiter, statt bis zur nächsten Nutzernachricht zu ruhen; der Status bleibt `arbeitet`.
- **`SessionStart`:** Bindet bei Start oder Fortsetzung einer bestätigten lokalen Claude-Sitzung genau
  einen absoluten Watchpfad `wake.json` ein. Der Arbeitskontext nennt den Fortsetzungspunkt des Themas.
  Die Registrierung ist lokal und setzt den Punkt nicht auf `ja`.
- **`CwdChanged` (#323):** Meldet denselben Weckpfad neu an und stellt nichts zu. Claude Code verwirft die
  Watchpfade bei jedem Verzeichniswechsel; ohne diese Regel weckt `FileChanged` den Chat danach nicht mehr.
  Die Regel ruft denselben Befehl wie `SessionStart` auf.
- **`FileChanged`:** Nur ein aktuell gültiger Auftrag für genau diese registrierte ruhende Sitzung kann das
  Wecksignal einmal beanspruchen. Der Hook schreibt dann einen festen technischen Hinweis auf stderr und
  endet mit Exit 2. Dafür braucht Claude Code in seiner lokalen Hook-Konfiguration eine `FileChanged`-Regel
  ohne Matcher mit `asyncRewake: true` und eine `SessionStart`-Regel. Beide rufen denselben Befehl wie oben auf.
  Bereits laufende Sitzungen ohne geladenen Watchpfad werden dadurch nicht nachträglich registriert.
- **Andere Ereignisse:** nichts.
- **Ausgabe vor Zustellung:** Das Postfach kennt zwei Schritte. `postfach.vormerken` prüft wie bisher
  (verwerfen, liegen lassen, zustellen), verschiebt aber nichts. Der Hook schreibt und leert seine Ausgabe
  und ruft **erst danach** `postfach.bestaetigen` auf: Es liest jede Datei unter der Themensperre erneut
  (geänderte oder fehlende Dateien werden übergangen) und trifft dieselbe Entscheidung wie früher `abholen`
  noch einmal: zustellen (nach `erledigt/`, Zustellung vermerken), verwerfen (nach `verworfen/` mit Grund)
  oder liegen lassen. Gültigkeitsprüfung und Zustellung sind so wieder ein Schritt unter der Themensperre
  (G5). **Grenze:** Wird eine Nachricht erst nach der Ausgabe ungültig (Master gewechselt), steht sie schon
  im Chat; der Vorgang wird aber nicht `im_chat`, und die Quittung schlägt fehl – der Text sagt für diesen
  Fall „Schlägt die Quittung fehl, beginne keinen Schritt“. Scheitert die Ausgabe oder stürzt der Hook dazwischen ab, liegt die
  Datei weiter bereit und die Nachricht kommt beim nächsten Ereignis **noch einmal** – gewollt: lieber doppelt
  als verloren. Gültig bleibt sie nur über die Quittung (`masterwechsel quittieren`, G5). Zwei gleichzeitige
  Hooks können dieselbe Datei vormerken (beide geben dann aus); bestätigen kann sie nur einer.
  `postfach.abholen` ist weiterhin `vormerken` + `bestaetigen` in einem Zug.
- **Abholen ist keine Übernahme:** `neu` setzt den Vorgang auf `im_chat`; übernommen ist erst, was der Chat
  mit `masterwechsel quittieren <id> neu` bestätigt.
- **Statusregister (K2):** `<datenordner>/status/claude-<kennung>.json` mit `zustand` (`arbeitet` | `ruht`),
  `zeit` (ISO, UTC) und `ereignis`; atomar geschrieben. `arbeitet` wird nur geschrieben, wenn der Zustand
  vorher ein anderer war oder die gespeicherte Zeit mindestens 60 s zurückliegt (Schutz vor Schreiblast bei
  vielen `PostToolUse`); `ruht` immer. `status.lesen(werkzeug, kennung)` liefert `(zustand, zeit)` oder `None`
  für „unbekannt“ (Datei fehlt oder ist kaputt) – für den späteren Ruhenachweis (G8b), der heute noch nicht
  gebaut ist.
- **Fehlerverhalten (K3):** kaputtes JSON, fehlende oder unzulässige `session_id` (Muster `A–Z a–z 0–9 _ -`,
  1–80 Zeichen), belegte Sperre, `OSError`, Importfehler oder jede andere Ausnahme enden mit Exit 0, ohne
  Ausgabe und ohne Ausgabe auf stderr; der Chat wird nie blockiert. Das Prozessende ist hart
  (`os._exit(0)` nach einem letzten `flush` für normale Ereignisse): scheiterte ein `flush()` an geschlossenem stdout, würde der
  Interpreter beim normalen Beenden erneut leeren und mit Meldung auf stderr und Exit 120 enden. Auf
  Modulebene importiert `claude_hook`
  nur die Standardbibliothek; `modi`, `status` und `postfach` werden innerhalb des Fehlerschutzes geladen
  (`orbitdesk/__init__.py` enthält nur Docstring und `__version__`). Fehlt allein das Statusregister,
  wird trotzdem zugestellt. Eine belegte Sperre lässt die Nachricht liegen, sie kommt beim nächsten Ereignis.
  Existiert der Postfachordner der Sitzung nicht, wird nichts weiter gelesen. Das Repo bestimmt wie sonst
  `ORBITDESK_REPO` bzw. der Ordner, in dem das Paket liegt (das `cwd` des Ereignisses wird nicht benutzt).
- **Laufzeit-Obergrenze:** Der Hook wartet auf Sperren (Themensperre, Dateisperre von `assistent.json`) nur
  `SPERRFRIST` = 0,3 s (ohne diese Angabe gelten die bisherigen 1 s bzw. 5 s). Dazu gibt es Zeitbudgets: das
  Vormerken fasst nach `VORMERK_BUDGET` = 0,6 s keine weitere Datei mehr an, das Bestätigen nach
  `BESTAETIGEN_BUDGET` = 0,4 s ebenfalls nicht (eigenes Budget, damit Ausgegebenes möglichst bestätigt wird).
  Nicht angefasste Dateien bleiben liegen und kommen beim nächsten Ereignis. Eine einzelne Datei kann ein
  Budget um höchstens die Sperrfristen überschreiten. `postfach.vormerken`, `bestaetigen` und `abholen`
  nehmen dafür die optionalen Parameter `frist` (Sekunden je Sperre) und `bis` (Zeitpunkt nach
  `time.monotonic()`); ohne Angabe bleibt das bisherige Verhalten. Ist beim Bestätigen die Dateisperre
  belegt, ist die Ausgabe schon erfolgt, die Datei bleibt aber liegen und die Nachricht kommt noch einmal.
- **Hängende Reste (#472):** Bricht Claude Code einen Hook genau beim Start ab, kann unter Windows ein angehaltener Prozess übrig bleiben.
  `python -m orbitdesk.hook_reste` listet solche Reste, `--beenden` beendet sie; in den Einstellungen gibt es dafür „Nachsehen“. Von selbst
  wird nichts beendet. Eine Zeitgrenze (`timeout`) von 20 statt 5 Sekunden im Eintrag lässt dem Start unter Last mehr Zeit.
- **Laufzeit:** gemessen etwa 0,8 bis 1,0 s je Aufruf als eigener Prozess (Windows, venv-Python); davon rund
  0,28 s das Importieren des Moduls samt `modi`. Ziel unter 2 s.

**Stand des Eintrags (ehrlich):** Seit 25.10.2026 ist der Hook nach Sebastians OK auf seinem PC in
`.claude/settings.local.json` des Workspaces eingetragen (gitignored, gilt nur dort). Ohne Eintrag holt kein
Claude-Chat das Postfach ab, und es wird kein Status geschrieben. Ein echter Empfang Ende-zu-Ende ist noch nicht
nachgewiesen. Beispiel (Pfad des venv-Pythons anpassen):

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {"hooks": [{"type": "command",
                  "command": "\"C:/Pfad/zu/OrbitDesk/.venv/Scripts/python.exe\" -m orbitdesk.claude_hook"}]}
    ],
    "PostToolUse": [
      {"matcher": "*",
       "hooks": [{"type": "command",
                  "command": "\"C:/Pfad/zu/OrbitDesk/.venv/Scripts/python.exe\" -m orbitdesk.claude_hook"}]}
    ],
    "Stop": [
      {"hooks": [{"type": "command",
                  "command": "\"C:/Pfad/zu/OrbitDesk/.venv/Scripts/python.exe\" -m orbitdesk.claude_hook"}]}
    ]
  }
}
```

## Antigravity-Empfang (Hook, v0.6.0)

Antigravity (Kürzel `agy`) ist eine vollwertige Themenrolle: `master-setzen THEMA agy`,
`worker-setzen THEMA agy`, `uebergeben THEMA agy --nach agy:<conversation-id>`. Empfangen wird über Hooks;
die Datei liegt im Arbeitsbereich als `.agents/hooks.json` (global wäre `~/.gemini/config/hooks.json`).
**Den Ereignisnamen liefert Antigravity nicht auf stdin** – er steht als Argument im `command`, deshalb gibt es
je Ereignis einen eigenen Eintrag:

```json
{
  "master-schalter": {
    "enabled": true,
    "PreInvocation": [
      {"type": "command",
       "command": "\"C:/Pfad/zu/OrbitDesk/.venv/Scripts/python.exe\" -m orbitdesk.agy_hook PreInvocation",
       "timeout": 30}
    ],
    "Stop": [
      {"type": "command",
       "command": "\"C:/Pfad/zu/OrbitDesk/.venv/Scripts/python.exe\" -m orbitdesk.agy_hook Stop",
       "timeout": 30}
    ]
  }
}
```

- **Ereignisse:** `SessionStart`, `PreInvocation` und `PostInvocation` melden den Status `arbeitet` und holen
  Nachrichten ab – erst die Wechselnachrichten des Postfachs, dann die Aufträge. Liegen welche vor, steht auf
  stdout genau `{"injectSteps": [{"systemMessage": {"systemMessage": <Text>}}]}`; ohne Nachricht gibt es **keine**
  Ausgabe. `Stop` meldet `ruht`; liegt etwas vor und ist die Bremse frei,
  `{"decision": "continue", "reason": <Text>}` – Antigravity arbeitet dann sofort weiter. Sonst steht `{}`.
- **Schleifenbremse:** Antigravity kennt kein `stop_hook_active`; `continue` setzt den Agenten **immer** wieder in
  Gang. Deshalb zählt der Hook die Fortsetzungen je Gespräch (`AGY_STOP_MAX`, Vorgabe 3, Zähler in
  `agy-stop.json` im Datenordner) und setzt bei `invocationNum == 0` – dem Beginn eines neuen Auftrags – zurück.
  Ein Zähler, der älter als eine Stunde ist, zählt nicht mehr. Ohne Bremse drehte sich die Schleife endlos;
  sie ist Teil des Vertrags, nicht Beiwerk.
- **Robustheit wie beim Claude-Hook (K3):** jeder Fehler – kaputtes JSON, unbekannter Ereignisname, unzulässige
  Kennung, belegte Sperre, jede Ausnahme – endet mit Rückgabe 0 ohne Ausgabe; auf stderr steht nichts. Zugestellt
  (Datei nach `erledigt/`) wird erst **nach** der Ausgabe; scheitert sie, kommt die Nachricht beim nächsten
  Ereignis erneut.
- **Grenzen (ehrlich):** Aufträge (`auftraege.py`, `claude-auftrag`) richten sich weiterhin nur an Claude – ein
  Antigravity-Chat empfängt Wechselnachrichten, keine Aufträge. Und es gibt **kein** Kontingent-Signal für
  Antigravity: Google stellt keinen Prozent-Endpunkt wie Claude und keine Messdatei wie Codex bereit. Deshalb
  steht Antigravity in keiner Zeile der Kaskaden-Matrix; die Rolle wird je Thema ausdrücklich gesetzt.
  Der globale Standard-Master (`wechsel`) kennt `agy` ebenfalls nicht – sie ist eine Themenrolle.

### Automatische Übergabe Codex → Antigravity bei Codex-Limit

Läuft die Leiste mit eingeschaltetem Hauptschalter Automatik im **Altweg** (`automatik_weg == alt`), prüft
`agy_automatik.lauf()` im Automatiktakt zusätzlich das **Codex-Kontingent** (im Weg `assistent` übernimmt stattdessen
einheitlich die 4-Harness-Kaskade `kaskade.lauf()`, sodass kein doppelter Vorgang entsteht). Fällig sind im Altweg Themen, wenn

- die Codex-Messung frisch ist (≤ 10 min) und das 5h- **oder** Wochenfenster die Schwelle erreicht,
- Claude nicht frei ist (im Limit oder ohne frische freie Messung),
- das Paar aktiv ist, die Besitzmarke `<thema>.master` den Besitzer `codex` trägt und der Profil-Master
  `kontingent` ist,
- kein Wechselvorgang des Themas offen ist und keine Modus-Zwischenmarke liegt.

Je fälligem Thema:

1. Gibt es in `zuordnung.json` schon ein bestätigtes `agy:<kennung>` für das Thema, wird dieses Gespräch genutzt.
   Sonst legt `agy_senden.neues_gespraech` mit `language_server.exe agentapi new-conversation
   --title="Thema: <thema>" <Startauftrag>` ein neues Antigravity-Gespräch an und bestätigt die Zuordnung.
2. Die Kennung `<thema>@codex:<reset>` wird in `automatik_ausgeloest.json` vermerkt – höchstens ein Versuch je
   Thema und Codex-Limitfenster. Scheitert schon die Chat-Anlage, wird nichts vermerkt; der nächste Takt versucht
   es erneut.
3. `assistent.uebergeben(thema, "agy", nach_chat=agy:<kennung>)` setzt die Rolle; die Übernahmenachricht liegt im
   Postfach (maßgeblich) und wird zusätzlich per `agentapi send-message` an das Gespräch geschickt, damit es
   aufwacht. Gültig wird der Wechsel erst mit `masterwechsel quittieren <vorgang> neu`.

`agentapi` braucht die Verbindungsdaten des laufenden Antigravity-Servers. Da die Leiste außerhalb des
Antigravity-Prozessbaums läuft, speichern der Hook, `masterwechsel postfach agy …` sowie `signale.gemini_messen`
diese lokalen Variablen in `agy-server.json` im Datenordner (Zeitgrenze `TIMEOUT_SEKUNDEN = 45`). Sie werden nie
ausgegeben oder protokolliert; der Aufruf läuft immer als Argumentliste ohne Shell. Ist Antigravity neu gestartet und
der gespeicherte Port veraltet, frischt `agy_senden.verbindung_auffrischen` bei fehlgeschlagener Zustellung oder
Chat-Anlage (nie bei Zeitüberschreitung `unklar`) die Verbindung einmalig über die aktiven Loopback-Daemon-Dateien
(`hub_*.json`) auf und wiederholt den Aufruf nur bei geänderter Adresse/Kennung.

## Aufträge an Claude (v0.5.1, unveröffentlicht)

Ein Master (Codex oder Hermes) beauftragt eine laufende Claude-Code-Sitzung, z. B. als Prüfer. Das Postfach des
Wechselassistenten kennt nur feste Wechselnachrichten; Aufträge laufen deshalb getrennt über `auftraege.py` und
ändern weder Besitz noch Profil.

```text
masterwechsel claude-sitzungen
masterwechsel claude-auftrag --sitzung <kennung> --thema <thema> --datei .hermes/<…>.md [--von codex|hermes]
```

- **Auftrag als Datei:** Der Inhalt steht in einer Markdown-Datei unter `.hermes/` (repo-relativ, muss existieren,
  kein `..`, kein absoluter Pfad; auch nach dem Auflösen von Verknüpfungen innerhalb von `.hermes/` und des Repos). Ins Postfach `<datenordner>/auftraege/claude/<kennung>/<id>.json` kommt nur
  `{auftrag, thema, von, datei, zeit}` (höchstens 4 KB, atomar, idempotent je ID).
- **Gemeinsame Dateibasis:** Pfade gelten im Hauptarbeitsbaum des Repos: `ORBITDESK_REPO`, sonst der
  Elternordner von `git rev-parse --git-common-dir`. Ein Aufruf aus einem Worktree findet so dasselbe `.hermes/`.
  `claude-auftrag` nennt den absoluten Pfad der Ergebnisdatei.
- **Zustellung:** über den Claude-Hook bei `UserPromptSubmit`/`PostToolUse` (Zusatzkontext) und bei `Stop`
  (`decision: block`, außer `stop_hook_active` ist `true`). Erst ausgeben, dann nach `erledigt/` verschieben;
  ungültige Dateien wandern mit Grund nach `verworfen/`. Ein Fehler bei den Aufträgen verhindert die
  Postfachzustellung nicht.
- **Ergebnis:** `<auftrag ohne .md>-ergebnis-<auftrag-id>.md` neben dem Auftrag, je Auftrag eine eigene Datei. Claude legt sie als **ersten** Schritt mit
  `ERGEBNIS: LÄUFT (Auftrag <id>)` an; die letzte Zeile am Ende ist `ERGEBNIS: FERTIG` oder `ERGEBNIS: BLOCKIERT`.
- **Schutz vor doppelter Ausführung:** Existiert die Ergebnisdatei dieses Auftrags schon, wird der Auftrag nicht erneut zugestellt,
  sondern mit Vermerk „Ergebnis vorhanden – bereits angenommen“ nach `erledigt/` verschoben.
- **Nachweis (27.10.2026):** Echter Auftrag per `claude-auftrag` an eine laufende Claude-Sitzung, Zustellung beim
  nächsten `PostToolUse`, Ergebnisdatei mit `ERGEBNIS: FERTIG`, Auftrag danach unter `erledigt/`. Die Zustellung bei
  `Stop` ist nur durch Tests belegt, noch nicht live. Der Hook-Eintrag zeigt seit 27.10. auf den Hauptstand.
- **Grenze:** Ruht die Sitzung zwischen zwei Antworten, kommt der Auftrag erst beim nächsten Ereignis an (z. B. der
  nächsten Nachricht von Sebastian). Ruhende Desktop-Sitzungen kann der Hook nicht wecken; dafür bleibt ein frischer
  `claude -p`-Lauf.

## Nachricht an einen gebundenen Chat (Auftragsmodus)

Eine App wie der ExamTrainer schickt ihren Text nicht selbst in einen Agenten-Chat. Sie stellt die Zustellung bei
OrbitDesk in Auftrag und bekommt sofort eine Antwort:

```text
masterwechsel nachricht <thema> --an claude|codex|hermes|agy (--text … | --datei …) [--json]
```

- **Prüfungen vor dem Auftrag:** genau eines von `--text`/`--datei`, höchstens 32.000 Zeichen, Sensibilität des
  Themas und eine **eindeutige Bindung** des Ziels aus `zuordnung.json` bzw. `paare.json`. Fehlt eine davon, endet
  der Aufruf mit Exit 1 bzw. 2 und einer Klartextmeldung; es wird nichts gesendet.
- **Antwort:** `{"ok": true, "status": "eingereiht", "harness": "hermes", "meldung": "…"}`.
- **Hintergrund (nur Hermes):** `chat_nachricht.senden(..., hintergrund=True)` startet den Lauf abgekoppelt
  (`subprocess.Popen`, Ausgabe nach `<datenordner>/chat_nachrichten/hermes-auftraege.log`) und meldet sofort
  `eingereiht`. Grund: ein vollständiger Hermes-Durchlauf dauert länger als das Zustell-Limit von 60 Sekunden und
  lief bisher in einen Timeout. Ohne `hintergrund` bleibt der Weg synchron und bestätigt wie bisher.
- **Unverändert:** Claude legt weiter eine Rückmeldungsdatei ab und weckt über den Watch, Codex reiht in seine Queue
  ein. An Bindungen schreibt der Befehl nichts.
- **Nachweis (11.12.2026):** Auftrag an Hermes per CLI und über den ExamTrainer, Status `eingereiht`; je Fall ein
  Test in `tests/test_nachricht_auftrag.py`.

## Master-Status für den Chat (unveröffentlicht)

`masterwechsel status` (Chat-Befehl `/master-status`) gibt in wenigen Zeilen ohne Tabellen aus, was man beim Steuern über eine
Remote-Sitzung sehen will. Die Kopfzeile lautet „Master-Status · HH:MM · Lage … · Hauptschalter Automatik an|aus“. Der frühere Befehl `kurz`
bleibt als **stiller Alias** mit gleicher Ausgabe (in der Hilfe nicht mehr aufgeführt); die bisherige Zwei-Zeilen-Ausgabe von `status`
(beide Kontingente) entfällt, sie steckt im Hauptfenster. Der Agent führt den Befehl aus und reicht die Ausgabe wörtlich in den Chat weiter.
Der Befehl liest nur: Er misst nicht, schreibt nichts und startet nichts.

- **Kontingent verbraucht:** je Abo und Fenster der *Verbrauch* („… % verbraucht“, auf 0–100 begrenzt), die Zeit bis zum Reset
  („Reset in 3 h 33 min, 01:39“) und die Messzeit. Ein Fenster nach Reset
  ohne neue Messung heißt „neu, nicht gemessen“, ein Messfehler „unbekannt (…)“.
- **Matrix:** Lage und Besetzung aus `rollen.BESETZUNG` (Planer/Prüfer/Ausführer), nur bei bekannter Lage.
- **Themen:** Master-Vorgabe, Besitzer aus `<thema>.master` (fehlend = claude, Lesefehler = unbekannt),
  **Prüfer** nach derselben Regel wie `pruefkreis.py`: Master laut `<name>.master` (Thema oder längster Anfang vor
  einem Bindestrich, leere Datei = claude) – Codex ⇒ „Prüfer Hermes (Master Codex)“, Claude/Hermes ⇒ „Prüfer
  Codex“. **Fehlt** die Datei oder ist sie unlesbar/unbekannt ⇒ „Prüfer ? (pruefkreis braucht --master)“, denn
  pruefkreis bricht dann ab – auch wenn die Besitzanzeige davor beim Rückfall „fehlend = claude“ bleibt.
  Aus einem Git-Worktree heraus liest der Master-Status Besitzdateien im **Hauptarbeitsbaum** (`uebergabe.haupt_wurzel`,
  `.git` → `gitdir` → `commondir`, wie `pruefkreis`); die schreibenden Teile behalten `repo_wurzel`.
  Ausführer mit Modell und ob die Automatik das Thema wirklich anfasst. „Auto an“ gilt nur bei aktivem Paar,
  Master-Vorgabe „nach Kontingent“ und eingeschalteter globaler Automatik, wie in `automatik.py`.
- **Sitzungen:** die drei jüngsten Einträge des Statusregisters, Kennung auf 8 Zeichen gekürzt, mit Thema aus
  einer von Sebastian bestätigten Zuordnung (`zuordnung.json`, siehe Chatliste), sonst „Thema nicht zugeordnet“. Ein
  „arbeitet“, das älter als 30 Minuten ist, erscheint als „arbeitet? (veraltet)“.
- **Als Nächstes:** zuerst „neu messen“, wenn ein Fenster zurückgesetzt ist, sonst der früheste Reset
  eines Fensters im Limit mit Uhrzeit und Restzeit („22:36 (in 24 min)“). Ein Reset ist keine Zusage, dass dann weitergearbeitet wird.
- **Wartet worauf:** je Thema die Meldung aus `masterwechsel warte THEMA TEXT…` (älteste zuerst, mit „seit“;
  älter als 24 h ⇒ „(veraltet?)“), sonst „Wartet worauf: nichts gemeldet“. Ablage `<datenordner>/wartet/<thema>.json`,
  eine Zeile, höchstens 120 Zeichen (Steuerzeichen und Zeilenumbrüche werden Leerzeichen); kaputte oder zu große
  Dateien werden übersprungen, nie geraten. `warte THEMA --fertig` entfernt die Meldung (idempotent). **Nur eine
  technische Kurzangabe** („Freigabe Vibe-Modus“, „Codex-Prüfung R2“) – keine Inhalte, Namen oder Pfade; der Code
  begrenzt nur Form und Länge.
  **Verwaiste Meldung:** Die Meldung von `pruefkreis` („Prüfung R<n> läuft“) enthält zusätzlich `"pid"` (Prozess der
  Prüfung; `warte` schreibt keine pid, alte Dateien ohne pid bleiben gültig, eine kaputte pid – Text, negativ, 0, zu groß –
  wird ignoriert). Ist der Prozess beendet, hängt die Zeile in Master-Status und Hauptfenster
  „(verwaist – Prozess beendet; `warte THEMA --fertig` räumt auf)“ an. `wartet.lebt(pid)`: Windows über
  `OpenProcess`/`GetExitCodeProcess` (Fehler 87 ⇒ beendet, Zugriff verweigert oder anderer Fehler ⇒ unbekannt,
  Exit-Code ≠ 259 ⇒ beendet), sonst `os.kill(pid, 0)`; „unbekannt“ zeigt die Zeile normal. Unter Windows gilt die Meldung
  auch als verwaist, wenn der Prozess **nach** der Meldung gestartet wurde (`GetProcessTimes`, 5 s Toleranz; die pid wurde
  dann wiederverwendet); unbekannte Startzeit zählt nur als „lebt“. Es wird **nie automatisch gelöscht** – das bleibt
  `warte THEMA --fertig` bzw. `pruefkreis` selbst.
- **Gemerkt:** steht eine Merkdatei des Sammelbefehls `alle` (siehe unten), zusätzlich
  „Gemerkt für „alle zurueck“: <thema> <rolle>, …“; eine ungültige Merkdatei nur als Hinweis.
- **Messfehler:** scheitert die Claude- oder Codex-Messung, steht direkt unter den Limitzeilen
  „Claude-Messung scheitert seit HH:MM (letzter Versuch HH:MM): <fester Text>“. Quelle ist `<datenordner>/messfehler.json`
  (`{"claude"|"codex": {"kategorie", "text", "seit", "zuletzt"}}`). Geschrieben wird in den zentralen Messfunktionen
  `claude_messen.messen` und `codex_messen.messen` selbst – also für jeden Messweg (Leiste, `claude-messen`,
  `codex-messen`, Automatik): Fehler ⇒ Eintrag der Quelle (`seit` bleibt beim ersten Fehler der Serie, `zuletzt` = jetzt),
  Erfolg ⇒ Eintrag derselben Quelle weg. Der Text ist der feste Fehlertext, nie Rohdaten oder Token. Es gibt **keine
  Verfallsgrenze**: ein Eintrag gilt, bis eine Messung derselben Quelle gelingt. Kann die Statusdatei nicht
  geschrieben werden, bleiben Messergebnis und Ausnahme unverändert; eine kaputte Datei zeigt einfach nichts an.
  Lesen-Ändern-Schreiben läuft unter der Sperre `messfehler.json.lock`, damit zwei Messwege (z. B. Leiste und CLI)
  sich nicht gegenseitig einen alten Stand zurückschreiben; bleibt sie 5 s belegt, entfällt dieses eine Update.

### Alle Themen auf einmal (`masterwechsel alle`, unveröffentlicht)

- `alle kontingent` stellt jedes Thema auf „Master nach Kontingent“. Vorher merkt es sich jede feste Rolle
  (`claude`/`codex`) in `<datenordner>/alle-vorher.json` – unter der Themensperre und für genau den Zustand, der
  umgeschaltet wird (`modi.master_setzen_wenn`). Ein Eintrag wird nur durch eine feste Rolle ersetzt, nie durch
  „kontingent“; ein zweiter Aufruf verliert nichts.
- `alle zurueck` stellt die gemerkten Rollen wieder her, solange das Thema noch auf Kontingent oder schon auf der
  gemerkten Rolle steht (halbfertige Wechsel werden abgeschlossen). Eine inzwischen von Hand gesetzte andere Rolle
  bleibt. Sind alle Einträge erledigt, wird die Merkdatei nach `alle-vorher.<zeitstempel>.json` **verschoben**, nie
  gelöscht; offene Einträge bleiben für einen erneuten Aufruf stehen.
- **Hermes bleibt immer unberührt:** Hermes-Master, Hermes-Besitz und ein abgebrochener Wechsel zu Hermes (eigene
  Zwischenmarke mit Ziel Hermes). Eine Zwischenmarke mit fremdem Ziel wird nie fortgesetzt („offen“).
- Beide Richtungen laufen unter der Sperre `alle` (zweiter gleichzeitiger Aufruf ⇒ „läuft schon“, nichts geändert).
  Exit 0 = alles erledigt, 1 = ein Thema offen oder Sperre belegt, 2 = Merkdatei ungültig (nichts geändert).
- Der globale Hauptschalter `automatik an|aus` ist davon getrennt. Wie `master-setzen` schreibt der Befehl den
  Besitz im Repo, in dem er läuft – echte Läufe aus dem Hauptarbeitsbaum, nicht aus einem Git-Worktree.

Codex-Chat-Kennungen, Chattitel und Pfade erscheinen nicht. Über Pipes schreiben `status` (und `kurz`) und alle
anderen Befehle (stdout und stderr, schon vor dem Einlesen der Argumente, also auch `--help`) UTF-8, damit Umlaute in Remote-Sitzungen und über `/master-status`
lesbar ankommen; einzige Ausnahme ist `statuszeile` (Anzeige der Claude-Code-Statuszeile, bewusst unverändert).

## Chatliste (v0.5.0, in Arbeit)

Das Programm kennt die in den letzten 24 Stunden benutzten Chats von Claude Code, Codex, Hermes und
Antigravity und schlägt jedem ein Projekt (Thema) vor. Das Fenster nutzt das Register für die Auswahl von Von- und
Nach-Chat; außerdem gibt es den Befehl `chats`.

- **Quellen** (je einzeln fehlertolerant; Pfade über Umgebungsvariablen umlenkbar):
  `claude-desktop` (`%LOCALAPPDATA%/Claude-Data/*/claude-code-sessions/**/local_*.json`, höchstens
  256 KB je Datei), `claude-cli` (`~/.claude/projects/*/<uuid>.jsonl`, nur direkte Kinder; Zeit =
  Dateiänderung; ergänzt nur Kennungen, die `claude-desktop` nicht liefert), `codex`
  (`~/.codex/state_5.sqlite`, Tabelle `threads`) und `hermes` (`$HERMES_HOME/state.db` bzw.
  `%LOCALAPPDATA%/hermes/state.db`, Tabelle `sessions`; nur Quellen `cli`, `desktop`, `telegram`,
  `api_server`), und `agy` (`~/.gemini/<Ausprägung>/conversation_summaries.db` für die Ausprägungen
  `antigravity`, `antigravity-cli` und `antigravity-ide`, Tabelle `conversation_summaries`; aus den
  Spalten `conversation_id`, `title`, `last_modified_time` und `workspace_uris` – die Spalten mit
  Inhalten, etwa `preview`, `raw_summary`, `user_body` und `agent_body`, werden nie angefasst). Bei
  Antigravity wird in Python gefiltert, weil die Übersicht die Zeit als Text in eigener Schreibweise
  ablegt; eine Folge ohne gültigen ISO-Zeitstempel wird übersprungen, ein Zeitstempel ohne Zone gilt
  als UTC. Bei Codex zählen nur Sebastians Chats (`thread_source = user`), keine automatischen
  Prüf- oder Subagenten-Threads. Eine in Claude Desktop archivierte Sitzung kommt auch über
  `claude-cli` nicht zurück; Desktop-Sitzungen ohne `cliSessionId` erscheinen nicht (sie können
  noch keine Nachricht über den Claude-Hook empfangen). Zeiten mehr als 5 Minuten in der Zukunft
  werden verworfen. Status je Quelle: `ok`, `fehlt`, `gesperrt`, `schema unbekannt`,
  `nicht lesbar: <Fehlerart>` (nie mit Pfad oder Ausnahmetext).
- **Nur Metadaten, nur lesend:** Kennung, Titel, Arbeitsordner und Zeit der letzten Nutzung.
  Nachrichten werden nicht gelesen (bei den `jsonl`-Dateien wird nur geparst, was `"custom-title"`
  oder `"ai-title"` enthält; die Tabelle `messages` wird nie abgefragt). SQLite-Dateien werden
  ausschließlich mit `mode=ro` und ausdrücklicher Spaltenliste geöffnet; passt das Schema nicht,
  meldet die Quelle „schema unbekannt“. Titel, Ordner und Kennungen werden nur lokal gelesen und
  nicht an Modelle weitergegeben; Nachrichten an Chats enthalten sie nicht.
- **Vorschlag:** `projekte.json` (je Thema Ordnerpräfixe und Stichwörter) und `zuordnung.json`
  (von Sebastian bestätigt, nur Claude- und Hermes-Chats) liegen im Datenordner. Rangfolge:
  bestätigt bzw. Paar (Codex), längstes Ordnerpräfix (ganze Pfadsegmente), Stichwort im Titel (nur
  wenn genau ein Projekt passt). Für Codex-Chats ist das Paar die Bestätigung: Bestätigen setzt das
  Paar des Themas (`aktiv` bleibt) und schreibt nichts in `zuordnung.json`.
- **Befehl:** `masterwechsel chats` druckt nur Quellenstatus und Zählwerte (keine Titel, Ordner oder
  Kennungen – auch für Agenten aufrufbar). `masterwechsel chats --liste` zeigt zusätzlich je Chat
  Werkzeug, die ersten 8 Zeichen der Kennung, Zeit, Vorschlag mit Grund und den Titel – nur für
  Sebastian, denn es zeigt persönliche Titel.

## Orbi (v0.7.0): Gedächtnis, Mehrschritt-Aufträge, Bestätigung

Orbi, der Sprachassistent von OrbitDesk, führt Änderungen nicht mehr „nebenbei“ aus. Ein Eingang
(`orbi_sitzung.antworten`) bedient den Live-Anruf, das Textfeld im Hauptfenster und `eingabe_senden`.

- **Gedächtnis:** die letzten 10 Wechsel (Äußerung, Antwort, Schritt-Ergebnisse) nur im Arbeitsspeicher, nie auf
  Platte. Darauf beziehen sich Sätze wie „und das gleiche auch für typefree“. Der Verlauf enthält Werkzeug, Thema, Rolle
  und ok/Fehler, keine Chat-Titel oder Kennungen.
- **Planer:** Für Handlungen (ändern, setzen, übergeben, löschen, umbenennen, anlegen, synchronisieren, Chat übernehmen,
  Mehrschritt-Sätze) schlägt das Modell (`deepseek/deepseek-v4.1-flash-1214`, ohne Stream, Temperatur 0, 8 s Zeitlimit) Schritte
  vor. **Der Code entscheidet:** `orbi_planer.validieren` lässt nur Werkzeuge der festen Liste zu (höchstens 12 Schritte),
  löst Themen exakt auf (nach Normalisierung plus feste Aliasse, **nie** per Teilstring oder Raten) und Rollen über feste
  Namen (Antigravity/Anti-Gravity/agy → `agy`). Unbekannt oder mehrdeutig ergibt eine Rückfrage, und es läuft nichts.
  **Hermes** wird nur gesetzt, wenn „Hermes“ in der aktuellen oder vorigen Äußerung steht.
- **Werkzeugliste:** lesend `status`, `kontingente`, `budgets`, `thema_ansage`, `wartende_tasks`, `limit_reset`; ändernd
  `thema_umbenennen`, `master_setzen`, `worker_setzen`, `pruefer_setzen`, `arbeitsweise_setzen`, `thema_uebergeben`,
  `thema_anlegen`, `goal_schritt_setzen`, `staende_synchronisieren`, `chat_uebernehmen`; löschend `thema_loeschen`,
  `goal_loeschen`. Jedes ruft dieselbe Funktion wie zuvor der Sprachbefehl-Zweig.
- **Bestätigung:** Orbi liest den geprüften Plan vor („Erstens … zweitens … Passt das?“, Text aus dem Code, nicht vom
  Modell). Nur lesende Pläne laufen sofort. Ändernde Pläne laufen bei „ja“, „passt“, „mach das“, „genau“, „okay“, „ja bitte“.
  Pläne mit Löschen verlangen „ja, löschen“ (ein einfaches „ja“ genügt nicht, der Plan bleibt stehen). „nein“, „abbrechen“,
  „stopp“, „doch nicht“ verwerfen. Alles andere („ja, aber nur typefree“) plant neu. Ein Plan verfällt nach 5 Minuten und
  beim Auflegen. Beim ersten Fehler stoppt die Ausführung; Orbi nennt, was lief, was scheiterte und was nicht ausgeführt wurde.
- **Ohne Modell** (kein Schlüssel, Ausfall, ungültige Antwort): nur die bisherigen Satzmuster als Einzelschritt, durch
  dieselbe Prüfung und wieder erst nach „ja“. Sonst: „Das habe ich nicht sicher verstanden, ich habe nichts geändert.“
- **Übergabe und Anstoßen:** `thema_uebergeben(…, anstossen=true)` stößt nur den **einen bestätigten** Chat des Zielwerkzeugs
  zum Thema an (Zuordnung `bestätigt` oder Codex-`Paar`; Vorschläge aus Ordner/Stichwort zählen nicht). Orbi meldet je
  Vorgangsphase wahrheitsgemäß: „abgeschickt, Empfang noch nicht bestätigt“ (`gesendet`), „liegt im Postfach, wartet auf
  Abholung“ (`im_postfach`), „Rolle gesetzt, Chat nicht angestoßen, weil …“ (`rolle_gesetzt`), bei `fehler`/`unklar` genau das,
  ohne zweiten Versuch. `von` („von Hermes zu Antigravity“) ist nur eine Vorbedingung gegen den aktuellen Master.
- **Datenschutz:** Alle Chat-Aufrufe von Orbi (Planer, Frage-Weg, Sprachveredelung) tragen `provider.data_collection = deny`.
  Chat-Titel, Ordner und Kennungen gehen nie ans Modell; Chat-Inhalte („Inhalt des Chats“, „welche Chats“, „Gedanken von X“,
  „neue Chats“) liest Orbi lokal vor, ohne Modellaufruf.
- **Grenzen:** Einzelnes Anstoßen eines Chats ohne Übergabe gibt es nicht (der Codex-Weg ist live nicht belegt). Bei einer
  Übergabe wird der **alte Chat nicht benachrichtigt** (kein Abgabe-Auftrag, `von_chat` bleibt leer). Fragen beantwortet Orbi
  weiter im Streaming-Weg, ohne etwas auszuführen.

## Orbi Sprachfluss (v0.7.1): zuverlässig zuhören, schneller antworten

Beschreibt, was `sprach_agent.FullDuplexVoicePipeline` und `orbi_sitzung` seit v0.7.1 tun. Gemessene Zeiten am echten
Mikrofon stehen noch aus (Live-Test mit Sebastian, Auswertung aus `orbi.log`).

- **Satzende:** Der Ruhepegel ist das 20-%-Quantil der letzten 150 Chunk-Pegel (3 s), begrenzt auf 0,002 bis 0,05. Er wird
  nach jedem aufgenommenen Chunk nachgeführt, auch mitten in einer Äußerung. Vor dem ersten Füllen gilt der Median der ersten 25
  Chunks nach der Begrüßung (in dieser halben Sekunde wird nichts erkannt). Die Historie füllt sich nicht, solange Orbi
  Audio abspielt (Antwort, Quittung, Begrüßung). Sprachbeginn: Pegel >= max(0,015; Ruhepegel x 2,5) über mindestens 3 Chunks
  in Folge. Stille: Pegel < max(0,010; Ruhepegel x 1,6). Die Äußerung wird nach 900 ms Stille abgegeben, spätestens nach 120 s.
- **Zuhören in DENKEN:** `_mic_loop` verarbeitet jeden Chunk sofort; die Transkription läuft entkoppelt in `_stt_loop`
  (`stt_queue`). Solange Orbi Audio abspielt, gilt nur die Barge-In-Regel (200 ms laut). Im Telefonmodus (#409)
  messen die ersten 200 ms jeder Sprechphase das Echo der eigenen Stimme, danach braucht ein Barge-In
  `max(0,04; Median-Echo × 2)`. Nach dem Sprechende und nach der Quittung startet 0,5 s lang keine neue Aufnahme.
  Eine echte akustische Echounterdrückung (AEC) gibt es nicht.
- **Zusammenführen:** Beginnt nach einer Abgabe neue Sprache, bevor Orbi den ersten Antwortsatz abspielt, wird der neue Text mit
  dem vorigen zu EINER Äußerung verbunden und der vorige Lauf zurückgenommen (`orbi_sitzung.antworten(..., lauf=, ersetzt=)`).
  Seit v0.7.2 entscheidet das **Ende der Sprache**, nicht das Eintreffen des Textes (die Erkennung liefert ihn typisch 1–2 s
  später) — siehe „Orbi Sprachfluss (v0.7.2)“.
  Zurückgenommen werden Verlauf-Eintrag und ein vom vorigen Lauf gesetzter oder verbrauchter ausstehender Plan. Nie verbunden
  werden Bestätigungen (ja, ja löschen, nein ...) und Folgesprache nach einem bereits ausgeführten ändernden Plan; dieser Plan wird
  durch neue Sprache auch nicht abgebrochen. Der Lauf eines Planers ist in der Pipeline immer höchstens einer; der nächste wartet
  auf das Ende des vorigen. Der erste Antwortsatz (nicht die Quittung) und ein Barge-In schließen das Fenster.
- **Spracherkennung:** `mai-transcribe-2` zuerst; ein leeres Ergebnis (HTTP 200) gilt als Stille, Whisper wird nur bei HTTP-Fehler
  oder Ausnahme (z. B. Zeitüberschreitung, Limit 8 s) befragt.
- **Frage-Weg:** Der Modellkontext (Status, Blocker, Chats je Harness, Themen) kommt während des Anrufs aus einem Cache, der beim
  Start, danach alle 20 s im Hintergrund und sofort nach jedem ausgeführten ändernden Plan neu gefüllt wird. Ist er ungültig oder
  älter als 60 s, wird synchron erzeugt wie zuvor.
- **Stimme:** Orbi spricht wahlweise mit **Klaus** (Standard, `microsoft/mai-voice-2-flash`), **Sadaltager** oder **Erinome**
  (`google/gemini-3.8-flash-lite-tts`); gewählt in den Einstellungen unter Orbi, gespeichert als
  `orbi_stimme` in `einstellungen.json`. Beide TTS-Aufrufe tragen `provider: {"zdr": true}`. Der Personal AI Agent bleibt bei Klaus.
- **Wiedergabe:** Antwortsätze werden als PCM (24 kHz, mono, 16 bit; Cache `audio_cache/<stimme>_<hash>.pcm`) erzeugt und über ein
  während des Anrufs offenes `sounddevice.RawOutputStream` abgespielt; Satz n+1 wird erzeugt, während Satz n spielt. Barge-In verwirft den
  Puffer sofort. Ohne `sounddevice` oder wenn PCM zweimal in Folge ausfällt, gilt der bisherige Weg (MP3 über PowerShell, zuletzt
  Windows-Stimme). Die Begrüßung und `sprechen()` außerhalb des Anrufs bleiben beim bisherigen Weg.
- **Sofortquittung:** Dauert es nach der Abgabe länger als 2,0 s bis zum ersten Antwortsatz, spielt Orbi „Moment.“ oder „Ich schau nach.“
  (beim Anrufstart vorab erzeugt). Höchstens eine je Äußerung; nie bei Bestätigungen, nie nachdem ein Satz kam, nie während
  Sebastian weiterspricht. Sie geht nicht in den Verlauf; während sie spielt, wird das Mikrofon ignoriert.
- **Anzeige:** Der Klaus-Text (`on_transkript("Klaus", ...)`) erscheint erst, wenn die Wiedergabe des Satzes beginnt. Wird ein Satz per
  Barge-In unterbrochen, kommt derselbe Text mit „(unterbrochen)“; nicht gesprochene Sätze erscheinen nie.
- **Log:** `orbi.log` im Datenordner (`%USERPROFILE%\.master-schalter\`, oder `ORBITDESK_DATEN`), Rotation 1 MB x 3. Zeilen wie
  `<Zeit> stt_fertig aeusserung=3 dauer_s=1.204 seit_abgabe_s=1.210 zeichen=42 fehler=keiner`. Stufen: `satzende`, `stt_fertig`,
  `erster_satz`, `tts_fertig`, `ton_startet`, `quittung`, `verbinden`, `fehler`, `weg`. Das Ereignis `weg` entsteht je Anfrage in
  `orbi_sitzung.antworten` (`art=lokal|planer|bestaetigung|sperre|llm`, `intent=<Name des Lesebefehls oder ->`, `zeichen=<Länge>`,
  ohne Wortlaut; Name aus `sprach_agent.lesebefehl_name`). Es werden nur Zahlen und kurze Kennwörter geschrieben,
  nie Transkripte, Antworttexte oder Schlüssel.
- **Version:** Der Fenstertitel trägt „OrbitDesk <Version>“.
- **Grenzen:** Kein Echtzeit-Sprachdienst mit Streaming-STT/TTS, keine Echo-Unterdrückung. Aus zusammengeführten Gedanken Aufgaben
  ableiten und ansagen ist nicht Teil von v0.7.1 (eigener Folgeschritt).
- **Datenschutz vor der Erkennung (`sprach_agent.stt_blockiert_grund`, Stand #163):** Ohne Fokus-Thema bzw. mit „(alle)“
  hört Orbi im Leitwarten-Modus zu, etwa für „Wer hat noch Kontingent?“. Kein Audio geht an die OpenRouter-Erkennung bei
  Sensibel-Modus, sensiblem Fokus-Thema (`personal-ai-agent`) oder sensiblen Audio-Metadaten. Erkannter Text mit
  sensiblem Thema geht nicht an das Antwortmodell. **Grenze:** Im Leitwarten-Modus wird das Audio erkannt, bevor sein
  Inhalt geprüft werden kann. Für Persönliches gilt deshalb: vorher den Sensibel-Modus (Zahnrad → Orbi) einschalten.

## Orbi Sprachfluss (v0.7.2): verstehen, zusammenführen, wirklich ändern

Behebt drei Befunde aus Sebastians Alltag mit der Sprachsteuerung (11.11.2026). Gilt zusätzlich zu v0.7.1.

- **Handlungsweiche (`orbi_sitzung._ZUSATZ_HANDLUNG`):** Gesprochene Kurzformen („mach“, „setz“, „stell“, „gib“, „schick“,
  „nimm“, „wechsle“, „synchronisier“ …) und Muster wie „als Master/Ausführer/Prüfer“, „gleich/um/raus/weiter/rüber“,
  „ab jetzt“, „nächster/nächsten Schritt“ gelten als Handlung und laufen über den Planer. Beleg vorher: 13 von 14 natürlichen
  Sprechweisen (u. a. „Mach den Master von typefree auf codex“) wurden als Frage eingestuft und erreichten den Planer nie.
  Reine Fragen („Wie ist der Stand?“) bleiben im Frage-Weg. Änderungen brauchen weiterhin Sebastians Bestätigung.
- **Zusammenführen am Sprechende (`sprach_agent._verbindung_erlaubt`):** Das Zusammenführungsfenster hängt nicht mehr an der
  Ankunft des Textes. Endete Sebastians Sprache vor dem ersten Antwortsatz (`_zeit_ton_start`), wird ihre Fortsetzung noch
  verbunden, auch wenn die Spracherkennung den Text erst danach liefert. Beleg aus `orbi.log` (echte Sitzung): Äußerung 25
  endete 09:27:37.524, der erste Antwortsatz begann 09:27:38.350, ihr Text kam 09:27:38.947 — kein einziges `verbinden`.
  Beim Zusammenführen verstummt der überholte Antwortsatz sofort (`klaus_engine.stoppen`), damit Sebastian nichts doppelt hört.
- **Abfragen mit echten Zahlen (`sprach_agent.kontext_bauen`):** Der Frage-Weg bekommt die gemessenen Kontingente mit
  („Aktuelle Kontingente (gemessen): …“). „Zeig mir die Kontingente“ antwortet damit aus den Messwerten, nicht aus dem
  Modellwissen. Der Kontext-Cache bleibt bei 20 s Hintergrund-Erneuerung / 60 s Höchstalter.
- **Tests:** `tests/test_orbi_sprachfluss.py::test_fortsetzung_endete_vor_sprechbeginn_wird_noch_zusammengefuehrt`,
  `::test_zusammenfuehren_stoppt_die_ueberholte_wiedergabe`, `::test_kontext_enthaelt_aktuelle_verbraeuche` und
  `tests/test_orbi_sitzung.py::test_natuerliche_sprechweisen_landen_beim_planer`.

## Ein Fenster, eigenes Symbol (#372)

Der Start sucht zuerst ein offenes, angemeldetes OrbitDesk-Fenster von Edge oder Chrome und holt es nach vorn. Nach
einem Serverneustart lädt es sich selbst neu. Ein Browser-Tab zählt nicht als Fenster. Verlangt das Fenster eine
Anmeldung, steht das im Titel, und der Start öffnet ein neues mit frischem Einmal-Code.

Das Symbol liegt in `src/orbitdesk/vendor/orbitdesk.ico`; `python -m orbitdesk.programmsymbol` zeichnet es
neu. Für die Desktop-Verknüpfung: Rechtsklick → Eigenschaften → Anderes Symbol → diese Datei wählen.

## Start und Autostart (Taskleiste)

- Start ohne Konsole: `.venv\Scripts\pythonw.exe -m orbitdesk.leiste`
- Abgekoppelter Starter (empfohlen; überlebt Terminal-Sitzungen, mit Protokoll und
  Doppelstart-Schutz): `%USERPROFILE%\.master-schalter\leiste_starten.cmd`.
  Protokolle: `leiste.log` (Fehler, u. a. Messfehler mit Zeitstempel; bei Claude mit Fehlerart `http`/`netz`/`antwort`/`speichern` bzw. `anmeldung_fehlt`/`anmeldung_defekt`/`anmeldung_abgelaufen`/`anmeldung_abgelehnt` und ggf. HTTP-Code) und `leiste-ausgabe.log`.
- Autostart: Verknüpfung im Startmenü-Startup-Ordner (`OrbitDesk-Leiste.lnk`) startet genau
  eine Leiste bei jeder Anmeldung.
- Nach tiefem Energiesparen kann das Taskleisten-Symbol verschwinden — Doppelklick auf den Starter
  genügt; die Erholung per Aufwach-Aufgabe ist als nächster Schritt vorgesehen.

## Woher die Zahlen kommen

Codex wird aus lokalen Sitzungsdateien gelesen und (seit v0.5.1) zusätzlich aktiv gemessen. Claude wird
über den OAuth-Usage-Endpunkt gemessen und das Ergebnis lokal zwischengespeichert.

- **Codex** schreibt seine Kontingente in die eigenen Sitzungsdateien
  `~/.codex/sessions/**/rollout-*.jsonl` (Ereignis `token_count`, `limit_id: "codex"`).
  Gelesen werden nur Zeilen mit `"rate_limits"`; übernommen werden nur Zahlen — für den
  Verbrauch ausschließlich Werte von 0 bis 100 (negativ, über 100, nicht endlich oder fehlend
  heißt „unbekannt" und löst nie einen Versand aus). Neue Werte
  entstehen nur, wenn Codex arbeitet — deshalb steht immer „Stand" dabei. Ein Fenster, dessen
  Rücksetzzeit vorbei ist, wird im Kontingentmenü als „zurückgesetzt" angezeigt. Bis ein
  neuer Messwert vorliegt, zeigen Tooltip und Balken weiterhin 0 %; das ist ein bekannter
  Fehler. Die Lage wertet das Fenster als unbekannt und nennt den Grund.
- **Codex, aktive Messung (v0.5.1)**: Sitzungsdateien sind nur frisch, solange Codex arbeitet. Arbeitet
  Claude und Codex ruht, wäre die Messung veraltet und die Automatik (verlangt eine Codex-Messung
  von höchstens 10 Minuten) würde nie auslösen. Deshalb startet `masterwechsel codex-messen` (und der
  Takt der Taskleiste) `codex.exe app-server` (Argumentliste ohne Shell, ohne Konsolenfenster, stderr
  verworfen, Umgebung ohne API-/Token-Schlüssel, Arbeitsordner ein leerer Ordner), schickt `initialize`,
  die Benachrichtigung `initialized` und `account/rateLimits/read` (Zeile je Nachricht, Frist 20 s) und
  beendet den Prozess samt allen Nachkommen **immer** wieder: unter Windows über ein Jobobjekt (greift auch, wenn der
  Elternprozess zuerst endet; `taskkill /T` fände die Kinder dann nicht mehr), sonst `taskkill /PID <eigene PID> /T /F`
  bzw. die eigene Prozessgruppe. Die Bereinigung ist hart zeitbegrenzt (Gnadenfrist 0,5 s + 5 s Kill-Wartezeit + 3 s
  Einsammeln des Lesefadens); `stdout` wird nie geschlossen, solange der Lesefaden liest (das würde unbegrenzt blockieren) —
  scheitert die Bereinigung, meldet die Messung „Bereinigung fehlgeschlagen“, statt zu hängen. Das kostet keine Tokens.
  Die beiden Fenster werden nach `windowDurationMins` zugeordnet (300 → „5h“, 10080 → „Woche“), nicht nach
  Position; Fenster mit anderer Dauer werden ignoriert (ein Ausweichdatensatz `rateLimitsByLimitId["codex"]` muss selbst
  zu `codex` gehören), fehlt eines der beiden oder liegt `usedPercent`
  außerhalb 0–100, ist die Messung ein Fehler und die vorhandene Datei bleibt unverändert. Gespeichert
  werden **nur** Prozent, Rücksetzzeit und Messzeit in `~/.master-schalter/codex-kontingent.json`
  — keine Kontofelder (Plan, Credits, Namen); Fehlertexte sind feste Texte mit Fehlerklasse
  („Codex-Messung fehlgeschlagen (Zeitüberschreitung)“), nie Text aus der Antwort. Der Takt misst höchstens
  alle 60 s und zusätzlich vor der Automatikprüfung, wenn die frische Claude-Messung die Schwelle
  erreicht und der Codex-Stand älter als 120 s ist; die Messung läuft im Messfaden.
  `signale.codex_lesen` nimmt den **neueren** Stand aus Sitzungsdateien und aktiver Messung (eine Messzeit
  mehr als eine Minute in der Zukunft wird ignoriert).
  **Bekannte Grenze:** Das Protokoll von `codex.exe app-server` ist eine Schnittstelle der Codex-App und kann
  sich ändern; ein Fehlschlag zeigt sich nur im Log (`leiste.log`) und dadurch, dass der Codex-Stand nicht
  frisch wird.
- **Claude Code**: `masterwechsel claude-messen` fragt
  `https://api.anthropic.com/api/oauth/usage` ab und speichert nur die beiden geprüften
  Prozentwerte und Rücksetzzeiten in `~/.master-schalter/kontingent-claude.json`.
  Beim Start des Taskleistensymbols, auf Klick und standardmäßig jede Minute wird
  gemessen; `claude_takt_min` in `einstellungen.json` kann auf 1–60 Minuten gesetzt werden.
  HTTP 429 verschiebt weitere Versuche bis zum nächsten Erfolg auf fünf Minuten. Der Access-Token
  wird zur Laufzeit aus `~/.claude/.credentials.json` gelesen, nur im Speicher verwendet und nie
  gespeichert, protokolliert oder angezeigt. Der Refresh-Token wird nicht verwendet oder erneuert.
  **Bekannte Grenze:** Der OAuth-Usage-Endpunkt ist eine inoffizielle Schnittstelle und kann sich
  ändern — ab 16.10.2026 liefert er ein leeres Fenster als `utilization: 0.0, resets_at: null`; das
  wird seit v0.3.3 als **0 %** gelesen (mit Verbrauch > 0 bleibt eine fehlende Rücksetzzeit weiter
  ungültig). Bei abgelaufener Anmeldung bleibt der bisherige Messwert mit Stand erhalten. Werte lassen
  sich weiterhin mit `masterwechsel claude-kontingent …` von Hand eintragen.
  **Selbsterneuerung bei abgelaufenem Zugang (Entwicklungsstand):** Endet eine Messung mit
  `anmeldung_abgelaufen`, startet `claude_messen.messen` (also jeder Messweg: Leiste, `claude-messen`,
  Automatik) `claude auth status` (`claude_anmeldung.erneuern`: ohne Konsole, Ein-/Ausgabe nach `DEVNULL`,
  nichts wird gelesen oder protokolliert, nach 30 s wird der Prozessbaum beendet – auch `taskkill` ohne
  Konsolenfenster –, wirft nie) und liest danach
  genau einmal neu. Das geschieht höchstens **einmal je 30 Minuten über alle Prozesse**: nicht blockierende
  Sperre `<datenordner>/claude-erneuerung.lock` (belegt ⇒ kein Versuch), Zeitstempel
  `<datenordner>/claude-erneuerung.json` (näher als 30 min an der Uhrzeit, davor oder danach ⇒ kein Versuch; die
  Uhrzeit wird erst unter der Sperre genommen); der neue Zeitstempel wird **vor** dem Start geschrieben, lässt er sich
  nicht schreiben, gibt es keinen Versuch. Eine kaputte Datei oder ein Zeitstempel mehr als 30 min in der Zukunft
  (falsche Uhr) gilt als alt. Andere Fehlerarten (fehlt, defekt, abgelehnt, HTTP, Netz) lösen nie
  eine Erneuerung aus. Bleibt der Zugang abgelaufen, steht in `messfehler.json` bzw. im Master-Status „Claude-Messzugang
  abgelaufen – automatische Erneuerung um HH:MM ohne Erfolg; Claude Code auth login --claudeai ausführen“.
  **Nicht belegt:** Ob `claude auth status` den OAuth-Token wirklich erneuert, ist eine Vermutung (am 28.10.2026
  scheiterte die Messung von 00:03 bis 02:40 mit `anmeldung_abgelaufen` und lief nach einem CLI-Aufruf wieder).
  Beim nächsten Ablauf erkennt man die Wirkung so: bleibt `messfehler.json` ohne Claude-Eintrag, hat die
  Erneuerung gewirkt; steht dort „ohne Erfolg“, hilft nur `claude auth login --claudeai` von Hand. Der
  Refresh-Token selbst wird von master-schalter weiterhin nicht gelesen.

## Einrichten

```powershell
cd "02_Softwareentwicklung_IT\OrbitDesk"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[leiste,dev]"
```

Optionaler Ersatzweg: Die bestehende Statuszeile in Claude Code kann weiterhin Werte
schreiben (z. B. über `.claude/settings.local.json`):

```json
"statusLine": { "type": "command", "command": "\"<Pfad>/.venv/Scripts/masterwechsel.exe\" statuszeile" }
```

### OrbitDesk Web unter Linux (#346)

Unter Linux läuft die Weboberfläche mit Projekten und Zielen. Python 3.12 ist geprüft. Im Projektordner:

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/masterwechsel web --port 8765
```

Claude Code, Codex und Antigravity werden gefunden, wenn `claude`, `codex` oder `agy` im Suchpfad liegen. Die Anmeldung geht
nur vom selben Rechner aus, von einem anderen Rechner also über einen SSH-Tunnel. Taskleisten-Symbol, Fensterkacheln und Orbis
Mikrofon gibt es nur unter Windows. Die CI startet den Server unter Linux, prüft ihn mit
`scripts/web_probe.py` und lässt dort alle Tests laufen.

### Programm-Paket `orbitdesk.exe` (#412)

Ein Tag `orbitdesk-vX.Y.Z` baut die EXE und legt einen Release-Entwurf an. Vorher startet die CI das Paket und prüft es mit
`scripts/web_probe.py --paket dist/orbitdesk.exe`; das geschieht auch bei jedem Pull Request. Ohne Argumente öffnet die EXE das
Hauptfenster und zeigt das Symbol in der Taskleiste. Sie liegt in keinem Repo. Deshalb einmal angeben, wo der Arbeitsordner
liegt, sonst bleiben Issues und Projekte leer:

```powershell
[Environment]::SetEnvironmentVariable("ORBITDESK_REPO", "<Pfad zum Repo>", "User")
```

**Rückweg:** Die EXE eines älteren Release starten. Entwürfe bis v0.10.31 starten den Webserver nicht. Im Alltag läuft
OrbitDesk weiterhin aus dem Quellordner. Das Mikrofon für Orbi ist nicht im Paket.

### Optional: Start bei der Windows-Anmeldung

Für einen Benutzer-Autostart kann eine eigene Verknüpfung im Windows-Ordner für
Benutzer-Startprogramme angelegt werden. `Win+R` drücken, `shell:startup` eingeben und
im geöffneten Ordner eine Verknüpfung mit diesen Eigenschaften erstellen:

- **Ziel:** `"<Projekt>\.venv\Scripts\pythonw.exe" -m orbitdesk.leiste`
- **Ausführen in:** `<Projekt>` (der Ordner mit `pyproject.toml`)

`pythonw.exe` startet das Taskleistensymbol ohne Konsolenfenster. Zum Deaktivieren nur
die eigene Verknüpfung `Master-Schalter.lnk` aus diesem Benutzer-Startordner entfernen.
Das Programm bringt dafür kein eigenes Autostart-Menü und kein Einrichtungs-Skript mit;
die Verknüpfung wird von Windows ausgeführt. Die auf diesem Rechner eingerichtete
Benutzer-Verknüpfung benötigt keine Administratorrechte.

v0.3.0 führte die automatische Übergabe ein; die Automatik bleibt standardmäßig aus, bis sie per `masterwechsel automatik an` eingeschaltet wird (der frühere Menühaken ist in v0.3.2 entfallen).

## Benutzen

```powershell
# Taskleisten-Symbol ohne Konsolenfenster starten
.\.venv\Scripts\pythonw.exe -m orbitdesk.leiste

# Master-Status (Konsole oder Remote-Sitzung): Verbrauch, Lage, Themen, Sitzungen – nur lesend
.\.venv\Scripts\masterwechsel.exe status

# „Wartet worauf“ melden (erscheint im Master-Status) und wieder entfernen
.\.venv\Scripts\masterwechsel.exe warte master-schalter Freigabe Vibe-Modus
.\.venv\Scripts\masterwechsel.exe warte master-schalter --fertig

# alle Themen (außer Hermes) nach Kontingent und wieder zurück auf die gemerkten Rollen
.\.venv\Scripts\masterwechsel.exe alle kontingent
.\.venv\Scripts\masterwechsel.exe alle zurueck

# 4-Harness-Kaskade prüfen (nur lesend), trocken testen oder Rückweg schalten (#273)
# (trocken: „Vorprüfung ok (…)“ = Übergabepunkt-Vorprüfung wie im Echtlauf bestanden, kein Versand;
#  Kandidaten ohne freies Ziel erscheinen als Blocker `kein_freies_ziel` mit Grund je Harness)
.\.venv\Scripts\masterwechsel.exe kaskade-status --json
.\.venv\Scripts\masterwechsel.exe kaskade-pruefen --trocken
.\.venv\Scripts\masterwechsel.exe kaskade-rueckweg an

# Rollenprofil inkl. Kaskadenkette und aufgelöstem Worker lesen
.\.venv\Scripts\masterwechsel.exe profil orbitdesk --json

# Claude-Kontingent über die OAuth-API messen
.\.venv\Scripts\masterwechsel.exe claude-messen

# Codex-Kontingent aktiv messen (kein Tokenverbrauch)
.\.venv\Scripts\masterwechsel.exe codex-messen

# aktiven Master, Lage und Rollen anzeigen
.\.venv\Scripts\masterwechsel.exe master

# Master wechseln und technisches Übergabepaket schreiben
.\.venv\Scripts\masterwechsel.exe wechsel codex --hinweis "Nur technische Hinweise"

# Claude-Werte von Hand eintragen (Ersatzweg ohne Statuszeile)
.\.venv\Scripts\masterwechsel.exe claude-kontingent --fuenf 90 --woche 70 --reset-fuenf 2026-10-14T18:40:00Z --reset-woche 2026-10-18T21:00:00Z

# Arbeitsweise Vibe eines Themas ein- oder ausschalten (nur von Hand; braucht Ausführer Claude)
.\.venv\Scripts\masterwechsel.exe vibe engineering an
.\.venv\Scripts\masterwechsel.exe vibe engineering aus

# Rollenvorgabe eines Themas lesen (verbindlich vor jedem neuen Workerauftrag)
.\.venv\Scripts\masterwechsel.exe profil engineering --json

# Ausführer samt Modell vorgeben
.\.venv\Scripts\masterwechsel.exe worker-setzen engineering codex
.\.venv\Scripts\masterwechsel.exe modell-setzen engineering gpt-6-luna

# Modellkataloge anzeigen und frisch abgleichen
.\.venv\Scripts\masterwechsel.exe modelle
.\.venv\Scripts\masterwechsel.exe modelle codex --aktualisieren

# Wechselassistent: Thema vom alten an den neuen Chat übergeben, dann weiterführen
.\.venv\Scripts\masterwechsel.exe uebergeben engineering codex --von claude:<Kennung> --nach codex:<Kennung>
.\.venv\Scripts\masterwechsel.exe fortsetzen

# Hauptfenster öffnen (Übergabe von Hand: Zahnrad)
.\.venv\Scripts\masterwechsel.exe fenster
```

Bei abgelaufenem oder vom Server abgelehntem lokalem Claude-Messzugang kann in den Einstellungen
bei „Claude“ **Anmelden** gewählt werden. Unter Windows öffnet das die offizielle Claude-Code-Anmeldung
(`claude auth login --claudeai`) in einem eigenen Konsolenfenster. Nach erfolgreichem Prozessende wird nur
eine neue Messung angefordert; erst deren tatsächlicher Erfolg bestätigt, dass die Kontingentwerte wieder
gelesen werden können. Der lokale Access-Token-Fehler sagt nichts darüber aus, ob Claude Desktop abgemeldet
ist oder das Abo abgelaufen ist. Die Selbsterneuerung (siehe „Claude Code“ oben) ist ein Versuch ohne belegte Wirkung; der
interaktive Login bleibt der sichere Weg. Ist
`CLAUDE_CONFIG_DIR` nicht gesetzt oder leer, gilt der Standardordner `~/.claude`; andernfalls wird dieser
Konfigurationsordner sowohl für Messung als auch CLI-Anmeldung verwendet.

Frische Claude-Werte aus der unabhängigen nativen Statuszeile bleiben bei einem Fehler der OAuth-Messung
nutzbar; zu alte Stände werden als **veraltet** markiert. Die bestehende Frischeprüfung der Automatik
bleibt maßgeblich. Die Windows-Autostart-Einrichtung ist von diesem Loginweg unabhängig und bleibt ein eigener
offener Punkt.

Einstellungen: `~/.master-schalter/einstellungen.json`, z. B.
`{"schwelle": 90, "claude_takt_min": 5, "automatik": false, "automatik_weg": "alt"}`. Die Schwelle liegt bei 1–100 (in den
Einstellungen 80, 90, 95, 97 oder 100; Standard 97), der Messungstakt bei 1–60 Minuten
(Standard 1), die Automatik ist ein Wahrheitswert (Standard aus), der Automatik-Weg ist `alt` oder `assistent`
(Standard `alt`). Die Paare liegen unter
`~/.master-schalter/paare.json`, die Vorgänge unter `~/.master-schalter/vorgaenge.json`.
Für Tests lassen sich die Ordner per Umgebungsvariable umlenken:
`ORBITDESK_DATEN`, `ORBITDESK_CODEX_SESSIONS`, `ORBITDESK_REPO`,
`ORBITDESK_CODEX`.

Der Datenordner liegt bewusst unter `%USERPROFILE%` und **nicht** unter `%LOCALAPPDATA%`:
Claude- und Codex-App sind MSIX-Pakete, deren Kindprozesse je Starter in
`AppData\Local\Packages\…` umgeleitet werden — dort läse jeder Starter einen anderen Zustand.

## Aufbau

```
src/orbitdesk/
  zustand.py   Aktiven Master und letzten Wechsel lokal speichern; Sperren (global und je Thema)
  modi.py      Rollenprofile v2 je Thema (Master, Ausführer, Modell) und fail-closed Themenbesitz
  arbeitsweise.py  Arbeitsweise je Thema (`protokoll`|`vibe`, `arbeitsweise.json`), nur von Hand geschrieben
  modelle.py   Modellkataloge der installierten Werkzeuge lesen/abgleichen (lokaler Metadatencache)
  rollen.py    Lage und Besetzung gemäß AGENTS.md bestimmen
  uebergabe.py Technische Metadaten als Übergabepaket schreiben (auch minimal, ohne Pläne)
  wechsel.py   Wechsel unter Themensperren ausführen: Paket, dann Zustand; Rückwechsel entwertet
  paare.py     Paare aus Thema, Codex-Chat und laufender Übergabedatei
  fenster_modell.py  Ansichtsmodell der Übergaben: Momentaufnahme, Chat-Auswahl, Zustellhinweise, Klartext, Aktionen
  assistent.py Wechselassistent: übergeben und fortsetzen (Abgabe, Frist, Rolle, Zustellung)
  assistent_vorgaenge.py  Vorgänge des Assistenten (`assistent.json`), Phasen, Quittung, Wiederaufnahme
  postfach.py  Postfach für Claude-/Hermes-Chats und feste Nachrichtentexte
  protokoll.py Entscheidungsprotokoll `protokoll.jsonl` (ohne Kennungen)
  claude_hook.py  Command-Hook für Claude Code: Postfach und Aufträge abholen, Status melden
  auftraege.py Aufträge eines Masters an eine Claude-Sitzung (Verweis auf eine `.hermes/`-Datei)
  status.py    Statusregister `status/<werkzeug>-<kennung>.json` (`arbeitet` | `ruht`)
  chat_register.py   Zuletzt benutzte Chats (nur Metadaten, nur lesend) aus Claude Code, Codex, Hermes
  chat_zuordnung.py  Projekte, bestätigte Zuordnung und Projekt-Vorschläge je Chat
  vorgaenge.py Vorgänge je Paar und Limitfenster (Phase, Kennung, Lauf-Kennung)
  besitz.py    Besitzmarkierung `<thema>.master` (claude / reserviert / codex); `exklusiv_schreiben` legt sie ohne Überschreiben an
  automatik.py Entscheidung (faellige) und Ablauf der Automatik unter der Themensperre; Weg alt oder assistent
  codex_senden.py  Paket bauen und den Auftrag an `codex.exe queue` übergeben
  ack.py       Bestätigung des Zielchats aus den Rollout-Dateien lesen
  signale.py   Kontingente lesen und Claude-Messwerte sicher lokal speichern; Messfehler-Status `messfehler.json`
  claude_messen.py  Claude OAuth-Usage messen und Werte validieren
  codex_messen.py   Codex aktiv messen (`codex.exe app-server`, Prozent und Rücksetzzeit; Prozess immer beendet)
  kurz.py      Master-Status für den Chat (`masterwechsel status`, Alias `kurz`), nur lesend; Bausteine auch für die Einstellungen
  uebersicht_modell.py  Modell der Einstellungen: Aufnahme, Repo-Ort, Aktionen mit Rückfragetext
  wartet.py    „Wartet worauf“ je Thema (`masterwechsel warte`), angezeigt im Master-Status
  alle.py      Sammelbefehl `masterwechsel alle kontingent|zurueck` (Merkdatei, Hermes ausgelassen)
  anzeige.py   Texte für Tooltip („Lage … · Claude n % · Codex n % verbraucht“), Benachrichtigung; Schwelle und Automatikschalter
  symbol.py    Bild des Symbols (drei Balken mit Oder-Anzeige, Pillow; Statusfarbe auch für die Einstellungen)
  leiste.py    Taskleisten-Symbol (pystray) — Linksklick öffnet das Hauptfenster
  mobile_server.py  Webserver: Adressen als Tabelle, je Adresse eine Methode, davor Rechner, Schlüssel und Herkunft
  leitwarte_ui.py   Setzt die Weboberfläche aus den Dateien in `oberflaeche/` zusammen
  oberflaeche/      `seite.html`, `stil.css` und das JavaScript in nummerierten Teilen (Kontingente, Chat, Hangar, Orbi …).
                    Die Nummer ist die Reihenfolge, alle Teile teilen sich ihre Variablen. Nach einer Änderung OrbitDesk neu starten.
  cli.py       Befehlszeile `masterwechsel`
tests/         pytest, nur synthetische Dateien
```

Der Kern (`signale`, `anzeige`, `paare`, `vorgaenge`, `besitz`, `automatik`, `codex_senden`,
`ack`, `cli`, `fenster_modell`) nutzt nur die Standardbibliothek; `pystray` und `Pillow` braucht nur die Taskleiste.

## Prüfbefehl

Vollständige Suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

**Versteht Orbis Modell noch, was gemeint ist?** (`scripts/orbi_bewertung.py`, #132): Zwölf erfundene Sätze gehen mit Orbis echter Anweisung an das
Modell, feste Regeln prüfen Werkzeug, Projekt und Zahl der Schritte. Ausgeführt wird nichts. Der Lauf braucht den OpenRouter-Schlüssel in der Umgebung,
startet nur von Hand und lohnt sich vor einer neuen Modellfassung oder nach Änderungen an der Anweisung.

```powershell
.\.venv\Scripts\python.exe scripts\orbi_bewertung.py --modell deepseek/deepseek-v4.1-flash-1214
```

**Tests vom fremden Prüfer** (`scripts/fremdtest.py`, #872): In den Spuren Normal und Voll schreibt ein Programm aus einer anderen Modellfamilie
eigene Tests für den neuen Teil. Es bekommt das Ziel aus dem Issue und die Änderung am Programmcode, nicht die Begründung oder die Tests des Entwicklers.

```powershell
.\.venv\Scripts\python.exe scripts\fremdtest.py schreiben 872 --pruefer codex      # schreiben lassen, dann ohne und mit der Änderung ausführen
.\.venv\Scripts\python.exe scripts\fremdtest.py nachbessern 872 --hinweis "…"      # einmal: einem roten Test begründet widersprechen
```

Die Tests bleiben als `tests/test_fremd_<nr>.py` im Projekt. Eine Prüfsumme zeigt, ob jemand sie geändert hat. Erlaubt ist das nur mit
`fremdtest.py anpassen <nr> --hinweis "<Grund>"`, und der Grund erscheint im Bericht. Löschen braucht einen Grund in `tests/fremdtests_entfernt.txt`. Auf GitHub führt ein eigener Prüfschritt neue Dateien ohne und mit der Änderung
aus: Ist kein Test ohne die Änderung rot oder einer mit ihr, wird der Pull Request rot. Er heißt „Eigene Tests vom Prüfer: <Anzahl>“, steht auch in der
Liste am Shuttle und nennt, wie viele neue Python-Zeilen berührt werden. JavaScript ist darin nicht messbar. Fremder Testcode läuft in Kopien mit leerem
Benutzerordner, ohne Schlüssel und nur mit erlaubten Importen. Das schützt vor Versehen, eine Sandbox ist es nicht.

Schnelle **Bereichstests** (`scripts/testbereiche.py`, #176) für gezielte Änderungen — jede Testdatei ist genau einem der vier Bereiche zugeordnet:

```powershell
.\.venv\Scripts\python.exe scripts\testbereiche.py --alle      # alle vier Bereiche gleichzeitig
git diff --name-only HEAD | .\.venv\Scripts\python.exe scripts\testbereiche.py --passend   # Kurztest wie vor dem Commit (#605)
.\.venv\Scripts\python.exe scripts\testbereiche.py --pruefen
.\.venv\Scripts\python.exe scripts\testbereiche.py --run uebersicht_github
.\.venv\Scripts\python.exe scripts\testbereiche.py --run uebergaben
.\.venv\Scripts\python.exe scripts\testbereiche.py --run quoten
.\.venv\Scripts\python.exe scripts\testbereiche.py --run orbi
```

Messung am 23.12.2026 (v0.10.83, lokal unter Windows): alle 3.446 Tests nebeneinander in gut **9 Minuten**, nacheinander **14 Minuten**. Ältere Messung: Der Bereich `orbi` (15 Testdateien, 401 Tests) lief in **83,5 s**, gegenüber der seriellen Gesamtsuite (**2.538 Tests in 727,4 s**). In GitHub Actions (`.github/workflows/orbitdesk.yml`) laufen alle vier Bereiche parallel als Matrix-Jobs; `release` (`needs: test`) und der Pflicht-Sammelcheck `OrbitDesk ok` (`needs: [changes, test]`) werden bei jedem fehlgeschlagenen Bereich angehalten.

Im Git-Haken `.githooks/pre-commit` läuft der **Kurztest** (`--passend`), sobald Code dieses Projekts committet wird: Grundtest,
geänderte Testdateien, gleichnamige Tests geänderter Module und bis zu zwölf Testdateien, die eine geänderte Funktion beim Namen nennen (#664). Nach zwei Minuten beginnt außer dem Grundtest kein
weiterer Test mehr, die Ausgabe nennt die Zahl und die Dateien. Tests mit der Marke `nur_github` (Chrome) lässt er aus. Die volle Suite prüft GitHub vor jedem Merge. Voller Lauf auf dem
PC: `ORBITDESK_ALLE_TESTS=1` vor dem Commit setzen.

## Fahrplan

| Version | Inhalt |
|---|---|
| v0.5.1 | Codex-Kontingent wird aktiv gemessen (`codex_messen`, CLI `codex-messen`, Takt der Leiste alle 5 Minuten und vor der Automatikprüfung); `codex_lesen` nimmt den neueren Stand aus Sitzungsdateien und Messung — Entwicklungsstand |
| **v0.5.0** | Wechselassistent: Ablauf, Postfach, Claude-Hook, Chatliste, Wechselfenster, Menü nach E9, Takt und Windows-Hinweise, Automatik wahlweise über den Assistenten — **veröffentlichter Stand** |
| v0.4.1 | Claude-Katalog mit nativem `claude.exe`; Tests unabhängig von der installierten Claude-Version |
| v0.4.0 | Rollen und Ausführermodelle je Thema (Profil v2), dynamische Modellkataloge von Claude Code und Codex, Menü mit Master-/Ausführer-/Modellwahl und „Modelle aktualisieren", CLI `profil`/`master-setzen`/`worker-setzen`/`modell-setzen`/`modelle`, sichere Prozessbaumbereinigung, NT-Pfadpräfix-Härtung |
| v0.3.5 | Menüwechsel außerhalb des Traycallbacks; parallele und direkte Wechsel werden während Dialog und Wechsel unterdrückt |
| v0.3.4 | Arbeitsmodus je Thema, Hermes-Schutz, natives Codex-gpt-6-luna-Code-Worker-Protokoll |
| v0.3.3 | Claude-Messung versteht die neue API-Form (leeres Fenster `0.0/null` → 0 %); Prüfer-Rolle ohne Luna (Input-Preis 5x) |
| v0.3.2 | Rückgabe an Codex (manuell, mit Bestätigungsdialog), Menü aufgeräumt (Automatik-Haken entfällt, „Jetzt prüfen" in „Aktualisieren"), Startfestigkeit |
| v0.1.1 | Kontingentwerte nach Reset, Messalter und Anzeigegrenzen korrigieren |
| v0.1.0 | Kontingent-Anzeige beider Master |
| v0.3.0 | Automatische Übergabe Claude → Codex: Paare, sicherer Übergabepunkt, Handschlag, Sperren, ACK, Datenschutz-Paket (Sebastians Freigabe 15.10.; Abschnitt „v0.3.0 im Detail" des Plans). Standardmäßig aus. |
| v0.2.1 | Hermes als dritter Master wählbar (Zustand, Menü, CLI; ohne Balken) |
| v0.2.0 | Masteranzeige, Lage und Besetzung, Wechsel per Klick, technisches Übergabepaket, Menüschwelle |
| v0.3.1 | Hermes-Prüfsitzungen benennen, registrieren und nach Abschluss archivieren; Übergabepaket um Issues und Prüfrunden ergänzen |
| danach | Automatischer Rückweg Codex → Claude und weitere Ausbaustufen |

### Codex-Übergabe und Weckstatus

OrbitDesk unterscheidet die Annahme der Nachricht in der Codex-Warteschlange von der Quittung des Zielchats.
Meldet Codex einen gescheiterten Resume, zeigt OrbitDesk „Nachricht eingereiht · wartet auf Weckung“.
Nach 60 Sekunden ab Versandbeginn zeigt es „Weckung unbestätigt“. Der bestehende Auftrag bleibt prüfbar.

Beim Weg über den Wechselassistenten zeigt der Statuskreis vier Stufen: eingereiht, im Codex-Chat angekommen,
Übernahme bestätigt und Arbeit begonnen. Für den Arbeitsbeginn zählt ein eigenes `START <Vorgang>` nach der
passenden Quittung. Die angezeigte Uhrzeit stammt aus dem Zielchat. Der Beleg bleibt lokal und enthält
Zeitpunkte, Vorgangs- und Chatzuordnung sowie einen Hash der Nachricht.
Eine gültige Quittung des registrierten Chats kann ihn bei gültiger Besitzmarke weiterhin bestätigen.
Beide Lesewege — Statusanzeige und ACK-Suche — lesen das Rollout ohne die Themensperre; unter der Sperre werden
nur Vorgang, Zielbindung, Besitzmarke und die Übereinstimmung von Thread und Versandzeit geprüft. Bei großen
Protokollen (gemessen 191 MiB) blockiert die Anzeige damit keine Quittung mehr.
Die Protokolldatei selbst findet `pfadsuche.py` (#381): je Wurzelordner ein Verzeichnis im Speicher, neu eingelesen
werden nur Ordner mit geändertem Änderungszeitpunkt. Das Ergebnis entspricht einer Vollsuche zum selben Zeitpunkt.

## Wechselt mein Thema bei Limit? (#387)

Die **Einstellungen** nennen, wie viele Projekte bei Limit automatisch wechseln, und je Projekt den
Grund, wenn nicht. Ein Thema wechselt nur, wenn alles zutrifft: Automatik an, Master „nach Kontingent“, Auto-Freigabe
an (falls es ein Codex-Paar hat), ein verbundener Chat in einem anderen freien Programm. Feste Master bleiben immer
stehen, sensible Themen gehören zu Hermes. Beim echten Wechsel muss der abgebende Chat zusätzlich einen frischen
Übergabepunkt gesetzt haben.

Ist ein Programm im Limit, steht der Hinweis über dem Pult: mit ausgeschalteter Automatik als Frage („Ja, Automatik an“
oder „Nein, selbst wählen“), sonst mit der Wirkung und **Selbst wählen**. `kaskade.wechsel_aussicht` rechnet dafür mit
der Prüfung des echten Laufs unter der Annahme, das jetzige Programm sei im Limit.

## Übergabe mit Zusammenhang (#279)

Ist ein Programm im Limit, kann es seine Übergabenotiz nicht mehr selbst schreiben. OrbitDesk ergänzt sie dann, wenn alles belegt ist:
Limit frisch gemessen, genau ein Chat verbunden, genau ein Arbeitsordner, fünf Minuten Ruhe in Chat und Dateien, Besitz unverändert.
Der erste Takt schreibt die Notiz, frühestens der nächste übergibt. Fehlt etwas, bleibt alles stehen und der Grund steht am Shuttle.

Der eingefügte Block nennt Aufgabe und Plan aus dem Issue, Ziel, Branch, HEAD, ungesicherte Dateien (nur die Zahl) und den Pull Request.
Der übrige Text der Notiz bleibt erhalten, die vorige Fassung liegt unter `notiz_sicherung` im Datenordner. „In X fortführen“ schreibt
denselben Block vor dem Wechsel; gelingt das nicht, startet nichts.

| Einstellung | Vorgabe | Wirkung |
|---|---|---|
| Letzte Wünsche aus dem Chat mitgeben | aus | Die letzten drei Wünsche und die letzte Antwort gehen an den Anbieter des übernehmenden Programms. |

Findet der Filter in diesem Text etwas Persönliches, einen Schlüssel, einen Pfad, eine Mailadresse oder eine Telefonnummer, geht gar nichts
aus dem Chat mit. Das gilt auch, wenn die Namensliste oder das Prüfprogramm fehlt. Ein Filter kann nicht jede persönliche Formulierung
erkennen. Aus Hermes und sensiblen Projekten wird nie gelesen, und an Hermes geht nie Chattext.

**Weiter, sobald frei** (am Shuttle im Limit) wartet auf das eigene Programm. OrbitDesk misst nach und weckt den verbundenen Chat genau
einmal. Übernimmt vorher ein anderer Chat, entfällt das Warten, spätestens nach acht Tagen auch.

Am Shuttle steht die Stufe der Übergabe: vorbereitet, eingereiht, zugestellt, angenommen, arbeitet. „Arbeitet“ erscheint erst mit einem
frischen Lebenszeichen des Ziels nach der Übergabe.

## Alte Namen (#212)

Das Modul heißt seit 0.11.0 `orbitdesk`. `python -m master_schalter.<modul>` und `import master_schalter` funktionieren weiter, in
`src/master_schalter/` liegt nur die Weiterleitung. Ein Prozess benutzt immer nur einen der beiden Namen. Umgebungsvariablen heißen
`ORBITDESK_<NAME>`; ist sie nicht gesetzt, gilt `MASTER_SCHALTER_<NAME>`. Der Datenordner heißt weiter `~/.master-schalter`. Die Befehle
`orbitdesk` und `orbitdesk-leiste` gibt es nach der nächsten Installation mit `pip install -e .`, die bisherigen bleiben bis dahin nutzbar.
`masterwechsel` behält seinen Namen.

## OrbitDesk auf dem Tablet ansehen (#481)

`masterwechsel tablet start --geraet 100.x.y.z` startet auf `127.0.0.1:8766` einen kleinen Dienst, der nur wenige Leseadressen an den
Webserver weitergibt: Bilder, Board, Tätigkeit, Commits, Beschreibungen und Hermes-Kosten je Chat (sensible Chats nur als Summe). Die Seite ist dieselbe wie am PC und lädt sich nach einem Update selbst neu. `tailscale serve --bg --https=8443 http://127.0.0.1:8766` macht ihn im
eigenen Tailscale-Netz erreichbar. Zugelassen ist nur das angegebene Gerät, und Daten gibt es nur mit dem Schlüssel aus
`masterwechsel tablet schluessel`. `masterwechsel tablet sperren` sperrt ihn sofort. Orbi, Chatinhalte und jede Bedienung sind dort
gesperrt, bis der Umfang „ansehen und bedienen“ gewählt ist. Dann gehen Orbi, Chats, Steuerung, Reihenfolge und Aufgaben wie am PC; vor Änderungen fragt die Oberfläche nach. Terminal,
Live-Anruf (Mikrofon des PCs), Anmeldecode und MCP bleiben beim Tablet auch dann am PC. Nie Port 8765 direkt weiterleiten: Der Webserver hielte das Gerät für diesen PC.
Texte ab 1,4 KB gehen gepackt (gzip) an das Gerät, der erste Aufruf braucht so rund 330 statt 1210 KB (#860).

## Orbi-Verlauf für das Handy (#269)

`orbitdesk_orbi_verlauf` (über `POST /api/mcp`, mit Bearer-Token) liefert den Verlauf, den auch die PC-Seite zeigt. Texte vom Handy über
`orbitdesk_orbi` und Anrufe am PC stehen im selben Verlauf.

| Feld | Bedeutung |
|---|---|
| `eintraege` | Nachrichten mit `id`, `rolle` (`nutzer`, `orbi`), `zeit`, `text`; älteste zuerst |
| `weiter` | als `nach` mitgeben, dann kommt nur Neues; `mehr` heißt, dass schon weitere bereitliegen |
| `laeuft` | Orbi antwortet gerade, der Wechsel folgt beim nächsten Abruf |
| `neu_beginnen` | OrbitDesk wurde neu gestartet, die Marke gilt nicht mehr |
| `vorhanden` | Kennungen der gespeicherten Wechsel; ein zurückgenommener Satz fehlt hier |
| `nur_pc` | Statusantwort, vorgelesener Chat oder sensibles Thema: Der Text bleibt am PC |

Der Verlauf fürs Handy umfasst zehn Wechsel, liegt nur im Arbeitsspeicher und endet mit dem Neustart. Lange Antworten sind darin gekürzt. Sensible
Themen erkennt der Filter am Namen; Privates ohne Namen erkennt er nicht. Schritte, Traces und Ton gehen nie hinaus. Schlägt ein Auftrag
fehl, steht am Handy nur, dass er fehlgeschlagen ist; den Grund zeigt der PC. Ausnahme: Feste
Hinweise einer Startsperre, etwa „Issue geschlossen“, stehen auch am Handy. Für die direkte Antwort von `orbitdesk_orbi` gelten dieselben
Grenzen.

`orbitdesk_orbi` und `orbitdesk_auftrag_starten` nehmen eine `anfrage_id` an. Dieselbe Kennung noch einmal gesendet liefert die erste Antwort
und löst nichts doppelt aus, auch nach einem Fehler. Für einen neuen Versuch braucht es eine neue Kennung. Die letzten 64 Antworten sind
gespeichert, ältere Kennungen werden mit einem Hinweis abgelehnt.

`orbitdesk_board` liefert den Stand, den der Webserver für die PC-Seite vorhält; `abgerufen` nennt dessen Zeit.

Der Webserver lauscht in der Grundeinstellung nur auf diesem PC. Ein eigener Zugang für das Handy fehlt noch, die Anzeige am Handy
baut das Projekt Personal AI Agent.

## Wechsel beim echten Limit (#545)

Der Claude-Hook `StopFailure` mit dem Filter `rate_limit` meldet nur „Limit erreicht“ (Status der Sitzung, ohne Fehlertext). Die Leiste misst 25 Sekunden später
nach und noch einmal nach 330 Sekunden, falls im Arbeitsordner eben noch geschrieben wurde. Ob gewechselt wird, entscheidet wie bisher die Messung mit der
eingestellten Schwelle. Nach der Meldung reichen 20 Sekunden Stille im alten Chat; schreibt er weiter, gelten wieder fünf Minuten.
Eintrag in `.claude/settings.local.json`: derselbe Befehl wie bei `Stop`, unter `StopFailure` mit `"matcher": "rate_limit"`.
Ohne den Eintrag bleibt es beim normalen Messtakt.

**Es schreibt immer nur ein Programm (#827):** Arbeitet der alte Chat bei gemessenen 100 % noch weiter, wartet der Wechsel auf die echte Limit-Meldung oder
auf Ruhe: zwei Minuten, wenn der Chat die Übergabe selbst freigegeben hat, sonst fünf. Meldet er zuletzt „arbeitet“, gilt das höchstens 30 Minuten. Läuft
irgendwo auf dem PC gerade ein Commit oder Push, beginnt das neue Programm erst danach (nur unter Windows geprüft).
Ein abgelöster Claude-Chat erfährt den Wechsel nach seinem nächsten Werkzeugaufruf. Commits eines abgelösten Claude- oder Codex-Chats hält
`.githooks/pre-commit` im Arbeitsordner an, bis der Besitz zurückkommt. Verworfen wird nichts. Antigravity hat keine Chatkennung in der
Umgebung, dort greift nur das Warten.

### Was ist nach einer Übergabe belegt? (#474)

Am 29.12.2026 wechselte OrbitDesk im laufenden Betrieb von Claude Code über Codex und Antigravity zurück zu Claude Code.
Alle drei Zielchats bestätigten den Empfang. Nur für Codex ist in dieser Kette auch der Arbeitsbeginn belegt.

| Wechsel | Ausgelöst (UTC) | Bestätigt (UTC) | Arbeit begonnen (UTC) |
| --- | --- | --- | --- |
| Claude Code → Codex | 08:07:09 automatisch bei Limit | 08:07:51 | 08:08:09 |
| Codex → Antigravity | 08:17:59 automatisch bei Limit | 08:18:37 | offen |
| Antigravity → Claude Code | 09:03:56 ohne Automatikbeleg | 09:04:16 | offen |

**Nächsten Wechsel prüfen.** Im OrbitDesk-Projektordner mit der lokalen Installation in PowerShell ausführen.
Die Abfrage wertet bis zu 50.000 der jüngsten Protokolleinträge aus und nummeriert die gefundenen Vorgänge nur für diese Ausgabe.
Sie startet keinen Wechsel und gibt weder Sitzungskennungen noch Chattexte aus.

```powershell
@'
from orbitdesk import assistent_vorgaenge, protokoll

wechsel = {v.id: v for v in assistent_vorgaenge.lesen() if v.thema == "orbitdesk"}
schritte = {"angelegt", "kaskade_ausgeloest", "automatik_ausgeloest",
            "abgabe_uebersprungen", "bestaetigt", "arbeit_begonnen"}
nummer = {}
for e in protokoll.lesen(50000):
    v = wechsel.get(e.get("vorgang"))
    if v and e.get("entscheidung") in schritte:
        nr = nummer.setdefault(v.id, len(nummer) + 1)
        print(nr, e["zeit"][:19], v.von, "->", v.ziel, e["entscheidung"])
'@ | .\.venv\Scripts\python.exe -B -
```

- Nur Zeilen derselben Nummer zusammen auswerten. `angelegt` gibt den Beginn des Vorgangs an.
  `automatik_ausgeloest` belegt die automatische Auslösung. Für den konkreten Auslöser die zugehörige Limitmeldung prüfen.
- `bestaetigt` belegt die Übernahme. Erst `arbeit_begonnen` belegt den Start im Zielchat.
  Diesen Nachweis erfasst OrbitDesk bisher nur für automatische Wechsel zu Codex (#932).
  Fehlende Zeilen lassen den jeweiligen Schritt offen. Auch ein späterer Commit identifiziert den Chat nicht.
- Beim Rückweg stand `abgabe_uebersprungen` im Protokoll. Die Kette lag vor der Änderung aus #827.
  Beim nächsten natürlichen Limit getrennt prüfen, ob der alte Chat vor dem ersten Schreibzugriff des neuen Chats aufgehört hat.
  Das Wechselprotokoll allein belegt das nicht.
- Für #545 müssen `LimitErreicht` im Sitzungsstatus und „Claude meldet das Limit“ im Leistenprotokoll
  zum selben Limitvorfall passen. Dieser gemeinsame Nachweis steht noch aus.

## Warteposition im Hangar (#546)

Wartet ein Shuttle im Hangar länger als 20 Sekunden auf den Merge oder setzt ein anderes auf, gleitet es auf einen Platz links vom Landeplatz:
bis zu zwei im Querformat, eines im Hochformat. Nach dem Merge gleitet es zurück und setzt dann auf.

## Vom Tablet sprechen und vorlesen lassen (#525)

🎙 neben dem Eingabefeld nimmt bis zu 60 Sekunden auf. `orbi_diktat.py` wandelt die Aufnahme über denselben Dienst wie beim Live-Anruf in Text um;
sie liegt nur im Arbeitsspeicher. ⏹ legt den Text ins Eingabefeld, „Senden“ während der Aufnahme schickt ihn gleich ab. Denselben Knopf hat das Nachrichtenfeld im
Chat eines Projekts oder Issues (#780). Schließt du das Fenster oder wechselst das Projekt, endet die Aufnahme und wird verworfen. Bei Sensibel-Modus wird nichts umgewandelt.
„Antworten vorlesen“ liest jede Antwort von Orbi vor, „Neues ansagen“ meldet von selbst, was passiert. Beides ist je Gerät einzeln einschaltbar.
Die Stimme steht in den Einstellungen unter „Vorlesen und Ansagen auf diesem Gerät“, mit Hörprobe (#772, #792): Klaus,
Sadaltager und Erinome erzeugt der PC über denselben Sprachdienst wie beim Live-Anruf (`orbi_stimme.py`, Route `/api/orbi/stimme`, Anfragen verlangen ZDR),
gespielt wird im Browser. Das kostet wie beim Anruf je Text. „Gerät“ nutzt die Stimmen des Browsers ohne Kosten. Bleibt eine Stimme aus, steht der Grund im
Chat und das Gerät liest weiter. Texte aus Projektchats, Orbis Antworten mit Chat-Inhalt und offene
Fragen aus Chats liest immer das Gerät selbst, dieselbe Grenze wie im Live-Anruf.
Der Knopf 🔈 sitzt immer rechts unten: an Antworten, Agentenbeiträgen, Karten und Beschreibungen (#792). Er liest nur diesen Text, ein zweiter Tipp
stoppt. Bei Issues sind das Titel, Kurzfassung und Plan. Fragen aus einem Chat liest er an Karten nicht. „🔔 Neues ansagen“ über dem Pult spricht
Neues aus dem Kurzbericht: gestartet, wartet auf dich, hakt, gelandet (#691). Am PC selbst bleibt „📞 Anruf“ der Live-Anruf über Mikrofon und Lautsprecher des PCs.

Im Anruf steht durchgehend da, was Orbi tut: zuhören, verstehen, nachdenken, sprechen (#794). Beim Nachdenken laufen die Sekunden mit. Dieselbe Frage
ein zweites Mal startet nichts doppelt. „Anruf beendet“ verschwindet nach fünf Sekunden.

Am Tablet und Handy ist „📞 Anruf“ ein Gespräch über das Gerät selbst (#769). Orbi hört zu, erkennt an einer Pause von 0,9 Sekunden das Satzende,
antwortet mit der gewählten Stimme und hört auch beim Denken und Sprechen weiter zu (#796). Dazwischenreden, „Stopp“ oder ein Tipp auf „Orbi
spricht“ unterbricht ihn. Nachgeschobenes kommt nach der laufenden Frage dran. Ein „Ja“ mitten in seinem Satz führt nichts aus. Hält er sich zweimal
selbst für dich, bleibt das Mikrofon beim Sprechen für diesen Anruf stumm. Dauert eine Antwort länger als eine Sekunde, sagt er kurz Bescheid. Genutzt werden dieselben Wege wie bei 🎙 und „Senden“. Änderungen führt Orbi weiter erst nach „Ja“ aus. „Auflegen“ geht per Knopf oder
gesprochen. Beim Verlassen der Seite und nach zwei Minuten Stille endet der Anruf von selbst. Der Browser braucht dafür die gesicherte Adresse.

## Orbi kennt alle Projekte (#520)

„Worum geht es bei Issue 474?“, „Was ist bei ExamTrainer offen?“ und „Was machen alle Projekte?“ beantwortet OrbitDesk ohne Sprachmodell.
Bei freien Fragen bekommt das Modell die genannten Issues mit, nie die aus sensiblen Projekten. Den technischen Stand des Personal AI Agent nennt
Orbi nur auf dem Weg ohne Modell, Chattexte bleiben gesperrt. „Schreib bei 474 dazu …“ liest den Entwurf vor und speichert erst nach „ja“.

## Verständliche Statusmeldungen (#526)

`klartext.py` übersetzt die kurzen Meldungen beim Anzeigen in ganze Sätze, auch für Orbi. Gespeichert bleibt die Kurzform, weil Abläufe daran hängen.
Neue Wartegründe brauchen dort einen Eintrag, sonst schlägt `tests/test_klartext.py` fehl.

## Datum an den Issues (#532)

Karten in „Was noch kommt“ und im Kanban nennen beide Zeiten kurz, etwa „angelegt 21.12. · bearbeitet heute 01:34“. „Bearbeitet“ ist die letzte Änderung
auf GitHub, also auch ein Kommentar oder ein neues Label.

## Personal AI Agent: nur der technische Stand (#529)

Sensibel sind die Daten in der App, nicht die Entwicklung. Steht das Projekt nicht in der Einstellung `sensible_themen`, behandelt OrbitDesk es wie jedes andere (#596). Steht es dort, gilt dieser Abschnitt: Sein Code liegt öffentlich auf GitHub. Die Leitwarte zeigt deshalb Arbeitsordner, Branch, Issue, Pull Request und
Gelandetes und seit #539 die Commits mit Betreff und Dateien, dazu Programm, Zeit und Tätigkeitsart des Chats. Welche Felder das sind, steht als feste Liste in `leitwarte_technik.py`. Im Board stehen sie
getrennt unter `technik`. Versand, Landung und Orbi lesen dieses Feld nicht.

Gesperrt bleiben Chattitel, Chattexte, App-Daten, Mitlesen, Nachrichten, der Start aus OrbitDesk und die Kosten je Chat. Um die Tätigkeitsart zu erkennen,
liest OrbitDesk auf diesem PC das Ende des Sitzungsprotokolls. Daraus verlässt nur die Art den Leser. Andere sensible Themen bleiben ganz verborgen.

## Eingeklappte Projekte bleiben eingeklappt (#528)

Klappen und Reihenfolge in „Was noch kommt“ gelten sofort und bleiben, bis der Server sie bestätigt hat. Schlägt das Speichern fehl, springt die Anzeige mit
einer Meldung zurück. Ändert ein anderes Gerät die Liste, übernimmt das Fenster sie beim nächsten Abruf.

## Kanban und Chat am Tablet (#531)

In breiten, niedrigen Fenstern (ab 900 Pixel Breite, höchstens 820 Pixel Höhe) zeigt „Kanban + Chat“ links die Aufgaben und rechts den Chat über die
volle Höhe. In allen anderen Fenstern stehen sie untereinander.

## Hermes-Kosten je Chat (#375)

Die Hermes-Karte nennt Betrag, Tokens und Aufrufe für einen Zeitraum. Der Knopf mit dem Namen des Zeitraums schaltet weiter, ▾ daneben zeigt alle (#493, #507):
15 und 30 Minuten, 1, 3, 24 und 48 Stunden, 7, 30 und 90 Tage, 1 Jahr, dann heute, gestern, diese und letzte Woche, dieser und letzter Monat,
dieses und letztes Jahr, gesamt. Kurze Spannen beginnen auf volle 5 Minuten abgerundet. Die Wahl bleibt gespeichert und gilt auch in der Liste.
Dort hat jeder Chat einen eigenen Knopf für seine Zeitspanne; er gilt, bis die Liste neu geladen wird. **Alle Chats** oder ein Klick auf die Karte öffnet die Liste aller Chats mit
Aufrufen, Tokens und Betrag, je 100 auf einmal. Chats, für die Hermes keinen Aufruf protokolliert hat, stehen als „nicht erfasst“ dabei. Der Balken zeigt den
Anteil am Verbrauch. Aufgeklappt stehen je Modell Tokens und Kosten für neue Eingabe, Zwischenspeicher und Ausgabe, dazu Aufrufe und Summe (#429, #524). Quelle ist das lokale Protokoll `hermes/kosten/api_calls.jsonl`
(`hermes_kosten.py`, Route `/api/hermes/kosten`). Gelesen werden Zahlen, Modell, Zeit und Chattitel, keine Inhalte.

- **Betrag:** Hat OpenRouter einen Aufruf laut `konto_zeilen_auto.csv` abgerechnet, gilt dieser Betrag. Alles andere ist eine Schätzung aus Tokens mal
  heutiger Preisliste. Aufrufe ohne bekannten Preis stehen gesondert dabei.
- **Vor der Messung (#524):** Das Protokoll beginnt am 06.10.2026. Chats, die davor endeten, kommen mit Tokens und geschätzten Kosten aus der
  Sitzungsdatenbank und zählen mit ihrer letzten Aktivität. Was dann noch bis zum Stand des Hermes-Schlüssels in `openrouter_schluessel.csv` fehlt, steht als
  eigene Zeile „Vor der Messung“, aber nur in Zeiträumen, die alles davor enthalten. Die Datei wird gelesen, der Schlüssel selbst nie. 
- **Laufender Abgleich (#533):** Die Hermes-Erweiterung `context-tank` legt höchstens stündlich `openrouter_verbrauch.json` neben das Protokoll, nur mit
  Verbrauch und Zeitpunkt, nie mit dem Schlüssel. Sie schreibt nur, während Hermes offen ist. In Zeiträumen, die alles enthalten, nennt die Liste den
  abgerechneten Betrag; was keinem Chat zugeordnet ist, zählt zur Summe. Liegt die Schätzung höher, steht der Unterschied dabei, die Summe bleibt.
- **Euro:** was die Nutzung wirklich kostet: Guthaben = Nutzung / 0,945, dazu 5,5 % Servicegebühr, darauf 19 % Umsatzsteuer. Dollar ist die reine Nutzung. Umgerechnet zum Tageskurs der Europäischen Zentralbank, Kurs und Datum stehen in der Liste. Der Webserver holt ihn ohne Schlüssel
  (`eurokurs.json` im Datenordner). Ohne Kurs oder mit einem älter als 14 Tage bleibt es bei Dollar. Auch ältere Kosten rechnen mit dem aktuellen Kurs.
- **Nach Projekt (#561):** Die Liste zeigt zuerst Projekte, ein Klick öffnet die Chats, der nächste die Modelle. „Alle Chats“ schaltet zur flachen Liste. Das
  Projekt kommt aus dem Arbeitsordner des Chats (`wt-<projekt>` oder ein Ordner aus `.githooks/branch-projekte.txt`), aus seinem Elternchat oder aus einer
  bestätigten Zuordnung, nie aus Titel oder Modell. Der Rest steht unter „Ohne Projekt“. Dort wählst du im aufgeklappten Chat ein Projekt oder nimmst die Wahl
  zurück (`kosten_projekte.json` im Datenordner, Route `/api/hermes/kosten/projekt`). Die Wahl gilt nur für die Kosten und steuert keinen Chat.
  Zeigt ein Beleg des Chats oder eines Elternchats auf ein gesperrtes Projekt, zählt er nur in der Summe „Geschützte Chats“.
- **Schlüssel (#561):** Name und Gesamtverbrauch je OpenRouter-Schlüssel kommen aus `openrouter_schluessel.csv`, mit dem Datum dieser Datei. Das ist dieselbe
  Nutzung aus anderer Sicht und wird nicht addiert. Namen, die wie ein Teil eines Schlüssels aussehen, werden ersetzt. Welcher Schlüssel zu welchem Aufruf
  gehört, zeichnet Hermes nicht auf, deshalb gibt es keine Aufteilung der Chats nach Schlüssel.
- **Sensible Chats** und ihre Unterchats erscheinen nur als Summe.
- **Preise:** die neuere aus der Liste von Hermes und der eigenen (`hermes_preise.json` im Datenordner). Sind beide älter
  als ein Tag, ruft der Webserver die öffentliche Modellliste von OpenRouter ohne Schlüssel ab.

## Mit Orbi Issues und Pull Requests durchgehen (#439)

„Geh die Issues von OrbitDesk mit mir durch“, „Lass uns die Pull Requests durchgehen“ oder „Zeig mir #12“, im Chat oder im Anruf.

- Orbi liest Titel und Kurztext vor, zeigt den Eintrag in der Detailkarte und fragt „Passt das so?“. „Weiter“, „zurück“, „nochmal“,
  „mehr“ und „stopp“ steuern den Durchgang.
- **Ändern:** „Titel: …“, „ergänze …“, „ersetze … durch …“, „nach oben“, „als erstes“. Orbi liest die Änderung vor und zeigt sie,
  gespeichert wird erst nach „Ja“. Hat inzwischen jemand anders den Text geändert, wird nichts überschrieben.
- **„Was macht der Chat von …?“** nennt den Stand der Aufgabe und die letzten Sätze des Chats, nur gelesen. Im Anruf öffnet sich das
  Projekt dazu. Sensible Themen bleiben bei Hermes.

### Quer durch alle Chats (#521)

- **„Was ist heute in allen Chats passiert?“** Orbi liest je Projekt und Programm den jüngsten zugeordneten Chat und fasst die heutigen Beiträge
  zusammen. Der Text geht nur an das Programm, aus dem der Chat stammt. Ist es im Limit, liest Orbi die letzten Sätze vor, nie springt ein anderes ein.
- **„Haben wir schon mal über … gesprochen?“** durchsucht alle zugeordneten Chats auf dem PC, ohne Modell, höchstens rund sechs Sekunden lang.
  Orbi nennt Projekt, Programm, Uhrzeit und die Stelle. Reicht die Zeit für lange Chats nicht, sagt er das dazu.
- Sensible Projekte, der Sensibel-Modus und Hermes-Chats sind vor dem Lesen gesperrt. Beiträge mit Schlüsseln, Pfaden, Personendaten oder
  sensiblen Namen werden nicht verschickt.

Im Live-Anruf liest diese Antworten die Windows-Stimme vor, nicht Orbis übliche Stimme: Die kommt von einem Sprachdienst, und Chattexte sollen dort
nicht landen. Am Tablet spricht wie immer die Stimme des Geräts.

Mit Ausnahme des Tagesüberblicks bekommt kein Sprachmodell diese Texte zu sehen. Eine andere Frage zwischendurch verwirft nur einen offenen Vorschlag, der Durchgang
bleibt 15 Minuten stehen.

## Wartende Shuttles fortsetzen (#428)

„Alle wartenden Shuttles fortsetzen“ oder „ShotReader in Claude fortführen“, getippt, gesprochen oder am Shuttle geklickt.

1. **Vorschau:** Projekt, Aufgabe, Wartezeit, letzter Chat, Ziel mit Kontingent und bei jedem übersprungenen Projekt der Grund.
   Die Vorschau ändert nichts.
2. **Ein „Ja“** startet genau diese Auswahl. Vor jedem Start prüft OrbitDesk Belegung, Rückfragen, Kontingent und Ziel neu.
3. **Belege:** „Was wurde fortgesetzt?“ trennt eingereiht, zugestellt, abgeholt und „arbeitet wirklich weiter“.
   „Die fehlgeschlagenen noch einmal versuchen“ wiederholt nur, was sicher nicht gestartet ist.

Übersprungen werden laufende, unklare, gesperrte und gemergte Aufgaben, offene Rückfragen und alles, was nur auf Prüfung oder Merge
wartet. Hermes startet nur, wenn du ihn nennst, weil er Geld kostet. Fehlt im genannten Programm ein Chat, legt OrbitDesk ihn nach
derselben Bestätigung an: Antigravity direkt, Claude und Codex in einem eigenen Fenster im Arbeitsordner. Einen neuen Codex-Chat
verbindest du danach einmal am Shuttle. Ein Projekt, das „nach Kontingent“ läuft, bleibt darauf eingestellt. Ungesicherte Dateien
bleiben unberührt.

## Orbi überblickt OrbitDesk (#430)

Ist eine Prüfung auf GitHub rot, liest `ci_grund.py` (#677) das Protokoll der ersten gescheiterten Prüfung, je Commit einmal und höchstens
drei Versuche lang. Am Shuttle stehen dann Prüfung und Test, in der Auskunft auch die Fehlerzeilen und der Link. Repariert wird dadurch nichts.

Der Orbi-Chat ist ein fortlaufendes Log (`orbi_chronik.py`, #715). Aus dem Kurzbericht (`orbi_bericht.py`, #582) werden Ereignisse mit Uhrzeit:
gestartet, wartet auf dich, hakt, arbeitet weiter, gelandet. Ein fehlendes Signal ist kein Ereignis. Die letzten 300 Ereignisse und 100
Wechsel mit Orbi liegen in `orbi-chronik.json` im Datenordner und stehen auch nach einem Neustart im Chat. Nicht gespeichert werden
Gespräche zu gesperrten Themen und Antworten, die Inhalte aus Chats tragen können. Sie entstehen, solange ein Fenster der Leitwarte den Stand abruft.

Diese Fragen beantwortet Orbi im Chat und im Anruf direkt aus der Leitwarte, ohne Sprachmodell (`orbi_ueberblick.py`):

| Frage, zum Beispiel | Antwort |
|---|---|
| „Was machen alle gerade?“ | je Aufgabe Programm, Tätigkeit, letztes Signal, Hindernis, nächster Schritt |
| „Was macht der Chat von Projekt X?“ | Aufgabe, Ziel, Stand, was hakt, was kommt. Issue, Commits, Dateien, Pull Request und Chat zum Aufklappen |
| „Wer darf landen?“, „Warum landet #21 nicht?“ | Landereihe und Gründe |
| „Was ist heute gelandet?“ | zuletzt gemergte Pull Requests |
| „Was hat Hermes heute gekostet?“ | geschätzte Kosten für heute, 7 Tage und den Monat |
| „Was hatte ich vorhin gesagt?“ | deine letzten Fragen und Orbis letzte Antwort |

Was nicht belegt ist, sagt Orbi auch so. Sensible Projekte fehlen. Der letzte Chatbeitrag wird erst auf Klick geladen und geht
nicht an das Sprachmodell. Das Gespräch bleibt nach dem Neuladen der Seite stehen. Ein Neustart von OrbitDesk leert es, weil es
nur im Arbeitsspeicher liegt.

## Vom Pull Request bis zur Landung (#431)

| Auf GitHub | In der Leitwarte |
|---|---|
| Pull Request offen, Prüfung läuft | wartet vor dem Schild: „Darf ich landen?“ |
| Prüfung bestanden, kein Hindernis | fliegt durch das Schild und schwebt im Hangar, immer nur eins |
| Prüfung bestanden, aber `main` ist inzwischen weiter | wartet vor dem Schild: „Branch aktualisieren“ |
| Prüfung rot, Konflikt, Entwurf, blockiert | bleibt vor dem Schild, der Grund steht an der Plakette |
| schon im Hangar, dann neuer Commit, neue Prüfung, rot oder Konflikt | bleibt im Hangar auf einem Warteplatz, der Grund steht an der Plakette (#603) |
| Stand veraltet oder GitHub nicht erreichbar | keine neue Einfahrt, wer drin oder im Anflug ist, bleibt auf Kurs |
| Merge bestätigt | setzt auf, wird entladen und fliegt an uns vorbei nach hinten rechts, immer nur eins |

„Vor dem Schild“ heißt seit v0.11.64: nach der Rechtskurve groß vor dem Hangartor, Nase nach vorn, bis zu drei hintereinander (#660).
Jedes Shuttle vor dem Tor zeigt an seiner Beschriftung drei Lichter: Pull Request, Prüfung, Freigabe (#766). Grün heißt erledigt, gelb läuft,
rot hakt, ein Ring steht noch aus. Den Grund nennt die Zeile darüber, bei wenig Platz erst nach dem Antippen. Ohne 3D-Modell bleibt es beim Platz im Orbit.

Das ist nur Anzeige. Sie mergt nichts und ändert nichts an der Prüfung.

## Tablet-Zugang startet mit (#488)

Einstellungen → „Tablet“: aus, nur ansehen oder ansehen und bedienen, dazu die Adresse des Geräts und ein neuer Schlüssel. Der Zugang läuft im
Webserver mit und hat nach einem Update denselben Stand. Ist er an, startet das Symbol nach der Windows-Anmeldung auch den Webserver, ohne ein
Fenster zu öffnen. „Aus“ sperrt sofort. Geschaltet wird nur am PC; das Tablet kann den eigenen Zugang nicht ändern. Auf der Kommandozeile:
`masterwechsel tablet einrichten --geraet 100.x.y.z --steuern`. `tailscale serve` merkt sich seine Weiterleitung selbst.

**Handy (#765):** Darunter steht derselbe Abschnitt noch einmal für das Handy, mit eigener Adresse, eigenem Schlüssel und eigenem Umfang. Jedes
Gerät lässt sich einzeln sperren. Der Dienst hört auf `127.0.0.1:8768`; `tailscale serve --bg --https=10000 http://127.0.0.1:8768` macht ihn im
eigenen Tailscale-Netz erreichbar. Auf der Kommandozeile gilt `--handy`, etwa `masterwechsel tablet einrichten --handy --geraet 100.x.y.z`.
Über diesen Zugang erreicht auch ein Agent auf dem Handy OrbitDesk: `/api/status` und die lesenden Werkzeuge von `/api/mcp` (Board, Status, Ziel,
Kosten, Stand einer Entscheidung). Orbi fragen und Aufträge starten geht erst mit „ansehen und bedienen“.

## OrbitDesk über Orbi bedienen (#475)

Getippt oder im Anruf, am PC und am Tablet. Ansichten öffnen sich sofort, und zwar auf dem Gerät mit dem Textfeld, aus dem die Frage kam; bei
einem Anruf am PC. Änderungen liest Orbi mit ihrer Folge vor und führt sie erst nach „Ja“ aus. „Ja“ gilt nur dem Vorschlag,
den dieses Gerät zeigt; gehört der offene Vorschlag zu einem anderen Gerät, sagt Orbi das und ändert nichts. Es gelten dieselben Prüfungen wie beim Klick.

Unter jedem Plan stehen „Ja“ und „Nein“ als Knöpfe und je Schritt der Stand: wartet, erledigt, gescheitert oder nicht ausgeführt (#808).
Auch „dann delegier das“ oder „mach das so“ zählt als Ja, nur als ganzer Satz. Nach fünf Minuten läuft der Plan ab und sagt das.

| Was | Beispielsatz |
|---|---|
| Kosten, auch mit Zeitraum | „Zeig mir die Kosten von diesem Monat“ |
| In Arbeit, Landeplatz, Einstellungen, offene Fragen | „Öffne die Einstellungen“ |
| Aufräumen, Erledigt, Protokoll, Gespräch, Projekt | „Zeig mir das Projekt OrbitDesk“ |
| Texte im Orbit, Spalte „Angekommen“, Pult | „Blende die Texte aus“, „Mach das Pult klein“ |
| Neu lesen, neu messen, schließen | „Aktualisiere die Tafel“, „Miss die Kontingente neu“, „Schließ das Fenster“ |
| Automatik, Rückweg, Chat mitgeben | „Schalte die Automatik aus“ |
| Je Projekt: Programmwechsel, nächste Aufgabe, Pull Requests, weiter sobald frei | „Schalte nächste Aufgabe starten bei typeFREE an“ |
| Schwelle, Standard-Programm, Reihenfolge, gleichzeitige Projekte | „Stell die Schwelle auf 90 Prozent“, „Lass höchstens zwei Projekte gleichzeitig arbeiten“ |
| Projekte und Aufgaben ordnen | „Schieb das Projekt ShotReader nach oben“, „Schieb Aufgabe 12 vor Aufgabe 10“ |

Sensible Projekte steuert und nennt Orbi hier nicht. Nur von Hand gehen Tablet-Zugang, Modellwahl, Chats verbinden, Anmelden und OrbitDesk beenden; dafür
öffnet Orbi die Einstellungen. „Öffne das Terminal“ geht nur am PC in einem offenen Projekt; einen eigenen Knopf hat es nicht mehr, dafür gibt es die Chatfenster.

## Heckklappe des Shuttles (#492)

Das Shuttle auf dem Startplatz steht mit offener Klappe da: Sie dreht um ihre Unterkante, fährt ein zweites Stück aus und liegt als Rampe eben auf dem Hallenboden, auch wenn das Shuttle wippt (#513). Kommt eine
Aufgabe hinein, schließt sie in 1,3 Sekunden, erst dann fliegt das Shuttle ab. Beim nächsten Shuttle öffnet sie nach dem Andocken. Bei
ausgeschalteter Bewegung bleibt sie offen stehen.

Im Laderaum stehen links ein Labor mit Probenkammer und Molekülanzeige (#515), in der Mitte eine Krankenstation mit verstellbarer Liege, Scannerring und Körperscan (#505, #508, #511), rechts ein Rechnerplatz und davor zwei Transportkisten im Stil der Halle (#503). Die Bildschirme
sind gezeichnete Dekoration und zeigen keine echten Werte.

Die Frontscheibe ist ein durchgehendes, gebogenes Stück und läuft an beiden Seiten nach hinten. Gondeln und Rumpf schließen unten auf einer
Höhe ab, dort setzt auch die Rampe auf (#501).

## Shuttle markieren und öffnen (#494)

Der erste Klick oder Tipp auf ein Shuttle markiert es und zeigt die kleine Karte daneben. Der zweite auf dasselbe Shuttle öffnet das große
Fenster. Ein Klick außerhalb des Orbits hebt die Markierung auf; im Orbit fliegt das markierte Shuttle dorthin (#423). **Demo** zeigt zum Spaß Start, Rundflug mit Loopings und Landung; das Demo-Shuttle ist nur im Bild und zählt nirgends mit (#517). **Texte ausblenden**
am Pult nimmt alle Textkästen aus dem Orbit, die Karte des markierten Shuttles nennt dann auch Programm und Stand. Die Wahl bleibt
gespeichert. Die Triebwerksstrahlen leuchten in der Farbe des Programms, das gerade am Shuttle arbeitet; ohne laufendes Programm sind sie aus.

## Landungen sehen und erneut abspielen (#382)

Große Shuttles nutzen den Fluchtpunkt des Hangarbilds (Mitte, 37,9 % der Bildhöhe). Sie stehen parallel zu den Schienen und fliegen
geradeaus entlang der Nase. Vor dem Merge wartet das Shuttle dicht über der Landeposition; aufsetzen und abfliegen kann es erst,
wenn GitHub den Merge meldet (#491).

Nach dem Merge landet das Shuttle rechts, das Laufband sagt es an. Es landet nur ein
Shuttle, das vorher schon zu sehen war; alte Merges spielt die Leitwarte nicht von selbst nach. Auf Wunsch abspielen: MERGED-Karte anklicken, **Landung ansehen**. GitHub meldet Merges bis zu zwei
Minuten verzögert; so lange wartet das Shuttle vor der Rampe, höchstens drei Minuten.

## Laufenden Chat am Shuttle mitlesen und schreiben (#360, #371)

Shuttle anklicken und **Kanban + Chat öffnen** wählen. Unter dem Kanban steht der Projektverlauf aller
registrierten Chats, zuerst die letzten 60 Beiträge, ältere laden beim Hochscrollen nach (#600). Darüber stehen Empfänger, Zustand und
Sitzungs-ID. Empfänger ist der Chat des gefilterten Programms, sonst der des zuständigen laut Besitzdatei, sonst der am Shuttle bekannte, sonst der
zuletzt geschriebene. Ohne registrierten Chat steht der Grund dort.
Das Mitlesen (`chat_verlauf.py`, `chat_mitlesen.py`, Route `/api/chat/mitlesen`) startet nichts und sendet nichts. Werkzeuge
erscheinen nur mit Namen. Der Text der Beiträge selbst wird nicht gefiltert. Sensible Themen bleiben ohne Inhalt.
Nachrichten, die während der Arbeit geschrieben wurden, stehen an ihrer Stelle; automatische Meldungen fehlen (#436). Gedanken
erscheinen eingeklappt: bei Claude Code vollständig, bei Codex als Zusammenfassung. Arbeitet der Chat, lädt die Ansicht alle
1,5 Sekunden nach, sonst alle 4. Aufgeklapptes und die gelesene Stelle bleiben dabei stehen.

Das Feld unter dem Chat sendet über `/api/chat/senden` höchstens 2.000 Zeichen an den genannten Chat, nur auf Enter
oder **Senden**. Das Ziel bestimmt der Server aus der Bindung; hat der Chat gewechselt, wird nichts gesendet. Ruht ein
Claude-Chat ohne Weckweg, liest er die Nachricht erst, wenn dort wieder etwas passiert. Das steht dann unter dem Feld.

Bei Codex zeigt der Kopf des Chats den letzten Versand mit Uhrzeit, auch nach dem erneuten Öffnen (#585): in der
Warteschlange, nicht aufgeweckt, im Chat angekommen oder unklar. Angekommen heißt nur, dass die Nachricht im Protokoll
dieses Chats steht, nicht, dass sie bearbeitet wird. OrbitDesk sendet nie von selbst erneut. Der Stand liegt nur im
Speicher und ist nach einem Neustart von OrbitDesk weg.

## Laufende Chats am Windows-PC öffnen (#583)

- **Einzeln.** Am Shuttle oder in der Arbeitskopie **Chat fortsetzen (Terminal)** anklicken. Auch „Öffne das Terminal“
  bietet für das geöffnete Projekt den Start am PC an.
- **Zusammen.** Zu Orbi „Öffne alle Chats von laufenden Projekten“ sagen, am PC **PC-Terminals anordnen** bestätigen.
  Ein Fenster nutzt die Arbeitsfläche, zwei teilen sie links und rechts. Drei bis acht stehen in zwei Reihen mit
  zwei bis vier Spalten. Je Projekt meldet Orbi den Start, die Wiederverwendung oder den Grund fürs Überspringen.
- **In der Leitwarte.** „Zeig mir alle aktiven Chats“ bleibt das interne Raster für PC und Tablet. Der Tablet-Zugang
  gibt keine PC-Terminals frei.

OrbitDesk prüft Projekt, Issue, Branch und Arbeitsordner. Es zählt das aktuelle Programm, sonst das zuletzt
am selben Auftrag belegte. Eine Master-Einstellung allein reicht dafür nicht. Die lokale Bindung bestimmt die Sitzung
in Claude Code, Codex, Antigravity oder Hermes. Bei unklarer Zuordnung oder veraltetem Stand bleibt das Fenster zu.
Der Aufruf sendet keinen Arbeitsauftrag. „Geöffnet“ bestätigt das Windows-Fenster. Ob das Programm den Chat laden kann
oder eine Anmeldung benötigt, siehst du dort. OrbitDesk erkennt seine markierten Konsolen wieder, auch nach einem
Neustart. Fremde Fenster bleiben unverändert. Externe Fenster bleiben beim Schließen der Projektansicht offen.

## Orbi nach dem Stand fragen

In der Leitwarte zeigen **Welche Arbeiten laufen?** und **Was wartet auf mich?**
die belegten Zuordnungen der Shuttles. In einer Issue-Karte öffnet
**Orbi nach Status fragen** die Antwort zur gewählten Aufgabe. Im Chat oder
im Live-Anruf funktionieren auch „Wie läuft Issue 31?“ und „Wie ist der Stand
bei OrbitDesk?“. Die Antwort entsteht lokal aus dem letzten Boardstand.
Die Spracherkennung und die Sprachausgabe nutzen weiterhin ihre eingestellten Dienste.

Orbi nennt Zeit und Tätigkeit, soweit belegt. Bei einem über 60 Sekunden alten
Board meldet Orbi den veralteten Stand. Mehrdeutige Zuordnungen bleiben offen.
Eine Statusfrage startet keinen Chat und bestätigt keinen wartenden Auftrag.

## Lokale Aktualisierung der Leitwarte

Neben Orbi steht die Uhrzeit des letzten lokalen Abrufs, auf der aktiven
Issue-Karte die Zeit des letzten Signals. Die sichtbare Leitwarte ruft
vier Sekunden nach Abschluss der vorherigen Abfrage den geschützten
Endpunkt `GET /api/aktivitaet` auf. Bei Rückkehr zum Tab prüft sie sofort.
Gleichzeitige Abrufe teilen sich die Messung. Die Zuordnung von
Arbeitskopie, Branch und Issue stammt weiterhin aus dem vollständigen Board.

Der schnelle Weg prüft gebundene Codex-, Claude-Code- und Antigravity-Sitzungen
lokal. Für Hermes und Helfer gilt der letzte technische Boardstand.
Die schnelle Abfrage lädt weder GitHub noch Konten oder Sprachmodelle.
Eine fehlende oder mehrdeutige Zuordnung bleibt erkennbar. Ein neuer lokaler
Abruf setzt das Alter der Projektdaten nicht zurück. Bei Ausfall der lokalen
Messung bleiben die separat belegten Hermes- und Helfersignale erhalten.
Wechselt die Bindung vor der zugehörigen Karte, zeigt die Leitwarte den
Projektwechsel bis zum nächsten vollständigen Boardstand an.
