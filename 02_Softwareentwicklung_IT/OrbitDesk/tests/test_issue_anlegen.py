"""#392: Eine erzählte Idee wird erst nach „ja“ eine Aufgabe. Kein echtes GitHub, erfundene Daten."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from orbitdesk import issue_anlegen as ia, leitwarte_daten as ld, orbi_planer as op, sprach_agent

AEHNLICH = ia.aehnliche
REPO = Path(__file__).resolve().parents[3]
LABELS = [{"name": "projekt:orbitdesk"}, {"name": "projekt:typefree"}, {"name": "projektidee"}]
OFFEN = [{"number": 7, "title": "OrbitDesk v0.10.84: Alte Fenster"}, {"number": 9, "title": "OrbitDesk v0.10.9: Älteres"}, {"number": 5, "title": "ohne Muster"}]


@pytest.fixture(autouse=True)
def umfeld(monkeypatch):
    monkeypatch.setattr(ia.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(ia, "projekte", lambda: {"readfree"})
    monkeypatch.setattr(ia, "aehnliche", lambda *a, **k: None)


class Gh:
    def __init__(self, offen=OFFEN, labels=LABELS, antwort="https://github.com/a/b/issues/410\n"):
        self.offen, self.labels, self.antwort, self.erstellt = offen, labels, antwort, []

    def __call__(self, befehl, cwd):
        if befehl[1:3] == ["label", "list"]:
            return json.dumps(self.labels)
        if befehl[1:3] == ["issue", "list"]:
            return json.dumps(self.offen)
        assert befehl[1:3] == ["issue", "create"]
        self.erstellt.append(dict(zip(befehl[3::2], befehl[4::2])))
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return self.antwort


def _anlegen(gh, projekt="orbitdesk", titel="Shuttle leuchtet", text="Das Shuttle soll beim Landen leuchten.", pii=lambda *_: []):
    return ia.anlegen(projekt, titel, text, repo=Path("."), runner=gh, pii_fn=pii)


def test_anlegen_mit_naechster_version_label_und_kurzfassung():
    gh = Gh()
    assert _anlegen(gh) == (410, "OrbitDesk v0.10.85: Shuttle leuchtet")
    (neu,) = gh.erstellt
    assert neu["--label"] == "projekt:orbitdesk" and neu["--title"] == "OrbitDesk v0.10.85: Shuttle leuchtet"
    kurz = ld.kurzfassung(neu["--body"])
    assert kurz["worum"] == "Das Shuttle soll beim Landen leuchten." and len(kurz["plan"]) == 2


def test_neue_aufgabe_erscheint_beim_naechsten_abruf(monkeypatch):
    monkeypatch.setattr(ld, "_cache", {("r", "issue", "f", "open", "100"): (0.0, []), ("r", "pr", "f", "open", "60"): (0.0, [])})
    _anlegen(Gh())
    assert [k[1] for k in ld._cache] == ["pr"]


def test_ohne_bekannte_version_keine_erfundene():
    assert _anlegen(Gh(offen=[]))[1] == "orbitdesk: Shuttle leuchtet"


@pytest.mark.parametrize("gh, kw, grund", [
    (Gh(), dict(projekt="geheim"), "sensibel"), (Gh(), dict(titel="ab"), "Titel"), (Gh(), dict(titel="x" * 81), "Titel"),
    (Gh(), dict(text="x" * 601), "länger"), (Gh(labels=[]), {}, "Projekt-Label"), (Gh(labels=[*LABELS, {"name": "Projekt:OrbitDesk"}]), {}, "Projekt-Label"),
    (Gh(offen=[{"number": 3, "title": "OrbitDesk v0.1.0: shuttle LEUCHTET"}]), {}, "schon als Nummer 3"),
    (Gh(), dict(pii=lambda *_: ["Mobilnummer"]), "Persönliches \\(Mobilnummer\\)"),
])
def test_abgelehntes_wird_nie_angelegt(gh, kw, grund):
    with pytest.raises(ia.Abgelehnt, match=grund):
        _anlegen(gh, **kw)
    assert not gh.erstellt


def test_ohne_funktionierende_pruefung_wird_nichts_angelegt(tmp_path):
    gh = Gh()
    with pytest.raises(ia.Abgelehnt, match="läuft gerade nicht"):
        ia.anlegen("orbitdesk", "Shuttle leuchtet", repo=tmp_path, runner=gh)
    assert not gh.erstellt


@pytest.mark.parametrize("antwort, grund", [(subprocess.TimeoutExpired("gh", 20), "trotzdem da"), ("unklar", "keine Nummer")])
def test_unklares_ergebnis_wird_ehrlich_gesagt_und_nicht_wiederholt(antwort, grund):
    gh = Gh(antwort=antwort)
    with pytest.raises(ia.Abgelehnt, match=grund):
        _anlegen(gh)
    assert len(gh.erstellt) == 1


@pytest.mark.skipif(not (REPO / "werkzeuge" / "pii_schranke.py").is_file(), reason="Kopie ohne Repo-Wurzel")
def test_echte_schranke_findet_adresse_vor_dem_bereinigen_und_nennt_sie_nicht():
    adresse = "vorname.nachname" + "@" + "firma-xy.de"
    with pytest.raises(ia.Abgelehnt) as fehler:
        ia.entwurf("orbitdesk", "Rückmeldung einbauen", f"Bitte an {adresse} schicken.", repo=REPO)
    assert "E-Mail-Adresse" in str(fehler.value) and "firma-xy" not in str(fehler.value)
    assert ia.entwurf("orbitdesk", "Shuttle leuchtet", "Frag @irgendwen danach.", repo=REPO)["text"] == "Frag irgendwen danach."


# --- Orbi: Entwurf, Rückfrage, Ja ------------------------------------------------------------------------------

@pytest.fixture
def ohne_pii(monkeypatch):
    echt = ia.entwurf
    monkeypatch.setattr(ia, "entwurf", lambda *a, **k: echt(*a, **{**k, "repo": Path("."), "pii_fn": lambda *_: []}))
    monkeypatch.setattr(ia, "label_fehlt", lambda p: p == "ohne-label")


@pytest.mark.parametrize("satz, thema, titel", [
    ("Mir ist zu OrbitDesk etwas eingefallen: Das Shuttle soll leuchten. Am besten beim Landen.", "OrbitDesk", "Das Shuttle soll leuchten"),
    ("mir ist gerade zum Projekt nichts", None, None),
    ("Ich habe für typefree eine Idee, das Diktat soll schneller starten", "typefree", "das Diktat soll schneller starten"),
    ("Leg eine neue Aufgabe für orbitdesk an: Kosten je Woche zeigen", "orbitdesk", "Kosten je Woche zeigen"),
    ("neue Idee zu readfree: Kapitel überspringen", "readfree", "Kapitel überspringen"),
])
def test_idee_wird_auch_ohne_modell_erkannt(satz, thema, titel):
    roh = sprach_agent.einzelschritt_erkennen(satz)
    if thema is None:
        assert roh is None or roh["werkzeug"] != "aufgabe_anlegen"
        return
    assert roh["werkzeug"] == "aufgabe_anlegen" and roh["args"]["thema"] == thema and roh["args"]["titel"] == titel


def test_plan_liest_alles_vor_und_aendert_noch_nichts(ohne_pii, monkeypatch):
    monkeypatch.setattr(ia, "anlegen", lambda *_: pytest.fail("erst nach ja"))
    plan = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "OrbitDesk", "titel": "Shuttle leuchtet", "text": "Beim Landen."}}],
                         ["orbitdesk"], "")
    assert isinstance(plan, op.Plan) and not plan.nur_lesend
    vor = plan.vorlesen()
    assert all(t in vor for t in ("orbitdesk", "„Shuttle leuchtet“", "„Beim Landen.“", "öffentlich auf GitHub", "Passt das?"))


def test_nach_ja_nennt_orbi_nummer_und_version(ohne_pii, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(ia, "anlegen", lambda *a: aufrufe.append(a) or (410, "OrbitDesk v0.10.85: Shuttle leuchtet"))
    plan = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "orbitdesk", "titel": "Shuttle leuchtet"}}], ["orbitdesk"], "")
    erg = op.ausfuehren(plan)
    assert erg.ok and "Aufgabe 410" in erg.text() and "0.10.85" in erg.text() and aufrufe == [("orbitdesk", "Shuttle leuchtet", "")]


@pytest.mark.parametrize("args, frage", [
    ({"titel": "Shuttle leuchtet"}, "Zu welchem Projekt"), ({"thema": "orbitdesk"}, "Worum soll es"),
    ({"thema": "unbekannt", "titel": "Shuttle leuchtet"}, "kenne ich nicht"), ({"thema": "geheim", "titel": "Shuttle leuchtet"}, "sensibel"),
])
def test_unklares_und_sensibles_fuehrt_zur_rueckfrage(ohne_pii, args, frage):
    erg = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": args}], ["orbitdesk", "geheim"], "")
    assert isinstance(erg, op.Rueckfrage) and frage in erg.text


def _roh(**args):
    return [{"werkzeug": "aufgabe_anlegen", "args": {"thema": "orbitdesk", **args}}]


def test_pruefpunkte_werden_vorgelesen_und_als_kaestchen_angelegt(ohne_pii):
    plan = op.validieren(_roh(titel="Shuttle leuchtet", fertig_wenn="Licht an beim Landen; Aus nach dem Parken"), ["orbitdesk"], "")
    assert "Fertig ist sie, wenn: Licht an beim Landen; Aus nach dem Parken" in plan.vorlesen()
    gh = Gh()
    ia.anlegen("orbitdesk", "Shuttle leuchtet", "", repo=Path("."), runner=gh, pii_fn=lambda *_: [], kriterien=plan.schritte[0].args["fertig_wenn"])
    assert [p["text"] for p in ld.kurzfassung(gh.erstellt[0]["--body"])["plan"]] == ["Licht an beim Landen", "Aus nach dem Parken"]


def test_persoenliches_in_pruefpunkten_verhindert_das_anlegen():
    gh = Gh()
    with pytest.raises(ia.Abgelehnt):
        ia.anlegen("orbitdesk", "Shuttle leuchtet", "", repo=Path("."), runner=gh, pii_fn=lambda t, r: ["Mail"] if "Licht" in t else [], kriterien="Licht an")
    assert not gh.erstellt


def test_aehnliche_aufgabe_fuehrt_zur_frage_statt_zum_doppel(ohne_pii, monkeypatch):
    offen = [{"number": 7, "title": "OrbitDesk v0.10.84: Shuttle leuchtet beim Landen", "labels": [{"name": "projekt:orbitdesk"}]},
             {"number": 8, "title": "typeFREE: Shuttle leuchtet beim Landen", "labels": [{"name": "projekt:typefree"}]}]
    monkeypatch.setattr(ia, "aehnliche", lambda p, t: AEHNLICH(p, t, repo=Path("."), runner=Gh(offen=offen)))
    erg = op.validieren(_roh(titel="Leuchten vom Shuttle bei Landung"), ["orbitdesk"], "")
    assert isinstance(erg, op.Rueckfrage) and "Aufgabe 7" in erg.text
    assert isinstance(op.validieren(_roh(titel="Leuchten vom Shuttle bei Landung", trotzdem="ja"), ["orbitdesk"], ""), op.Plan)
    assert isinstance(op.validieren(_roh(titel="Kosten als Tabelle"), ["orbitdesk"], ""), op.Plan)


def test_ergaenzen_nur_bei_offener_aufgabe_ohne_persoenliches():
    befehle = []

    def gh(befehl, cwd):
        befehle.append(befehl)
        return json.dumps({"title": "T", "state": gh.stand, "labels": gh.labels})
    gh.stand, gh.labels = "OPEN", [{"name": "projekt:orbitdesk"}]
    assert ia.ergaenzen(7, "Auch beim Start.", repo=Path("."), runner=gh, pii_fn=lambda *_: []) == "T"
    assert befehle[-1][:4] == ["gh", "issue", "comment", "7"] and "Auch beim Start." in befehle[-1][-1]
    for stand, labels, funde in (("CLOSED", gh.labels, []), ("OPEN", [{"name": "projekt:geheim"}], []), ("OPEN", gh.labels, ["Mail"])):
        gh.stand, gh.labels = stand, labels
        with pytest.raises(ia.Abgelehnt):
            ia.ergaenzen(7, "Auch beim Start.", repo=Path("."), runner=gh, pii_fn=lambda *_: funde)
    assert sum(b[2] == "comment" for b in befehle) == 1


def test_projekt_ohne_chat_thema_ist_erlaubt(ohne_pii):
    plan = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "readfree", "titel": "Kapitel überspringen"}}], ["orbitdesk"], "")
    assert isinstance(plan, op.Plan) and plan.schritte[0].args["thema"] == "readfree"


def test_genanntes_projekt_schlaegt_das_thema_des_modells(ohne_pii, monkeypatch):
    """#771: Orbi nahm einen Chatnamen und merkte das fehlende Label erst nach dem Ja."""
    monkeypatch.setattr(ia, "projekte", lambda: {"concertify", "orbitdesk", "personal-ai-agent"})
    roh = [{"werkzeug": "aufgabe_anlegen", "args": {"thema": "portfolio-optimierung", "titel": "Doku ehrlich korrigieren"}},
           {"werkzeug": "auftrag_delegieren", "args": {"thema": "portfolio-optimierung", "nachricht": "Bitte bearbeiten."}}]
    themen = ["portfolio-optimierung", "orbitdesk", "concertify"]
    for jetzt, vorher in (("Neues Issue für Concertify bitte", ""), ("Ja passt und gleich starten", "Neues Issue für Concertify bitte")):
        plan = op.validieren(roh, themen, jetzt, vorher)
        assert [s.args["thema"] for s in plan.schritte] == ["concertify", "concertify"]
    assert "keinen eindeutigen Chat" in op.validieren(roh, themen[:2], "Neues Issue für Concertify").text
    assert op.validieren(roh[:1], themen, "Neues Issue bitte").schritte[0].args["thema"] == "workspace", "Chatname wird zum Projekt"
    assert ia.genannt("Concertify und OrbitDesk", ia.projekte()) == "" and ia.genannt("beim Personal AI Agent", ia.projekte()) == "personal-ai-agent"


def test_fehlendes_label_faellt_vor_dem_ja_auf(ohne_pii):
    erg = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "ohne-label", "titel": "Shuttle leuchtet"}}], ["ohne-label"], "")
    assert isinstance(erg, op.Rueckfrage) and "kein Projekt-Label" in erg.text


def test_label_muss_eindeutig_sein():
    def gh(befehl, cwd):
        return json.dumps([{"name": "projekt:orbitdesk"}, {"name": "projekt:doppelt"}, {"name": "projekt:Doppelt"}])
    assert [ia.label_fehlt(p, repo=Path("."), runner=gh) for p in ("orbitdesk", "doppelt", "fehlt")] == [False, True, True]
