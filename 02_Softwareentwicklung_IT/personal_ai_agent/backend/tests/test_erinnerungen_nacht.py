"""Erinnerungen nachts selbst aufräumen (Issue #814). Alle Texte sind erfunden, nie der echte Speicher."""
from datetime import datetime, timedelta

import pytest

from app.db.chroma_client import chroma_client
from app.services import erinnerungen_nacht as nacht
from app.services import memory_service as mod
from app.services.llm_service import llm_service

NACHT = datetime(2026, 12, 29, 3, 10)
MORGEN = NACHT + timedelta(days=1)


@pytest.fixture(autouse=True)
def gefragt(tmp_path, monkeypatch):
    """Modell-Ersatz: „Heute …“ ist belanglos. Gibt alle vorgelegten Texte zurück."""
    monkeypatch.setattr(chroma_client, "persist_dir", str(tmp_path))
    monkeypatch.setattr(chroma_client, "store_path", str(tmp_path / "memory_store.json"))
    monkeypatch.setattr(mod, "openrouter_vektor", lambda text: None)
    monkeypatch.setattr(nacht.settings, "erinnerungen_nachts", True)
    chroma_client._memories, chroma_client._loaded = [], True
    liste = []

    def urteil(texte):
        liste.extend(texte)
        return [i for i, t in enumerate(texte) if t.startswith("Heute")]
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", urteil)
    yield liste
    chroma_client._memories, chroma_client._loaded = [], False


def _neu(text, **felder):
    return chroma_client.add_memory(text, embedding=[1.0, 0.0], **felder)


def _aktiv():
    return {m["id"] for m in chroma_client.get_all_memories(limit=1000)}


def test_einmal_je_nacht_nur_in_den_papierkorb(gefragt):
    tee, suppe = _neu("Mag Tee lieber als Kaffee"), _neu("Heute gab es Suppe")
    wichtig = _neu("Heute gab es Brot", importance=4)
    assert nacht.lauf(NACHT.replace(hour=2)) is None and nacht.bericht() == {}
    assert nacht.lauf(NACHT) == {"tag": "2026-12-29", "verschoben": 1, "aktiv": 2, "noch_offen": 0, "unbeurteilt": 0}
    assert _aktiv() == {tee, wichtig} and [m["id"] for m in chroma_client.papierkorb()] == [suppe]
    _neu("Heute gab es Reis")
    assert nacht.lauf(NACHT.replace(hour=20)) is None and nacht.bericht()["verschoben"] == 1


def test_zurueckgeholtes_und_behaltenes_bleibt_in_ruhe(gefragt):
    _neu("Mag Tee lieber als Kaffee")
    suppe, von_hand = _neu("Heute gab es Suppe"), _neu("Heute war Regen")
    chroma_client.papierkorb_setzen([von_hand], True)
    nacht.lauf(NACHT)
    chroma_client.papierkorb_setzen([suppe, von_hand], False)
    gefragt.clear()
    assert nacht.lauf(MORGEN)["verschoben"] == 0
    assert gefragt == [] and {suppe, von_hand} <= _aktiv()


def test_zwischen_zwei_naechten_zurueckgeholtes_bleibt(gefragt):
    nacht.lauf(NACHT)
    suppe = _neu("Heute gab es Suppe")
    chroma_client.papierkorb_setzen([suppe], True)
    chroma_client.papierkorb_setzen([suppe], False)
    assert nacht.lauf(MORGEN)["verschoben"] == 0 and _aktiv() == {suppe} and gefragt == []


def test_obergrenze_gilt_fuer_den_ganzen_tag(monkeypatch):
    monkeypatch.setattr(nacht, "JE_NACHT", 2)
    for i in range(4):
        _neu("Mag Tee lieber als Kaffee")
    _neu("Wohnt am See")
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", lambda t: None)
    assert [nacht.lauf(NACHT)["verschoben"] for _ in range(3)] == [2, 2, 2]
    assert len(_aktiv()) == 3


def test_obergrenze_je_nacht_der_rest_folgt(monkeypatch):
    monkeypatch.setattr(nacht, "JE_NACHT", 2)
    for wort in ("Suppe", "Regen", "Kino"):
        _neu(f"Heute {wort}")
    assert (nacht.lauf(NACHT)["noch_offen"], len(_aktiv())) == (1, 1)
    assert nacht.lauf(MORGEN)["verschoben"] == 1 and not _aktiv()


def test_ohne_modell_bleibt_alles_und_es_gibt_nur_drei_versuche(monkeypatch):
    _neu("Heute gab es Suppe")
    aufrufe = []
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", lambda t: aufrufe.append(1))
    assert [nacht.lauf(NACHT) is not None for _ in range(5)] == [True, True, True, False, False]
    assert len(aufrufe) == 3 and len(_aktiv()) == 1 and nacht.bericht()["unbeurteilt"] == 1


def test_unlesbarer_stand_und_ausgeschaltet_verschieben_nichts(tmp_path, monkeypatch):
    _neu("Heute gab es Suppe")
    (tmp_path / "erinnerungen_nacht.json").write_text("{", encoding="utf-8")
    assert nacht.lauf(NACHT) is None and nacht.bericht() == {}
    (tmp_path / "erinnerungen_nacht.json").unlink()
    monkeypatch.setattr(nacht.settings, "erinnerungen_nachts", False)
    assert nacht.lauf(NACHT) is None and len(_aktiv()) == 1


def test_waehrend_des_laufs_zurueckgeholt_bleibt(monkeypatch):
    suppe = _neu("Heute gab es Suppe")

    def urteil(texte):
        chroma_client.papierkorb_setzen([suppe], True)
        chroma_client.papierkorb_setzen([suppe], False)
        return [0]
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", urteil)
    assert nacht.lauf(NACHT)["verschoben"] == 0 and _aktiv() == {suppe}


def test_abbruch_nach_dem_verschieben_zaehlt_fuer_die_obergrenze(monkeypatch):
    _neu("Mag Tee lieber als Kaffee"), _neu("Mag Tee lieber als Kaffee"), _neu("Wohnt am See")
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", lambda t: None)
    echt, rufe = nacht._schreiben, []

    def bricht_beim_zweiten(stand):
        rufe.append(1)
        if len(rufe) == 2:
            raise OSError
        echt(stand)
    monkeypatch.setattr(nacht, "_schreiben", bricht_beim_zweiten)
    with pytest.raises(OSError):
        nacht.lauf(NACHT)
    assert nacht.bericht()["verschoben"] == 1 and len(_aktiv()) == 2


def test_waehrend_des_laufs_geaendert_bleibt(monkeypatch):
    suppe = _neu("Heute gab es Suppe")

    def urteil(texte):
        chroma_client.aktualisiere_memory(suppe, {"content": "Kocht jeden Sonntag Suppe"})
        return [0]
    monkeypatch.setattr(llm_service, "belanglose_erinnerungen", urteil)
    assert nacht.lauf(NACHT)["verschoben"] == 0 and _aktiv() == {suppe}
