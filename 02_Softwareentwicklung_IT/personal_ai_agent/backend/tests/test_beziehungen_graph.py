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
