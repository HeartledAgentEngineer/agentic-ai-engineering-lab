"""Synthetische Tests & Messung fuer den SQLite-Beziehungsgraph (Issue #814, Teil 3).

Ausschliesslich erfundene Personen, Orte, Ereignisse und Themen in `tmp_path`.
"""
from __future__ import annotations

import pytest

from app.services.beziehungen_graph import BeziehungenGraph, messen_gegen_wortsuche


def _beispiel_graph_und_fakten(tmp_path):
    """Baut einen rein erfundenen Datenbestand (Personen, Orte, Ereignisse, Themen)."""
    graph = BeziehungenGraph(tmp_path / "life_archive.db")
    # Kanten mit belegten Fundstellen
    graph.kante_hinzufuegen("person", "Mira", "teilgenommen_an", "ereignis", "Sommerfest 2025", "archiv:chat-1#12", "2025-07-12")
    graph.kante_hinzufuegen("person", "Timo", "teilgenommen_an", "ereignis", "Sommerfest 2025", "archiv:chat-1#14", "2025-07-12")
    graph.kante_hinzufuegen("ereignis", "Sommerfest 2025", "fand_statt_in", "ort", "Nordenburg", "archiv:chat-1#15", "2025-07-12")
    graph.kante_hinzufuegen("ereignis", "Sommerfest 2025", "thema_von", "thema", "Jazzkonzert", "archiv:chat-1#16", "2025-07-12")
    graph.kante_hinzufuegen("person", "Klara", "trainiert_in", "ort", "Kletterhalle West", "archiv:chat-2#03", "2025-09-01")
    graph.kante_hinzufuegen("ort", "Kletterhalle West", "thema_von", "thema", "Bouldern", "archiv:chat-2#04", "2025-09-01")
    graph.kante_hinzufuegen("person", "Mira", "arbeitet_an", "thema", "Solarprojekt", "archiv:chat-3#07", "2025-10-10")

    fakten = [
        {"text": "Mira war beim Sommerfest 2025.", "fundstelle": "archiv:chat-1#12"},
        {"text": "Timo war beim Sommerfest 2025.", "fundstelle": "archiv:chat-1#14"},
        {"text": "Das Sommerfest 2025 fand in Nordenburg statt.", "fundstelle": "archiv:chat-1#15"},
        {"text": "Beim Sommerfest 2025 gab es ein Jazzkonzert.", "fundstelle": "archiv:chat-1#16"},
        {"text": "Klara trainiert in der Kletterhalle West.", "fundstelle": "archiv:chat-2#03"},
        {"text": "In der Kletterhalle West geht es um Bouldern.", "fundstelle": "archiv:chat-2#04"},
        {"text": "Mira arbeitet am Solarprojekt.", "fundstelle": "archiv:chat-3#07"},
    ]
    return graph, fakten


def test_knoten_kanten_fundstelle_und_ueberholen(tmp_path):
    graph = BeziehungenGraph(tmp_path / "life_archive.db")

    # Pflichtpruefungen
    with pytest.raises(ValueError):
        graph.knoten_sichern("unbekannt", "Mira")
    with pytest.raises(ValueError):
        graph.kante_hinzufuegen("person", "Mira", "kennt", "person", "Timo", "")

    # Idempotenz
    k1 = graph.kante_hinzufuegen("person", "Mira", "wohnt_in", "ort", "Altstadt", "archiv:1")
    k2 = graph.kante_hinzufuegen("person", "  mira ", "WOHNT_IN", "ort", "Altstadt", "archiv:1")
    assert k1 == k2
    assert graph.statistik() == {"knoten": 2, "kanten_aktiv": 1, "kanten_ueberholt": 0}

    # Ueberholen statt hartem Loeschen
    assert graph.kante_ueberholen(k1) is True
    assert graph.statistik() == {"knoten": 2, "kanten_aktiv": 0, "kanten_ueberholt": 1}
    assert graph.nachbarn("Mira", max_tiefe=1) == []
    assert len(graph.nachbarn("Mira", max_tiefe=1, nur_aktiv=False)) == 1


def test_messung_fragenliste_graph_schlaegt_flache_wortsuche_bei_2_hop(tmp_path):
    graph, fakten = _beispiel_graph_und_fakten(tmp_path)

    fragenliste = [
        # 1-Hop-Fragen
        {"frage": "Woran arbeitet Mira?", "art": "1-hop", "erwartet": "Solarprojekt"},
        {"frage": "Wo trainiert Klara?", "art": "1-hop", "erwartet": "Kletterhalle West"},
        {"frage": "Wo fand das Sommerfest 2025 statt?", "art": "1-hop", "erwartet": "Nordenburg"},
        # 2-Hop-Verknuepfungsfragen (flache Wortsuche findet die Bruecke nicht)
        {"frage": "Welchen Ort besuchte Mira ueber das Fest?", "art": "2-hop", "erwartet": "Nordenburg"},
        {"frage": "Welcher Sport gehoert zu Klara?", "art": "2-hop", "erwartet": "Bouldern"},
        {"frage": "Wer war gemeinsam mit Timo unterwegs?", "art": "2-hop", "erwartet": "Mira"},
        {"frage": "Welches Musikthema gehoert zu Timo?", "art": "2-hop", "erwartet": "Jazzkonzert"},
        # Negativfrage (kein Halluzinieren)
        {"frage": "Wo wohnt Zora?", "art": "negativ", "erwartet": None},
    ]

    messung = messen_gegen_wortsuche(fragenliste, fakten, graph)
    # Exakte gemessene Werte festnageln (Graph 8/8, 4/4 bei 2-Hop vs. flache Wortsuche 5/8, 1/4 bei 2-Hop)
    assert messung["graph_treffer"] == 8
    assert messung["flach_treffer"] == 5
    assert messung["zwei_hop_graph"] == 4
    assert messung["zwei_hop_flach"] == 1
    assert messung["fundstellen_abdeckung"] == 1.0
    assert messung["sqlite_reicht"] is True


def test_rein_lesende_helfer_legen_fehlende_db_nicht_an(tmp_path):
    from app.services.beziehungen_graph import graph_status_lesen, graph_suchen_lesen

    fehlend = tmp_path / "nicht_vorhanden.db"
    assert graph_status_lesen(None)["vorhanden"] is False
    assert graph_suchen_lesen(None, "Mira")["vorhanden"] is False
    st = graph_status_lesen(fehlend)
    assert st == {"vorhanden": False, "knoten": 0, "kanten_aktiv": 0, "kanten_ueberholt": 0}
    su = graph_suchen_lesen(fehlend, "Woran arbeitet Mira?")
    assert su == {"vorhanden": False, "erkannte_knoten": [], "treffer": [], "fundstellen": []}
    assert not fehlend.exists(), "Rein lesender Aufruf darf keine fehlende DB-Datei anlegen"


def test_werkzeug_beziehungen_graph_suchen_end_to_end(tmp_path, monkeypatch):
    from app.services import archiv_suche as archiv_mod
    from app.services import werkzeuge as wz

    # 1. Fehlende DB -> ehrliche Meldung, keine Datei angelegt
    fehlend = tmp_path / "leer.db"
    monkeypatch.setattr(archiv_mod, "archiv_suche", archiv_mod.ArchivSuche(pfad=str(fehlend)))
    e_fehlend = wz.ausfuehren("beziehungen_graph_suchen", {"frage": "Mira"})
    assert e_fehlend.ok and "noch nicht angelegt" in e_fehlend.text
    assert not fehlend.exists()

    # 2. Vorhandener Graph -> 2-Hop-Treffer mit Pflicht-Fundstelle
    graph, _ = _beispiel_graph_und_fakten(tmp_path)
    monkeypatch.setattr(archiv_mod, "archiv_suche", archiv_mod.ArchivSuche(pfad=str(graph.db_pfad)))
    e_treffer = wz.ausfuehren("beziehungen_graph_suchen", {"frage": "Welcher Sport gehoert zu Klara?"})
    assert e_treffer.ok
    assert "Bouldern" in e_treffer.text
    assert "2-Hop" in e_treffer.text
    assert "archiv:chat-2#03" in e_treffer.text
    assert "archiv:chat-2#04" in e_treffer.text

    # 3. Negativfrage -> ehrliche Meldung ohne Halluzination
    e_leer = wz.ausfuehren("beziehungen_graph_suchen", {"frage": "Wo wohnt Zora?"})
    assert e_leer.ok and "keine passenden Verbindungen" in e_leer.text


def test_router_archiv_wissen_graph_status_und_suchen(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.router import archiv_wissen
    from app.services.archiv_suche import ArchivSuche

    graph, _ = _beispiel_graph_und_fakten(tmp_path)
    dummy_dienst = ArchivSuche(pfad=str(graph.db_pfad))
    monkeypatch.setattr(archiv_wissen, "_dienst", lambda service=None: dummy_dienst)

    app = FastAPI()
    app.include_router(archiv_wissen.router)
    client = TestClient(app)

    r_status = client.get("/api/archiv/wissen/graph/status")
    assert r_status.status_code == 200
    assert r_status.json() == {"vorhanden": True, "knoten": 9, "kanten_aktiv": 7, "kanten_ueberholt": 0}

    r_suche = client.get("/api/archiv/wissen/graph/suchen", params={"frage": "Welches Musikthema gehoert zu Timo?"})
    assert r_suche.status_code == 200
    daten = r_suche.json()
    assert daten["vorhanden"] is True
    assert any(t["knoten"]["name"] == "Jazzkonzert" for t in daten["treffer"])
    assert "archiv:chat-1#14" in daten["fundstellen"]
    assert "archiv:chat-1#16" in daten["fundstellen"]


def test_beziehungen_jsonl_import_idempotent_und_2_hop_suchbar(tmp_path):
    import json
    from app.services.beziehungen_graph import beziehungen_jsonl_importieren, graph_suchen_lesen

    # 1. Fehlende JSONL legt keine DB an
    db_pfad = tmp_path / "life_archive.db"
    res_fehlt = beziehungen_jsonl_importieren(db_pfad, tmp_path / "fehlt.jsonl")
    assert res_fehlt["ok"] is False and res_fehlt["grund"] == "datei_fehlt"
    assert not db_pfad.exists()

    # 2. Synthetische JSONL inkl. defekter Zeile
    jsonl = tmp_path / "beziehungen.jsonl"
    zeilen = [
        json.dumps({
            "anlass_id": "2025-07-12_Anlass-01",
            "datum": "2025-07-12",
            "unterart": "fotos_und_chat",
            "thema": "Sommerfest",
            "kategorie": "Konzertabend",
            "personen": [
                {"bestaetigt": True, "kennung": "Person_001", "name": "Mira"},
                {"bestaetigt": True, "kennung": "Person_002", "name": "Timo"},
                {"bestaetigt": False, "kennung": "Person_003", "name": None},
            ],
        }),
        "{defektes json",
        json.dumps({"datum": "2025-07-12"}),  # ohne anlass_id -> defekt
    ]
    jsonl.write_text("\n".join(zeilen) + "\n", encoding="utf-8")

    # 3. Erstimport mit nur_bestaetigte=True (Person_003 wird uebersprungen)
    r1 = beziehungen_jsonl_importieren(db_pfad, jsonl, nur_bestaetigte=True)
    assert r1["ok"] is True
    assert r1["gelesen"] == 3
    assert r1["defekt"] == 2
    assert r1["knoten_neu"] == 5  # Anlass + Sommerfest + Konzertabend + Mira + Timo
    assert r1["kanten_neu"] == 4  # Anlass->Sommerfest, Anlass->Konzertabend, Mira->Anlass, Timo->Anlass

    # 4. Idempotenz: Zweiter Lauf fuegt nichts doppelt ein
    r2 = beziehungen_jsonl_importieren(db_pfad, jsonl, nur_bestaetigte=True)
    assert r2["ok"] is True
    assert r2["knoten_neu"] == 0
    assert r2["kanten_neu"] == 0

    # 5. 2-Hop-Abfrage findet Verbindung Mira -> Anlass -> Timo & Sommerfest samt Fundstelle
    suche = graph_suchen_lesen(db_pfad, "Wer war gemeinsam mit Mira unterwegs?")
    namen = {t["knoten"]["name"] for t in suche["treffer"]}
    assert "Timo" in namen
    assert "Sommerfest" in namen
    assert "beziehungen.jsonl:1" in suche["fundstellen"]
