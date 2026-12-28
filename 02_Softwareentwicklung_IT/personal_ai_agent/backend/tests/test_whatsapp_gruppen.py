"""Mitglieder von WhatsApp-Gruppen im Archiv (Issue #636). Alles erfunden."""
import json
import sqlite3

import pytest

from app.router import chat
from app.services import archiv_suche as modul
from app.services import werkzeuge as wz
from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche
from scripts import whatsapp_db_import as wdi
from scripts import whatsapp_kennungen as wk
from tests.test_whatsapp_kennungen import NUMMER, _db, ziel  # noqa: F401

GRUPPE = "WhatsApp-Gruppe: Zeltlager"
LENA = {"name": "Lena Probe", "dabei": True, "chat": "wa-lena"}
MARGA = {"name": "Marga Muster", "dabei": True}


# ── Import ──────────────────────────────────────────────────────────────────

def _gruppen_db(mit_liste=True):
    con = _db([(1, NUMMER, "s.whatsapp.net", None), (2, "8001", "g.us", "Zeltlager")],
              [(1, 0, 0, "Hallo", None), (2, 0, 1, "Wer bringt Kohle?", 3), (2, 0, 2, "Ich nicht", 5)],
              zuordnung_lid=[(3, 1), (7, 6)], lid_namen=[(3, "Lenchen"), (5, "Jolanda")])
    con.executemany("INSERT INTO jid (_id, user, server) VALUES (?,?,?)", [
        (3, "9001", "lid"), (4, "491510000002", "s.whatsapp.net"), (5, "9003", "lid"),
        (6, "491510000009", "s.whatsapp.net"), (7, "9000", "lid"), (8, "9000", "lid_me"),
        (9, "491510000005", "s.whatsapp.net")])
    if mit_liste:
        con.execute("CREATE TABLE group_participant_user (group_jid_row_id INTEGER, user_jid_row_id INTEGER)")
        con.executemany("INSERT INTO group_participant_user VALUES (2,?)", [(1,), (3,), (4,), (6,), (8,), (9,)])
    return con


ZUORDNUNG = {1: {"telefonbuch_namen": ["Lena Probe"]},
             2: {"teilnehmer": [{"name": "Marga Muster", "im_telefonbuch": True, "jid_row_id": 4}]}}


def _import(ziel, con):  # noqa: F811
    buch = wk.Kennungsbuch.laden(wk.standard_pfad(ziel))
    ergebnis = wdi.baue_zeilen(con, wdi.lade_bestehende(ziel), wdi.lade_chats(con), ZUORDNUNG,
                               wdi.lade_zusatz(con), buch)
    buch.speichern()
    return ergebnis, wk.Kennungsbuch.laden(wk.standard_pfad(ziel)).gruppen


def test_import_liest_mitglieder_ohne_nummern(ziel):  # noqa: F811
    ergebnis, gruppen = _import(ziel, _gruppen_db())
    (gruppe,) = gruppen.values()
    assert gruppe["personen"] == [
        {"name": "Jolanda", "dabei": False},                                     # schrieb, steht nicht in der Liste
        {"name": "Lena Probe", "dabei": True, "chat": "whatsapp-Lena Probe"},    # Nummer und LID: einmal
        {"name": "Marga Muster", "dabei": True}]                                 # Telefonbuch, ohne Einzelchat
    assert gruppe["liste"] is True and gruppe["unbekannt"] == 1                  # ich selbst zaehle nicht
    assert "49151" not in json.dumps(gruppen)
    bericht = wdi.bericht_text(ergebnis, wdi.lade_bestehende(ziel), "Test", {})
    assert "1 mit 3 benannten Personen, 1 Mitglieder ohne Namen" in bericht and "Marga" not in bericht


def test_ohne_mitgliederliste_zaehlt_der_verlauf(ziel):  # noqa: F811
    (gruppe,) = _import(ziel, _gruppen_db(mit_liste=False))[1].values()
    assert gruppe["liste"] is False
    assert [(p["name"], p["dabei"]) for p in gruppe["personen"]] == [("Jolanda", False), ("Lena Probe", False)]


# ── Suche ───────────────────────────────────────────────────────────────────

@pytest.fixture
def index(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    con = sqlite3.connect(tmp_path / "archiv_index.db")
    con.executescript(SCHEMA_SQL)
    for nr, (kennung, titel, text) in enumerate([
            ("wa-lena", "WhatsApp mit Lena Probe", "Das Zelt ist rot."),
            ("wa-zelt", GRUPPE, "[Lena Probe] Das Zelt ist undicht."),
            ("wa-chor", "WhatsApp-Gruppe: Chor", "[Marga Muster] Im Zelt singen?"),
            ("wa-fremd", "WhatsApp mit Erik Alpha", "Mein Zelt ist weg.")], 1):
        con.execute("INSERT INTO gespraeche (conversation_id, source, title) VALUES (?,'whatsapp',?)", (kennung, titel))
        con.execute("INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn, ende, title) "
                    "VALUES (?,?,'whatsapp',?,'[1]','2025-01-01','2025-01-01',?)", (nr, kennung, text, titel))
        con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?,?)", (nr, text))
    con.commit()
    con.close()
    dienst = ArchivSuche(str(tmp_path / "archiv_index.db"), frage_einbetter=lambda _f: None)
    monkeypatch.setattr(modul, "archiv_suche", dienst)
    return dienst


def _setzen(index, zelt=(LENA, MARGA), chor=(MARGA,), wert=None):
    daten = {"wa-zelt": {"liste": True, "unbekannt": 2, "personen": list(zelt)},
             "wa-chor": {"liste": True, "unbekannt": 0, "personen": list(chor)}}
    con = sqlite3.connect(index.pfad)
    con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (modul.META_GRUPPEN, wert or json.dumps(daten)))
    con.commit()
    con.close()


def _suchen(kontakt, frage="Zelt"):
    return wz.ausfuehren("archiv_suchen", {"frage": frage, "kontakt": kontakt}).text


def _gruppen(name):
    return wz.ausfuehren("whatsapp_gruppen", {"name": name}).text


def test_suche_nimmt_gemeinsame_gruppen_mit(index):
    _setzen(index)
    text = _suchen("Lena Probe")
    assert "Zelt ist rot" in text and "undicht" in text and GRUPPE in text and "eckigen Klammern" in text
    einer = wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Lena Probe", "anzahl": 1}).text
    assert "rot" in einer and "undicht" not in einer and "eckigen" not in einer
    assert "singen" not in text and "Mein Zelt" not in text
    treffer = chat._archiv_treffer("Was habe ich mit Lena Probe über das Zelt geschrieben?", True)
    assert any("undicht" in (t.get("text") or "") for t in treffer) and "eckigen Klammern" in treffer[-1]["hinweis"]


def test_person_nur_aus_gruppen(index):
    _setzen(index)
    text = _suchen("Marga")
    assert "singen" in text and "undicht" in text and "keinen" not in text and "nur Gruppen" in text
    assert "rot" not in text
    assert "Darin steht nichts" in _suchen("Marga", "Fahrrad")


def test_gleicher_name_ohne_beleg_ist_nicht_dieselbe_person(index):
    _setzen(index, zelt=[{"name": "Lena Probe", "dabei": True}])
    assert index.gruppen_zu_kontakt("Lena Probe")["gruppen"] == []
    assert "undicht" not in _suchen("Lena Probe")


def test_mehrere_passende_mitglieder_fuehren_zur_rueckfrage(index):
    _setzen(index, zelt=[MARGA, {"name": "Marga Neumann", "dabei": True}])
    assert "Frage nach" in _suchen("Marga") and "Frage nach" in _gruppen("Marga")
    assert "Zeltlager" in _gruppen("Marga Neumann")


def test_ohne_thema_nur_der_eigene_chat(index):
    _setzen(index)
    treffer = chat._archiv_treffer("Was habe ich zuletzt mit Lena Probe geschrieben?", True)
    assert not any("undicht" in (t.get("text") or "") for t in treffer)


def test_werkzeug_nennt_gruppen_und_mitglieder(index):
    _setzen(index, chor=[MARGA, {**LENA, "dabei": False}])
    text = _gruppen("Lena Probe")
    assert GRUPPE in text and "Chor (nur im Verlauf" in text
    text = _gruppen("Zeltlager")
    assert "Lena Probe, Marga Muster" in text and "2 Mitglieder ohne bekannten Namen" in text
    assert "keiner archivierten" in _gruppen("Erik Alpha")


@pytest.mark.parametrize("wert", [None, "{kaputt", "[1]", '{"wa-zelt": 5}', '{"wa-zelt": {"personen": 3}}'])
def test_ohne_lesbare_mitglieder_bleibt_alles_wie_bisher(index, wert):
    if wert:
        _setzen(index, wert=wert)
    assert "noch nicht" in _gruppen("Lena Probe") and "noch nicht" in _gruppen("Zeltlager")
    text = _suchen("Lena Probe")
    assert "rot" in text and "undicht" not in text and "eckigen" not in text


def test_mitglieder_kommen_in_den_index(index, ziel):  # noqa: F811
    gruppen = _import(ziel, _gruppen_db())[1]
    wk.namen_in_index(ziel, index.pfad)
    con = sqlite3.connect(index.pfad)
    wert = con.execute("SELECT wert FROM meta WHERE schluessel=?", (modul.META_GRUPPEN,)).fetchone()[0]
    con.close()
    assert json.loads(wert) == gruppen
