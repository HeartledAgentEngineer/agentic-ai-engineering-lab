"""#857: Orbi liest den Stand je Anfrage höchstens einmal frisch und wartet nur, wenn die Antwort ihn braucht."""
from __future__ import annotations

import pytest

from orbitdesk import orbi_durchgang, orbi_nachsehen, orbi_sitzung, orbi_stand, sprach_agent


def _quelle(gelesen, **board):
    def lesen(art):
        gelesen.append(art)
        return {"stand_alter_s": 1, "issues": [], "prs": [], "worktrees": [], **board}
    return orbi_stand.Quelle(lambda: lesen("frisch"), lambda: lesen("sofort"))


def _fragen(text, quelle, sitzung=None):
    lauf = orbi_sitzung.neuer_lauf()
    lauf.board_fn = quelle
    return (sitzung or orbi_sitzung.Sitzung()).antworten(text, lambda s: None, lauf=lauf), lauf


def test_ein_stand_je_anfrage_und_vor_dem_start_immer_neu():
    gelesen = []
    stand = orbi_stand.fuer(_quelle(gelesen))
    assert stand.sofort() is stand.sofort() and stand() is stand() and stand.sofort() is stand()
    assert gelesen == ["sofort", "frisch"] and orbi_stand.fuer(stand) is stand
    stand.quelle(), stand.quelle()
    assert gelesen[2:] == ["frisch", "frisch"]


def test_ohne_schnellen_weg_gilt_der_bisherige_und_ein_fehler_bleibt_nicht_haengen():
    werte = iter([OSError("weg"), {"n": 1}])

    def lesen():
        wert = next(werte)
        if isinstance(wert, Exception):
            raise wert
        return wert
    stand = orbi_stand.fuer(lesen)
    with pytest.raises(OSError):
        stand()
    assert stand.sofort() == {"n": 1} == stand()


def test_ein_wunsch_wartet_nicht_auf_github(monkeypatch):
    gelesen = []
    monkeypatch.setattr(orbi_nachsehen, "fragen", lambda *a, **k: {"art": "antwort", "text": "Verstanden.", "gelesen": [], "chat": False, "meta": {}})
    monkeypatch.setattr(orbi_sitzung.orbi_brain, "waehle_brain", lambda **k: type("W", (), {"provider": "claude", "profil": "claude", "modell": "m"})())
    _fragen("Die Karte ist mir zu klein und die Schrift dort auch", _quelle(gelesen))
    assert gelesen == ["sofort"]


def test_ja_ohne_plan_und_nein_lesen_keinen_stand(monkeypatch):
    gelesen, sitzung = [], orbi_sitzung.Sitzung()
    plan = orbi_sitzung.orbi_planer.Plan(())
    lauf = orbi_sitzung.neuer_lauf()
    sitzung._setze_ausstehend((plan, orbi_sitzung._uhr(), "x"), lauf)
    antwort, _ = _fragen("Nein", _quelle(gelesen), sitzung)
    assert "verworfen" in antwort and gelesen == []


def test_statusfrage_bekommt_weiter_den_frischen_stand():
    gelesen = []
    _, lauf = _fragen("Wer arbeitet gerade?", _quelle(gelesen))
    assert lauf.weg[0] == "lokal" and gelesen.count("frisch") == 1


@pytest.mark.parametrize("text, name", [("Gibt es Fehler?", "fehler"), ("Was ist neu?", "neuigkeiten"),
                                        ("Ich habe einen größeren Fehler gefunden. " + "Die letzte Nachricht wurde nicht vorgelesen und der Knopf fehlt. " * 4, "-")])
def test_ein_langer_bericht_ist_kein_kurzbefehl(text, name):
    assert sprach_agent.lesebefehl_name(text) == name and sprach_agent.ist_lokaler_lesebefehl(text) is (name != "-")


def test_gedanken_bleiben_auch_in_langem_text_lokal():
    text = "Ich habe hier noch einen Bericht. " * 8 + "Zeig mir dazu die Gedanken aus dem Chat."
    assert sprach_agent.lesebefehl_name(text) == "gedanken" and sprach_agent.ist_lokaler_lesebefehl(text)


def test_ein_laufender_durchgang_speichert_nur_mit_frischem_stand():
    gelesen, sitzung, boards = [], orbi_sitzung.Sitzung(), []

    class Durchgang:
        zeit, entwurf, stand = orbi_sitzung._uhr(), {"x": 1}, None

        def antwort(self, text, board, ja, nein):
            boards.append(board["art"])
            return "Gespeichert.", False
    sitzung.durchgang = Durchgang()

    def lesen(art):
        gelesen.append(art)
        return {"art": art, "stand_alter_s": 1, "issues": [], "prs": [], "worktrees": []}
    antwort, _ = _fragen("ja", orbi_stand.Quelle(lambda: lesen("frisch"), lambda: lesen("sofort")), sitzung)
    assert antwort == "Gespeichert." and boards == ["frisch"]


def test_ohne_frischen_stand_wird_keine_reihenfolge_gespeichert(monkeypatch):
    monkeypatch.setattr(orbi_durchgang.issue_reihenfolge, "verschieben", lambda *a: pytest.fail("darf nicht speichern"))
    durchgang = type("D", (), {"entwurf": {"liste": [1, 2], "vor": 2}, "punkt": {"projekt": "alpha", "nummer": 1}})()
    antwort = orbi_durchgang.Durchgang._sichern(durchgang, {"aktualisierung": "fehlgeschlagen"})
    assert "nichts gespeichert" in antwort and durchgang.entwurf["vor"] == 2
