"""Synthetische Tests fuer den OrbitDesk-Mobil-Proxy (#867)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.router import orbitdesk_ui_proxy as proxy


def test_pfad_allowlist_und_traversal_schutz():
    assert proxy.pfad_erlaubt("GET", "") is True
    assert proxy.pfad_erlaubt("GET", "app.js") is True
    assert proxy.pfad_erlaubt("GET", "leitwarte") is True
    assert proxy.pfad_erlaubt("GET", "api/status") is True
    assert proxy.pfad_erlaubt("POST", "api/mcp") is True
    assert proxy.pfad_erlaubt("POST", "api/entscheidungen/e-123/antworten") is True

    assert proxy.pfad_erlaubt("GET", "../etc/passwd") is False
    assert proxy.pfad_erlaubt("GET", "api/anmelden") is False
    assert proxy.pfad_erlaubt("POST", "api/status") is False
    assert proxy.pfad_erlaubt("DELETE", "api/board") is False


def test_pruefen_ohne_konfig_und_ssrf_sperre(monkeypatch):
    client = TestClient(app)
    monkeypatch.delenv("ORBITDESK_PC_URL", raising=False)
    monkeypatch.delenv("ORBITDESK_PC_TOKEN", raising=False)
    r = client.get("/api/orbitdesk-ui/pruefen")
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["code"] == "einrichten"

    # Oeffentliche IP strikt blockiert (SSRF-Schutz)
    monkeypatch.setenv("ORBITDESK_PC_URL", "http://8.8.8.8:8765")
    monkeypatch.setenv("ORBITDESK_PC_TOKEN", "geheim")
    r_pub = client.get("/api/orbitdesk-ui/pruefen")
    assert r_pub.status_code == 200
    assert r_pub.json()["ok"] is False and r_pub.json()["code"] == "gesperrt"


def test_proxy_html_js_umschreibung_bearer_und_sameorigin(monkeypatch):
    monkeypatch.setenv("ORBITDESK_PC_URL", "http://100.86.47.47:8765")
    monkeypatch.setenv("ORBITDESK_PC_TOKEN", "geheim-token")
    aufrufe = []

    def fake_abruf(methode, url, headers, body, timeout):
        aufrufe.append((methode, url, dict(headers), body))
        if url.endswith("/api/status"):
            return 200, "application/json", b'{"ok":true}'
        if url.endswith("/api/board"):
            return 200, "application/json", b'{"projekte":[]}'
        if url.endswith("/"):
            return 200, "text/html; charset=utf-8", b'<html><script src="/app.js"></script></html>'
        if url.endswith("/app.js"):
            return 200, "application/javascript", b"fetch('/api/board')"
        return 404, "text/plain", b"not found"

    monkeypatch.setattr(proxy, "_standard_abruf", fake_abruf)
    client = TestClient(app)

    r_check = client.get("/api/orbitdesk-ui/pruefen")
    assert r_check.status_code == 200
    assert r_check.json()["ok"] is True
    assert r_check.json()["url"] == "/api/orbitdesk-ui/"

    r_root = client.get("/api/orbitdesk-ui/")
    assert r_root.status_code == 200
    assert r_root.headers.get("x-frame-options") == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in (r_root.headers.get("content-security-policy") or "")
    # proxy-boot.js wird VOR app.js eingebunden, damit OrbitDesk nicht am Token-Dialog stehen bleibt
    boot_pos = r_root.text.find('<script src="/api/orbitdesk-ui/proxy-boot.js"></script>')
    app_pos = r_root.text.find('<script src="/api/orbitdesk-ui/app.js')
    assert boot_pos != -1 and app_pos != -1 and boot_pos < app_pos
    assert "geheim-token" not in r_root.text

    r_boot = client.get("/api/orbitdesk-ui/proxy-boot.js")
    assert r_boot.status_code == 200
    assert "orbitdesk_mobile_token" in r_boot.text
    assert "proxy-aktiv" in r_boot.text
    assert "geheim-token" not in r_boot.text

    r_js = client.get("/api/orbitdesk-ui/app.js")
    assert r_js.status_code == 200
    assert "fetch('/api/orbitdesk-ui/api/board')" in r_js.text

    # Client sendet Platzhalter-Bearer -> Proxy ueberschreibt serverseitig mit echtem Token
    r_board = client.get(
        "/api/orbitdesk-ui/api/board",
        headers={"Authorization": "Bearer proxy-aktiv"},
    )
    assert r_board.status_code == 200
    assert r_board.json() == {"projekte": []}

    # Bearer-Token wurde nur serverseitig an OrbitDesk uebergeben
    assert all(h.get("Authorization") == "Bearer geheim-token" for _, _, h, _ in aufrufe)

    # Nicht erlaubter Pfad -> 404 (kein Upstream-Aufruf)
    vorher = len(aufrufe)
    r_404 = client.get("/api/orbitdesk-ui/geheim.env")
    assert r_404.status_code == 404
    assert len(aufrufe) == vorher
