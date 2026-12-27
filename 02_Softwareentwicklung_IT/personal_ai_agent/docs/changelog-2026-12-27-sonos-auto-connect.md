# Changelog 2026-12-27 — Sonos Music Drop: automatische Netzwerksuche & Auto-Connect (Issue #32)

## Anlass
Im Tab **Sonos Music Drop** mussten Box-IPs bisher oft manuell eingetragen und danach separat gespeichert werden, wenn SSDP über das Standard-Interface (z. B. neben Tailscale/mehreren Netzen) nichts fand.

## Änderungen
- **`backend/app/services/sonos_drop.py`:**
  - `_ist_lan_rfc1918_ip()` und `_lokale_ipv4_adressen()` ermitteln lokale private LAN-IPv4-Schnittstellen (ohne Loopback, Link-Local oder Tailscale/CGNAT `100.64.0.0/10`).
  - `_ssdp_abfragen()` sendet SSDP `M-SEARCH` über das Standard-Interface und alle erkannten LAN-Interfaces (`IP_MULTICAST_IF`, fehlertolerant bei OSError).
  - `_lan_port1400_scannen()` und `_ist_sonos_geraet()` bieten als Fallback einen parallelen `/24`-TCP-Port-1400-Scan (maximal 2 lokale Netze) mit UPnP-Bestätigung über `http://<ip>:1400/xml/device_description.xml` und striktem `_ist_lokale_ip()`-SSRF-Schutz.
  - `DropEngine.auto_verbinden(erzwingen=False)` sucht und speichert gefundene lokale Sonos-IPs automatisch mit 30-Sekunden-Cooldown (`AUTO_SUCHE_COOLDOWN_S`).
- **`backend/app/router/sonos.py`:**
  - `GET /api/sonos/stand?erfrischen=true` führt bei leerer Boxenliste oder nicht erreichbaren Gruppen automatisch `auto_verbinden()` aus und liefert den verbundenen Stand zurück.
  - `POST /api/sonos/suchen` speichert und verbindet gefundene Boxen standardmäßig direkt (`speichern: true`) und gibt `gespeichert` sowie den aktuellen `stand` mit zurück.
- **`frontend/sonos.js` & `frontend/index.html` (`sonos.js?v=20261227A`):**
  - Beim Öffnen des Sonos-Tabs ruft `oeffnen()` direkt `/api/sonos/stand?erfrischen=true` auf.
  - `boxenSuchen()` verbindet und aktualisiert den Stand ohne zusätzlichen Speichern-Klick.
  - Das manuelle IP-Eingabefeld (`#sonos-boxen`) bleibt als einklappbarer Fallback (`#sonos-manuell-details`) erhalten.

## Verifikation
- Synthetische Backend-Tests: `pytest tests/test_sonos_suchen.py tests/test_sonos_router.py tests/test_sonos_drop.py tests/test_orbi_duckt_sonos.py tests/test_datenschutz_waechter.py`
- Frontend-Tests: `node tests/test_sonos.js sonos.js`
- Hinweis: Die echte Netzwerkerkennung im Heim-WLAN mit physischen Sonos-Boxen wird nach dem Merge am Handy geprüft.
