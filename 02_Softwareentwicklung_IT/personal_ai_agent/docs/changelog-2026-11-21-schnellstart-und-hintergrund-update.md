# Changelog 2026-11-21: Backend-Schnellstart & asynchrone Hintergrund-Aktualisierung

**Auftraggeber:** Sebastian (`/goal` vom 21.11.2026, höchste Priorität)  
**Thema:** `schnellstart-und-hintergrund-update`  
**Branch:** `feat/schnellstart-und-hintergrund-update`

---

## Ausgangslage & Messwerte

* **`import app.main` vor Umbau (gemessen 21.11.2026):** **31.048,5 ms**
  * Davon `openai` über `app/services/llm_service.py:13,334`: **20.379,6 ms** (65,6 %).
  * `numpy` über `chroma_client.py`, `memory_service.py`, `archiv_service.py`, `archiv_suche.py`: **1.152,6 ms** cum.
  * `PIL` / `pdfminer` über `router/upload.py`: **911,4 ms** cum.
* **`import app.main` nach Umbau (gemessen 21.11.2026):** **2.331,1 ms** (-92,5 %, davor erste Messung **2.277,4 ms**), `HEAVY LOADED: []` (`openai`, `numpy`, `PIL`, `pdfminer` beim App-Import nicht geladen).
* **Termux-Startwege vor Umbau:** `termux/agent-ensure.sh` und `termux/agent-start` riefen `termux/start-vorbereiten.sh` (Git pull, pCloud-Übernahmen, `uebergabe_uebernehmen.py`, `memory.db`-Prüfsummen) synchron **vor** `termux/backend-starten.sh` auf.

---

## Änderungen

### 1. Python-Backend-Schnellstart
* [`backend/app/services/llm_service.py`](../backend/app/services/llm_service.py): Top-Level-Import `openai` entfernt; thread-sicheres `@property def client` mit Lazy-Import beim ersten API-Aufruf, `@client.setter` für Test-Mocks sowie `@client.deleter` (unterstützt `del svc.client` und den Teardown von `unittest.mock.patch.object(svc, "client", ...)`, das in `Lib/unittest/mock.py:1576` bei `is_local=False` auf Klassen-`@property`-Deskriptoren `delattr` aufruft), `is_configured` prüft `api_key` ohne Paketimport, `_ist_api_status_fehler()` prüft ohne Top-Level-Import, `vorwaermen()` lädt den Client bei Bedarf still im Hintergrund nach; `_vorlese_client()` importiert `OpenAI` ebenfalls erst bei Bedarf.
* [`backend/app/db/chroma_client.py`](../backend/app/db/chroma_client.py), [`backend/app/services/memory_service.py`](../backend/app/services/memory_service.py), [`backend/app/services/archiv_service.py`](../backend/app/services/archiv_service.py), [`backend/app/services/archiv_suche.py`](../backend/app/services/archiv_suche.py): Top-Level-`import numpy as np` entfernt und lokal in die Vektor-Methoden verschoben.
* [`backend/app/router/upload.py`](../backend/app/router/upload.py): `_HAT_PIL` und `_HAT_PDFMINER` per leichtgewichtigem `importlib.util.find_spec("PIL")` bzw. `find_spec("pdfminer")` ermittelt.
* [`backend/app/main.py`](../backend/app/main.py): `lifespan` verlagert Track-C-Prüfung (`hermes_local`), `verwaiste_auftraege_schliessen()` und bedingtes `llm_service.vorwaermen()` (nicht unter pytest/`AGENT_KEIN_VORWAERMEN`) in einen über `laufende_arbeiten` sichtbaren Hintergrundthread `_startup_hintergrund`.

### 2. Termux Schnellstart & Hintergrund-Aktualisierung
* [`termux/hintergrund-aktualisieren.sh`](../termux/hintergrund-aktualisieren.sh) *(neu)*: Abgekoppelter Ablauf (`--abloesen` per `setsid`/`nohup`) mit selbstheilendem Lock `.hintergrund-update.lock` (`kill -0`, 600 s Ablauf), Protokoll `<Download>/hermes_diag/hintergrund_update.log` (sichtbar in `/api/laeuft`), Aufruf von `start-vorbereiten.sh --laufend`, gezielter H3b-TLS-Umstellung falls Zertifikate frisch ankamen sowie Marker `update_bereit.txt` bei neuem Git-HEAD.
* [`termux/start-vorbereiten.sh`](../termux/start-vorbereiten.sh): Neuer Schalter `--nur-sicherung` für den Offline-Sicherungsauftrag bei gestopptem Server.
* [`termux/agent-ensure.sh`](../termux/agent-ensure.sh) & [`termux/agent-start`](../termux/agent-start): Kaltstart führt nur bei vorliegender `AUFTRAG`-Datei `--nur-sicherung` aus (sonst 0 ms), startet danach sofort `backend-starten.sh` und stößt erst anschließend `hintergrund-aktualisieren.sh --abloesen` an.

### 3. Tests
* [`backend/tests/test_schnellstart.py`](../backend/tests/test_schnellstart.py) *(neu)*: Isolierter Subprozess-Importtest, `LLMService`-Unit-Tests, Git-Bash-Sandkasten-Tests für nicht-blockierenden App-Kaltstart mit 4 s Sleep, `--nur-sicherung` mit `AUFTRAG`, Lock-Takeover/Überspringen und `update_bereit.txt`.
* Angepasste Startweg-Wächter an die neue Schnellstart-Reihenfolge: `test_ein_startweg.py`, `test_agent_ensure_app.py`, `test_widget_agent_start.py`, `test_backend_start_stopp.py`, `test_termux_sicherung.py`.
