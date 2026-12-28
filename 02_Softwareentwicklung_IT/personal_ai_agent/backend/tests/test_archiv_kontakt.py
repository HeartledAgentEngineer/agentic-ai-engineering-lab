"""Archivsuche nach Kontakt (#540). Offline, nur erfundene Namen und Texte."""
import logging

import numpy as np
import pytest

from app.router import chat
from app.services import archiv_suche as modul
from app.services import werkzeuge as wz
from app.services.archiv_standard import StandardArchiv
from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche, ausschnitt, erwaehnungs_text

LANG = "Belangloses Geplauder ohne Bezug. " * 25
CHATS = [
    ("wa-marga", "WhatsApp mit Marga Muster", ["Das Zelt steht im Keller.", LANG + "Der Kompass liegt im Rucksack."]),
    ("wa-jolanda", "WhatsApp mit Jolanda Probe", ["Morgen Kino?"]),
    ("wa-erik-a", "WhatsApp mit Erik Alpha", ["Fahrrad ist kaputt."]),
    ("wa-erik-b", "WhatsApp mit Erik Beta", ["Fahrrad verkauft."]),
    ("wa-gruppe", "WhatsApp-Gruppe: Zeltlager", ["Wer bringt Kohle mit?"]),
    ("wa-ohne", "WhatsApp mit unbekannt", ["Alles gut."]),
    ("fremd", "Urlaub planen", ["Marga hat ein Zelt, das Zelt von Marga ist gut."] * 30),
]


@pytest.fixture(autouse=True)
def ohne_echte_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))


@pytest.fixture
def suche(tmp_path):
    import sqlite3
    pfad = tmp_path / "archiv_index.db"
    con = sqlite3.connect(pfad)
    con.executescript(SCHEMA_SQL)
    nr = 0
    for kennung, titel, texte in CHATS:
        con.execute("INSERT INTO gespraeche (conversation_id, source, title) VALUES (?,?,?)",
                    (kennung, "whatsapp", titel))
        for text in texte:
            nr += 1
            zeit = f"2025-01-{nr % 28 + 1:02d}T10:00:00+00:00"
            con.execute("INSERT INTO chunks (id, conversation_id, source, text, nachricht_ids, beginn, ende, title) "
                        "VALUES (?,?,?,?,?,?,?,?)", (nr, kennung, "whatsapp", text, f"[{nr}]", zeit, zeit, titel))
            con.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?,?)", (nr, text))
            # Der fremde Chat ist der Frage immer aehnlicher als der eigene.
            vektor = [1.0, 0.0] if kennung == "fremd" else [0.8, 0.6]
            con.execute("INSERT INTO vektoren (chunk_id, dimension, vektor) VALUES (?,?,?)",
                        (nr, 2, np.asarray(vektor, dtype=np.float16).tobytes()))
    con.commit()
    con.close()
    return ArchivSuche(str(pfad), frage_einbetter=lambda _f: np.asarray([1.0, 0.0], dtype=np.float32))


@pytest.fixture
def verdrahtet(suche, monkeypatch):
    monkeypatch.setattr(modul, "archiv_suche", suche)
    return suche


def chats(treffer):
    return {t["zeiger"]["chat_kennung"] for t in treffer}


def test_name_nur_im_titel_und_viele_bessere_fremdtreffer(suche):
    ids = suche.gespraeche_zu_kontakt("marga")["gespraeche"]
    assert ids == ["wa-marga"]
    assert chats(suche.volltext_suche("Zelt", 5)) == {"fremd"}          # ohne Filter verdraengt
    assert chats(suche.volltext_suche("Zelt", 5, ids)) == {"wa-marga"}
    assert chats(suche.semantische_suche("Zelt", 5)) == {"fremd"}
    assert chats(suche._semantisch_mit_status("Zelt", 5, ids)[0]) == {"wa-marga"}
    assert chats(suche.hybrid("Zelt", gespraeche=ids)["treffer"]) == {"wa-marga"}
    assert suche.hybrid("Zelt", gespraeche=[])["treffer"] == []


@pytest.mark.parametrize("name, status, namen", [
    ("Marga Muster", "eindeutig", ["Marga Muster"]), ("Jo", "unbekannt", []),
    ("Erik", "mehrdeutig", ["Erik Alpha", "Erik Beta"]), ("erik beta", "eindeutig", ["Erik Beta"]),
    ("Zeltlager", "eindeutig", ["Zeltlager"]), ("Norbert", "unbekannt", []),
    ("unbekannt", "unbekannt", []), ("", "unbekannt", [])])
def test_kontakt_finden(suche, name, status, namen):
    fund = suche.gespraeche_zu_kontakt(name)
    assert (fund["status"], fund["namen"]) == (status, namen)
    assert fund["gruppe"] is (name == "Zeltlager")


def test_ausschnitt_liegt_um_das_suchwort(suche):
    assert "Kompass" in suche.volltext_suche("Kompass")[0]["text"]
    text = ausschnitt(LANG + "Der Kompass liegt hier. " + LANG, 400, ["kompass"])
    assert text.startswith("… ") and text.endswith(" …") and "Kompass" in text and len(text) <= 404
    assert ausschnitt(LANG, 100) == LANG[:100].strip() + " …"
    assert ausschnitt(LANG, 100, ["fehlt"]) == ausschnitt(LANG, 100)


def test_werkzeug_sucht_nur_beim_kontakt(verdrahtet):
    e = wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Marga"})
    assert e.ok and "Zelt steht im Keller" in e.text and "WhatsApp mit Marga Muster" in e.text
    assert "Urlaub planen" not in e.text


def test_werkzeug_fragt_nach_und_faellt_nicht_still_zurueck(verdrahtet, monkeypatch):
    e = wz.ausfuehren("archiv_suchen", {"frage": "Fahrrad", "kontakt": "Erik"})
    assert "Erik Alpha, Erik Beta" in e.text and "kaputt" not in e.text
    e = wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Norbert"})
    assert "Kein eigener Chat" in e.text and "Keller" not in e.text
    monkeypatch.setattr(modul, "archiv_suche", type("Weg", (), {"is_available": False})())
    monkeypatch.setattr("app.services.archiv_service.archiv_service",
                        type("Alt", (), {"is_available": True, "hybrid": lambda *a, **k: [{"text": "fremd"}]})())
    e = wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Marga"})
    assert not e.ok and "nicht erreichbar" in e.text and "fremd" not in e.text


def test_werkzeug_schema_kennt_kontakt():
    schema = next(w for w in wz.schemata() if w["function"]["name"] == "archiv_suchen")["function"]["parameters"]
    assert "kontakt" in schema["properties"] and schema["required"] == ["frage"]


@pytest.mark.parametrize("frage, erwartet", [
    ("Was habe ich mit Marga über das Zelt geschrieben?", {"wa-marga"}),
    ("was hab ich mit marga muster über zelt gechattet", {"wa-marga"}),
    ("Worüber habe ich zuletzt mit Jolanda geschrieben?", {"wa-jolanda"})])
def test_vorabsuche_beachtet_den_kontakt(verdrahtet, frage, erwartet):
    assert chats(chat._archiv_treffer(frage, True)) == erwartet


def test_vorabsuche_mehrdeutig_mischt_keine_chats(verdrahtet):
    [eintrag] = chat._archiv_treffer("Was habe ich mit Erik über das Fahrrad geschrieben?", True)
    assert "Erik Alpha, Erik Beta" in eintrag["hinweis"] and set(eintrag) == {"hinweis"}


@pytest.mark.parametrize("name", ["Marga Probe", "marga probe"])
def test_vorabsuche_nimmt_bei_anderem_nachnamen_nicht_den_vornamen(verdrahtet, name):
    [eintrag] = chat._archiv_treffer(f"Was habe ich mit {name} über das Zelt geschrieben?", True)
    assert set(eintrag) == {"hinweis"}
    assert f"„{name}“ gibt es nicht" in eintrag["hinweis"] and "Marga Muster" in eintrag["hinweis"]


def test_vorabsuche_unbekannt_liefert_nur_erwaehnungen(verdrahtet):
    [eintrag] = chat._archiv_treffer("Was habe ich mit Norbert über das Zelt geschrieben?", True)
    assert "kein eigener Chat mit „Norbert“" in eintrag["hinweis"]
    # „Morgen" steht nur im Chat mit Jolanda: Erwaehnung ja, fremde Zeltstellen nein.
    *stellen, eintrag = chat._archiv_treffer("Was habe ich mit Morgen über Kino geschrieben?", True)
    assert chats(stellen) == {"wa-jolanda"} and "hinweis" in eintrag


def test_vorabsuche_thema_fehlt_im_chat(verdrahtet, monkeypatch):
    monkeypatch.setattr(verdrahtet, "_frage_einbetter", lambda _f: None)
    [eintrag] = chat._archiv_treffer("Was habe ich mit Jolanda über das Zelt geschrieben?", True)
    assert "gibt es" in eintrag["hinweis"]


def test_vorabsuche_ohne_index_fragt_nicht_den_alten_dienst(monkeypatch):
    monkeypatch.setattr(modul, "archiv_suche", ArchivSuche("gibt/es/nicht.db"))
    alt = type("Alt", (), {"is_available": True, "hybrid": lambda *a, **k: [{"text": "fremd"}]})()
    monkeypatch.setattr("app.services.archiv_service.archiv_service", alt)
    [eintrag] = chat._archiv_treffer("Was habe ich mit Marga über das Zelt geschrieben?", True)
    assert "nicht erreichbar" in eintrag["hinweis"]
    assert chat._archiv_treffer("Wo liegt das Zelt?", True) == [{"text": "fremd"}]


def test_hinweis_erreicht_das_modell_ohne_leere_fundstelle():
    from app.services.llm_service import LLMService
    bau = LLMService._build_archiv_context
    assert bau([]) == ""
    assert "Bitte nachfragen" in bau([{"hinweis": "Bitte nachfragen"}])
    assert "FRÜHEREN GESPRÄCHEN" not in bau([{"hinweis": "Bitte nachfragen"}])
    beides = bau([{"text": "Zelt", "source": "whatsapp"}, {"hinweis": "Nur erwähnt"}])
    assert "Zelt" in beides and beides.endswith("Nur erwähnt")


@pytest.mark.parametrize("frage", ["Ich fahre mit Marga und dem Zelt weg", "Was habe ich mit dem Zelt geschrieben?",
                                   "Was habe ich mit meinem Bruder geschrieben?", "Was habe ich mit ChatGPT besprochen?", ""])
def test_vorabsuche_ohne_kontakt_bleibt_wie_bisher(verdrahtet, frage):
    assert StandardArchiv().kontakt_in_frage(frage) is None


def test_eigener_chat_ohne_namen_im_text(suche):
    fund = suche.erwaehnung_treffer("Jolanda")
    assert (fund["anzahl"], fund["eigene_chats"]) == (0, 1)
    assert "nicht vor" not in erwaehnungs_text(fund) and "nicht vor" not in fund["hinweis"]


def test_namen_stehen_nicht_im_protokoll(verdrahtet, caplog):
    caplog.set_level(logging.DEBUG)
    wz.ausfuehren("archiv_suchen", {"frage": "Zelt", "kontakt": "Marga"})
    chat._archiv_treffer("Was habe ich mit Marga über das Zelt geschrieben?", True)
    verdrahtet.erwaehnung_treffer("Marga")
    from app.services.archiv_service import ArchivService
    alt = ArchivService()
    alt._pfad, alt._geprueft = verdrahtet._pfad_ausdruecklich, True
    assert alt.suche("Marga Zelt")
    assert "marga" not in caplog.text.lower()
