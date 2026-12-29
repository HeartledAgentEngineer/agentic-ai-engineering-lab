# Änderungsprotokoll — Concertify

Dieses Protokoll dokumentiert die Entwicklung der Demo-Konzert-Playlist-App
Concertify, damit Nutzer und Entwickler den Stand nachvollziehen können.
Versionsnummern werden erst mit dem ersten Tag `concertify-vX.Y.Z` vergeben —
vorher trägt dieser Stand die Überschrift „Unveröffentlicht".

Aufbau nach „Keep a Changelog". Jeder Punkt endet in Klammern mit seinem Beleg:
der Pull-Request-Nummer `(#N)` oder, wenn keine genannt ist, der Kurz-SHA.

## [Unveröffentlicht]

### Hinzugefügt

- Im Abend-Tab (Hauptact, Co-Headliner und Support Acts) zeigt eine kompakte
  Ladeleiste (`.setlist-loading-bar`) jederzeit Band, Tour bzw. Modus und
  Ladephase (`Touren laden` / `Setlist.fm` / `Spotify-Abgleich`) samt
  `✕ Abbrechen`-Knopf (`AbortController`). Bestehende Songlisten bleiben
  während des Ladens stabil im DOM stehen, ohne dass die Scrollposition springt
  (#31).

- Im Konzert-Playlist-Tab (Abend-Tab) lassen sich Bands bei Co-Headline-Touren
  mit einem Klick (`⇄ Headliner` / `↓ Support`) gleichwertig als
  Doppel-Headliner bzw. Co-Headliner darstellen, statt sie unter „Support Acts“
  zu führen. Die Zuordnung wird über `services/co_headliner_service.py` und
  `/set_co_headliner` dauerhaft in `concert_data.json` (`co_headliners`)
  gespeichert; Titelzeile, Badges, Playlist-Name, Beschreibung und
  `artist_snapshot` (`source: "co_headliner"`) behandeln beide Bands
  gleichwertig (#30).

- Hat eine gewählte Tour auf setlist.fm noch keine gespielten Songs (Tour noch
  nicht gestartet), bleibt der Tour-Name erhalten und Concertify zeigt als
  Vorhersage die Setlist.fm-Statistik der letzten 210 Tage — oder bei fehlenden
  aktuellen Shows das Setlist.fm-Best-of — statt einer leeren Liste
  (453e04af, ae676116).

- Ein größerer Funktionsstand aus einem Feature-Branch kam auf `main`, u. a.
  Playlist-Cover mit kostenfreiem Deezer-Fallback und Einfügen eigener Bilder
  per Strg+V, ein Filter für nicht-musikalische Show-Elemente, deutschsprachige
  Muster für die Support-Act-Suche und ein Alben-Fallback für den
  Spotify-Song-Abgleich (`_resolve_uris_via_discography`) (#136).

- Concertify bekam einen eigenen CI-Workflow mit dem Sammel-Check `concertify ok`,
  der bei Pull Requests läuft, die Concertify berühren. Das Job-Summary zeigt
  jeden Test mit Ergebnis und die Zeilenabdeckung je Modul; JUnit- und
  Abdeckungsbericht liegen als Artefakt bei (886fe5b8, ddb98099).

- Konzerte von Eventim fließen direkt in die Suche ein, eine dauerhafte Blacklist
  blendet unerwünschte Künstler aus, dazu kommen vier Setlist-Modi inklusive
  70/30-Mix und ein Track-Cache (4ed2cc92).

- Das setlist.fm-Tageskontingent ist nun auch in den Daten-Abruf eingebunden
  (b67e763c).

### Geändert

- Mindestversionen in `requirements.txt` angehoben: `anthropic` von `>=0.40.0`
  auf `>=2.20.0` (übernimmt Dependabot PR #143) und `beautifulsoup4` von
  `>=4.12.0` auf `>=4.15.0` (übernimmt Dependabot PR #144). Beide Aufrufer
  (`external/claude_concert_client.py`, `external/claude_setlist_client.py`,
  `BeautifulSoup`-Nutzung mit `html.parser` und `lxml`) wurden gegen
  `anthropic 2.25.0` und `beautifulsoup4 4.15.0` geprüft; keine inkompatiblen
  Sampling-Parameter (`temperature`/`top_p`/`top_k`), Fehlerhierarchie
  unverändert (#805).

- Dokumentation zu Status, Netzwerkzugriff, Datenschutz und Sicherheit ehrlich
  am Code ausgerichtet: Concertify ist eine Demo (Flask-Entwicklungsserver),
  bindet auf `0.0.0.0:5000` (im lokalen Netzwerk erreichbar, keine
  `CONCERTIFY_HOST`-Variable) und besitzt keine Authentifizierung, kein TLS,
  keine `Host`/`Origin`/`Referer`/`Sec-Fetch-Site`- oder CSRF-Prüfung und
  keine OAuth-`state`-Prüfung bzw. HTML-Escaping auf `/callback`. Lokale
  Speicherdateien und ausgehende Drittanbieter-Aufrufe sind explizit benannt;
  die Korrektur betrifft `README.md`, `CLAUDE.md`, `CHANGELOG.md` und
  `02_Softwareentwicklung_IT/README.md` (#770).

- Die sieben `/snapshots`-Routen liegen nun gebündelt in `routes/snapshots.py`; URLs und Antworten bleiben erhalten (#70).

- Die Hauptdatei heißt jetzt `concertify.py` statt `app.py`; die Struktur wurde
  im selben Zug auf `external/` für die API-Clients und `services/` für die
  Fachmodule umgestellt
  (#136, fde9e24f).

- Die Mindestversionen der Abhängigkeiten wurden auf Flask 3.1.3, lxml 6.1.3,
  requests 2.34.2, spotipy 2.26.0 und python-dotenv 1.2.4 angehoben (91d06d86).

- Das Gemini-Setlist-Modell wurde von `gemini-2.0-flash-lite` auf
  `gemini-3.5-flash-lite` aktualisiert (7dea2c25).

- Die SQLite-Snapshot-Datenbank wird erst beim ersten Zugriff angelegt statt
  schon beim Import, und `pytest.ini` führt `testpaths = tests` (cbbd69e4,
  a75f219f).

- Aufgeräumt: verwaiste Wegwerf-Skripte und der ungenutzte bandsintown-Client
  wanderten ins Archiv, der `external/`-Docstring wurde auf den Ist-Stand
  gebracht (9bee24eb, 8e87cf23, df46726f).

### Behoben

- Cover-Upload (Strg+V, Drag & Drop, Dateiauswahl) und KI-Cover brachen mit
  „No module named 'PIL'" ab, weil Pillow nicht in `requirements.txt` stand und
  im venv fehlte — der Fehlertext war nur 4 s sichtbar. Pillow ist jetzt
  Abhängigkeit, die Bild-Aufbereitung liegt in `_prepare_cover_jpeg()`
  (640×640 JPEG, ≤ 250 KB), und ohne Ziel-Playlist meldet der Kasten sichtbar,
  statt still abzubrechen (#376).

- Web-/KI-Setlist-Quellen liefern keine Seiten-Fragmente mehr als „Songs": Ein
  konservativer Titel-Filter (`external/song_title_filter.py`) verwirft Labels,
  Uhrzeiten, Datumszeilen, Klammer-Platzhalter und Video-Hinweise; der
  Tavily-Setlist-Client und der KI-Merge nutzen ihn (#371).

- Der Spotify-Suchabgleich findet Titel mit Klammer-Zusatz: „White Christ" und
  „The Hour Grows Late" (Insomnium) existieren nur als „… (feat. …)" und blieben
  deshalb unauflösbar; der Suchpfad normalisiert jetzt wie der Alben-Pfad
  (Klammer-Zusätze entfernt), der Künstler-Check bleibt bestehen (#371).

- Die Claude-Konzert- und die Claude-Setlist-Suche unterscheiden jetzt die Fehlerart in `last_error_kind`:
  `rate_limit`, `verbindung`, `server`, `api`, `werkzeug` oder `unerwartet`.
  Die Konzertsuche meldet Fehlschläge über `last_error` und eine `[WARN]`-Zeile.
  Nach einem Rate-Limit stellt sie im selben Durchgang keine weitere Anfrage (#242).

- Beim Setlist-Abruf bleibt bei HTTP 404 das Seitenende erhalten, und der
  Tour-Name bleibt im Abend-Header und im Playlist-Namen erhalten (#201).

- Die Claude-Haiku-4.5-Clients nutzen das kompatible Web-Search-Werkzeug und
  melden Fehler sichtbar (auch Fehlerergebnisse trotz HTTP 200,
  `web_search_tool_result_error`) statt still leer zurückzugeben
  (db773ab0, 9a2b6cfc).

- Tour-Abfragen rufen setlist.fm während einer laufenden Sperrzeit nicht erneut
  auf, sondern melden die verbleibende Wartezeit zurück (6c1a9f36).

- Support-Setlists lassen sich gezielt mit der aktuellen Auswahl (Konzert,
  Festival, Best-of oder konkrete Tour) neu laden (579ce3c0).

- Die Setlist-Mix-Aktionsleiste erscheint nur noch im Mix-Tab und blendet sich
  im Konzert-Playlist-Tab und im Playlists-Tab zuverlässig aus (135fa9ee).

- Der Testbericht bricht bei unlesbarer XML nicht mehr ab, sondern nennt Datei
  und Grund und bleibt grün (#123).

- Die Tests, die über eine Route schreiben, biegen `BASE_DIR` auf ein
  temporäres Verzeichnis um, sodass die echte `concert_data.json`,
  `.track_cache.json` und `concertify.db` unberührt bleiben (886fe5b8, 3e3c62ce).

- Dark-Mode-Dropdown, Song-Hinzufügen und Künstler-Suche funktionieren
  zuverlässig, und der Song-Auto-Fetch läuft wieder (6b1d3005).

- Die Pfadauflösung für `services/fetch_data.py` wurde korrigiert und das
  SSE-Erfolgssignal in der UI ausgelöst (99086eca).

- Die Eventim-Künstlersuche läuft parallel (40 Hamburger Konzerte), und die
  UTF-8-Ausgabe im Subprozess wurde korrigiert (7dea2c25).

- Der RIP-Namensfilter wurde geschärft und die Festival-Jahreslogik robuster
  (8af2087f).

### Sicherheit

- Eine versehentlich eingecheckte Log-Datei wurde entfernt und lokale
  technische Pfade neutralisiert, damit keine Rechner-spezifischen Angaben im
  Repository landen (#211).

## Entwicklung vor November 2026

### Oktober 2026

- Die Festival-Suche leitet das Jahr aus dem gewählten UI-Zeitraum ab statt es
  auf 2026 festzuschreiben, sodass Festivals auch über 2026 hinaus gefunden
  werden (dcf95e53).

- Die Route `/apply_import_to_mix` nutzte die Variable `today` vor ihrer
  Definition; behoben und mit einem Regressionstest abgesichert (20dbb873).

### Juli 2026

- Concertify wurde als Teil des IT/OT-Portfolios in die Werkstatt aufgenommen:
  die initiale Flask-App-Fassung mit allen damaligen Clients, Diensten und der
  Weboberfläche (36df4c6a).
