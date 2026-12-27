# Changelog 2026-12-27 — Orbi Chat mit PC-Verlauf über MCP synchronisieren (Issue #271)

## Anlass
Im mobilen OrbitDesk-Tab las der Untertab **Orbi Chat** bisher noch den lokalen Hauptchat (`conv_main`) und sendete über `sendMessage()`. Er soll stattdessen ausschließlich den freigegebenen PC-Orbi-Verlauf über OrbitDesk-MCP synchronisieren.

## Änderungen
- **`backend/app/router/voice_stream.py`:**
  - `GET /api/voice/orbi-verlauf?nach=&limit=20` (hinter `require_api_key`): liest `orbitdesk_orbi_verlauf` über `orbitdesk_mcp` und liefert klare Zustände (`ok`, `einrichten`, `offline`, `gesperrt`, `fehler`) ohne PC-Schlüssel oder interne URLs.
  - `POST /api/voice/orbi-nachricht` (`{text, anfrage_id}`, hinter `require_api_key`): sendet Nachrichten und Plan-Bestätigungen (`ja`/`nein`) über `orbitdesk_mcp.orbi_fragen` und signalisiert `wartet` sowie `nur_pc`.
- **`frontend/app.js` & `frontend/index.html` (`app.js?v=20261227C`):**
  - `conv_main` und `sendMessage()` im OrbitDesk-Tab vollständig entfernt; kein Rückfall auf den persönlichen Hauptchat, kein automatisches Vorlesen beim Synchronisieren.
  - Reine Hilfsfunktion `orbitVerlaufZusammenfuehren()` dedupliziert Einträge eindeutig per `id`, leert bei `neu_beginnen` (PC-Neustart), entfernt zurückgenommene Einträge anhand `vorhanden` und maskiert `nur_pc`-Inhalte.
  - `orbitChatSenden()` unterscheidet Senden, Bestätigung (`wartet`), Offline und Fehler, leert das Eingabefeld erst nach bestätigtem Versand (Entwurf bleibt bei Abbruch erhalten) und wiederholt schreibende Befehle nie automatisch.
  - Neue Statuszeile `#orbit-chat-status` und Knopf `#orbit-chat-neu` (`min-height: 44px`).
- **Tests:**
  - Neu `backend/tests/test_orbit_chat_sync.py` (Auth-Prüfung, 2 Clients + Verbindungsabbruch ohne Duplikate, Validierung, kein Token-Leak).
  - Neu `frontend/tests/test_orbit_chat_sync.js` (2 Clients, Deduplizierung, `neu_beginnen`, `nur_pc`, kein `conv_main`/TTS/`innerHTML`, Entwurfserhalt).
  - `frontend/tests/test_tab_leiste.js` angepasst.

## Prüfung im Browser

Chrome im isolierten Profil, 390 × 800, mit dem Chatabschnitt aus index.html und app.js und einer simulierten PC-Verbindung. Eine verzögerte Versandbestätigung lässt den inzwischen neu getippten Entwurf stehen. Ein Versand, zwei Leseabrufe, zwei verschiedene Nachrichten und die Bestätigungsfrage waren nach 2,4 Sekunden sichtbar. Der geöffnete Chat lädt bei laufender Antwort nach 1,5 Sekunden, sonst nach fünf Sekunden nach. Geschützte Antworttexte entfernt das Backend auch bei fehlerhafter Zulieferung. Dieser Test verwendet keine produktive PC-Sitzung.
