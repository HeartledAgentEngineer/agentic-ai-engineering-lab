"""#649: Alle offenen Fragen an einer Stelle. Eine Antwort geht genau einmal an den richtigen Chat."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest

from orbitdesk import folgestart as fs, geparkt as gp, issue_aktionen, issue_reihenfolge as ir, orbi_anstoss as oa, orbi_fragen as of, orbi_planer, orbi_sitzung, orbi_ueberblick, sprach_agent


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(of.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    w = SimpleNamespace(gesendet=[], ok=True, ziel=("codex", "chat-1"))
    monkeypatch.setattr(of.fd, "_bindung", lambda *a, **k: w.ziel)
    monkeypatch.setattr(of.fd, "_chat", lambda p: p)
    monkeypatch.setattr(of.ld, "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(of.chat_nachricht, "senden", lambda h, s, t, text, **k: w.gesendet.append((h, s, t, text)) or SimpleNamespace(ok=w.ok))
    jetzt = time.time()
    w.frage = lambda p, nr, text, alter=0: oa._merken(dict(projekt=p, issue=nr, beleg="b", stand="s", frage=text, antwort="", zeit=jetzt - alter,
                                                         phase="nutzer", zahl=0, gesamt=0))
    w.frage("alpha", 7, "Soll ich die Daten löschen?", 60)
    gp._merken(dict(projekt="beta", issue=9, branch="feat/beta-x-9", frage="Darf es online gehen?", antwort="", phase="geparkt", zeit=jetzt - 600))
    w.frage("geheim", 3, "Persönliches")
    return w


def test_liste_nennt_alle_fragen_aelteste_zuerst_ohne_sensible(welt):
    assert [(f["projekt"], f["issue"], f["art"]) for f in of.liste()] == [("beta", 9, "geparkt"), ("alpha", 7, "chat")]
    text = of.text()
    assert text.startswith("2 Fragen") and text.index("online") < text.index("löschen") and "geheim" not in text


def test_antwort_geht_genau_einmal_an_den_richtigen_chat(welt):
    frage = of.finden("alpha")
    assert "alpha" in of.antworten(frage, "Nein, behalten.")
    with pytest.raises(of.Abgelehnt, match="nicht mehr offen"):      # zweites Gerät oder Doppeltipp
        of.antworten(frage, "Nein, behalten.")
    assert len(welt.gesendet) == 1 and welt.gesendet[0][:3] == ("codex", "chat-1", "alpha") and "Nein, behalten." in welt.gesendet[0][3]
    assert [f["projekt"] for f in of.liste()] == ["beta"]


def test_geparkte_aufgabe_nimmt_den_rueckholweg(welt):
    of.antworten(of.finden("beta"), of.ERLEDIGT)
    assert not welt.gesendet and gp.offene("beta")[9]["phase"] == "beantwortet"


def test_auch_bei_geparkten_zaehlt_nur_die_gelesene_frage(welt):
    with pytest.raises(issue_aktionen.AktionsFehler, match="etwas anderes"):
        issue_aktionen.ausfuehren("antwort", 9, wert="Ja", frage="Alte Frage?")
    assert gp.offene("beta")[9]["phase"] == "geparkt" and not gp.offene("beta")[9]["antwort"]


def test_unbeantwortete_frage_bleibt_auch_nach_tagen_stehen(welt):
    welt.frage("alpha", 7, "Soll ich die Daten löschen?", 3 * 86400)
    assert [f["projekt"] for f in of.liste()] == ["alpha", "beta"]


def test_abgelehnte_zustellung_laesst_die_frage_offen(welt, monkeypatch):
    welt.ok = False
    with pytest.raises(of.Abgelehnt, match="bleibt offen"):
        of.antworten(of.finden("alpha"), "Ja")
    assert "alpha" in [f["projekt"] for f in of.liste()]
    monkeypatch.setattr(of.fd, "_bindung", lambda *a, **k: (_ for _ in ()).throw(fs.Warten("Projekt wechselt gerade")))
    with pytest.raises(of.Abgelehnt, match="wechselt"):
        of.antworten(of.finden("alpha"), "Ja")
    assert len(welt.gesendet) == 1


def test_neue_frage_waehrenddessen_bekommt_nicht_die_alte_antwort(welt):
    alt = of.finden("alpha")
    welt.frage("alpha", 7, "Welche Farbe?")
    with pytest.raises(of.Abgelehnt):
        of.antworten(alt, "Ja")
    assert not welt.gesendet


def test_mehrere_fragen_werden_nie_geraten(welt):
    with pytest.raises(of.Abgelehnt, match="Welche meinst du"):
        of.finden()


def test_orbi_liest_vor_und_fragt_vor_dem_senden(welt):
    for satz in ("Was brauchen die Chats von mir?", "Welche Fragen sind offen?", "Wer wartet auf mich?"):
        assert orbi_ueberblick.frage(satz, ["alpha", "beta"]) == ("fragen", None), satz
    plan = orbi_planer.validieren([{"werkzeug": "frage_beantworten", "args": {"projekt": "alpha", "text": "Nein"}}], ["alpha"], "Antworte alpha: nein")
    assert isinstance(plan, orbi_planer.Plan) and not plan.nur_lesend and "löschen" in plan.vorlesen() and "Nein" in plan.vorlesen()
    assert not welt.gesendet
    schritt = plan.schritte[0]
    welt.frage("alpha", 7, "Welche Farbe?")      # zwischen Vorlesen und Ja kam eine neue Frage
    assert not orbi_planer.WERKZEUGE[schritt.werkzeug].ausfuehren(schritt.args).ok and not welt.gesendet


def test_fragetext_geht_nie_an_ein_bezahltes_modell(welt, monkeypatch):
    gesehen = []
    antwort = json.dumps({"art": "plan", "schritte": [{"werkzeug": "frage_beantworten", "args": {"projekt": "alpha", "text": "Nein"}}]})
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(orbi_sitzung, "modell_aufruf", lambda n, *a, **k: gesehen.append(json.dumps(n, ensure_ascii=False)) or antwort)
    s = orbi_sitzung.Sitzung()
    monkeypatch.setattr(s, "_themen", lambda: ["alpha", "beta"])
    saetze = []
    s.antworten("Setze alpha und beantworte die Frage mit nein", saetze.append)
    assert s.ausstehend and s.ausstehend[0].aus_chat and all(isinstance(x, sprach_agent.NurLokal) for x in saetze)
    s.antworten("Schreib lieber ja", saetze.append)      # Änderung am Plan
    assert s.ausstehend is None and not welt.gesendet
    s.antworten("Setze alpha auf codex", saetze.append)
    assert gesehen and not any("löschen" in n for n in gesehen)


def test_gleicher_schritt_wird_nur_einmal_geplant(welt):
    doppelt = [{"werkzeug": "aufgabe_ergaenzen", "args": {"nummer": "7", "text": "Auch beim Start."}}] * 2
    assert len(orbi_planer.validieren(doppelt, ["alpha"], "").schritte) == 1


def test_knopf_in_der_liste_benutzt_denselben_weg(welt):
    with pytest.raises(issue_aktionen.AktionsFehler, match="etwas anderes"):
        issue_aktionen.ausfuehren("antwort", 7, wert="Ja", frage="Alte Frage?")
    assert issue_aktionen.ausfuehren("antwort", 7, wert="Ja, löschen", frage="Soll ich die Daten löschen?")["ok"]
    assert issue_aktionen.ausfuehren("antwort", 9, wert="Ja")["ok"]
    assert len(welt.gesendet) == 1 and not of.liste()
    with pytest.raises(issue_aktionen.AktionsFehler):
        issue_aktionen.ausfuehren("antwort", 7, wert="Noch mal")


def test_parkantwort_nur_einmal_an_die_gewaehlte_offene_frage(welt):
    f = of.finden("beta", 9)
    gp._merken(dict(projekt="beta", issue=10, branch="feat/beta-y-10", frage=f["frage"],
                    antwort="", phase="geparkt", zeit=f["zeit"]))

    def senden(**aenderung):
        ziel = {"projekt": f["projekt"], "zeit": f["zeit"], **aenderung}
        return issue_aktionen.ausfuehren("parkantwort", 9, wert="Ja", frage=f["frage"], ziel=ziel)

    for falsch in ({"projekt": "alpha"}, {"zeit": f["zeit"] - 1}):
        with pytest.raises(issue_aktionen.AktionsFehler):
            senden(**falsch)
    assert senden()["ok"]
    with pytest.raises(issue_aktionen.AktionsFehler):
        senden()
    assert gp.status()["9"]["antwort"] == "Ja" and gp.status()["10"]["antwort"] == ""
    assert welt.gesendet == []


def test_parkantwort_veraltete_auswahl_antwortet_nie_einem_anderen_chat(welt):
    f = of.finden("beta", 9)
    welt.frage("beta", 9, f["frage"])
    with pytest.raises(issue_aktionen.AktionsFehler):
        issue_aktionen.ausfuehren("parkantwort", 9, wert="Ja", frage="Anderer Text", ziel=f)
    assert gp.status()["9"]["antwort"] == "" and welt.gesendet == []


def _chatantwort(f, text="Bitte prüfen"):
    return issue_aktionen.ausfuehren("chatantwort", f["issue"] or 0, frage=f["frage"], wert=text,
                                     ziel={k: f[k] for k in ("projekt", "zeit", "art")})


def test_antwort_ohne_issue_bleibt_bei_genau_einer_frage(welt):
    welt.frage("alpha", None, "Ist das fertig?")
    oa._offen_halten("alpha", "Welche Farbe?", 20)
    oa._offen_halten("alpha", "Welche Größe?", 30)
    offen = [f for f in of.einzelfragen() if f["projekt"] == "alpha"]
    assert [f["frage"] for f in offen] == ["Welche Farbe?", "Welche Größe?", "Ist das fertig?"]
    assert _chatantwort(offen[0], "Blau")["ok"]
    assert len(welt.gesendet) == 1 and "Welche Farbe?" in welt.gesendet[0][-1] and "Größe" not in welt.gesendet[0][-1]
    with pytest.raises(issue_aktionen.AktionsFehler):
        _chatantwort(offen[0])
    assert _chatantwort(offen[2], "Ja")["ok"]
    assert [f for f in of.einzelfragen() if f["projekt"] == "alpha"] == [offen[1]]


def test_chatantwort_nicht_an_veraltete_oder_fremde_frage(welt):
    welt.frage("alpha", None, "Weiter?", 100)
    f = next(z for z in of.einzelfragen() if z["projekt"] == "alpha")
    welt.frage("alpha", None, "Weiter?")
    for ziel in [f, dict(f, projekt="geheim"), dict(f, issue=7), dict(f, art="geparkt"), dict(f, frage="Andere Frage")]:
        with pytest.raises(issue_aktionen.AktionsFehler):
            _chatantwort(ziel)
    assert not welt.gesendet and all(z["projekt"] != "geheim" for z in of.einzelfragen())


def test_chatantwort_bei_ablehnung_bleibt_genau_diese_frage_offen(welt):
    oa._offen_halten("beta", "Weiter?", 30)
    f = next(z for z in of.einzelfragen() if z["frage"] == "Weiter?")
    welt.ok = False
    with pytest.raises(issue_aktionen.AktionsFehler):
        _chatantwort(f)
    assert f in of.einzelfragen()
    welt.ok = True
    assert _chatantwort(f)["ok"]
    assert f not in of.einzelfragen()
