"""WhatsApp-Sicherung direkt in den Suchindex am Handy (Issue #519). Alles erfunden."""
import importlib
import json
import sqlite3
import zlib

import pytest

from app.services.archiv_suche import META_CHAT_NAMEN, META_GRUPPEN, SCHEMA_SQL, ArchivSuche
from scripts import archiv_nachpflege as pflege
from scripts import whatsapp_db_import as wdi
from scripts import whatsapp_index_import as wii
from scripts import whatsapp_kennungen as wk
from tests.test_whatsapp_db_import import BASIS_MS
from tests.test_whatsapp_kennungen import NUMMER, _db
from tests.test_whatsapp_sicherung_lesen import SCHLUESSEL, _sicherung, umg  # noqa: F401

LENA = [{"name": "Lena Probe", "nummern": ["+49 151 0000001"]}]
CHATS = [(1, NUMMER, "s.whatsapp.net", None), (2, "8001", "g.us", "Zeltlager")]
ALT = [(1, i % 2, i, f"Alte Nachricht {i}", None) for i in range(6)]
NEU = [(1, 1, 60, "Hast du das Zelt?", None), (1, 0, 61, "Ja, im Keller.", None),
       (2, 0, 62, "Wer bringt Kohle?", 1), (1, 0, 60 * 24 * 3, "Drei Tage später", None)]


@pytest.fixture
def pfad(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    ziel = str(tmp_path / "archiv_index.db")
    con = sqlite3.connect(ziel)
    con.executescript(SCHEMA_SQL)
    con.execute("INSERT INTO nachrichten VALUES (0,'fremd','chatgpt','2025-01-01T00:00:00+00:00','user','x','y',NULL)")
    con.executemany("INSERT INTO nachrichten VALUES (?,'wa-alt','whatsapp',?,?,?,'WhatsApp mit Lena Probe',NULL)", [
        (i + 1, wdi.zu_iso_ms(BASIS_MS + i * 60_000), "user" if i % 2 else "kontakt", f"Alte Nachricht {i}")
        for i in range(6)])
    con.execute("INSERT INTO chunks VALUES (1,'wa-alt','whatsapp','Alte Nachrichten','[1,2]',"
                "'2025-01-01','2025-01-01','WhatsApp mit Lena Probe',NULL,0,NULL,1)")
    con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (1,'Alte Nachrichten')")
    con.execute("INSERT INTO gespraeche VALUES ('wa-alt','whatsapp','WhatsApp mit Lena Probe',NULL,NULL,NULL,6,1)")
    con.commit()
    con.close()
    return ziel


def _alle(pfad, tabelle):
    con = sqlite3.connect(pfad)
    try:
        return con.execute(f"SELECT * FROM {tabelle} ORDER BY 1").fetchall()
    finally:
        con.close()


def _meta(pfad):
    return dict(_alle(pfad, "meta"))


def test_probelauf_schreibt_nichts(pfad, tmp_path):
    vorher = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    zahlen = wii.importieren(_db(CHATS, ALT + NEU), pfad, LENA)
    assert (zahlen["neu"], zahlen["schon_da"], zahlen["chats"], zahlen["neue_chats"]) == (4, 6, 2, 1)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == vorher


def test_neues_kommt_dazu_und_altes_bleibt(pfad):
    nachrichten, chunks = _alle(pfad, "nachrichten"), _alle(pfad, "chunks")
    con = _db(CHATS, ALT + NEU)
    assert wii.importieren(con, pfad, LENA, schreiben=True)["neu"] == 4
    assert _alle(pfad, "nachrichten")[:7] == nachrichten and _alle(pfad, "chunks")[:1] == chunks
    suche = ArchivSuche(pfad, frage_einbetter=lambda _f: None)
    fund = suche.gespraeche_zu_kontakt("Lena Probe")
    assert fund["gespraeche"] == ["wa-alt"]                                # kein zweiter Chat
    treffer = suche.volltext_suche("Keller", 5, fund["gespraeche"])
    assert "Ich: Hast du das Zelt?" in treffer[0]["text"] and "Gegenüber: Ja" in treffer[0]["text"]
    assert "Drei Tage" not in treffer[0]["text"]                           # lange Pause trennt
    weiter = suche.weiterlesen(suche.stelle("wa-alt", treffer[0]["zeiger"]["ordinal"]), "weiter", 20)
    assert [n["text"] for n in weiter["nachrichten"]][-1] == "Drei Tage später"
    assert suche.gruppen_zu_kontakt("Lena Probe")["gruppen"][0]["titel"] == "WhatsApp-Gruppe: Zeltlager"
    stand = _alle(pfad, "nachrichten"), _alle(pfad, "chunks")
    zweiter = wii.importieren(con, pfad, LENA, schreiben=True)
    assert zweiter["neu"] == 0 and (_alle(pfad, "nachrichten"), _alle(pfad, "chunks")) == stand
    assert json.loads(_meta(pfad)[wii.META_IMPORTE])[0]["nachrichten"] == [7, 10]


def test_kein_text_wird_fuer_vektoren_vorgemerkt(pfad):
    wii.importieren(_db(CHATS, ALT + NEU), pfad, LENA, schreiben=True)
    assert pflege.OFFENE_VEKTOREN not in _meta(pfad) and _alle(pfad, "vektoren") == []


def test_abbruch_laesst_den_alten_stand(pfad, monkeypatch):
    vorher = _alle(pfad, "nachrichten"), _alle(pfad, "chunks"), _meta(pfad)
    con = _db(CHATS, ALT + NEU)
    with monkeypatch.context() as m:
        def kaputt(*a, **k):
            raise RuntimeError("Abbruch")
        m.setattr(wii, "_meta", lambda *a: a[2])
        m.setattr(wii.json, "dumps", kaputt)
        m.setattr(wk.Kennungsbuch, "speichern", lambda self: None)
        with pytest.raises(RuntimeError):
            wii.importieren(con, pfad, LENA, schreiben=True)
    assert (_alle(pfad, "nachrichten"), _alle(pfad, "chunks"), _meta(pfad)) == vorher
    assert wii.importieren(con, pfad, LENA, schreiben=True)["neu"] == 4


def test_namen_vom_pc_bleiben(pfad):
    con = sqlite3.connect(pfad)
    con.executemany("INSERT INTO meta VALUES (?,?)", [
        (META_CHAT_NAMEN, json.dumps({"wa-alt": ["WhatsApp mit Lena Neumann"], "wa-x": ["WhatsApp mit X"]})),
        (META_GRUPPEN, json.dumps({"wa-g": {"liste": True, "unbekannt": 0, "personen": []},
                                   "whatsapp-gruppe-Zeltlager": {"liste": True, "personen": [{"name": "PC"}]}}))])
    con.commit()
    con.close()
    wii.importieren(_db(CHATS, ALT + NEU), pfad, [], schreiben=True)       # ohne Telefonbuch
    assert json.loads(_meta(pfad)[META_CHAT_NAMEN])["wa-alt"] == ["WhatsApp mit Lena Neumann"]
    assert '"PC"' in _meta(pfad)[META_GRUPPEN]
    wii.importieren(_db(CHATS, ALT + NEU), pfad, [{**LENA[0], "name": "Lena Muster"}], schreiben=True)
    namen = json.loads(_meta(pfad)[META_CHAT_NAMEN])
    assert namen["wa-alt"] == ["WhatsApp mit Lena Neumann", "WhatsApp mit Lena Muster"] and "wa-x" in namen
    assert '"PC"' not in _meta(pfad)[META_GRUPPEN] and set(json.loads(_meta(pfad)[META_GRUPPEN])) == {"wa-g", "whatsapp-gruppe-Zeltlager"}


def test_nachgeladener_und_geloeschter_anhang_verdoppelt_nichts(pfad):
    con = _db(CHATS, ALT + [(1, 0, 70, None, None), (1, 0, 80, None, None)])
    con.execute("INSERT INTO message_media VALUES (7, NULL, NULL)")
    con.execute("INSERT INTO message_media VALUES (8, 'Media/bild.jpg', NULL)")
    assert wii.importieren(con, pfad, LENA, schreiben=True)["neu"] == 2
    con.execute("UPDATE message_media SET file_path = CASE message_row_id WHEN 7 THEN 'Media/neu.jpg' END")
    assert wii.importieren(con, pfad, LENA, schreiben=True)["neu"] == 0


def test_index_im_projekt_wird_abgelehnt():
    with pytest.raises(ValueError):
        wii.importieren(None, pflege.PROJEKT_WURZEL + "/archiv_index.db", [], schreiben=True)


# ── Werkzeug am Handy, von der verschluesselten Datei bis in den Index ──────

def _werkzeug_lauf(umg, pfad, capsys, *schalter):  # noqa: F811
    m = importlib.import_module("whatsapp_importieren")
    umg.mp.setattr(m, "_kontakte", lambda: LENA)
    code = m.main(["--datenbank-ordner", str(umg.db), "--schluessel", str(umg.schluessel),
                   "--index", pfad, *schalter])
    aus = capsys.readouterr()
    for geheim in (SCHLUESSEL, "Lena", "Zelt", NUMMER, str(umg.tmp)):
        assert geheim not in aus.out + aus.err
    return code, aus.out, aus.err


def test_werkzeug_von_der_sicherung_bis_zum_index(umg, pfad, capsys):  # noqa: F811
    umg.ablegen(_sicherung(zlib.compress(_db(CHATS, ALT + NEU).serialize())))
    umg.ablegen(b"x", "msgstore-increment-1.db.crypt15")
    code, out, err = _werkzeug_lauf(umg, pfad, capsys)
    assert (code, err) == (0, "") and "neu: 4 Nachrichten in 2 Chats, davon 1 neue Chats" in out
    assert "nichts gespeichert" in out and "Zusatzdateien: 1" in out and len(_alle(pfad, "nachrichten")) == 7
    code, out, err = _werkzeug_lauf(umg, pfad, capsys, "--schreiben")
    assert (code, err) == (0, "") and "gespeichert" in out and len(_alle(pfad, "nachrichten")) == 11
    assert "neu: 0" in _werkzeug_lauf(umg, pfad, capsys, "--schreiben")[1]


def test_werkzeug_meldet_hindernisse_ohne_schaden(umg, pfad, capsys, tmp_path):  # noqa: F811
    inhalt = bytearray(_sicherung(zlib.compress(_db(CHATS, ALT + NEU).serialize())))
    umg.ablegen(bytes(inhalt))
    (tmp_path / wk.DATEINAME).write_text("{kaputt", encoding="utf-8")
    code, _, err = _werkzeug_lauf(umg, pfad, capsys, "--schreiben")
    assert code == 3 and "Merkdatei" in err
    inhalt[-40] ^= 1
    umg.ablegen(bytes(inhalt))
    assert _werkzeug_lauf(umg, pfad, capsys, "--schreiben")[0] == 1
    assert _werkzeug_lauf(umg, pfad + "x", capsys, "--schreiben")[0] == 3
    assert len(_alle(pfad, "nachrichten")) == 7


def test_bildreferenzen_fuer_alt_und_neu(pfad, tmp_path):
    datei = tmp_path / "bilder.json"
    def beleg(mid, minute):
        return {"belegt": True, "nachrichten": [
            {"chat": 1, "nachricht": mid, "zeit_ms": BASIS_MS + minute * 60000, "gesendet": True}]}
    datei.write_text(json.dumps({"version": 1, "bilder": {"17": beleg(2, 1), "28": beleg(7, 60)}}))
    con = _db(CHATS, ALT + NEU)
    for erwartet in (4, 0):
        zahlen = wii.importieren(con, pfad, LENA, schreiben=True, bildpfad=datei)
        assert zahlen["neu"] == erwartet
        dienst = ArchivSuche(pfad)
        for nr, fid in ((2, "17"), (7, "28")):
            fund = dienst.original(chat_kennung="wa-alt", ordinal=nr, kontext=1)
            assert fund["fundstelle"]["bild_fileid"] == fid
            weiter = dienst.weiterlesen(dienst.stelle("wa-alt", nr))
            assert weiter["nachrichten"][0]["bild_fileid"] == fid
    con.close()
