"""Aelteres Archiv ersetzt keinen neueren Stand am Handy (Issue #618). Erfundene Daten."""
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from app.services.archiv_suche import ArchivSuche
from scripts import archiv_nachpflege as mn
from scripts import archiv_uebernehmen as ueb
from tests.test_archiv_nachpflege import CH_BASIS, NA_BASIS, _index_bauen, _scalar, _sha

PROJEKT = Path(__file__).resolve().parents[2]


@pytest.fixture
def orte(tmp_path):
    (tmp_path / "download").mkdir()
    (tmp_path / "home").mkdir()
    quelle, ziel = str(tmp_path / "download" / "archiv_index.db"), str(tmp_path / "home" / "archiv_index.db")
    _index_bauen(quelle, NA_BASIS, CH_BASIS)
    _index_bauen(ziel, NA_BASIS, CH_BASIS)
    return quelle, ziel


def _nachricht(pfad, text, nummer=900):
    con = sqlite3.connect(pfad)
    con.execute("INSERT INTO nachrichten (id, conversation_id, source, timestamp, role, text) "
                "VALUES (?, 'gespraech-probe-1', 'probe', '2024-05-01T00:00:00+00:00', 'user', ?)", (nummer, text))
    con.commit()
    con.close()


def _hat(pfad, text):
    return _scalar(pfad, "SELECT count(*) FROM nachrichten WHERE text = ?", (text,)) == 1


def test_aeltere_datei_ersetzt_nichts(orte, capsys):
    quelle, ziel = orte
    _nachricht(ziel, "Nur am Handy.")
    os.utime(quelle, (4e9, 4e9))            # neueres Dateidatum taeuscht nicht
    vorher = _sha(ziel)
    assert ueb.main([quelle, ziel]) == 1
    assert _sha(ziel) == vorher and os.path.exists(quelle)
    aus = capsys.readouterr().out
    assert "fehlen 1 Nachrichten" in aus and "Nur am Handy" not in aus
    assert sorted(os.listdir(os.path.dirname(ziel))) == ["archiv_index.db", "archiv_index.db.sperre",
                                                         "archiv_index.db.uebernahme"]


def test_abgelehnte_datei_wird_nicht_jedes_mal_neu_geprueft(orte, monkeypatch):
    quelle, ziel = orte
    _nachricht(ziel, "Nur am Handy.")
    ueb.main([quelle, ziel])
    monkeypatch.setattr(ueb.shutil, "copyfile", lambda *a: pytest.fail("erneut kopiert"))
    assert ueb.main([quelle, ziel]) == 0


def test_vollstaendige_neuere_datei_wird_uebernommen(orte):
    quelle, ziel = orte
    _nachricht(quelle, "Neu vom PC.")
    assert ueb.main([quelle, ziel]) == 0
    assert _hat(ziel, "Neu vom PC.") and not os.path.exists(quelle)
    alt = ziel.replace(".db", "_alt.db")
    assert os.path.exists(alt) and not _hat(alt, "Neu vom PC.")


def test_fehlender_vektor_wird_trotz_gleicher_anzahl_bemerkt(orte):
    quelle, ziel = orte
    con = sqlite3.connect(quelle)
    con.execute("UPDATE vektoren SET chunk_id = 2 WHERE chunk_id = 1")
    con.commit()
    con.close()
    assert ueb.main([quelle, ziel]) == 1


@pytest.mark.parametrize("art", ["muell", "abgeschnitten", "andere_db"])
def test_beschaedigte_datei_wird_abgelehnt(orte, art):
    quelle, ziel = orte
    roh = Path(quelle).read_bytes()
    os.remove(quelle)
    if art == "andere_db":
        sqlite3.connect(quelle).executescript("CREATE TABLE x (y);")
    else:
        Path(quelle).write_bytes(b"kein Index" * 500 if art == "muell" else roh[: len(roh) // 2])
    vorher = _sha(ziel)
    assert ueb.main([quelle, ziel]) == 1
    assert _sha(ziel) == vorher and os.path.exists(quelle)


def test_ohne_index_am_handy_wird_uebernommen(orte):
    quelle, ziel = orte
    os.remove(ziel)
    assert ueb.main([quelle, ziel]) == 0
    assert os.path.exists(ziel)


def test_aelterer_rueckweg_mit_eigenem_inhalt_bleibt(orte):
    quelle, ziel = orte
    alt = ziel.replace(".db", "_alt.db")
    shutil.copy(ziel, alt)
    _nachricht(alt, "Nur im Rueckweg.")
    assert ueb.main([quelle, ziel]) == 0
    assert _hat(alt, "Nur im Rueckweg.")
    assert len([n for n in os.listdir(os.path.dirname(ziel)) if "_alt_" in n]) == 1


def test_nachtlauf_haelt_die_uebernahme_an(orte, monkeypatch):
    quelle, ziel = orte
    monkeypatch.setattr(ueb, "SPERRE_WARTEN_S", 0.2)
    vorher = _sha(ziel)
    with mn.index_sperre(ziel):              # so lange arbeitet der Nachtlauf
        assert ueb.main([quelle, ziel]) == 2
    assert _sha(ziel) == vorher and os.path.exists(quelle)
    assert ueb.main([quelle, ziel]) == 0     # beim naechsten Start klappt es


def test_uebernahme_haelt_den_nachtlauf_an(orte, monkeypatch):
    quelle, ziel = orte
    echt = ueb._lesen
    gesperrt = []

    def pruefen(pfad):
        with pytest.raises(sqlite3.OperationalError):
            with mn.index_sperre(ziel, 0.1):
                pass
        gesperrt.append(pfad)
        return echt(pfad)
    monkeypatch.setattr(ueb, "_lesen", pruefen)
    assert ueb.main([quelle, ziel]) == 0 and gesperrt


def test_abbruch_durch_den_nutzer_stellt_den_index_zurueck(orte, monkeypatch):
    quelle, ziel = orte
    echt = os.replace

    def abbruch(von, nach):
        if von.endswith(".neu"):
            raise KeyboardInterrupt
        return echt(von, nach)
    vorher = _sha(ziel)
    monkeypatch.setattr(ueb.os, "replace", abbruch)
    with pytest.raises(KeyboardInterrupt):
        ueb.main([quelle, ziel])
    assert _sha(ziel) == vorher and os.path.exists(quelle)


def test_scheitert_der_tausch_bleibt_der_index_am_platz(orte, monkeypatch):
    quelle, ziel = orte
    echt = os.replace

    def kaputt(von, nach):
        if von.endswith(".neu"):
            raise OSError("Probe")
        return echt(von, nach)
    vorher = _sha(ziel)
    monkeypatch.setattr(ueb.os, "replace", kaputt)
    assert ueb.main([quelle, ziel]) == 2
    assert _sha(ziel) == vorher and os.path.exists(quelle)


def test_zu_wenig_speicher(orte, monkeypatch):
    quelle, ziel = orte
    monkeypatch.setattr(ueb.shutil, "disk_usage", lambda p: type("U", (), {"free": 0})())
    assert ueb.main([quelle, ziel]) == 1
    assert os.path.exists(quelle)


def test_suche_nimmt_den_gepflegten_index_vor_dem_download():
    k = ArchivSuche._pfad_kandidaten()
    assert k.index("/data/data/com.termux/files/home/archiv_index.db") < k.index("/sdcard/Download/archiv_index.db")


def test_startskript_verschiebt_den_index_nicht_mehr_selbst():
    text = (PROJEKT / "start-termux.sh").read_text(encoding="utf-8")
    assert "scripts/archiv_uebernehmen.py" in text
    assert 'mv -f "$HOME/archiv_index.db"' not in text and 'mv "$QUELLE_INDEX"' not in text
