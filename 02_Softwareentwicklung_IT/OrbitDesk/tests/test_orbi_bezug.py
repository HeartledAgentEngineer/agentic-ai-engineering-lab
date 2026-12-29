"""#857: Worauf sich „das“ bezieht, und Ergänzen statt einer zweiten Aufgabe. Erfundene Gespräche über mehrere Projekte."""
from __future__ import annotations

import json

import pytest

from orbitdesk import issue_anlegen as ia, leitwarte_orbi as lo, orbi_bezug as ob, orbi_sitzung as os_
from test_orbi_issue_tempo import SATZ, _frage, gh  # noqa: F401 - gemeinsames erfundenes GitHub

BOARD = {"issues": [
    {"nummer": 11, "titel": "OrbitDesk v1.0.1: Schrift größer", "labels": ["projekt:orbitdesk"]},
    {"nummer": 12, "titel": "OrbitDesk v1.0.2: Neue Farben", "labels": ["projekt:orbitdesk"]},
    {"nummer": 21, "titel": "Concertify v2.0.0: Karte der Konzerte", "labels": ["projekt:concertify"]},
    {"nummer": 31, "titel": "Geheim v1: darf nie vorkommen", "labels": ["projekt:personal-ai-agent"]},
    {"nummer": 41, "titel": "Ohne Projekt", "labels": []}]}
NAMEN = ["orbitdesk", "concertify", "typefree", "personal-ai-agent"]


@pytest.fixture(autouse=True)
def sensibel(monkeypatch):
    monkeypatch.setattr(ob.chat_inspektor, "ist_sensibles_thema", lambda t: t == "personal-ai-agent")


def runde(frage, antwort="", **mehr):
    return {"aeusserung": frage, "antwort": antwort, **mehr}


def test_bezug_auf_das_zuletzt_genannte_projekt_und_die_aufgabe():
    t = ob.lesen("Mach das noch dazu", [runde("Was läuft bei Concertify?"), runde("Und Aufgabe 11 bei Orbit Desk?", "Aufgabe 11 wartet.")], NAMEN, BOARD)
    assert "neueste zuerst: orbitdesk, concertify." in t and "11 „Schrift größer“ (orbitdesk)" in t
    assert "Offene Aufgaben in orbitdesk: 12 Neue Farben; 11 Schrift größer." in t


def test_projektwechsel_mitten_im_gespraech():
    alt = [runde("Bei OrbitDesk ist die Schrift zu klein", "Vorschlag für orbitdesk")]
    assert "neueste zuerst: concertify, orbitdesk." in ob.lesen("Bei Concertify fehlt auch noch was", alt, NAMEN, BOARD)
    assert "neueste zuerst: concertify, orbitdesk." in ob.lesen("Erst OrbitDesk, dann Concertify", [], NAMEN, BOARD)


def test_nur_namen_und_nummern_nie_wortlaut_und_nichts_sensibles():
    alt = [runde("Was sagt der Chat zu #21?", "GEHEIMER CHATTEXT", nur_lokal=True), runde("Und bei Personal AI Agent, Aufgabe 31?", "x")]
    t = ob.lesen("Dazu noch was", alt, NAMEN, BOARD)
    assert "21 „Karte der Konzerte“ (concertify)" in t
    assert not any(w in t for w in ("GEHEIMER", "personal", "Geheim", "31", "Ohne Projekt"))


def test_ohne_bezug_kein_hinweis_und_lange_listen_werden_gekuerzt():
    assert ob.lesen("Hallo Orbi", [runde("Wie geht es dir?")], NAMEN, BOARD) == ""
    viele = {"issues": [{"nummer": n, "titel": f"OrbitDesk v1: Sache {n}", "labels": ["projekt:orbitdesk"]} for n in range(100, 150)]}
    t = ob.lesen("Bei OrbitDesk", [], NAMEN, viele)
    assert "149 Sache 149" in t and "Sache 109" not in t and "und 10 ältere" in t


def test_modell_bekommt_den_bezug_als_information(monkeypatch):
    s, gesehen = os_.Sitzung(), []
    s.verlauf.append(runde("Aufgabe 12?", "Die Farben.", nur_lokal=True, schritte=[]))
    monkeypatch.setattr(os_.issue_anlegen, "projekte", lambda: set(NAMEN))
    monkeypatch.setattr(s, "_themen", lambda: ["orbitdesk"])

    def modell(*a, **k):
        gesehen.append(json.dumps(a, default=str, ensure_ascii=False) + json.dumps(k, default=str, ensure_ascii=False))
        raise OSError
    monkeypatch.setattr(os_.orbi_brain, "aufrufen", modell)
    lauf = os_.neuer_lauf()
    lauf.board_fn = lambda: BOARD
    assert "12 „Neue Farben“" in s._bezug("Mach das heller", lauf)
    assert "12 „Neue Farben“" in s._nachrichten("Mach das heller", ["orbitdesk"], None, s._bezug("Mach das heller", lauf))[-2]["content"]
    lauf.board_fn = lambda: 1 / 0
    assert s._bezug("Mach das heller", lauf) == ""


@pytest.mark.parametrize("satz, nummer", [
    ("Ergänz es bei Aufgabe 11", 11), ("Nein, lieber ergänze das bei #11.", 11), ("Pack es zu Issue 11", 11), ("Häng das bitte an Aufgabe 11 an", 11),
    ("Füg es bei 11 hinzu", 11), ("Ja", None), ("Ergänz bei Aufgabe 11 noch, dass der Knopf blau ist", None), ("Starte Aufgabe 11", None),
    ("Ergänz es bei OrbitDesk", None)])
def test_ergaenzen_wird_nur_als_kurze_antwort_erkannt(satz, nummer):
    assert ob.ergaenzen_bei(satz) == nummer


def test_ein_klick_macht_aus_der_neuen_aufgabe_eine_ergaenzung(gh, monkeypatch):  # noqa: F811
    gh.issues.append({"number": 41, "title": "OrbitDesk v1.0.0: Schrift in der Leitwarte zu klein", "labels": [{"name": "projekt:orbitdesk"}]})
    ergaenzt = []
    monkeypatch.setattr(ia, "ergaenzen", lambda n, t, **k: ergaenzt.append((n, t)) or "Schrift")
    erste = _frage(SATZ)
    gh.alle()
    from orbitdesk import orbi_auftrag
    assert orbi_auftrag.stand(erste["nebenher"])["nummer"] == 41
    zweite = lo.frage("Ergänz es bei Aufgabe 41", erste["vorschlag"], board_fn=lambda: BOARD, nebenher=True)
    assert zweite["wartet"] and "41" in zweite["antwort"] and zweite["vorschlag"] != erste["vorschlag"] and not ergaenzt
    _frage("ja", zweite["vorschlag"])
    gh.alle()
    assert ergaenzt == [(41, "Die Schrift in der Leitwarte ist zu klein")] and not gh.erstellt


def test_alte_karte_aendert_keinen_neueren_vorschlag(gh):  # noqa: F811 - Befund von Codex
    erste = _frage(SATZ)
    zweite = _frage("Neues Issue für OrbitDesk: Der Hangar ist zu dunkel.", erste["vorschlag"])
    assert zweite["wartet"]
    antwort = _frage("Ergänz es bei Aufgabe 41", erste["vorschlag"])
    assert "gilt nicht mehr" in antwort["antwort"] and "Hangar" in os_._SITZUNG.ausstehend[0].schritte[0].args["titel"]


@pytest.mark.parametrize("aus_chat", [True, False])
def test_ergaenzung_behaelt_kriterien_und_schutz_des_chattexts(gh, aus_chat):  # noqa: F811 - Befunde von Codex
    from dataclasses import replace
    _frage(SATZ)
    s = os_._SITZUNG
    plan, seit, gesagt = s.ausstehend
    schritt = replace(plan.schritte[0], args={**plan.schritte[0].args, "fertig_wenn": "Schrift ist 16 Pixel groß"})
    s.ausstehend = (replace(plan, schritte=(schritt,), aus_chat=aus_chat), seit, gesagt)
    lauf = os_.neuer_lauf()
    s.antworten("Ergänz es bei Aufgabe 41", lambda _t: None, lauf=lauf)
    neu = s.ausstehend[0]
    assert neu.schritte[0].werkzeug == "aufgabe_ergaenzen" and neu.schritte[0].args["text"].endswith("Fertig, wenn: Schrift ist 16 Pixel groß")
    assert neu.aus_chat is aus_chat and bool(s.verlauf[-1].get("nur_lokal")) is aus_chat and lauf.chat_inhalt is aus_chat
    if aus_chat:
        assert "Schrift" not in s.verlauf[-1]["antwort"]


@pytest.mark.parametrize("titel, text, spur", [
    ("Schrift größer machen", "", "Schnell"), ("Nachricht an zwei Chats senden", "", "Voll"), ("Farbe der Knöpfe", "Danach startet der Agent neu.", "Voll"),
    ("Suche in der Liste", "", "Normal")])
def test_spur_ist_im_zweifel_die_strengere(titel, text, spur):
    assert ob.spur(titel, text) == spur and f"Vorgeschlagene Spur: {spur}." in ia._text(titel, text)
