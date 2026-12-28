# Concertify — Konzert-Playlist-Generator (Flask & SSE)

Eine lokale Web-App, die aus gefolgten Spotify-Künstlern automatisch Playlists für bevorstehende Konzerte erstellt. Die Applikation importiert die Follows über die Spotify-API, sucht Konzerte in frei konfigurierbaren Städten sowie Festival-Lineups (z. B. Rock im Park) und generiert Playlists auf Basis echter Live-Setlists (setlist.fm).

Änderungen: siehe [CHANGELOG.md](CHANGELOG.md).

---

## Architektur

Layered Architecture mit klarer Schichtentrennung — jede Schicht hat ihren eigenen Testspiegel unter `tests/` (286 Unit-, Domain- und UI-Tests):

| Schicht | Ordner | Verantwortung |
|---|---|---|
| Domain | `domain/` | Reine Datenmodelle (Artist, Concert, Setlist, Song) und Show-Element-Erkennung (`show_elements.py`) ohne Framework-Abhängigkeiten |
| Repositories | `repositories/` | Persistenz hinter Interfaces: JSON-Datei (Konzertdaten) und SQLite (Setlist-Snapshots) |
| Services | `services/` | Geschäftslogik: Playlist-Import/-Speichern, Setlists, Song-Status, Support-Act-Reihenfolge |
| Routes | `routes/` | Flask-Blueprints (HTTP-Schicht), darunter die sieben Snapshot-Routen in `routes/snapshots.py` |
| External | `external/` | Schutzmechanismen für Fremd-APIs (u. a. setlist.fm-Tageskontingent) |

```mermaid
graph TD
    Browser[Web Browser / UI] <-->|HTTP GET/POST| Flask[Flask Server<br/>concertify.py & Blueprints]
    Browser <-->|SSE-Stream /refresh_stream| SSE_Gen[SSE-Generator<br/>subprocess.Popen]

    subgraph Backend_Services [Dienste & Speicher]
        SSE_Gen --> Script[services/fetch_data.py]
        Script --> JSON_File[concert_data.json]
        Flask -.->|Lock-geschützt, atomar| JSON_File
        Flask --> SQLite[(SQLite<br/>concertify.db)]
    end

    subgraph Data_Retrieval [Datenbeschaffung]
        Script --> Spotify[Spotify API<br/>spotipy]
        Script --> TM[Ticketmaster API]
        Script --> Eventim[Eventim Scraper]
        Script --> Tavily[Tavily Search API<br/>Proximity-Filter]
        Script --> Gemini[Gemini AI Client]
    end

    classDef sse fill:#ffebee,stroke:#c62828,stroke-width:2px;
    class SSE_Gen,Script sse;
```

Die SQLite-Datenbank (`concertify.db`, Tabelle `setlist_snapshots`) versioniert benannte Setlist-Stände. Das Schema führt `user_id` (Default `local`) von Anfang an mit, damit ein späterer Multi-User-Ausbau ohne Migration der Bestandsdaten auskommt. Die Datei entsteht erst beim ersten Snapshot-Zugriff, nicht schon beim Import von `concertify.py`.

---

## Design-Entscheidungen

### 1. Server-Sent Events (SSE) für lange Suchläufe
Die Konzertsuche (`fetch_data.py`) kann wegen API-Kontingenten mehrere Minuten dauern. Um HTTP-Timeouts zu vermeiden, wird sie über `subprocess.Popen` entkoppelt; die Standardausgabe wird zeilenweise als SSE-Stream (`text/event-stream`) live an die Weboberfläche gereicht.
*   **Abbruch-Erkennung:** Schließt der Benutzer den Browsertab, wirft Flask eine `GeneratorExit`-Exception. Der Server fängt sie ab und beendet den Subprozess per `terminate()` — keine Zombie-Prozesse.

### 2. Atomares JSON-Schreiben
Web-Requests und Hintergrund-Suche greifen parallel auf `concert_data.json` zu. Alle Schreibzugriffe laufen deshalb durch eine zentrale Funktion (`_save_concert_data`): globaler Thread-Lock, Schreiben in eine temporäre Datei, dann atomares Umbenennen per `Path.replace()`. Ein Absturz mitten im Schreibvorgang kann die Datei so nicht korrumpieren.

### 3. setlist.fm-Kontingente: Zählen statt Hoffen
Die setlist.fm-API (Free Tier) erlaubt 1440 Requests pro Tag und sperrt bei Überschreitung die IP für 24 Stunden. Vier Mechanismen greifen ineinander:
*   **Tageskontingent-Zähler:** `external/setlistfm_quota.py` zählt jeden API-Call thread-sicher in einer JSON-Datei mit und stoppt bei einem Soft-Limit von 1000 — bewusst 30 % unter dem harten Limit, damit die Web-UI immer Restbudget behält.
*   **Thread-sicherer Burst-Rate-Limiter:** In `external/setlist_client.py` erzwingt ein Mutex-Lock mindestens 550 ms Pause zwischen aufeinanderfolgenden HTTP-Requests (max. ~1,8 Req/s), sodass das Amazon-API-Gateway von Setlist.fm (2 Req/s Burst-Grenze) selbst bei parallelen Batch-Aufrufen im Frontend niemals überlastet wird.
*   **Differenzierte 429-Behandlung, 404-Seitenende & Early-Stopping:** Antwortet die API dennoch mit `429 Too Many Requests`, wird zwischen temporären Burst-Limits (3 Sekunden Retry) und echtem Tageskontingent-Ablauf (Sperre bis Mitternacht UTC) unterschieden. Bei kleineren Künstlern beendet `SetlistClient` die Seitennavigation (`get_tour_options`, `get_setlist_ordered`) bei HTTP 404 oder erreichter `total`-Anzahl sauber und behält alle zuvor geladenen Seiten (statt sie zu verwerfen). Bei Festivals stoppt der Client die Seitennavigation frühzeitig, sobald das 4-Jahre-Fenster überschritten ist.
*   **Persistentes Caching:** Einmal abgerufene Setlists werden dauerhaft in `concert_data.json` gespeichert; erneute Suchen bedienen sich aus dem lokalen Cache statt neuer API-Calls.

### 4. Tavily Proximity-Check (Distanz-Filter gegen False Positives)
Tavily durchsucht das Web nach Tourdaten — Tour-Seiten listen aber meist alle weltweiten Termine. Der `TavilyConcertClient` akzeptiert ein Datum deshalb nur, wenn es im Suchtext innerhalb eines Fensters von 400 Zeichen (`_WINDOW = 400`) um ein Schlüsselwort der gesuchten Stadt steht (`_extract_date_near_city`). Für die Default-Stadt Hamburg existiert zusätzlich ein kuratierter Venue-Katalog („Barclays Arena", „Stadtpark", …), der die Trefferqualität weiter erhöht. Das verhindert z. B., dass ein Berlin-Termin einem Hamburg-Konzert zugeordnet wird.



### 5. Setlist-Schnappschüsse & Standalone-Playlists
Setlists können als benannte Schnappschüsse (setlist_snapshots in SQLite) gesichert werden:
*   **Intelligente Namensgebung:** Schnappschuss-Namen enthalten automatisch Band, Ort und Datum (Band — Venue, Stadt · Datum) bzw. Festival und Bühne (Band — Festival, Ort · Datum · Bühne).
*   **Metadaten-Payload:** Venue, Stadt, Datum, Festival, Bühne (stage), Festival-Tag (day) und Slot-Zeiten (start/end) werden im Snapshot-Payload mitgespeichert.
*   **Wiederherstellung & Export:** Snapshots lassen sich im Mix-Tab, Abend-Tab (Tab 2) und in der Playlists-Übersicht (Tab 3) einsehen, in den Abend-Flow laden oder mit einem Klick (/snapshots/export_playlist) als eigenständige, separate Playlist direkt in Spotify veröffentlichen.
*   **Responsive Vergleichsansicht (Diff-Modal):** Die Diff-Ansicht beim Neuladen („Behalten / Übernehmen“) passt sich flexibel an (max. 85vh, scrollbare Spalten, Sticky-Footer mit Aktionsbuttons, Schließen per ✕, Klick ins Leere oder ESC), sodass auch bei langen Setlists mit vielen Änderungen die Buttons immer erreichbar bleiben.

### 6. Spotify Quota-Schutz & Zweistufiger Track-Cache
Die Spotify Search-API (`/v1/search`) unterliegt im Entwicklermodus harten Kontingenten:
*   **Cache-First vor API-Aufruf:** `/check_spotify` prüft zunächst `concert_data.json` und die globale `.track_cache.json`. Bereits bekannte Songs werden sofort ohne Netzwerk-Request zurückgegeben.
*   **Zwei-Keys-Fallback (Client1 → Client2):** Beide Spotify-Apps laufen als ClientCredentials-Clients (kein Login nötig) und werden nacheinander probiert — der Health-Status wird je Client getrennt geführt (Suchsperre auf Key 1 blockiert Key 2 nicht). Antwortet ein Client mit 429, übernimmt sofort der andere.
*   **Alben-Fallback ohne Suche:** Ist `/search` auf beiden Keys gesperrt (eigenes, strengeres Limit als die übrigen Endpunkte), löst der Abgleich fehlende Titel über die Diskografie des Künstlers auf (`/artists/{id}/albums` + Album-Tracks, bis 40 Releases, Matching mit Titel-Varianten wie „(Live)“ oder „ - Remastered“). Die Artist-ID kommt dafür aus einem Wochen-Cache der gefolgten Künstler (`/me/following`), das Ergebnis wird in `.track_cache.json` gecacht. Damit bleiben Songlisten auch während einer Suchsperre grün und hörbar.
*   **Drosselung & Rate-Limit-Sicherheit:** Unbekannte Songs werden auf 2 parallele Worker gedrosselt (0,35 s Pause pro Request, max. 40 Songs pro Aufruf). Selbst wenn Spotify 429 meldet, werden bereits gecachte URIs zurückgegeben, anstatt die gesamte Songliste als fehlerhaft zu markieren. Ein Klick auf gelbe Statuspunkte erlaubt gezielte Einzel-Retries, und ein Endlos-Refill bei Rate-Limit wird unterbunden.
*   **setlist.fm-Burst-Retry:** Transiente 429er des Setlist.fm-Gateways (ohne oder mit kleinem `Retry-After`) werden automatisch bis zu zweimal wiederholt, bevor ein Aufruf als gesperrt gilt — „Songs neu laden“ läuft dadurch auch bei kurzen Drosselungen durch.

### 7. Hörproben-Kette (automatisches Durchhören)
Im Mix-Tab startet der 🎧-Button eine Hörproben-Kette über alle ausgewählten Songs mit geprüfter Spotify-URL: ein Track wird im Embed-Player abgespielt, am Trackende springt die Kette automatisch zum nächsten (Erkennung über die `playback_update`-Events der Spotify-IFrame-API — `position`/`duration`). Dazu gehören ein 🔀-Shuffle-Schalter (merkt sich die Einstellung, mischt auch den Rest einer laufenden Kette), ⏮/⏭ plus Fortschrittszähler im Player-Popup und ein Watchdog, der nie gestartete Tracks nachstößt und hängende überspringt. Die Kette läuft event-getrieben weiter, auch wenn der Browser-Tab im Hintergrund ist.

### 8. Show-Elemente-Filter, Support-Act-Fallbacks & Cover-Suche
*   **Domain-Filter für Show-Elemente (`domain/show_elements.py`):** Nicht-musikalische Setlist.fm-Einträge (Pre-recorded-/Tape-Notizen, PSAs, Mental-Health-/Suicide-Prevention-Videos) werden bereits im `SetlistClient` (geordnete Setlists, Häufigkeiten und unveröffentlichte Live-Songs), in `/more_songs`, `/check_spotify` sowie im Jinja-Filter `real_songs` ausgefiltert, während reguläre Songs mit Wortbestandteilen wie „Video Games“ erhalten bleiben.
*   **Mehrsprachige Support-Act-Suche & Venue-Fallback:** `services/support_act_search.py` erkennt neben englischen Mustern (`support act`, `special guest`, `supported by`) auch deutsche Konzertankündigungen (`Vorband`, `Vorgruppe`) und wird einheitlich für Serper- und Tavily-Ergebnisse genutzt. Für Shows in der Barclays Arena Hamburg ergänzt `/search_support_acts` einen datumsgeprüften Direktabgleich der Hallen-Eventseite (z. B. bei AXS-Shows ohne Ticketmaster-Support-Eintrag). In Mix- und Abend-Ansicht können Support-Setlists mit der aktuellen Auswahl (`Konzert`, `Festival`, `Best-of` oder konkrete Tour) über „Neu laden“ gezielt aktualisiert werden; während einer vorhandenen Setlist.fm-Sperrzeit liefern Tour-Abfragen die verbleibende Wartezeit und rufen den Anbieter nicht erneut auf. Hat eine gewählte Tour auf Setlist.fm noch keine gespielten Songs (Tour noch nicht gestartet), bleibt der Tour-Name erhalten und `SetlistClient.get_setlist_ordered` liefert als Vorhersagevermutung automatisch die Setlist.fm-Statistiken der letzten 210 Tage (`recent_210_prediction`) — oder bei fehlenden aktuellen Shows das Setlist.fm-Best-of (`best_of_fallback`) — samt Hinweisbanner (`tour_not_started`) statt des statistiklosen Spotify-Top-Fallbacks. Beim Laden im Abend-Tab (Hauptact, Co-Headliner und Support Acts) zeigt eine kompakte Ladeleiste (`.setlist-loading-bar`) Band, aktive Tour bzw. Modus und Phase (`Touren laden` / `Setlist.fm` / `Spotify-Abgleich`) samt `✕ Abbrechen`-Button (`AbortController`), sodass unnötige Folge-API-Aufrufe gestoppt werden können und bestehende Songlisten ohne Scroll-Sprung stehen bleiben.
*   **Robuste Playlist-Cover-Suche & Upload (`/search_cover_images`, `/apply_cover_url`, `/upload_cover_image`, `/generate_cover`):** Ticketmaster-Bilder werden zuerst für Deutschland und anschließend global (für internationale Tour-Poster) nach Asset-ID dedupliziert (keine 7-fachen Ausschnitte desselben Fotos, keine generischen `/dam/c/`-Platzhalter). Für Shows in der Barclays Arena Hamburg wird das offizielle Event-Poster (`og:image`, ohne generisches `meta_image`) direkt an Position 1 gezogen. Fehlen Serper-/Tavily-Credits, liefert ein kostenfreier Deezer-Fallback hochauflösende 1000×1000 Künstler- und Album-Cover. Zusätzlich lässt sich jedes selbst gesuchte Bild (z. B. Eventim-FanTicket über den 1-Klick-Schnelllink) direkt per **Strg+V** (Zwischenablage), Drag & Drop oder Datei-Auswahl in den Cover-Picker einfügen (`/upload_cover_image`). Beim Upload werden Bilder per `ImageOps.fit` sauber quadratisch auf 640×640 JPEG (≤ 250 KB) zentriert und sofort in der UI-Vorschau aktualisiert. Der Weg braucht **Pillow** (in `requirements.txt`); fehlt es, bricht er ab und meldet „No module named 'PIL'" direkt im Cover-Kasten. Ist keine Ziel-Playlist vorhanden, erscheint jetzt eine sichtbare Warnung statt eines stillen Abbruchs. Nach dem Erstellen einer Konzertabend-Playlist startet die Cover-Suche automatisch, und der Tour-Name wird (sobald bekannt) direkt in den Header und Playlist-Namen übernommen (`Artist — Tour · Datum`) — auch wenn für die Songliste vorübergehend auf `Best-of` gewechselt wird.
*   **Einheitliche Spotify-Kern-Scopes (`_SPOTIFY_CORE_SCOPE`):** `_make_spotify_oauth` und `_probe_spotify_oauth` nutzen dieselben 5 Kern-Scopes wie `SpotifyClient`, sodass `.cache` nach einer Playlist-Erstellung in Tab 3 („Meine Playlists“) weiterhin ohne Neu-Anmeldung gültig bleibt.
*   **Tab-gebundene Mix-Aktionsleiste (`#action-bar`):** Die fixierte Setlist-Mix-Aktionsleiste wird sowohl per CSS (`body:has(#r-abend:checked)` / `body:has(#r-playlists:checked)`) als auch per `syncActionBarVisibility()` (bei Seitenstart, `pageshow`, `savedTab`, `restore_abend`, `openInAbendTab` und `goBack`) ausschließlich in Tab 1 angezeigt und blendet sich in Tab 2 („Konzert-Playlist“) und Tab 3 zuverlässig aus.
*   **Doppel-Headliner / Co-Headliner im Konzert-Playlist-Tab (`services/co_headliner_service.py`, `/set_co_headliner`):** Acts lassen sich im Abend-Tab mit einem Klick (`⇄ Headliner` / `↓ Support`) dauerhaft in `concert_data.json` (`co_headliners`) zwischen „Support Acts“ und gleichwertigen Headliner-Karten umstufen. Beide Headliner erscheinen mit `HEADLINER`-Badge, gemeinsamer Titelzeile (`Band A & Band B`), angepasstem Playlist-Namen/Beschreibungstext (getrennt von echten Support-Acts) und eigenem `source: "co_headliner"`-Snapshot.
*   **Claude-Web-Search-Clients (`external/claude_setlist_client.py`, `external/claude_concert_client.py`):** Für optionale Claude-Setlists (`USE_CLAUDE_SETLIST=1`) nutzt `ClaudeSetlistClient` `claude-haiku-4-5` mit dem kompatiblen Basiswerkzeug `web_search_20250305` und meldet sowohl API-Exceptions als auch HTTP-200-`web_search_tool_result_error`-Blöcke sichtbar über `error`, `last_error`, `logging` sowie `stderr` (statt stiller Leerrückgabe); `ClaudeConcertClient` nutzt `claude-opus-4-6` mit `web_search_20260209`. Beide Clients unterscheiden gezielt Rate-Limit, Verbindungsabbruch, Server-, API- und Werkzeugfehler (`last_error_kind`: `rate_limit`, `verbindung`, `server`, `api`, `werkzeug`, `unerwartet`); `ClaudeConcertClient` setzt dazu `last_error`, `last_error_kind` und `fehlgeschlagene_suchen`, stellt nach einem Rate-Limit im selben Durchgang keine weitere Anfrage und `services/main.py` gibt dann eine `[WARN]`-Zeile aus.

---
## Setup & Start

### 1. Abhängigkeiten installieren
```bash
pip install -r requirements.txt
```
Die Mindestversionen stehen in `requirements.txt` (zuletzt angehoben am 19.11.2026: Flask 3.1.3, lxml 6.1.3, requests 2.34.2, spotipy 2.26.0, python-dotenv 1.2.4).

### 2. `.env`-Datei konfigurieren
Erstelle eine `.env`-Datei basierend auf [.env.example](.env.example):
```env
SPOTIFY_CLIENT_ID=dein_client_id
SPOTIFY_CLIENT_SECRET=dein_client_secret
# Optional: zweite Spotify-App als Fallback bei Such-Rate-Limits
SPOTIFY_CLIENT2_ID=deine_client2_id
SPOTIFY_CLIENT2_SECRET=dein_client2_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
TICKETMASTER_API_KEY=dein_ticketmaster_key
TAVILY_API_KEY=dein_tavily_key
GEMINI_API_KEY=dein_gemini_key
CONCERT_CITIES=Hamburg
ACTIVE_FESTIVALS=Rock im Park
```

### 3. Server starten
```bash
python concertify.py
```
Öffne `http://localhost:5000` im Browser.

---

## Testen

Die Testsuite spiegelt die Schichtenarchitektur (`tests/domain/`, `tests/repositories/`, `tests/services/`, `tests/external/`, `tests/db/`) und ergänzt UI-nahe Tests für die wichtigsten Endpunkte:

```bash
pytest tests/
# 284 passed, 2 skipped
```

CI (19.11.2026): `.github/workflows/concertify.yml` startet bei jedem Pull Request und testet unter Linux, sobald Concertify oder der Workflow betroffen ist. Der Lauf schlägt fehl, wenn ein Test Dateien im Projektordner hinterlässt. Tests, die über eine Route schreiben, biegen `BASE_DIR` deshalb auf `tmp_path` um; die echte `concert_data.json`, `.track_cache.json` und `concertify.db` bleiben beim Testen unberührt. Der Sammel-Check `concertify ok` meldet bei jedem PR ein Ergebnis und taugt als Pflicht-Check für `main`. Das Job-Summary jedes Laufs listet jeden Test mit Ergebnis (übersprungene mit Grund) und die Zeilenabdeckung je Modul; JUnit- und Abdeckungsbericht hängen 14 Tage als Artefakt `concertify-testberichte` am Lauf (Skript: `.github/scripts/testbericht.py`). Ist ein Bericht nicht lesbar, nennt das Summary Datei und Grund; der Berichtsschritt bleibt grün, über Grün oder Rot entscheidet der pytest-Schritt. Stand 19.11.2026: 26 % der Zeilen abgedeckt, `app.py` 23 %, `external/` 11 %.
