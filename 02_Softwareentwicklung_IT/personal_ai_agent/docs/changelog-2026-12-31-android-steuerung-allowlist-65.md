# Sichere Android-Steuerung über lokales ADB (#65)

## Was neu ist
- **Neuer Dienst (`backend/app/services/android_steuerung.py`):**
  - **Nur im eigenen Netz (`ist_lokales_ziel`):** erlaubt ausschließlich Loopback (`127.0.0.1`, `localhost`), privates LAN (RFC 1918) und Tailscale (`100.64.0.0/10`) mit gültigem Port `1..65535`; lehnt öffentliche IPs, fremde Hostnamen und Shell-Sonderzeichen ab.
  - **Feste Allowlist (`ERLAUBTE_AKTIONEN`):** `lautstaerke_lesen`, `musik_status`, `einstellung_lesen` (feste harmlose Schlüssel-Allowlist), `lautstaerke_setzen`, `musik_steuern`, `helligkeit_setzen`, `bildschirm_timeout_setzen`. Kein `shell=True`, keine freien Shell-Befehle, kein Abschalten von Schutzfunktionen.
  - **Bestätigungspflicht & Aktionsprotokoll:** jede ändernde Aktion verlangt `bestaetigt=True` (sonst `status="bestaetigung_noetig"`, kein ADB-Aufruf). Jeder Versuch wird als JSONL-Eintrag protokolliert.
- **Sprachbefehle (`backend/app/services/sprachbefehl_service.py`):** erkennt `android_steuern` für Handy-Lautstärke, Handy-Musik und Handy-Helligkeit (stets mit `bestaetigung_erforderlich=True`); unverstandene Vorsätze lösen keine Steuerung aus.
- **API-Router & Chat-Werkzeug (`router/android_steuerung.py`, `main.py`, `werkzeuge.py`, `sprach_ansage.py`):**
  - `GET /api/android/aktionen` (feste Allowlist), `GET /api/android/status` (rein lesende lokale ADB-Verbindungsprüfung über `adb_status_pruefen()`), `GET /api/android/protokoll` (neueste Einträge des Aktionsprotokolls über `protokoll_lesen()`) und `POST /api/android/aktion` (hinter `require_api_key`, HTTP 400 bei verbotener Aktion oder fremdem Ziel, `bestaetigung_noetig` ohne `bestaetigt=true`).
  - Chat-Werkzeug `android_steuern` (mit Sprach-Ansage in `sprach_ansage.py`), standardmäßig `bestaetigt=false`.
- **Frontend-Bestätigungskarte (`frontend/android_steuerung.js?v=20261231E`, `frontend/app.js?v=20261231F`, `frontend/index.html`):**
  - `androidSteuernVorschlagen()` wechselt zum Chat-Tab (`window.appAktiviereTab('chat')`), rendert für erkannte `android_steuern`-Sprachbefehle eine reine DOM-Bestätigungskarte (kein `innerHTML`, 44-px-Schaltflächen) mit „Ausführen“, „Abbrechen“, „Protokoll“ und „ADB-Status“ und scrollt sie in den Sichtbereich. Ohne Klick wird kein API-Aufruf ausgelöst; erst „Ausführen“ sendet `POST /api/android/aktion` mit `bestaetigt: true`.
  - „Protokoll“ (`window.androidSteuernProtokollLaden()`) ruft rein lesend `GET /api/android/protokoll?limit=10` ab; „ADB-Status“ (`window.androidSteuernStatusPruefen()`) prüft rein lesend `GET /api/android/status` direkt in der Karte (beide auch nach „Ausführen“ oder „Abbrechen“ nutzbar).
- **Tests (synthetisch, ohne echtes Gerät):** `backend/tests/test_android_steuerung.py`, `frontend/tests/test_android_steuerung.js`, `test_werkzeuge.py`, `test_daten_aendern_werkzeuge.py`.
