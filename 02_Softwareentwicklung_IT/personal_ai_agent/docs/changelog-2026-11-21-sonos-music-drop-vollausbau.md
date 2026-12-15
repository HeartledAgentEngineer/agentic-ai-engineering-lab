# Changelog 21.11.2026 — Sonos Music Drop Vollausbau

## Überblick

Der in `personal_ai_agent` eingebaute Sonos Music Drop wurde auf den vollen Funktionsumfang der eigenständigen Anwendung (`02_Softwareentwicklung_IT/SonosMusicDrop`) erweitert — weiterhin rein über direktes UPnP/SOAP auf Port 1400 im lokalen WLAN, ohne zusätzliche Abhängigkeit (`soco`), ohne Internet-Aufruf und hinter `auth.require_api_key`.

## Änderungen im Detail

### 1. Backend-Service (`backend/app/services/sonos_drop.py`)

- **SSRF-Schutz:** `_ist_lokale_ip()` erzwingt private, link-local oder Loopback-IPv4-Adressen in `boxen_setzen()`, `SonosSteuerung._soap()`, `led_blinken()` und beim TCP-Fallback der Suche. Öffentliche IPs, Hostnamen, Multicast oder `0.0.0.0` werden mit `ValueError` / `SonosFehler` abgewiesen.
- **Zonen, Stereopaare & Track-Info:**
  - `zonen_detail_lesen()` entpackt `ZoneGroupState` (inkl. escaped XML), erkennt `L`/`R`-Stereopaare über `ChannelMapSet`, ordnet getrennt gemeldete unsichtbare `orphans` (`separate=True`) wieder zu, liest `MicEnabled` aus und disambiguiert doppelte Zonennamen mit `· <koordinator_ip>`.
  - `track_lesen()` extrahiert `Interpret – Titel` aus `GetPositionInfoResponse` (`DIDL-Lite`) und filtert interne Streaming-URIs (`x-rincon*`, `x-sonos*`, `http(s)://`, `zp-`).
  - `_tcp_boxen_pruefen()` ergänzt `boxen_suchen()` um einen direkten TCP-Port-1400-Check bekannter Box-IPs als Fallback, falls SSDP-Multicast im WLAN blockiert ist.
- **Steuerung (`SonosSteuerung`) & Modi (`DropEngine`):**
  - `SonosSteuerung` erweitert um `gruppen_detail()`, `lautstaerke_holen()`, `snapshot_group_volume()`, `get_group_volume()`, `set_group_volume()`, `transport_holen()`, `track_holen()`, `play()`, `pause()`, `stop()`, `next_track()`, `previous_track()`, `led_setzen()` (`SetLEDState`).
  - `DropEngine` unterstützt `modus` (`duck` oder `pause` mit Ducking-Fallback bei `SonosFehler` für Line-In/TV), sanfte Restore-Rampen (`rampe_s`), per-Box-Spreizungserhalt (`_snapshot_boxes`), Erkennung manueller Lautstärkeänderungen (`_manuell_geaendert()`), Sprachband-/Crest-/ZCR-Filter (`sprach_block_analysieren`, `sprache_filter`), Hysterese (`HOLD_FAKTOR = 0.60`), `sofort_stopp()`, `transport_steuern()`, `gruppe_lautstaerke()`, `paar_lautstaerke()`, `paar_balance()`, `seiten_probe()` und `led_blinken()`.
  - Absturzsicherung über `recovery_pfad()` (`SONOS_RECOVERY_PFAD` / `~/sonos_recovery.json`) mit `recovery_laden()`, `recovery_speichern()` und `DropEngine.recover()`.

### 2. HTTP-API (`backend/app/router/sonos.py`)

- `engine()` ruft beim Initialstart fehlertolerant `neu.recover()` auf.
- `/api/sonos/drop` akzeptiert zusätzlich `modus`, `rampe_s`, `sprache_filter`; `/api/sonos/pegel` akzeptiert `ist_sprache`; `/api/sonos/boxen` und `/api/sonos/suchen` prüfen lokale IPs.
- Neue Endpunkte (alle hinter `auth.require_api_key`):
  - `POST /api/sonos/transport` (`play|pause|toggle|stop|next|previous|stop_now`)
  - `POST /api/sonos/lautstaerke`
  - `POST /api/sonos/paar/lautstaerke`
  - `POST /api/sonos/paar/balance` (`LF`/`RF`)
  - `POST /api/sonos/paar/probe` (`L`/`R`)
  - `POST /api/sonos/blinken`

### 3. Chat-/Sprach-Werkzeuge & Fähigkeiten

- `backend/app/services/werkzeuge.py`: Neue Werkzeuge `sonos_status` und `sonos_steuern` registriert (`REGISTER` 23 → 25 Werkzeuge) inkl. `argument_detail()`.
- `backend/app/services/faehigkeiten.py`: `sonos_steuerung` in `FAEHIGKEITEN["kann"]` sowie Sonos-Stichworte in `_PERSOENLICHE_DATEN_SIGNALE` ergänzt.

### 4. Web-UI (`frontend/index.html`, `frontend/style.css`, `frontend/sonos.js`)

- Neue Steuerleiste mit Sofort-Stopp (`#sonos-sofort-stopp`), Titelanzeige (`#sonos-track`), Transport-Knöpfen (`#sonos-prev`, `#sonos-play-pause`, `#sonos-next`), Live-Gruppen- & Stereopaar-Karten (`#sonos-gruppen-liste` mit Gruppen-Slider, Paar-Master-Slider, L/R-Balance, 3s-Seitenprobe, LED-Blinken) sowie Modus-/Rampen-/Stimmfilter-Einstellungen (`#sonos-modus`, `#sonos-rampe`, `#sonos-stimmfilter`).
- `sonosStimmeAnalysieren()` und `sonosTrackText()` im Browser ohne externe URLs und ohne `innerHTML`. Cache-Bump: `style.css?v=20261121B`, `sonos.js?v=20261121B`.

## Verifikation

- Backend-Tests: `backend/tests/test_sonos_drop.py`, `backend/tests/test_sonos_router.py`, `backend/tests/test_sonos_suchen.py`, `backend/tests/test_werkzeuge.py`, `backend/tests/test_daten_aendern_werkzeuge.py`, `backend/tests/test_faehigkeiten.py`, `backend/tests/test_datenschutz_waechter.py`, `backend/tests/test_frontend_node.py`, `backend/tests/test_sicherheit_herkunft.py`
- Frontend-Tests: `frontend/tests/test_sonos.js`
