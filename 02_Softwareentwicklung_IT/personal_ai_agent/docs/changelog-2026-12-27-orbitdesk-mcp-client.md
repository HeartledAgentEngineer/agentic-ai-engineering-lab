# Changelog 2026-12-27 — OrbitDesk MCP-Client (/api/mcp) für Chat & Sprache (Issue #69)

## Anlass
Der Agent sprach OrbitDesk bisher nur über `/api/status` und `/api/delegieren` (`pc_bridge_service.py`) an. Die geschützte JSON-RPC-2.0-Schnittstelle `POST /api/mcp` von OrbitDesk (Allowlist `FERN_ERLAUBT`) wurde noch nicht durch eigene Chat- und Sprachwerkzeuge genutzt.

## Änderungen
- **Neu `backend/app/services/orbitdesk_mcp.py`:**
  - Schlanker MCP-Client (`mcp_aufrufen`) über `POST {ORBITDESK_PC_URL}/api/mcp` mit derselben SSRF-Netzsperre (`pc_bridge_service._ist_lokale_pc_url`), demselben Bearer-Token (`ORBITDESK_PC_TOKEN`) und demselben Schutz sensibler Themen (`pc_bridge_service._thema_ist_sensibel`).
  - Strikte clientseitige Allowlist `FERN_ERLAUBT` (11 freigegebene Fernwerkzeuge); lokale Werkzeuge wie `orbitdesk_chat_wecken` oder `orbitdesk_goal_aktualisieren` werden fail-closed abgewiesen.
  - Fachfunktionen & deutsche Klartext-Formatierer: `leitwarte_abfragen`, `hinweise_abfragen`, `status_abfragen`, `kosten_abfragen`, `entscheidung_status_abfragen`, `orbi_fragen` (Bestätigung bleibt bei OrbitDesk: Pläne laufen erst nach „ja“) sowie `orbi_verlauf_laden` (Grundlage für #271).
- **`backend/app/services/werkzeuge.py` & `faehigkeiten.py`:**
  - Zwei neue Werkzeuge für Chat und Sprach-Orbi gemeinsam (`REGISTER` 34 → 36): `orbitdesk_leitwarte` (`board` | `hinweise` | `status` | `kosten` | `entscheidung`) und `orbitdesk_orbi` (Fragen/Aufträge an Orbi am PC).
  - Bestehende Werkzeuge `pc_jobs_status` und `pc_job_delegieren` bleiben unverändert erhalten.
- **Tests:**
  - Neu `backend/tests/test_orbitdesk_mcp.py` (synthetisch mit Attrappen-Transport: Allowlist, SSRF-Sperre, sensible Themen, Offline-/RPC-Fehler, Orbi-Fragen & Verlauf, Werkzeug-Ausführung).
  - `test_werkzeuge.py` und `test_daten_aendern_werkzeuge.py` auf 36 Register-Werkzeuge aktualisiert.
