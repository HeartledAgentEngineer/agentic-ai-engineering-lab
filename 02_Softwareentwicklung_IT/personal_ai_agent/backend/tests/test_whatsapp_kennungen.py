"""WhatsApp-Chats behalten beim Umbenennen ihre feste Zuordnung (Issue #623). Alles erfunden."""
import io
import json
import os

import pytest

from scripts import whatsapp_db_import as wdi
from scripts import whatsapp_kennungen as wk
from tests.test_whatsapp_db_import import BASIS_MS, _db_bauen

NUMMER = "491510000001"


def _db(chats, nachrichten, zuordnung_lid=(), lid_namen=()):
    """chats: (id, user, server, subject); nachrichten: (chat, von_mir, minute, text, absender_jid)."""
    con = _db_bauen()
    con.execute("CREATE TABLE jid_map (lid_row_id INTEGER, jid_row_id INTEGER)")
    con.execute("CREATE TABLE lid_display_name (lid_row_id INTEGER, display_name TEXT)")
    for cid, user, server, subject in chats:
        con.execute("INSERT INTO jid (_id, user, server) VALUES (?,?,?)", (cid, user, server))
        con.execute("INSERT INTO chat (_id, jid_row_id, subject) VALUES (?,?,?)", (cid, cid, subject))
    con.executemany("INSERT INTO jid_map VALUES (?,?)", zuordnung_lid)
    con.executemany("INSERT INTO lid_display_name VALUES (?,?)", lid_namen)
    for i, (chat, von_mir, minute, text, absender) in enumerate(nachrichten, 1):
        con.execute("INSERT INTO message (_id, chat_row_id, from_me, sender_jid_row_id, timestamp, text_data) "
                    "VALUES (?,?,?,?,?,?)", (i, chat, von_mir, absender, BASIS_MS + minute * 60_000, text))
    con.commit()
    return con


@pytest.fixture
def ziel(tmp_path):
    pfad = tmp_path / "messages.jsonl"
    pfad.write_text("", encoding="utf-8")
    return str(pfad)


def _lauf(ziel, con, namen, schreiben=True):
    zuordnung = {cid: {"chat_row_id": cid, "telefonbuch_namen": [n]} for cid, n in namen.items()}
    buch = wk.Kennungsbuch.laden(wk.standard_pfad(ziel))
    ergebnis = wdi.baue_zeilen(con, wdi.lade_bestehende(ziel), wdi.lade_chats(con), zuordnung,
                               wdi.lade_zusatz(con), buch)
    if schreiben:
        buch.speichern()
        wdi.schreibe_anhaengen(ziel, ergebnis["zeilen"], {}, jetzt="1")
    return ergebnis


def _archiv(ziel):
    with io.open(ziel, encoding="utf-8") as f:
        return [json.loads(z) for z in f if z.strip()]


def _vergessen(ziel):
    os.remove(wk.standard_pfad(ziel))


EINZEL = [(1, NUMMER, "s.whatsapp.net", None)]
TEXTE = [(1, 1, 0, "Hallo Probe", None), (1, 0, 5, "Hallo zurueck", None)]


def test_umbenannter_kontakt_bleibt_ein_gespraech(ziel):
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"})
    e = _lauf(ziel, _db(EINZEL, TEXTE + [(1, 0, 9, "Neu", None)]), {1: "Lena Muster"})
    assert [z["text"] for z in e["zeilen"]] == ["Neu"]
    assert {z["conversation_id"] for z in _archiv(ziel)} == {"whatsapp-Lena Probe"}


def test_umbenannte_gruppe_bleibt_ein_gespraech(ziel):
    n = [(1, 1, 0, "Hallo Gruppe", None)]
    _lauf(ziel, _db([(1, "8001", "g.us", "Probegruppe")], n), {})
    e = _lauf(ziel, _db([(1, "8001", "g.us", "Neuer Name")], n), {})
    assert e["zeilen"] == []


def test_neue_zeilennummer_aendert_nichts(ziel):
    """Nach einem Handywechsel vergibt WhatsApp andere Zeilennummern."""
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"})
    e = _lauf(ziel, _db([(7, NUMMER, "s.whatsapp.net", None)], [(7, *n[1:]) for n in TEXTE]), {7: "Lena Muster"})
    assert e["zeilen"] == []


def test_wechsel_auf_lid_bleibt_dieselbe_person(ziel):
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"})
    chats = EINZEL + [(2, "9001", "lid", None)]
    e = _lauf(ziel, _db(chats, TEXTE + [(2, 0, 9, "Per LID", None)], zuordnung_lid=[(2, 1)]), {1: "Lena Probe"})
    assert [z["conversation_id"] for z in e["zeilen"]] == ["whatsapp-Lena Probe"]


def test_gleicher_name_sind_zwei_gespraeche(ziel):
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"})
    chats = EINZEL + [(2, "491510000002", "s.whatsapp.net", None)]
    con = _db(chats, TEXTE + [(2, 0, 9, "Andere Lena", None)])
    e = _lauf(ziel, con, {1: "Lena Probe", 2: "Lena Probe"})
    assert [z["conversation_id"] for z in e["zeilen"]] == ["whatsapp-Lena Probe-2"]
    assert _lauf(ziel, con, {1: "Lena Probe", 2: "Lena Probe"})["zeilen"] == []


def test_bestand_ohne_merkdatei_wird_ueber_inhalt_verknuepft(ziel):
    viele = [(1, 0, m, f"Nachricht {m}", None) for m in range(6)]
    _lauf(ziel, _db(EINZEL, viele), {1: "Lena Probe"})
    _vergessen(ziel)
    e = _lauf(ziel, _db(EINZEL, viele), {1: "Lena Muster"})
    assert e["zeilen"] == []
    e = _lauf(ziel, _db(EINZEL, viele + [(1, 0, 9, "Neu", None)]), {1: "Lena Muster"})
    assert [z["conversation_id"] for z in e["zeilen"]] == ["whatsapp-Lena Probe"]


def test_kurzer_bestand_mit_anruf_wird_erkannt(ziel):
    con = _db(EINZEL, [(1, 0, 3, None, None)])
    con.execute("INSERT INTO call_log VALUES (1, 0, 0)")
    con.execute("INSERT INTO message_call_log VALUES (1, 1)")
    _lauf(ziel, con, {1: "Lena Probe"})
    _vergessen(ziel)
    assert _lauf(ziel, con, {1: "Lena Probe"})["zeilen"] == []


def test_unklare_zuordnung_bleibt_offen(ziel):
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"})
    _vergessen(ziel)
    # kurzer Chat, neuer Name: zwei Treffer belegen nicht, dass es derselbe ist
    e = _lauf(ziel, _db(EINZEL, TEXTE + [(1, 0, 9, "Neu", None)]), {1: "Lena Muster"})
    assert e["zeilen"] == [] and e["zahlen"]["offene_chats"] == 1 and e["zahlen"]["offen"] == 3
    assert "offen" in wdi.bericht_text(e, wdi.lade_bestehende(ziel), "Probe", {1: {}})


def test_absender_in_gruppen(ziel):
    chats = [(1, "8001", "g.us", "Probegruppe"), (2, NUMMER, "s.whatsapp.net", None), (3, "9003", "lid", None)]
    n = [(1, 0, 0, "Von Lena", 2), (1, 0, 1, "Von Bert", 3), (1, 1, 2, "Von mir", None), (1, 0, 3, "Fremd", 99)]
    con = _db(chats, n, lid_namen=[(3, "Bert [Probe]")])
    e = _lauf(ziel, con, {2: "Lena Probe"})
    assert [z["text"] for z in e["zeilen"]] == ["[Lena Probe] Von Lena", "[Bert Probe] Von Bert", "Von mir", "Fremd"]
    # Absender umbenannt: kein Doppel; auch ohne Merkdatei nicht
    assert _lauf(ziel, con, {2: "Lena Muster"})["zeilen"] == []


def test_alter_bestand_ohne_absender_wird_nicht_verdoppelt(ziel):
    chats = [(1, "8001", "g.us", "Probegruppe"), (2, NUMMER, "s.whatsapp.net", None)]
    n = [(1, 0, m, f"Gruppe {m}", None) for m in range(5)]
    _lauf(ziel, _db(chats, n), {})
    _vergessen(ziel)
    mit_absender = [(*z[:4], 2) for z in n]
    assert _lauf(ziel, _db(chats, mit_absender), {2: "Lena Probe"})["zeilen"] == []


def test_merkdatei_enthaelt_keine_nummer_und_trockenlauf_schreibt_nichts(ziel):
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"}, schreiben=False)
    assert not os.path.exists(wk.standard_pfad(ziel))
    _lauf(ziel, _db(EINZEL, TEXTE), {1: "Lena Probe"})
    with open(wk.standard_pfad(ziel), encoding="utf-8") as f:
        assert NUMMER not in f.read()


def test_kaputte_merkdatei_bricht_ab_statt_neu_zu_beginnen(ziel, tmp_path, capsys):
    db = tmp_path / "m.db"
    ziel_db = __import__("sqlite3").connect(db)
    _db(EINZEL, TEXTE).backup(ziel_db)
    ziel_db.close()
    with open(wk.standard_pfad(ziel), "w", encoding="utf-8") as f:
        f.write("{kaputt")
    assert wdi.main(["--db", str(db), "--ziel", ziel, "--zuordnung", "", "--schreiben"]) == 2
    assert _archiv(ziel) == []
    with open(wk.standard_pfad(ziel), encoding="utf-8") as f:
        assert f.read() == "{kaputt"
