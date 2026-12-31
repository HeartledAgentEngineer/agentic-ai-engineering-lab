# Sichere Android-Steuerung über lokales ADB (#65)

## Was neu ist
- **Neuer Dienst (`backend/app/services/android_steuerung.py`):**
  - **Nur im eigenen Netz (`ist_lokales_ziel`):** erlaubt ausschließlich Loopback (`127.0.0.1`, `localhost`), privates LAN (RFC 1918) und Tailscale (`100.64.0.0/10`) mit gültigem Port `1..65535`; lehnt öffentliche IPs, fremde Hostnamen und Shell-Sonderzeichen ab.
  - **Feste Allowlist (`ERLAUBTE_AKTIONEN`):** `lautstaerke_lesen`, `musik_status`, `einstellung_lesen` (feste harmlose Schlüssel-Allowlist), `lautstaerke_setzen`, `musik_steuern`, `helligkeit_setzen`, `bildschirm_timeout_setzen`. Kein `shell=True`, keine freien Shell-Befehle, kein Abschalten von Schutzfunktionen.
  - **Bestätigungspflicht & Aktionsprotokoll:** jede ändernde Aktion verlangt `bestaetigt=True` (sonst `status="bestaetigung_noetig"`, kein ADB-Aufruf). Jeder Versuch wird als JSONL-Eintrag protokolliert.
- **Sprachbefehle (`backend/app/services/sprachbefehl_service.py`):** erkennt `android_steuern` für Handy-Lautstärke, Handy-Musik und Handy-Helligkeit (stets mit `bestaetigung_erforderlich=True`); unverstandene Vorsätze lösen keine Steuerung aus.
- **Tests (synthetisch, ohne echtes Gerät):** `backend/tests/test_android_steuerung.py`.
