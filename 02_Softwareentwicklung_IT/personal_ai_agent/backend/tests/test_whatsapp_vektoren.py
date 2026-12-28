"""Vektoren fuer neu importierte WhatsApp-Abschnitte (Issue #661), nur mit erfundenen Texten."""
import importlib
import sqlite3

import httpx
import pytest

from app.services.archiv_suche import ArchivSuche
from scripts import archiv_nachpflege as pflege
from scripts import whatsapp_index_import as wii
from scripts.archiv_index_bauen import STANDARD_MODELL, EinbetterOpenRouter
from tests.test_whatsapp_index_import import ALT, CHATS, LENA, NEU, _alle, pfad  # noqa: F401
from tests.test_whatsapp_kennungen import _db
from tests.test_whatsapp_sicherung_lesen import umg  # noqa: F401  (legt tools/handy in den Suchpfad)


class Falsch:
    """Erfundener Dienst: ein Vektor je Text, faellt auf Wunsch ab einem Buendel aus."""
    modell = STANDARD_MODELL

    def __init__(self, bis=99):
        self.bis, self.texte = bis, []

    def __call__(self, texte):
        if self.bis <= 0:
            raise RuntimeError("Inhalt darf nie in einer Meldung stehen")
        self.bis -= 1
        self.texte += texte
        return [[1.0, 0.0] if "Zelt" in t else [0.0, 1.0] for t in texte], 7


@pytest.fixture
def wv(umg, pfad, monkeypatch):  # noqa: F811
    m = importlib.import_module("whatsapp_vektoren")
    monkeypatch.setattr(m, "_modell", lambda: STANDARD_MODELL)
    wii.importieren(_db(CHATS, ALT + NEU), pfad, LENA, schreiben=True)
    return m


def _lauf(wv, pfad, capsys, *schalter):  # noqa: F811
    code = wv.main(["--index", pfad, *schalter])
    aus = capsys.readouterr()
    for geheim in ("Zelt", "Lena", "Inhalt", pfad):
        assert geheim not in aus.out + aus.err
    return code, aus.out + aus.err


def test_probelauf_sendet_und_schreibt_nichts(wv, pfad, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setattr(wv, "_dienst", lambda: pytest.fail("Probelauf darf nichts senden"))
    vorher = open(pfad, "rb").read()
    code, aus = _lauf(wv, pfad, capsys)
    assert code == 0 and "Abschnitte ohne Vektor: 3" in aus and "nichts gesendet" in aus
    assert open(pfad, "rb").read() == vorher


def test_nur_neue_abschnitte_und_danach_nach_bedeutung_auffindbar(wv, pfad, capsys, monkeypatch):  # noqa: F811
    con = sqlite3.connect(pfad)
    con.execute("INSERT INTO chunks VALUES (90,'wa-alt','whatsapp','Alter Abschnitt','[1]',NULL,NULL,'x',NULL,9,NULL,0)")
    con.commit()
    con.close()
    dienst = Falsch()
    monkeypatch.setattr(wv, "_dienst", lambda: dienst)
    texte = [z[3] for z in _alle(pfad, "chunks")]
    code, aus = _lauf(wv, pfad, capsys, "--schreiben")
    assert code == 0 and "gerechnet: 3, noch offen: 0" in aus
    assert not any("Alte" in t for t in dienst.texte)
    assert [z[3] for z in _alle(pfad, "chunks")] == texte
    treffer = ArchivSuche(pfad, frage_einbetter=lambda _f: [1.0, 0.0]).semantische_suche("Campingausruestung", 1)
    assert "Zelt" in treffer[0]["text"]
    assert "nichts zu tun" in _lauf(wv, pfad, capsys, "--schreiben")[1] and len(dienst.texte) == 3
    assert "gerechnet: 1," in _lauf(wv, pfad, capsys, "--schreiben", "--alle")[1]


def test_nach_ausfall_geht_es_dort_weiter(wv, pfad, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setattr(wv, "STAPEL", 1)
    monkeypatch.setattr(wv, "_dienst", lambda: Falsch(bis=1))
    code, aus = _lauf(wv, pfad, capsys, "--schreiben")
    assert code == 1 and "gerechnet: 1, noch offen: 2" in aus
    monkeypatch.setattr(wv, "_dienst", Falsch)
    assert "gerechnet: 2, noch offen: 0" in _lauf(wv, pfad, capsys, "--schreiben")[1]
    assert len(_alle(pfad, "vektoren")) == 3


def test_kostengrenze_und_fremdes_modell_senden_nichts(wv, pfad, capsys, monkeypatch):  # noqa: F811
    dienst = Falsch()
    monkeypatch.setattr(wv, "_dienst", lambda: dienst)
    with monkeypatch.context() as teuer:
        teuer.setattr(wv, "ZEICHEN_JE_TOKEN", 0.0000001)
        assert _lauf(wv, pfad, capsys, "--schreiben", "--max-cent", "1")[0] == 2
    con = sqlite3.connect(pfad)
    con.execute("INSERT INTO vektoren VALUES (1, 2, 'anderes/modell', x'00000000')")
    con.commit()
    con.close()
    assert _lauf(wv, pfad, capsys, "--schreiben")[0] == 3
    assert dienst.texte == []


def test_fremde_vormerkungen_werden_nicht_mitgesendet(wv, pfad, capsys, monkeypatch):  # noqa: F811
    """Einwand der Gegenpruefung: Was der Probelauf nicht zeigt, darf auch nicht hinausgehen."""
    con = sqlite3.connect(pfad)
    con.execute("INSERT INTO chunks VALUES (90,'fremd','chatgpt','Fremder Abschnitt','[0]',NULL,NULL,'y',NULL,0,NULL,0)")
    con.execute("INSERT INTO meta (schluessel, wert) VALUES (?, '[[90, 90]]')", (pflege.OFFENE_VEKTOREN,))
    con.commit()
    con.close()
    dienst = Falsch()
    monkeypatch.setattr(wv, "_dienst", lambda: dienst)
    assert "gerechnet: 3, noch offen: 0" in _lauf(wv, pfad, capsys, "--schreiben")[1]
    assert not any("Fremder" in t for t in dienst.texte)
    assert dict(_alle(pfad, "meta"))[pflege.OFFENE_VEKTOREN] == "[[90, 90]]"


def test_ueberlanger_text_wird_nur_fuer_das_modell_gekuerzt(wv):
    dienst = Falsch()
    wv.Einbetter(dienst)(["x" * (wv.MAX_ZEICHEN + 5), "  "])
    assert [len(t) for t in dienst.texte] == [wv.MAX_ZEICHEN, 1]


def test_anfrage_verlangt_speicherausschluss(wv, monkeypatch):
    gesendet = {}

    def post(_url, **mehr):
        gesendet.update(mehr["json"])
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]}, request=httpx.Request("POST", _url))

    monkeypatch.setattr(httpx, "post", post)
    from app.config import settings
    monkeypatch.setattr(settings, "openrouter_api_key", "erfunden")
    wv._dienst()(["Text"])
    assert gesendet["provider"] == {"data_collection": "deny", "zdr": True}
    gesendet.clear()
    EinbetterOpenRouter("erfunden")(["Text"])
    assert "provider" not in gesendet     # ohne Vorgabe bleibt der Baustein wie bisher


def test_agentenverlaeufe_und_whatsapp_bleiben_getrennt(wv, pfad, capsys, monkeypatch):  # noqa: F811
    from scripts import agentenverlaeufe_import as ai
    from tests.test_agentenverlaeufe_import import ERST, _sitzung
    ai.importieren([_sitzung(ERST), _sitzung(ERST, "hermes")], pfad, schreiben=True)
    dienst = Falsch()
    monkeypatch.setattr(wv, "_dienst", lambda: dienst)
    code, aus = _lauf(wv, pfad, capsys, "--quelle", "agenten", "--schreiben")
    assert code == 0 and "Agentenverlaeufe insgesamt ohne Vektor: 2" in aus and "gerechnet: 2, noch offen: 0" in aus
    assert all("Bau den" in t for t in dienst.texte)                       # nichts aus WhatsApp gesendet
    con = sqlite3.connect(pfad)
    offen = {q for (q,) in con.execute("SELECT DISTINCT source FROM chunks WHERE hat_vektor = 0")}
    con.close()
    assert offen == {"whatsapp"}
