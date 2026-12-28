"""Archivsuche nach Zeitraum und Quelle (#661). Offline, nur erfundene Namen und Texte."""
import sqlite3
from datetime import date

import numpy as np
import pytest

from app.services import archiv_suche as modul
from app.services import werkzeuge as wz
from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche, _tagesbeginn_utc

# (Gespraech, Quelle, Titel, Text, Beginn, Ende)
STELLEN = [
    ("wa-marga", "whatsapp", "WhatsApp mit Marga Muster", "Das Zelt ist im Sommer gerissen.",
     "2024-07-10T10:00:00+00:00", "2024-07-10T10:05:00+00:00"),
    ("wa-marga", "whatsapp", "WhatsApp mit Marga Muster", "Das Zelt ist im Winter verkauft.",
     "2025-01-15T10:00:00+00:00", "2025-01-15T10:05:00+00:00"),
    ("cc-1", "claude-code", "Zeltplaner", "Das Zelt bekommt eine Datenbank.",
     "2025-01-20T10:00:00+00:00", "2025-01-20T10:05:00+00:00"),
    ("web-1", "claude", "Zeltkauf", "Welches Zelt ist leicht?",
     "2023-03-01T10:00:00+00:00", "2023-03-01T10:05:00+00:00"),
    ("nacht", "chatgpt", "Nachts", "Zelt nach Mitternacht.",
     "2024-07-31T22:30:00+00:00", "2024-07-31T22:40:00+00:00"),      # 1. August, 0:30 Uhr Ortszeit
    ("ohne", "gemini", "Ohne Zeit", "Zelt ohne Datum.", None, None),
]
SOMMER = {"von": date(2024, 6, 1), "bis": date(2024, 7, 31)}


@pytest.fixture
def suche(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    pfad = tmp_path / "archiv_index.db"
    con = sqlite3.connect(pfad)
    con.executescript(SCHEMA_SQL)
    for nr, (kennung, quelle, titel, text, beginn, ende) in enumerate(STELLEN, 1):
        con.execute("INSERT OR IGNORE INTO gespraeche (conversation_id, source, title) VALUES (?,?,?)",
                    (kennung, quelle, titel))
        con.execute("INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn, ende, title) "
                    "VALUES (?,?,?,?,?,?,?,?)", (nr, kennung, quelle, text, f"[{nr}]", beginn, ende, titel))
        con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?,?)", (nr, text))
        vektor = [0.8, 0.6] if "Sommer" in text else [1.0, 0.0]      # die gesuchte Stelle ist die unaehnlichste
        con.execute("INSERT INTO vektoren (chunk_id, dimension, vektor) VALUES (?,?,?)",
                    (nr, 2, np.asarray(vektor, dtype=np.float16).tobytes()))
    con.commit()
    con.close()
    dienst = ArchivSuche(str(pfad), frage_einbetter=lambda _f: np.asarray([1.0, 0.0], dtype=np.float32))
    monkeypatch.setattr(modul, "archiv_suche", dienst)
    return dienst


def texte(treffer):
    return {t["text"] for t in treffer}


def test_beide_suchwege_filtern_vor_der_auswahl(suche):
    assert texte(suche.volltext_suche("Zelt", 1, **SOMMER)) == {STELLEN[0][3]}
    assert "Sommer" not in str(texte(suche.semantische_suche("Zelt", 1)))
    treffer, status = suche._semantisch_mit_status("Zelt", 1, **SOMMER)
    assert (texte(treffer), status) == ({STELLEN[0][3]}, "ok")


@pytest.mark.parametrize("von,bis,erwartet", [
    (date(2024, 8, 1), date(2024, 8, 1), {STELLEN[4][3]}),
    (date(2024, 7, 31), date(2024, 7, 31), set()),
    (date(2025, 1, 15), None, {STELLEN[1][3], STELLEN[2][3]}),
    (None, date(2023, 12, 31), {STELLEN[3][3]}),
])
def test_grenztage_zaehlen_mit_in_ortszeit(suche, von, bis, erwartet):
    assert texte(suche.hybrid("Zelt", 8, von=von, bis=bis)["treffer"]) == erwartet


@pytest.mark.parametrize("tag,erwartet", [
    (date(2024, 3, 31), "2024-03-30T23:00:00"), (date(2024, 4, 1), "2024-03-31T22:00:00"),
    (date(2024, 10, 27), "2024-10-26T22:00:00"), (date(2024, 10, 28), "2024-10-27T23:00:00"),
])
def test_tagesbeginn_an_der_zeitumstellung(tag, erwartet):
    assert _tagesbeginn_utc(tag) == erwartet


def test_quelle(suche):
    assert suche.quellen_zu("Claude")[0] == ["claude", "claude-code"]
    assert suche.quellen_zu("Claude Code")[0] == ["claude-code"]
    assert suche.quellen_zu("agenten")[0] == ["claude-code"]
    assert suche.quellen_zu("Brieftaube")[0] == []
    assert texte(suche.hybrid("Zelt", 8, quellen=["claude-code"])["treffer"]) == {STELLEN[2][3]}


def test_werkzeug_kontakt_und_zeitraum(suche):
    e = wz._archiv_suchen({"frage": "Zelt", "kontakt": "Marga", "von": "2024-06-01", "bis": "2024-08-31"})
    assert "gerissen" in e.text and "verkauft" not in e.text


def test_werkzeug_ohne_treffer_nennt_die_grenzen_und_sucht_nicht_ausserhalb(suche):
    e = wz._archiv_suchen({"frage": "Zelt", "von": "2020-01-01", "bis": "2020-12-31"})
    assert "von 01.01.2020 bis 31.12.2020" in e.text and "Außerhalb" in e.text and "gerissen" not in e.text


@pytest.mark.parametrize("args,stueck", [
    ({"von": "Sommer"}, "Datum"), ({"von": "2025-02-01", "bis": "2025-01-01"}, "vor seinem Beginn"),
    ({"quelle": "Brieftaube"}, "whatsapp"),
])
def test_werkzeug_lehnt_unklare_grenzen_ab(suche, args, stueck):
    e = wz._archiv_suchen({"frage": "Zelt", **args})
    assert not e.ok and stueck in e.text


def test_ohne_grenzen_bleibt_die_suche_wie_bisher(suche):
    assert len(suche.hybrid("Zelt", 8)["treffer"]) == len(STELLEN)


def test_das_modell_kennt_das_heutige_datum():
    assert f"{date.today():%d.%m.%Y}" in wz.heute_hinweis()
