"""Grundtest (#666): läuft vor jedem Commit und zeigt schnell, ob die App als Ganzes noch startet."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_app_startet_und_antwortet():
    antwort = TestClient(app).get("/health")
    assert antwort.status_code == 200


def test_kernwege_und_schnittstellenbeschreibung_sind_da():
    """Baut alle Datenmodelle einmal auf; ein kaputtes Modell oder ein fehlender Router fällt hier auf."""
    wege = app.openapi()["paths"]
    for weg in ("/api/chat", "/api/memory", "/health"):
        assert weg in wege, weg
