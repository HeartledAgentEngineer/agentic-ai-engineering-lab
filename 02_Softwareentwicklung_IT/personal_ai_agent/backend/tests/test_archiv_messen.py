"""Messung der Archivsuche bei alten KI-Gespraechen (Issue #698). Alles erfunden, kein Netz."""
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from app.services import archiv_suche as archiv_mod
from app.services.llm_service import llm_service

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "handy"))
import archiv_messen as messen  # noqa: E402

THEMEN = ["Kuppelzelt", "Sauerteig", "Fahrradkette", "Teleskop"]


@pytest.fixture
def index(tmp_path, monkeypatch):
    ziel = str(tmp_path / "archiv_index.db")
    con = sqlite3.connect(ziel)
    con.executescript(archiv_mod.SCHEMA_SQL)
    for i, thema in enumerate([*THEMEN, "Privates"]):
        quelle = "whatsapp" if thema == "Privates" else "chatgpt"
        text, tag = f"{thema} " + "blindtext " * 60, f"2025-0{i + 1}-01"
        con.execute("INSERT INTO nachrichten VALUES (?,?,?,?,?,?,?,NULL)", (i, f"g{i}", quelle, tag, "user", text, "T"))
        for nr, inhalt in ((i, text), (i + 10, "zu kurz")):
            con.execute("INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn) VALUES (?,?,?,?,?,?)",
                        (nr, f"g{i}", quelle, inhalt, f"[{i}]", tag))
    con.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
    con.commit()
    con.close()
    monkeypatch.setattr(messen.logging, "disable", lambda stufe: None)
    monkeypatch.setattr(llm_service, "_katalog", lambda pfad: [
        {"id": llm_service.model, "pricing": {"prompt": "0.0000001", "completion": "0.0000004"}}])
    return ziel


@pytest.fixture
def modell(monkeypatch):
    anfragen = []

    def create(**kw):
        anfragen.append(kw)
        thema = kw["messages"][0]["content"].split("Ausschnitt:\n")[1].split()[0]
        return N(usage=N(cost=0.0001), choices=[N(message=N(content=f"Wie war das mit {thema} nochmal?"))])

    monkeypatch.setattr(llm_service, "client", N(chat=N(completions=N(create=create))))
    return anfragen


def test_ohne_schalter_nur_kosten_und_kein_text(index, modell, tmp_path, capsys):
    assert messen.main(["--index", index]) == 0
    aus = capsys.readouterr().out
    assert "KI-Gespraeche: 4, davon als Messfrage geeignet: 4, ausgewaehlt: 4" in aus and "US-Dollar" in aus
    assert "lokal, 0 US-Dollar Modellkosten" in aus
    assert "Summe Fragenliste und Erkenntnisse" in aus and "ohne Einbettungen" in aus
    assert "Eingabe 0.1, Ausgabe 0.4" in aus
    assert not modell and [p.name for p in tmp_path.iterdir()] == ["archiv_index.db"]


def test_erzeugen_und_messen_zeigen_nur_zahlen(index, modell, tmp_path, monkeypatch, capsys):
    assert messen.main(["--index", index, "--erzeugen"]) == 0
    assert "Fragen gespeichert: 4 von 4, abgerechnet: 0.040 US-Cent" in capsys.readouterr().out
    assert all(a["extra_body"]["provider"]["data_collection"] == "deny" for a in modell)
    assert not any("Privates" in a["messages"][0]["content"] for a in modell)
    assert [e["abschnitt"] for e in json.loads((tmp_path / messen.LISTE).read_text(encoding="utf-8"))] == [0, 1, 2, 3]

    def semantisch(self, frage, top_k=5, *_a, **_k):       # findet nur das Zelt
        return (self.volltext_suche(frage, top_k) if "Kuppelzelt" in frage else []), "ok"

    monkeypatch.setattr(archiv_mod.ArchivSuche, "_semantisch_mit_status", semantisch)
    assert messen.main(["--index", index, "--messen"]) == 0
    aus = capsys.readouterr().out
    assert "Wortsuche: richtiges Gespraech 4, richtige Stelle 4, ohne Treffer 0" in aus
    assert "Bedeutungssuche: richtiges Gespraech 1, richtige Stelle 1, ohne Treffer 3" in aus
    assert not any(t in aus for t in THEMEN)


def test_grenzen_halten(index, modell, tmp_path, monkeypatch, capsys):
    assert messen.main(["--index", index, "--messen"]) == 3                       # keine Liste
    monkeypatch.setattr(messen, "TOKEN_ANTWORT", 10_000_000)
    assert messen.main(["--index", index, "--erzeugen"]) == 2 and not modell      # zu teuer
    monkeypatch.setattr(llm_service, "_katalog", lambda pfad: [])
    assert messen.main(["--index", index, "--erzeugen"]) == 3 and not modell      # Preis unbekannt
    assert str(tmp_path) not in "".join(capsys.readouterr())


def test_abbruch_sobald_die_rechnung_die_grenze_erreicht(index, modell, tmp_path):
    gewaehlt = [(i, f"g{i}", f"{t} x") for i, t in enumerate(THEMEN)]
    assert messen.erzeugen(llm_service, gewaehlt, str(tmp_path / "l.json"), 0.015)[0] == 2


def test_ohne_bedeutungssuche_keine_halbe_messung(index, modell, monkeypatch):
    messen.main(["--index", index, "--erzeugen"])
    monkeypatch.setattr(archiv_mod.ArchivSuche, "_semantisch_mit_status", lambda *a, **k: ([], "einbettung_fehlgeschlagen"))
    assert messen.main(["--index", index, "--messen"]) == 3


def test_auswahl_ist_gleichmaessig_und_fest():
    assert messen.auswahl(range(100), 4) == [12, 37, 62, 87] == messen.auswahl(range(100), 4)
    assert messen.auswahl([1, 2], 4) == [1, 2]

def test_vorschau_rechnet_lange_gespraeche_vollstaendig():
    assert messen.erkenntnis_vorschau([], (1, 2)) == (0, 0)
    anzahl, usd = messen.erkenntnis_vorschau([12001, 12000, 0], (1, 2))
    assert anzahl == 3
    assert usd == pytest.approx((24001 / 3 + 3 * 250 + 3 * 800 * 2) * 5 / 1_000_000)
