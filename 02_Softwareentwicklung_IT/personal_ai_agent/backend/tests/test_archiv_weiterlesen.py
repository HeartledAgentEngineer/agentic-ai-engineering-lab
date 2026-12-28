"""Im Chatverlauf ab einer Fundstelle weiterlesen (Issue #628). Alles erfunden."""
import json
import logging
import re
import sqlite3

import pytest

from app.services import archiv_suche as modul
from app.services import werkzeuge as wz
from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche


@pytest.fixture
def index(tmp_path, monkeypatch):
    """Chat a: 60 Nachrichten, eine davon spaeter angehaengt; dazwischen Chat b."""
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    pfad = tmp_path / "archiv_index.db"
    con = sqlite3.connect(pfad)
    con.executescript(SCHEMA_SQL)
    for kennung, titel in (("a", "WhatsApp mit Marga Muster"), ("b", "WhatsApp mit Jolanda Probe")):
        con.execute("INSERT INTO gespraeche (conversation_id, source, title) VALUES (?,'whatsapp',?)", (kennung, titel))

    def nachricht(nr, chat, minute, text):
        con.execute("INSERT INTO nachrichten VALUES (?,?,'whatsapp',?,?,?,'t',NULL)",
                    (nr, chat, f"2025-01-02T10:{minute:02d}:00+00:00", "user" if nr % 2 else "kontakt", text))
    for i in range(60):
        if i != 31:
            nachricht(i * 2 + 1, "a", i, f"Satz {i}.")
        nachricht(i * 2 + 2, "b", i, f"Fremd {i}.")
    nachricht(500, "a", 31, "Satz 31.")              # spaeter importiert, zeitlich mittendrin
    con.execute("INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn, ende, title) VALUES "
                "(1,'a','whatsapp','Satz 30. Zelt','[61]','2025-01-02','2025-01-02','WhatsApp mit Marga Muster')")
    con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (1, 'Satz 30. Zelt')")
    con.commit()
    con.close()
    dienst = ArchivSuche(str(pfad), frage_einbetter=lambda _f: None)
    monkeypatch.setattr(modul, "archiv_suche", dienst)
    return dienst


def _stelle(text):
    return re.search(r"Stelle (\d+-[0-9a-f]+)", text)[1]


def _saetze(text):
    return [int(n) for n in re.findall(r"Satz (\d+)\.", text)]


@pytest.fixture
def fund(index):
    return _stelle(wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Marga"}).text)


def _lesen(**args):
    return wz.ausfuehren("archiv_weiterlesen", args)


def test_weiter_in_zeitlicher_reihenfolge_und_nur_dieser_chat(fund):
    e = _lesen(stelle=fund, anzahl=5)
    assert e.ok and _saetze(e.text) == [30, 31, 32, 33, 34]
    assert "Fremd" not in e.text and "Marga Muster" in e.text


def test_naechster_schritt_schliesst_luckenlos_an(fund):
    gelesen, stelle = [], fund
    while stelle:
        text = _lesen(stelle=stelle, anzahl=8).text
        gelesen += _saetze(text)
        m = re.search(r"richtung=weiter, stelle=(\S+)", text)
        stelle = m and m[1]
    assert gelesen == list(range(30, 60)) and "Ende des Chats" in text


def test_zurueck_bis_zum_anfang(fund):
    gelesen, stelle = [], fund
    while stelle:
        text = _lesen(stelle=stelle, richtung="zurueck", anzahl=12).text
        gelesen = _saetze(text) + gelesen
        m = re.search(r"richtung=zurueck, stelle=(\S+)", text)
        stelle = m and m[1]
    assert gelesen == list(range(30)) and "Anfang des Chats" in text


def test_obergrenze(fund):
    assert len(_saetze(_lesen(stelle=fund, anzahl=1000).text)) <= modul.WEITERLESEN_MAX


@pytest.mark.parametrize("richtung", ["weiter", "zurueck"])
def test_lange_nachrichten_fallen_nicht_unter_den_tisch(index, richtung):
    con = sqlite3.connect(index.pfad)
    con.execute("UPDATE nachrichten SET text = text || ? WHERE conversation_id='a'", (" Lang" * 300,))
    con.commit()
    con.close()
    gelesen, stelle = [], index.stelle("a", 61)
    while stelle:
        e = _lesen(stelle=stelle, richtung=richtung, anzahl=40)
        assert len(e.text) <= wz.MAX_ZEICHEN and "gekürzt," not in e.text
        gelesen.append(_saetze(e.text))
        m = re.search(rf"richtung={richtung}, stelle=(\S+)", e.text)
        stelle = m and m[1]
    if richtung == "zurueck":
        gelesen.reverse()
    assert sum(gelesen, []) == (list(range(30, 60)) if richtung == "weiter" else list(range(30)))


@pytest.mark.parametrize("stelle", ["", "61", "61-000000000000", "abc", "99999-abcdefabcdef", None])
def test_unbekannte_stelle(index, stelle):
    e = _lesen(stelle=stelle)
    assert not e.ok and not _saetze(e.text) and "archiv_suchen" in e.text


def test_stelle_gilt_nicht_nach_neuer_nummerierung(index, fund):
    """Ein neuer Index kann unter derselben Nummer einen anderen Chat fuehren."""
    con = sqlite3.connect(index.pfad)
    con.execute("UPDATE nachrichten SET conversation_id='b' WHERE id=61")
    con.commit()
    con.close()
    assert not _lesen(stelle=fund).ok


def test_umbenannter_chat_nennt_heutigen_namen(index, fund):
    con = sqlite3.connect(index.pfad)
    con.execute("INSERT INTO meta VALUES (?,?)",
                (modul.META_CHAT_NAMEN, json.dumps({"a": ["WhatsApp mit Marga Neumann"]})))
    con.commit()
    con.close()
    assert "Marga Neumann" in _lesen(stelle=fund).text


def test_ohne_index_ehrliche_meldung(monkeypatch):
    monkeypatch.setattr(modul, "archiv_suche", ArchivSuche("gibt/es/nicht.db"))
    e = _lesen(stelle="61-abcdefabcdef")
    assert not e.ok and "nicht erreichbar" in e.text


def test_nichts_im_protokoll(fund, caplog):
    with caplog.at_level(logging.DEBUG):
        _lesen(stelle=fund)
    assert "Satz" not in caplog.text and "Marga" not in caplog.text
