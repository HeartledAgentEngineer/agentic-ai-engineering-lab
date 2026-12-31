# OrbitDesk-Mobilvariante direkt im OrbitDesk-Tab (#867)

- **Geschützter Reverse-Proxy (`backend/app/router/orbitdesk_ui_proxy.py`, eingehängt in `main.py` hinter `require_api_key`):**
  - Bindet die vorhandene OrbitDesk-Mobilvariante (`/`, `/app.js`, `/leitwarte`, `/leitwarte.js` und die freigegebenen `/api/*`-Routen) über `ORBITDESK_PC_URL` (SSRF-Schutz: nur localhost, privates LAN oder Tailscale) und serverseitigen `ORBITDESK_PC_TOKEN` (nie im Browser) ein.
  - Schreibt Root-Pfade in HTML/JS auf `/api/orbitdesk-ui/...` um, bindet vor `app.js`/`leitwarte.js` das kleine Boot-Skript `/api/orbitdesk-ui/proxy-boot.js` ein (setzt nur einen nicht-geheimen `sessionStorage`-Platzhalter `'proxy-aktiv'`, das echte Bearer-Token ergänzt ausschließlich der Server) und setzt `X-Frame-Options: SAMEORIGIN` + `frame-ancestors 'self'` ausschließlich für diesen Proxy-Pfad.
  - `GET /api/orbitdesk-ui/pruefen` meldet ehrlich, ob OrbitDesk erreichbar ist oder warum nicht (`einrichten`, `offline`, `schluessel`, `kein_zugang`, `gesperrt`).
- **Frontend (`frontend/index.html`, `frontend/orbit-kanban.js?v=20261231C`):**
  - Neuer 44-px-Umschalter **„OrbitDesk Vollansicht“** im Projekte-Bereich (die beiden Untertabs „Orbi Chat“ und „Projekte“ bleiben unverändert).
  - Prüft zuerst `/api/orbitdesk-ui/pruefen` und lädt bei Erfolg die echte OrbitDesk-Mobilvariante ins `<iframe>`; bei fehlender Verbindung steht dort der Grund statt einer leeren Fläche.
- **Tests (synthetisch):** `backend/tests/test_orbitdesk_ui_proxy.py`, `frontend/tests/test_orbit_vollansicht.js`.
