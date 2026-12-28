# ==============================================================================
# Script      : tests/test_web_schnittstelle.py
# Description : Tests der Webschnittstelle: CORS nur für die eigene Oberfläche und
#               Quellen 1:1 an die DOKUMENT-Nummern gebunden (kein Dedupe).
#               Kein Netz, keine echte Datenbank, kein Ingest.
# ==============================================================================

def _client(monkeypatch, origin=None):
    """Baut einen Testclient; RAG_WEB_ORIGIN wird VOR der App-Erzeugung gesetzt."""
    if origin is None:
        monkeypatch.delenv("RAG_WEB_ORIGIN", raising=False)
    else:
        monkeypatch.setenv("RAG_WEB_ORIGIN", origin)
    import main

    return main.create_app(), main


def test_standard_herkunft_ist_lokale_oberflaeche(monkeypatch):
    app, _ = _client(monkeypatch)
    assert app.user_middleware, "CORS-Middleware fehlt"
    assert "http://localhost:3000" in str(app.user_middleware[0].kwargs["allow_origins"])


def test_header_nur_fuer_erlaubte_herkunft(monkeypatch):
    app, _ = _client(monkeypatch, "http://localhost:3000")
    from fastapi.testclient import TestClient

    client = TestClient(app)

    erlaubt = client.get("/", headers={"Origin": "http://localhost:3000"})
    assert erlaubt.headers.get("access-control-allow-origin") == "http://localhost:3000"

    fremd = client.get("/", headers={"Origin": "http://fremde.example"})
    assert "access-control-allow-origin" not in fremd.headers


def test_preflight_nur_fuer_erlaubte_herkunft(monkeypatch):
    app, _ = _client(monkeypatch, "http://localhost:3000")
    from fastapi.testclient import TestClient

    client = TestClient(app)

    erlaubt = client.options(
        "/chat",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert erlaubt.status_code == 200
    assert erlaubt.headers.get("access-control-allow-origin") == "http://localhost:3000"

    fremd = client.options(
        "/chat",
        headers={
            "Origin": "http://fremde.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert fremd.status_code == 400
    assert "access-control-allow-origin" not in fremd.headers


def test_mehrere_herkuenfte_komma_getrennt(monkeypatch):
    app, _ = _client(monkeypatch, "http://localhost:3000, https://example.org")
    herkuenfte = app.user_middleware[0].kwargs["allow_origins"]
    assert herkuenfte == ["http://localhost:3000", "https://example.org"]


def test_sources_eins_zu_eins_ohne_dedupe(monkeypatch):
    """Quelle n muss zu DOKUMENT n passen; Duplikate bleiben erhalten."""
    app, main = _client(monkeypatch, "http://localhost:3000")

    chunks = [
        {"metadata": {"file_name": "a.md", "page_number": 1}, "content": "Text A"},
        {"metadata": {"file_name": "a.md", "page_number": 1}, "content": "Text A"},
        {"metadata": {"course": "Kurs", "module": "Modul"}, "content": "Text B"},
    ]
    monkeypatch.setattr(main, "search_db", lambda frage, match_count=10: chunks)
    monkeypatch.setattr(main, "generate_answer", lambda frage, chks: "Antwort [1] [2] [3]")

    from fastapi.testclient import TestClient

    antwort = TestClient(app).post("/chat", json={"message": "Worum geht es?"})
    assert antwort.status_code == 200
    daten = antwort.json()

    assert len(daten["sources"]) == len(chunks)
    assert daten["sources"][0] == daten["sources"][1]
    assert daten["sources"][2]["name"] == "Kurs -> Modul"
    assert daten["sources"][0]["url"].startswith("/files/")
    assert daten["sources"][2]["url"] is None


def test_leere_nachricht_wird_abgelehnt(monkeypatch):
    app, _ = _client(monkeypatch, "http://localhost:3000")
    from fastapi.testclient import TestClient

    antwort = TestClient(app).post("/chat", json={"message": "   "})
    assert antwort.status_code == 400
