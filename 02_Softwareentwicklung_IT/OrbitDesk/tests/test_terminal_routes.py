"""Tests: Terminal-Routen im Webserver (#161)."""
from pathlib import Path


def _quelle():
    from orbitdesk import mobile_server
    return Path(mobile_server.__file__).read_text(encoding="utf-8")


def test_routen_vorhanden():
    quelle = _quelle()
    for teil in ('"/api/terminal/start"', "_TERMINAL_RE", "terminal_backend.lies",
                 "terminal_backend.schreibe", "terminal_backend.stoppe"):
        assert teil in quelle, teil


def test_csp_bleibt_self():
    from orbitdesk import mobile_server
    assert "connect-src 'self'" in mobile_server._CSP_HEADER
