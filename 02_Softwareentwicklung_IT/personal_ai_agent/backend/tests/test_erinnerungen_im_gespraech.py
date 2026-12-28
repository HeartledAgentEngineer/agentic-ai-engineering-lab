"""Erinnerungen im Gespräch aufräumen (Issue #753). Alle Texte sind erfunden, nie der echte Speicher."""
import pytest

from app.db.chroma_client import chroma_client
from app.services import memory_service as mod
from app.services import werkzeuge as wz
from app.services.llm_service import llm_service


@pytest.fixture(autouse=True)
def speicher(tmp_path, monkeypatch):
    monkeypatch.setattr(chroma_client, "persist_dir", str(tmp_path))
    monkeypatch.setattr(chroma_client, "store_path", str(tmp_path / "memory_store.json"))
    monkeypatch.setattr(mod, "openrouter_vektor", lambda text: None)
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen",
                        lambda texte: [i for i, t in enumerate(texte) if t.startswith("Heute")])
    chroma_client._memories, chroma_client._loaded = [], True
    wz._VORSCHLAG.clear(), wz._RUECKFRAGEN.clear()
    wz.neue_nachricht()
    yield
    chroma_client._memories, chroma_client._loaded = [], False
    wz._VORSCHLAG.clear(), wz._RUECKFRAGEN.clear()


def _neu(*texte):
    return [chroma_client.add_memory(t, embedding=[1.0, 0.0]) for t in texte]


def _ruf(**args):
    return wz.ausfuehren("erinnerungen_aufraeumen", args)


def _aktiv():
    return {m["id"] for m in chroma_client.get_all_memories()}


def test_vorschlag_aendert_nichts_und_verschoben_wird_erst_nach_der_naechsten_nachricht():
    tee, suppe, brot = _neu("Mag Tee lieber als Kaffee", "Heute gab es Suppe", "Heute gab es Brot")
    text = _ruf(aktion="vorschlagen").text
    assert "Von 3 Erinnerungen können 2 weg: 2 ohne bleibenden Wert" in text and "Heute gab es Suppe" in text
    assert "Mag Tee" not in text
    assert "Noch nichts verschoben" in _ruf(aktion="verschieben", bestaetigt=True).text     # selbst bestaetigt
    assert _aktiv() == {tee, suppe, brot}
    wz.neue_nachricht()
    assert "2 Erinnerungen liegen jetzt im Papierkorb, 1 sind noch aktiv" in _ruf(aktion="verschieben", bestaetigt=True).text
    assert _aktiv() == {tee}
    assert not _ruf(aktion="verschieben", bestaetigt=True).ok                               # Vorschlag verbraucht
    assert "2 Erinnerungen sind zurück" in _ruf(aktion="zurueckholen").text
    assert _aktiv() == {tee, suppe, brot}


@pytest.mark.parametrize("falsch", [[9], ["1"], [True], "1", 1])
def test_nummern_bleiben_und_unklare_nummern_verschieben_nichts(falsch):
    ids = _neu("Heute gab es Suppe", "Heute gab es Brot")
    _ruf(aktion="vorschlagen")
    wz.neue_nachricht()
    assert not _ruf(aktion="verschieben", bestaetigt=True, behalten=falsch).ok
    assert _aktiv() == set(ids)
    behalten = wz._VORSCHLAG[1][0]
    assert _ruf(aktion="verschieben", bestaetigt=True, behalten=[1]).ok
    assert _aktiv() == {behalten}


def test_seit_dem_vorschlag_geaendertes_bleibt():
    suppe, brot = _neu("Heute gab es Suppe", "Heute gab es Brot")
    _ruf(aktion="vorschlagen")
    chroma_client.aktualisiere_memory(suppe, {"content": "Verträgt keine Suppe"})
    wz.neue_nachricht()
    _ruf(aktion="verschieben", bestaetigt=True)
    assert _aktiv() == {suppe}


def test_lange_liste_verschiebt_nur_gezeigtes_und_passt_ungekuerzt():
    _neu(*(f"Heute war Tag {i} {'x' * i} " + "lang " * 40 for i in range(60)))
    ergebnis = _ruf(aktion="vorschlagen")
    assert "können 60 weg" in ergebnis.text and "\n40. " in ergebnis.text and "\n41. " not in ergebnis.text
    wz.neue_nachricht()
    _ruf(aktion="verschieben", bestaetigt=True)
    assert len(_aktiv()) == 20


def test_ohne_modell_nennt_er_das_unbeurteilte(monkeypatch):
    _neu("Heute gab es Suppe")
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", lambda texte: None)
    assert "1 Einträge blieben unbeurteilt" in _ruf(aktion="vorschlagen").text


def test_einzeln_loeschen_geht_ueber_die_suche_in_den_papierkorb():
    tee, suppe = _neu("Mag Tee lieber als Kaffee", "Heute gab es Suppe")
    assert f"[memory_id {suppe}]" in wz.ausfuehren("erinnerungen_suchen", {"frage": "Suppe"}).text
    assert wz.ausfuehren("erinnerung_loeschen", {"memory_id": suppe}).ok
    assert _aktiv() == {tee} and [m["id"] for m in chroma_client.papierkorb()] == [suppe]
    assert not wz.ausfuehren("erinnerung_loeschen", {"memory_id": "gibt-es-nicht"}).ok
    assert not _ruf(aktion="zurueckholen", stichwort="Brot").ok
    assert _ruf(aktion="zurueckholen", stichwort="suppe").ok and _aktiv() == {tee, suppe}
