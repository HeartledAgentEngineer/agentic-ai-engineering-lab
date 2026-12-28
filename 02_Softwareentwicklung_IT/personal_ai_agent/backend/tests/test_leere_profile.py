"""Orbi loescht leere Personenprofile und legt keine doppelten an (Issue #609). Erfundene Namen."""
import json

import pytest

from app.services import gesichter_service, gruppen_quiz as gq, werkzeuge as wz
from tests.test_gruppen_quiz import basis  # noqa: F401  (Fixture)


@pytest.fixture(autouse=True)
def sauber(basis, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gesichter_service, "KATALOG_DATEI", tmp_path / "katalog.json")
    monkeypatch.setattr(wz, "_RUECKFRAGEN", {})
    monkeypatch.setattr(wz, "_NACHRICHT", 1)


def _profile():
    return gq._profile_laden()["profile"]


def _setzen(name, **eintrag):
    daten = gq._profile_laden()
    daten["profile"][name] = {"beziehung": "", "notizen": [], **eintrag}
    gq._atomar_schreiben(gq.PROFILE_DATEINAME, daten)


def _loeschen(**args):
    return wz.ausfuehren("person_profil_loeschen", args)


def _aendern(**args):
    return wz.ausfuehren("person_profil_aendern", args)


def test_leeres_profil_erst_fragen_dann_loeschen():
    _setzen("Tilda Probe")
    erste = _loeschen(name="tilda probe")
    assert "Noch nichts gelöscht" in erste.text and "Tilda Probe" in _profile()
    wz.neue_nachricht()
    assert "gelöscht" in _loeschen(name="Tilda Probe", bestaetigt=True).text
    assert "Tilda Probe" not in _profile()


def test_modell_kann_sich_nicht_selbst_bestaetigen():
    _setzen("Tilda Probe")
    _loeschen(name="Tilda Probe", bestaetigt=True)
    _loeschen(name="Tilda Probe", bestaetigt=True)
    assert "Tilda Probe" in _profile()


def test_alte_rueckfrage_verfaellt():
    _setzen("Tilda Probe")
    _loeschen(name="Tilda Probe")
    wz.neue_nachricht()
    wz.neue_nachricht()
    _loeschen(name="Tilda Probe", bestaetigt=True)
    assert "Tilda Probe" in _profile()


def test_ja_gilt_nur_fuer_das_gefragte_profil():
    _setzen("Tilda Probe")
    _setzen("Oskar Probe")
    _loeschen(name="Tilda Probe")
    wz.neue_nachricht()
    _loeschen(name="Oskar Probe", bestaetigt=True)
    assert set(_profile()) == {"Tilda Probe", "Oskar Probe"}


def test_rueckfrage_nennt_notizen_und_geburtstag_ohne_inhalt():
    _setzen("Tilda Probe", geburtstag="1990-01-02", notizen=[
        {"id": "a", "text": "Mag Probekuchen"}, {"id": "b", "text": "weg", "zurueckgenommen": True}])
    text = _loeschen(name="Tilda Probe").text
    assert "1 Notiz(en)" in text and "Geburtstag" in text
    assert "Probekuchen" not in text


def _gruppe():
    assert gq.antworten("Person_1001", "name", name="Tilda Probe")["ok"]


def _zugeordnet():
    gq._atomar_schreiben(gq.VORGABEN_DATEINAME, {"zugeordnet": [
        {"bild_id": "100", "index": 0, "name": "Tilda Probe", "kennung": "Person_1001"}]})


def _rahmen():
    gq._atomar_schreiben(gq.KORREKTUREN_DATEINAME, {"version": 1, "bilder": {"100": {"rahmen": {
        "0": {"bbox_norm": [0.1, 0.1, 0.2, 0.2], "quelle": "hand", "name": "Tilda Probe",
              "breite": 100, "hoehe": 100}}}}})


def _referenz():
    gesichter_service.KATALOG_DATEI.write_text(
        json.dumps({"personen": [{"name": "Tilda Probe"}]}), encoding="utf-8")


def _kontakt():
    _setzen("Tilda Probe", kontakt={"id": "7", "name": "Tilda Probe"})


@pytest.mark.parametrize("anlegen, grund", [
    (_gruppe, "Bildgruppen: 1"), (_zugeordnet, "zugeordnete Gesichter: 1"), (_rahmen, "zugeordnete Gesichter: 1"),
    (_referenz, "Referenzeinträge: 1"), (_kontakt, "Telefonbuch-Kontakt: 1")])
def test_profil_mit_inhalt_wird_abgelehnt(anlegen, grund):
    _setzen("Tilda Probe")
    anlegen()
    ergebnis = _loeschen(name="Tilda Probe")
    assert not ergebnis.ok and grund in ergebnis.text
    wz.neue_nachricht()
    assert not _loeschen(name="Tilda Probe", bestaetigt=True).ok
    assert "Tilda Probe" in _profile()


def test_unlesbare_zuordnung_loescht_nichts(basis):  # noqa: F811
    _setzen("Tilda Probe")
    with open(gq._schreibpfad(gq.VORGABEN_DATEINAME), "w", encoding="utf-8") as f:
        f.write("{kaputt")
    assert not gq.leeres_profil_loeschen("Tilda Probe", bestaetigt=True)["ok"]
    assert "Tilda Probe" in _profile()


def test_rueckgaengig_stellt_das_profil_wieder_her():
    _setzen("Tilda Probe", geburtstag="1990-01-02", notizen=[{"id": "a", "text": "Probe"}])
    _setzen("Oskar Probe", beziehung="Freund")
    vorher = _profile()
    assert gq.leeres_profil_loeschen("Tilda Probe", bestaetigt=True)["geloescht"]
    assert gq.rueckgaengig()["zurueckgenommen"]["art"] == "profil_geloescht"
    assert _profile() == vorher


def test_unbekannter_name_legt_nichts_still_an():
    _setzen("Matilda Probe")
    ergebnis = _aendern(name="Mathilda Probe", notiz="Testnotiz")
    assert not ergebnis.ok and "Matilda Probe" in ergebnis.text
    assert list(_profile()) == ["Matilda Probe"]
    assert not _aendern(name="Mathilda Probe", notiz="Testnotiz", neu_anlegen=True).ok   # gleicher Zug
    wz.neue_nachricht()
    assert _aendern(name="Mathilda Probe", notiz="Testnotiz", neu_anlegen=True).ok
    assert "Mathilda Probe" in _profile()


def test_bekannte_person_ohne_profil_braucht_keine_rueckfrage():
    _gruppe()
    assert _aendern(name="Tilda Probe", beziehung="Freundin").ok
    assert _profile()["Tilda Probe"]["beziehung"] == "Freundin"


@pytest.mark.parametrize("eingabe", ["tilda  probe", "Tílda Probe", "Tilda", "Tili", "Tilda Prohbe"])
def test_aehnliche_namen(eingabe):
    _setzen("Tilda Probe", spitznamen=["Tili"])
    _setzen("Konrad Muster")
    assert gq.aehnliche_personen(eingabe) == ["Tilda Probe"]


def test_chat_und_sprache_melden_jede_neue_nachricht(monkeypatch):
    """Ohne diese Meldung bliebe jede Rueckfrage fuer immer unbeantwortet."""
    import asyncio

    from app.services import voice_session, werkzeug_schleife
    from app.services.llm_service import LLMService

    class Gemeldet(Exception):
        pass

    def melden():
        raise Gemeldet
    monkeypatch.setattr(wz, "neue_nachricht", melden)
    monkeypatch.setattr(werkzeug_schleife, "laufe", lambda *a, **k: iter(()))
    with pytest.raises(Gemeldet):
        list(LLMService._chat_stream_mit_werkzeugen(object(), [{"role": "system", "content": ""}], None, "off", False))
    with pytest.raises(Gemeldet):
        asyncio.run(voice_session.FullDuplexVoicePipeline._stream_openrouter_sentences(object(), "Ja", 1))
