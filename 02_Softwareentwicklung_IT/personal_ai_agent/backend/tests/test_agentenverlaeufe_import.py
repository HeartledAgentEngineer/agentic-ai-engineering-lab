"""Agentenverlaeufe vom Paket bis in den Suchindex (Issue #653). Alles erfunden, kein Netz."""
import gzip
import importlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche
from scripts import agentenverlaeufe_import as ai

TOOLS = Path(__file__).resolve().parents[2] / "tools"
for _ordner in (TOOLS / "handy", TOOLS / "archiv", TOOLS / "pcloud"):
    if str(_ordner) not in sys.path:
        sys.path.insert(0, str(_ordner))


def _n(rolle, minute, text):
    return {"rolle": rolle, "zeit": f"2026-12-20T10:{minute:02d}:00.000Z", "text": text}


def _sitzung(nachrichten, programm="claude-code", kennung="s1", titel="Zeltplan"):
    return json.dumps({"id": f"{programm}:{kennung}", "programm": programm, "titel": titel, "projekt": "demo",
                       "nachrichten": nachrichten}, ensure_ascii=False)


ERST = [_n("user", 1, "Bau den Zeltplan"), _n("assistant", 2, "Der Zeltplan steht im Kalender.")]


@pytest.fixture
def pfad(tmp_path):
    ziel = str(tmp_path / "archiv_index.db")
    con = sqlite3.connect(ziel)
    con.executescript(SCHEMA_SQL)
    con.execute("INSERT INTO nachrichten VALUES (0,'fremd','whatsapp','2025-01-01T00:00:00+00:00','user','x','y',NULL)")
    con.execute("INSERT INTO chunks VALUES (1,'fremd','whatsapp','Ich: x','[0]','2025-01-01','2025-01-01','y',NULL,0,NULL,1)")
    con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (1,'Ich: x')")
    con.commit()
    con.close()
    return ziel


def _alle(pfad, sql):
    con = sqlite3.connect(pfad)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_probelauf_schreibt_nichts_und_import_ist_auffindbar(pfad):
    vorher = Path(pfad).read_bytes()
    assert ai.importieren([_sitzung(ERST)], pfad)["neu"] == 2 and Path(pfad).read_bytes() == vorher
    assert ai.importieren([_sitzung(ERST)], pfad, schreiben=True)["neu"] == 2
    treffer = ArchivSuche(pfad, frage_einbetter=lambda _f: None).volltext_suche("Kalender", 5)
    assert " ".join(treffer[0]["text"].split()) == "Ich: Bau den Zeltplan Claude Code: Der Zeltplan steht im Kalender."
    assert _alle(pfad, "SELECT source, project, hat_vektor FROM chunks WHERE id = 2") == [("claude-code", "demo", 0)]
    assert _alle(pfad, "SELECT text FROM nachrichten WHERE id = 0") == [("x",)]


def test_zweiter_lauf_bringt_nur_neues_auch_wenn_die_bereinigung_sich_aendert(pfad):
    ai.importieren([_sitzung(ERST)], pfad, schreiben=True)
    anders = [_n("user", 1, "Bau den [Zugangsdaten entfernt]"), ERST[1]]
    assert ai.importieren([_sitzung(anders)], pfad, schreiben=True)["neu"] == 0
    assert ai.importieren([_sitzung(anders + [_n("user", 5, "Danke")])], pfad, schreiben=True)["neu"] == 1
    assert _alle(pfad, "SELECT teil, nachricht_ids FROM chunks WHERE source = 'claude-code' ORDER BY id") == [
        (0, "[1, 2]"), (1, "[3]")]
    assert _alle(pfad, "SELECT anzahl_nachrichten, anzahl_chunks FROM gespraeche") == [(3, 2)]
    laeufe = json.loads(_alle(pfad, f"SELECT wert FROM meta WHERE schluessel = '{ai.META_IMPORTE}'")[0][0])
    assert [(x["nachrichten"], x["abschnitte"]) for x in laeufe] == [([1, 2], [2, 2]), ([3, 3], [3, 3])]


def test_zwei_nachrichten_zur_selben_zeit_bleiben_beide_erhalten(pfad):
    paar = [_n("user", 1, "Eins"), _n("user", 1, "Zwei")]
    assert ai.importieren([_sitzung(paar)], pfad, schreiben=True)["neu"] == 2
    assert ai.importieren([_sitzung(paar)], pfad, schreiben=True)["neu"] == 0


def test_frage_steht_vor_der_entscheidung_und_hermes_ist_eine_eigene_quelle(pfad):
    paar = [_n("user", 1, "Los"), _n("assistant", 2, "Frage: Rot?"), _n("user", 2, "Entscheidung: Rot"),
            _n("assistant", 2, "Frage: Rund?"), _n("user", 2, "Entscheidung: Rund")]
    ai.importieren([_sitzung(paar, "hermes")], pfad, schreiben=True)
    assert [t for (t,) in _alle(pfad, "SELECT text FROM nachrichten WHERE source = 'hermes' ORDER BY id")] == [
        n["text"] for n in paar]


def test_lange_antwort_wird_ohne_verlust_geteilt(pfad):
    lang = " ".join(f"Wort{i}" for i in range(900))
    ai.importieren([_sitzung([_n("user", 1, "Frage"), _n("assistant", 2, lang)], "codex")], pfad, schreiben=True)
    texte = [t for (t,) in _alle(pfad, "SELECT text FROM chunks WHERE source = 'codex' ORDER BY teil")]
    assert max(map(len, texte)) <= ai.ABSCHNITT_ZEICHEN + 20
    assert " ".join(texte).split() == ["Ich:", "Frage", "Codex:"] + lang.split()


@pytest.mark.parametrize("zeile", ["{", "[]", _sitzung(ERST, "fremd"), _sitzung([{**ERST[0], "rolle": "system"}]),
                                   _sitzung([{**ERST[0], "zeit": "gestern"}])])
def test_kaputtes_paket_schreibt_nichts(pfad, zeile):
    vorher = Path(pfad).read_bytes()
    with pytest.raises(ai.PaketKaputt):
        ai.importieren([_sitzung(ERST), zeile], pfad, schreiben=True)
    assert Path(pfad).read_bytes() == vorher


@pytest.fixture
def werkzeug(tmp_path, monkeypatch):
    m = importlib.import_module("agentenverlaeufe_importieren")
    monkeypatch.setattr(m, "ABLAGE", str(tmp_path / "ablage"))
    return m


def test_werkzeug_holt_das_paket_und_nennt_nur_zahlen(werkzeug, pfad, monkeypatch, capsys):
    def holen(*, ordner, ziel, protokoll):
        assert ordner == "/Agent/verlaeufe"
        Path(ziel).mkdir()
        (Path(ziel) / werkzeug.PAKET).write_bytes(gzip.compress((_sitzung(ERST) + "\n").encode("utf-8")))
        return {"geholt": [werkzeug.PAKET]}
    monkeypatch.setattr(werkzeug.pcloud_dateien_holen, "holen", holen)
    assert werkzeug.main(["--index", pfad, "--schreiben"]) == 0
    ausgabe = "".join(capsys.readouterr())
    assert "neu: 2 Nachrichten in 1 Sitzungen" in ausgabe
    assert "Zeltplan" not in ausgabe and pfad not in ausgabe


def test_ohne_neues_paket_gilt_ein_altes_nicht_als_erfolg(werkzeug, pfad, monkeypatch, tmp_path):
    (tmp_path / "ablage").mkdir()
    (tmp_path / "ablage" / werkzeug.PAKET).write_bytes(gzip.compress(_sitzung(ERST).encode("utf-8")))
    monkeypatch.setattr(werkzeug.pcloud_dateien_holen, "holen", lambda **_: {"geholt": []})
    assert werkzeug.main(["--index", pfad, "--schreiben"]) == 3


@pytest.mark.parametrize("roh", [b"kein gzip", gzip.compress(_sitzung(ERST).encode("utf-8"))[:-12]])
def test_abgeschnittenes_paket_wird_gemeldet(werkzeug, pfad, tmp_path, roh):
    (tmp_path / "p.gz").write_bytes(roh)
    assert werkzeug.main(["--index", pfad, "--paket", str(tmp_path / "p.gz"), "--schreiben"]) == 1
    assert _alle(pfad, "SELECT count(*) FROM nachrichten") == [(1,)]


def test_senden_laedt_nur_geaendertes_in_den_eigenen_ordner(tmp_path, monkeypatch, capsys):
    senden = importlib.import_module("agentenverlaeufe_senden")
    geladen = []
    monkeypatch.setattr(senden.pcloud, "ordner_holen_oder_anlegen", lambda ordner, **_: geladen.append(ordner) or 7)
    monkeypatch.setattr(senden.pcloud, "hochladen", lambda name, daten, folderid, **_: geladen.append(name) or 9)
    datei = tmp_path / "h" / ".claude" / "projects" / "p" / "s1.jsonl"
    datei.parent.mkdir(parents=True)
    datei.write_text(json.dumps({"type": "user", "uuid": "u1", "timestamp": "2026-12-20T10:00:00Z",
                                 "message": {"role": "user", "content": "Bau den Zeltplan"}}) + "\n", encoding="utf-8")
    ruf = ["--heim", str(tmp_path / "h"), "--ziel", str(tmp_path / "z")]
    assert senden.main(ruf) == 0 and geladen == []
    assert senden.main(ruf + ["--schreiben"]) == 0 and geladen == ["/Agent/verlaeufe", senden.lesen.PAKET]
    assert senden.main(ruf + ["--schreiben"]) == 0 and len(geladen) == 2
    assert "Zeltplan" not in "".join(capsys.readouterr())
    zeilen = gzip.decompress((tmp_path / "z" / senden.lesen.PAKET).read_bytes()).decode("utf-8").splitlines()
    assert ai.paket_lesen(zeilen)[0]["text"] == "Bau den Zeltplan"        # Format von PC und Handy passt zusammen
