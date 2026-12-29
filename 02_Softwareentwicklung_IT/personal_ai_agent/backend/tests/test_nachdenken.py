"""Nachts über Gespräche nachdenken (Issue #814, Teil 2). Alle Gespräche sind erfunden, kein Netz."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.db.chroma_client import chroma_client
from app.services import chat_verlauf, nachdenken
from app.services import memory_service as mod
from app.services.llm_service import llm_service

NACHT = datetime(2026, 12, 29, 3, 10)


@pytest.fixture(autouse=True)
def modell(tmp_path, monkeypatch):
    monkeypatch.setattr(chroma_client, "persist_dir", str(tmp_path))
    monkeypatch.setattr(chroma_client, "store_path", str(tmp_path / "memory_store.json"))
    monkeypatch.setattr(mod, "openrouter_vektor", lambda text: None)
    monkeypatch.setattr(nachdenken.settings, "nachdenken_nachts", True)
    monkeypatch.setattr(chat_verlauf, "conversations", {})
    chroma_client._memories, chroma_client._loaded = [], True
    ersatz = SimpleNamespace(fakten=[], gesehen=[], bestand=[])

    def denken(nachrichten, bestand):
        ersatz.gesehen.append([n["text"] for n in nachrichten])
        ersatz.bestand = bestand
        return ersatz.fakten, 0.002
    monkeypatch.setattr(llm_service, "nachdenken", denken)
    yield ersatz
    chroma_client._memories, chroma_client._loaded = [], False


def _sagt(text, vor_stunden=5.0, gespraech="conv_main", rolle="user"):
    zeit = (NACHT - timedelta(hours=vor_stunden)).astimezone().isoformat(timespec="seconds")
    chat_verlauf.conversations.setdefault(gespraech, []).append({"role": rolle, "content": text, "zeit": zeit})


def _alt(text, **felder):
    return chroma_client.add_memory(text, embedding=[1.0, 0.0], **felder)


def _aktiv():
    return {m["content"]: m for m in chroma_client.get_all_memories(limit=1000)}


def test_fakt_mit_fundstelle_loest_den_alten_ab(modell):
    alt = _alt("Der Nutzer wohnt in Altstadt")
    _sagt("Wo wohnst du?", 5.1, rolle="assistant")
    _sagt("Ich bin letzten Monat nach Neudorf gezogen")
    modell.fakten = [{"fakt": "Der Nutzer wohnt seit Kurzem in Neudorf", "beleg": 1, "ersetzt": 1}]
    assert nachdenken.lauf(NACHT.replace(hour=2)) is None
    assert nachdenken.lauf(NACHT) == {"tag": "2026-12-29", "gelesen": 1, "gelernt": 1, "abgeloest": 1, "noch_offen": 0,
                                      "kosten_usd": 0.002}
    neu = _aktiv()["Der Nutzer wohnt seit Kurzem in Neudorf"]
    assert len(_aktiv()) == 1 and neu["fundstelle"]["text"].startswith("Ich bin letzten Monat")
    assert neu["history"][0]["inhalt"] == "Der Nutzer wohnt in Altstadt"
    weg = chroma_client.papierkorb()
    assert [m["id"] for m in weg] == [alt] and weg[0]["ueberholt_durch"] == neu["id"]
    assert not mod.memory_service.aussortiert("Der Nutzer wohnt in Altstadt")       # darf wieder wahr werden
    assert nachdenken.lauf(NACHT.replace(hour=20)) is None


def test_wichtiges_und_zurueckgeholtes_wird_nicht_abgeloest(modell):
    wichtig = _alt("Der Nutzer isst kein Fleisch", importance=4)
    geholt = _alt("Der Nutzer mag Tee")
    chroma_client.papierkorb_setzen([geholt], True)
    chroma_client.papierkorb_setzen([geholt], False)
    _sagt("Neuerdings esse ich wieder Fleisch und trinke lieber Kaffee")
    modell.fakten = [{"fakt": "Seit Neuestem steht wieder Fleisch auf dem Speiseplan", "beleg": 1, "ersetzt": 1},
                     {"fakt": "Lieblingsgetränk ist jetzt Kaffee", "beleg": 1, "ersetzt": 2}]
    assert nachdenken.lauf(NACHT)["abgeloest"] == 0
    assert {wichtig, geholt} <= {m["id"] for m in _aktiv().values()} and len(_aktiv()) == 4


@pytest.mark.parametrize("wichtig", [3, 5])
def test_fast_gleicher_widerspruch_geht_ueber_papierkorb_und_schutz(modell, wichtig, caplog):
    caplog.set_level("DEBUG")
    kennung = _alt("Der Nutzer hat 2 Katzen", importance=wichtig)
    chroma_client.aktualisiere_memory(kennung, {"fundstelle": {"text": "alte Stelle"}})
    _sagt("Wir haben jetzt 3 Katzen")
    modell.fakten = [{"fakt": "Der Nutzer hat 3 Katzen", "beleg": 1, "ersetzt": None}]
    zahlen = nachdenken.lauf(NACHT)
    neu = _aktiv()["Der Nutzer hat 3 Katzen"]
    assert neu["fundstelle"]["text"] == "Wir haben jetzt 3 Katzen" and neu["id"] != kennung
    frei = wichtig < 4
    assert (zahlen["gelernt"], zahlen["abgeloest"], len(_aktiv())) == ((1, 1, 1) if frei else (1, 0, 2))
    assert [m["id"] for m in chroma_client.papierkorb()] == ([kennung] if frei else [])
    assert "Katzen" not in caplog.text                        # kein Erinnerungstext im Protokoll


@pytest.mark.parametrize("fakt", [
    {"fakt": "Der Nutzer spielt gerne Geige", "beleg": 1},          # steht nicht in der Nachricht
    {"fakt": "Der Nutzer klettert gerne", "beleg": 2}, {"fakt": "Der Nutzer klettert gerne"},
    {"fakt": "Der Nutzer klettert gerne", "beleg": "1"}, {"fakt": None, "beleg": 1}, {},
    {"fakt": "Der Nutzer mag das Klettern", "beleg": 1}])          # vom Nutzer schon aussortiert
def test_ohne_beleg_oder_aussortiert_wird_nichts_gelernt(modell, fakt):
    chroma_client.papierkorb_setzen([_alt("Der Nutzer mag das Klettern")], True)
    _sagt("Der Lehrer klettert gerne, ich mag das Klettern")
    modell.fakten = [fakt]
    assert nachdenken.lauf(NACHT)["gelernt"] == 0 and not _aktiv()


def test_nur_neues_eigenes_ohne_handytext_und_ohne_programmierchat(modell):
    _sagt("Uralt", 40)
    _sagt("Baue Knopf ein", gespraech="conv_code")
    _sagt("Lies das <handy_text>Fremder Text</handy_text>")
    _sagt("Antwort des Agenten", rolle="assistant")
    _sagt("Ich lerne Segeln", 4)
    nachdenken.lauf(NACHT)
    assert modell.gesehen == [["Ich lerne Segeln"]]
    _sagt("Ich lerne auch Rudern", -10)
    nachdenken.lauf(NACHT + timedelta(days=1))
    assert modell.gesehen[1:] == [["Ich lerne auch Rudern"]]


def test_viel_text_wird_auf_naechte_verteilt(modell, monkeypatch):
    monkeypatch.setattr(nachdenken, "MAX_ZEICHEN", 25)
    for i in range(3):
        _sagt(f"Nachricht Nummer {i}", 5 - i)
    assert nachdenken.lauf(NACHT)["noch_offen"] == 2
    assert nachdenken.lauf(NACHT + timedelta(days=1))["noch_offen"] == 1
    assert modell.gesehen == [["Nachricht Nummer 0"], ["Nachricht Nummer 1"]]


def test_ohne_antwort_bleiben_die_gespraeche_fuer_morgen(modell):
    _sagt("Ich lerne Segeln")
    modell.fakten = None
    laeufe = [nachdenken.lauf(NACHT) for _ in range(4)]
    assert [bool(e) for e in laeufe] == [True, True, True, False]
    assert nachdenken.bericht()["kosten_usd"] == 0.006 and nachdenken.bericht()["noch_offen"] == 1
    for tag in (1, 2, 3):                                     # tagelanger Ausfall: Nichts faellt aus dem Fenster
        nachdenken.lauf(NACHT + timedelta(days=tag))
    modell.fakten = []
    nachdenken.lauf(NACHT + timedelta(days=4))
    assert modell.gesehen[-1] == ["Ich lerne Segeln"]


def test_ausgeschaltet_unlesbar_und_ohne_gespraeche_kein_aufruf(modell, tmp_path, monkeypatch):
    assert nachdenken.lauf(NACHT)["gelesen"] == 0 and modell.gesehen == []
    _sagt("Ich lerne Segeln")
    (tmp_path / "nachdenken.json").write_text("{", encoding="utf-8")
    assert nachdenken.lauf(NACHT) is None
    (tmp_path / "nachdenken.json").unlink()
    monkeypatch.setattr(nachdenken.settings, "nachdenken_nachts", False)
    assert nachdenken.lauf(NACHT) is None and modell.gesehen == []


@pytest.mark.parametrize("roh, soll", [
    ('["Fehler"]', None), ('[{"error": "x"}]', None), ("Geht nicht", None), ('[{"fakt": "Der Nutzer segelt"}]', None),
    ('[{"fakt": "Der Nutzer segelt", "beleg": 2}]', None), ("[]", []),
    ('```json\n[{"fakt": "Der Nutzer segelt", "beleg": 1}, "Unsinn"]\n```', [{"fakt": "Der Nutzer segelt", "beleg": 1}])])
def test_modellaufruf_mit_speicherausschluss_und_kosten(monkeypatch, roh, soll):
    monkeypatch.undo()
    aufruf = {}

    def create(**kw):
        aufruf.update(kw)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=roh))], usage=SimpleNamespace(cost=0.003))
    ersatz = SimpleNamespace(is_configured=True, model="test/modell", _extra_body=llm_service._extra_body,
                             client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    nachricht = {"text": "Ich segle", "davor": "", "zeit": NACHT, "gespraech": "conv_main"}
    fakten, kosten = type(llm_service).nachdenken(ersatz, [nachricht], ["Alt"])
    assert (fakten, kosten) == (soll, 0.003)
    assert aufruf["extra_body"]["provider"]["data_collection"] == "deny"
