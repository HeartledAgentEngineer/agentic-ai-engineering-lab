"""Archiv-Index sicher fortschreiben (Issue #612). Alle Daten sind erfunden."""
import json
import os
import sqlite3
import subprocess
import sys

import pytest

from app.services.archiv_suche import ArchivSuche
from scripts import archiv_index_ergaenzen as ergaenzen
from scripts import archiv_nachpflege as mn
from tests.test_archiv_nachpflege import (  # noqa: F401  (umgebung ist eine Fixture)
    _FakeEinbetter, _meta, _q_chunk, _q_nachricht, _scalar, umgebung,
)

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = "2024-03-01T00:00:00+00:00"


class _Kaputt(_FakeEinbetter):
    """Liefert ``gut`` Buendel und faellt dann aus."""

    def __init__(self, gut=0):
        super().__init__()
        self.gut = gut

    def __call__(self, texte):
        if self.aufrufe >= self.gut:
            raise RuntimeError("Dienst nicht erreichbar: geheimer Probetext")
        return super().__call__(texte)


def _neue_chunks(u, von, anzahl):
    for i in range(von, von + anzahl):
        _q_chunk(u["quelle"], i, "gespraech-probe-2", f"Neuer Probe-Chunk {i}.", TAG, TAG, teil=i)


def _heil(pfad):
    return _scalar(pfad, "PRAGMA integrity_check") == "ok"


def _lauf(u, **mehr):
    return mn.nachpflegen(u["quelle"], u["index"], schreiben=True, **mehr)


def test_harter_abbruch_laesst_den_alten_stand_lesbar(umgebung):
    def nachrichten(von, bis):
        con = sqlite3.connect(umgebung["quelle"])
        con.executemany(
            "INSERT INTO messages (id, conversation_id, source, timestamp, role, text) VALUES (?,?,?,?,?,?)",
            [(i, f"gespraech-{i * 7919 % 3000:05d}", "probe", TAG, "user", f"Probe {i} " + "wort " * 60)
             for i in range(von, bis)])
        con.commit()
        con.close()
    nachrichten(100, 3100)
    _lauf(umgebung)
    nachrichten(3100, 6100)
    vorher = _scalar(umgebung["index"], "SELECT count(*) FROM nachrichten")
    # Beendet den Prozess wie Android: ohne Aufraeumen, kurz vor dem Festschreiben
    # Der winzige Zwischenspeicher zwingt SQLite wie am grossen Index, schon vorher in die Datei zu schreiben
    code = ("import os, sqlite3, sys\nfrom scripts import archiv_nachpflege as mn\n"
            "echt = sqlite3.connect\n"
            "def klein(*a, **k):\n    c = echt(*a, **k)\n    c.execute('PRAGMA cache_size = 5')\n    return c\n"
            "sqlite3.connect = klein\n"
            "class Uhr:\n    @staticmethod\n    def now(*a): os._exit(9)\n"
            "mn.datetime = Uhr\nmn.nachpflegen(sys.argv[1], sys.argv[2], schreiben=True)\n")
    lauf = subprocess.run([sys.executable, "-c", code, umgebung["quelle"], umgebung["index"]],
                          cwd=BACKEND, capture_output=True, text=True, timeout=120)
    assert lauf.returncode == 9, lauf.stderr[-500:]
    # Orbi fragt zuerst, noch vor dem naechsten Lauf: nur lesend, und muss trotzdem antworten
    suche = ArchivSuche(umgebung["index"])
    db = suche._ro()
    assert db.execute("SELECT count(*) FROM nachrichten").fetchone()[0] == vorher
    db.close()
    assert _heil(umgebung["index"])
    # Zweiter Abbruch, diesmal kommt der naechste Lauf zuerst
    subprocess.run([sys.executable, "-c", code, umgebung["quelle"], umgebung["index"]],
                   cwd=BACKEND, capture_output=True, timeout=120)
    assert os.path.exists(umgebung["index"] + "-journal")
    assert _lauf(umgebung)["neu_nachrichten"] == 3000
    assert _scalar(umgebung["index"], "SELECT count(*) FROM nachrichten") == vorher + 3000
    assert _heil(umgebung["index"])


def test_text_bleibt_wenn_der_vektordienst_ausfaellt(umgebung, capsys):
    _neue_chunks(umgebung, 3, 5)
    z = _lauf(umgebung, einbetter=_Kaputt(gut=1), stapel=2)
    assert _scalar(umgebung["index"], "SELECT count(*) FROM chunks WHERE id > 2") == 5
    assert _scalar(umgebung["index"], "SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH 'Neuer'") == 5
    assert (z["vektoren_gerechnet"], z["ohne_vektor"]) == (2, 3)
    assert z["fehler"] == 1
    aus = capsys.readouterr()
    assert "geheimer Probetext" not in aus.out + aus.err


def test_naechster_lauf_holt_nur_die_eigenen_offenen_vektoren_nach(umgebung):
    # Chunk 2 hat aus frueherer Zeit keinen Vektor; den bestellt niemand von selbst
    _neue_chunks(umgebung, 3, 5)
    _lauf(umgebung, einbetter=_Kaputt(gut=1), stapel=2)
    e = _FakeEinbetter()
    z = _lauf(umgebung, einbetter=e, stapel=2)
    assert len(e.texte) == 3 and z["vektoren_gerechnet"] == 3 and z["ohne_vektor"] == 0
    assert _scalar(umgebung["index"], "SELECT count(*) FROM chunks WHERE id > 2 AND hat_vektor = 0") == 0
    assert _scalar(umgebung["index"], "SELECT hat_vektor FROM chunks WHERE id = 2") == 0
    assert _scalar(umgebung["index"], "SELECT count(*) FROM vektoren WHERE chunk_id > 2") == 5
    ruhe = _FakeEinbetter()
    _lauf(umgebung, einbetter=ruhe)
    assert ruhe.aufrufe == 0
    assert json.loads(_meta(umgebung["index"])["nachpflege_offene_vektoren"]) == []


def test_bewusst_ohne_vektoren_bleibt_ohne_vektoren(umgebung):
    """Nur Volltext gewaehlt: Ein spaeterer Lauf mit Vektoren schickt diese Texte nicht nach."""
    _neue_chunks(umgebung, 3, 2)
    _lauf(umgebung)
    e = _FakeEinbetter()
    _neue_chunks(umgebung, 5, 1)
    _lauf(umgebung, einbetter=e)
    assert e.texte == ["Neuer Probe-Chunk 5."]


def test_zu_wenige_vektoren_gelten_als_ausfall(umgebung):
    class Luecke(_FakeEinbetter):
        def __call__(self, texte):
            vektoren, token = super().__call__(texte)
            return vektoren[:-1], token
    _neue_chunks(umgebung, 3, 2)
    z = _lauf(umgebung, einbetter=Luecke())
    assert z["vektoren_gerechnet"] == 0 and z["ohne_vektor"] == 2
    assert _scalar(umgebung["index"], "SELECT count(*) FROM chunks WHERE id > 2 AND hat_vektor = 1") == 0


def test_zwei_laeufe_gleichzeitig_schreiben_nichts_doppelt(umgebung, monkeypatch):
    _q_nachricht(umgebung["quelle"], 50, "gespraech-probe-2", TAG, "user", "Neue Probe.")
    _neue_chunks(umgebung, 3, 3)
    echt = mn.bestand_lesen
    zustand = {"dran": False}

    def dazwischen(con):
        ergebnis = echt(con)
        if not zustand["dran"]:
            zustand["dran"] = True
            # der andere Lauf schreibt genau jetzt, an der Laufsperre vorbei
            mn._nachpflegen(umgebung["quelle"], umgebung["index"], schreiben=True)
        return ergebnis
    monkeypatch.setattr(mn, "bestand_lesen", dazwischen)
    z = _lauf(umgebung)
    assert (z["neu_nachrichten"], z["neu_chunks"]) == (0, 0)
    assert _scalar(umgebung["index"], "SELECT count(*) FROM chunks WHERE id > 2") == 3
    assert _scalar(umgebung["index"], "SELECT count(*) FROM nachrichten WHERE text = 'Neue Probe.'") == 1
    assert _heil(umgebung["index"])


def test_zweites_werkzeug_lehnt_fremd_nummerierten_index_ab(umgebung):
    # Nachpflege vergibt eigene Nummern; das andere Werkzeug uebernimmt die der Quelle
    _q_chunk(umgebung["quelle"], 40, "gespraech-probe-2", "Neuer Probe-Chunk.", TAG, TAG)
    _lauf(umgebung)
    _q_chunk(umgebung["quelle"], 3, "gespraech-probe-1", "Spaeterer Probe-Chunk.", TAG, TAG)
    with pytest.raises(ergaenzen.FremdeNummern):
        ergaenzen.index_erweitern(umgebung["index"], umgebung["quelle"], None)
    assert ergaenzen.main(["--archiv", umgebung["tmp"], "--memory-db", umgebung["quelle"],
                           "--index", umgebung["index"], "--nur-index", "--schreiben"]) == 2
    assert _lauf(umgebung)["neu_chunks"] == 1      # der gemeinsame Weg findet ihn


def test_nach_dem_anderen_werkzeug_findet_nachpflege_nichts_doppelt(umgebung):
    _q_chunk(umgebung["quelle"], 40, "gespraech-probe-2", "Neuer Probe-Chunk.", TAG, TAG)
    ergaenzen.index_erweitern(umgebung["index"], umgebung["quelle"], None)
    assert _lauf(umgebung)["neu_chunks"] == 0


def test_kein_werkzeug_ueberschreibt_eintraege():
    for modul in (mn, ergaenzen):
        with open(modul.__file__, encoding="utf-8") as f:
            text = f.read()
        assert "INSERT OR REPLACE INTO nachrichten" not in text
        assert "INSERT OR REPLACE INTO chunks" not in text
        assert "journal_mode = MEMORY" not in text
