"""Umbenannte Chats und Spitznamen in der Archivsuche (Issue #626). Alles erfunden."""
import json
import sqlite3

import pytest

from app.router import chat
from app.services import archiv_suche as modul
from app.services import werkzeuge as wz
from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche
from scripts import whatsapp_kennungen as wk
from tests.test_whatsapp_kennungen import EINZEL, NUMMER, TEXTE, _db, _lauf, ziel  # noqa: F401

CHATS = [("wa-1", "Marga Muster"), ("wa-2", "Jolanda Probe"), ("wa-3", "Erik Alpha")]


@pytest.fixture
def index(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    pfad = tmp_path / "archiv_index.db"
    con = sqlite3.connect(pfad)
    con.executescript(SCHEMA_SQL)
    for nr, (kennung, name) in enumerate(CHATS, 1):
        titel, text = f"WhatsApp mit {name}", f"Das Zelt von Chat {nr}."
        con.execute("INSERT INTO gespraeche (conversation_id, source, title) VALUES (?,'whatsapp',?)", (kennung, titel))
        con.execute("INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn, ende, title) "
                    "VALUES (?,?,'whatsapp',?,'[1]','2025-01-01','2025-01-01',?)", (nr, kennung, text, titel))
        con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?,?)", (nr, text))
    con.commit()
    con.close()
    dienst = ArchivSuche(str(pfad), frage_einbetter=lambda _f: None)
    monkeypatch.setattr(modul, "archiv_suche", dienst)
    return dienst


def _namen(dienst, namen):
    con = sqlite3.connect(dienst.pfad)
    con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (modul.META_CHAT_NAMEN, json.dumps(namen)))
    con.commit()
    con.close()


def _spitznamen(tmp_path, profile):
    from app.services import gruppen_quiz
    (tmp_path / gruppen_quiz.PROFILE_DATEINAME).write_text(
        json.dumps({"profile": {n: {"spitznamen": s} for n, s in profile.items()}}), encoding="utf-8")


@pytest.mark.parametrize("name", ["Marga Muster", "Marga Neumann", "marga", "Neumann"])
def test_umbenannter_chat_unter_altem_und_neuem_namen(index, name):
    _namen(index, {"wa-1": ["WhatsApp mit Marga Neumann"]})
    fund = index.gespraeche_zu_kontakt(name)
    assert (fund["status"], fund["namen"], fund["gespraeche"]) == ("eindeutig", ["Marga Neumann"], ["wa-1"])


def test_heutiger_name_geht_vor_dem_frueheren(index):
    """Wer heute so heisst, ist gemeint, nicht wer frueher so hiess."""
    _namen(index, {"wa-1": ["WhatsApp mit Marga Neumann"], "wa-2": ["WhatsApp mit Marga Muster"]})
    assert index.gespraeche_zu_kontakt("Marga Muster")["gespraeche"] == ["wa-2"]
    assert index.gespraeche_zu_kontakt("Marga")["status"] == "mehrdeutig"


def test_antwort_erklaert_den_alten_titel(index):
    _namen(index, {"wa-1": ["WhatsApp mit Marga Neumann"]})
    text = wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Marga Neumann"}).text
    assert "Zelt von Chat 1" in text and "Chat 2" not in text and "derselbe Chat" in text
    treffer = chat._archiv_treffer("Was habe ich mit Marga Neumann über das Zelt geschrieben?", True)
    assert treffer[0]["text"] and "derselbe Chat" in treffer[-1]["hinweis"]


def test_ohne_umbenennung_kein_hinweis(index):
    assert "derselbe Chat" not in wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Marga"}).text


@pytest.mark.parametrize("wert", ["{kaputt", "[1]", '{"wa-1": 5, "wa-2": [7]}'])
def test_kaputte_namensliste_stoert_die_suche_nicht(index, wert):
    con = sqlite3.connect(index.pfad)
    con.execute("INSERT INTO meta VALUES (?,?)", (modul.META_CHAT_NAMEN, wert))
    con.commit()
    con.close()
    assert index.gespraeche_zu_kontakt("Marga")["gespraeche"] == ["wa-1"]


def test_spitzname_fuehrt_zum_chat(index, tmp_path):
    _spitznamen(tmp_path, {"Marga Muster": ["Mimi"]})
    fund = index.gespraeche_zu_kontakt("mimi")
    assert (fund["status"], fund["gespraeche"]) == ("eindeutig", ["wa-1"])
    assert "Spitzname" in wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Mimi"}).text
    assert index.gespraeche_zu_kontakt("Mim")["status"] == "unbekannt"


def test_mehrdeutiger_spitzname_fragt_nach(index, tmp_path):
    _spitznamen(tmp_path, {"Marga Muster": ["Mimi"], "Jolanda Probe": ["Mimi"]})
    fund = index.gespraeche_zu_kontakt("Mimi")
    assert fund["status"] == "mehrdeutig" and fund["namen"] == ["Marga Muster", "Jolanda Probe"]


def test_spitzname_einer_person_ohne_chat_zaehlt_mit(index, tmp_path):
    """Sonst landete die Frage still bei der falschen Person."""
    _spitznamen(tmp_path, {"Marga Muster": ["Mimi"], "Norbert Ohnechat": ["Mimi"]})
    assert index.gespraeche_zu_kontakt("Mimi")["status"] == "mehrdeutig"


def test_spitzname_gleich_dem_namen_eines_anderen_chats(index, tmp_path):
    _spitznamen(tmp_path, {"Marga Muster": ["Erik"]})
    fund = index.gespraeche_zu_kontakt("Erik")
    assert fund["status"] == "mehrdeutig" and set(fund["namen"]) == {"Marga Muster", "Erik Alpha"}
    assert index.gespraeche_zu_kontakt("Erik Alpha")["gespraeche"] == ["wa-3"]


# ── Weg vom Import in den Index ─────────────────────────────────────────────

def test_import_merkt_den_neuen_namen_und_index_nimmt_ihn(ziel, index):  # noqa: F811
    con = _db(EINZEL, TEXTE)
    _lauf(ziel, con, {1: "Lena Probe"})
    assert wk.namen_in_index(ziel, index.pfad) == 0              # nichts umbenannt
    for name in ("Lena Muster", "Lena Muster", "Lena Neumann"):
        _lauf(ziel, con, {1: name})
    assert wk.namen_in_index(ziel, index.pfad) == 1
    db = sqlite3.connect(index.pfad)
    wert = json.loads(db.execute("SELECT wert FROM meta WHERE schluessel=?", (modul.META_CHAT_NAMEN,)).fetchone()[0])
    db.close()
    assert wert == {"whatsapp-Lena Probe": ["WhatsApp mit Lena Muster", "WhatsApp mit Lena Neumann"]}


def test_zurueckbenannt_und_ohne_namen(ziel):  # noqa: F811
    con = _db(EINZEL, TEXTE)
    for name in ("Lena Probe", "Lena Muster", "Lena Probe"):
        _lauf(ziel, con, {1: name})
    _lauf(ziel, con, {})                                         # Name gerade unbekannt: nichts merken
    buch = wk.Kennungsbuch.laden(wk.standard_pfad(ziel))
    assert buch.weitere_namen() == {"whatsapp-Lena Probe": ["WhatsApp mit Lena Muster", "WhatsApp mit Lena Probe"]}


def test_telefonbuch_geht_vor_whatsapp_anzeigename(ziel):  # noqa: F811
    """Nummer- und LID-Chat derselben Person: Der Name aus dem Telefonbuch bleibt der heutige."""
    from scripts import whatsapp_db_import as wdi
    con = _db([(1, NUMMER, "s.whatsapp.net", None), (2, "9001", "lid", None)],
              TEXTE + [(2, 0, 9, "Per LID", None)], zuordnung_lid=[(2, 1)])
    buch = wk.Kennungsbuch()
    zuordnung = {1: {"telefonbuch_namen": ["Lena Probe"]}, 2: {"whatsapp_name": "Lenchen"}}
    wdi.baue_zeilen(con, wdi.lade_bestehende(ziel), wdi.lade_chats(con), zuordnung, wdi.lade_zusatz(con), buch)
    assert buch.weitere_namen()["whatsapp-Lena Probe"][-1] == "WhatsApp mit Lena Probe"


def test_ohne_oder_mit_kaputter_merkdatei_bleibt_der_index(tmp_path, index):
    _namen(index, {"wa-1": ["WhatsApp mit Marga Neumann"]})
    archiv = str(tmp_path / "messages.jsonl")
    assert wk.namen_in_index(archiv, index.pfad) is None
    (tmp_path / wk.DATEINAME).write_text("{kaputt", encoding="utf-8")
    assert wk.namen_in_index(archiv, index.pfad) is None
    assert index.gespraeche_zu_kontakt("Neumann")["gespraeche"] == ["wa-1"]


def test_heutiger_name_gilt_fuer_alle_kennungen_des_gespraechs():
    """Eine zweite, laenger nicht gesehene WhatsApp-Kennung schiebt den alten Namen nicht zurueck."""
    buch = wk.Kennungsbuch()
    buch.merken(["a@s.whatsapp.net"], "k", "T0")
    buch.merken(["b@lid"], "k", "T0")
    buch.heutiger_titel(["b@lid"], "T1")
    buch.heutiger_titel(["a@s.whatsapp.net"], "T2")
    assert buch.weitere_namen() == {"k": ["T1", "T2"]}
    buch.heutiger_titel(["a@s.whatsapp.net"], "T0")
    assert buch.weitere_namen()["k"][-1] == "T0"


def test_spitzname_ohne_chat_gegen_teilname_fragt_nach(index, tmp_path):
    _spitznamen(tmp_path, {"Norbert Ohnechat": ["Erik"]})
    fund = index.gespraeche_zu_kontakt("Erik")
    assert fund["status"] == "mehrdeutig" and set(fund["namen"]) == {"Norbert Ohnechat", "Erik Alpha"}


def test_frueherer_name_verdeckt_keinen_spitznamen(index, tmp_path):
    _namen(index, {"wa-3": ["WhatsApp mit Mimi", "WhatsApp mit Erik Alpha"]})
    assert index.gespraeche_zu_kontakt("Mimi")["gespraeche"] == ["wa-3"]
    _spitznamen(tmp_path, {"Marga Muster": ["Mimi"]})
    assert index.gespraeche_zu_kontakt("Mimi")["status"] == "mehrdeutig"
