"""#857: Worauf sich „das“ bezieht, und Ergänzen statt einer zweiten Aufgabe. Erfundene Gespräche über mehrere Projekte."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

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


# --- Platz in der Warteschlange ----------------------------------------------------------------------------------

@pytest.mark.parametrize("satz, erwartet", [
    ("Neues Issue für OrbitDesk, dringend: Der Anruf bricht ab.", True), ("Bitte priorisieren, der Anruf bricht ab.", True),
    ("Setz es ganz nach oben in der Warteschlange.", True), ("Das hat höchste Priorität.", True), ("Bitte so schnell wie möglich.", True),
    ("Das ist nicht dringend.", False), ("Das eilt nicht.", False), ("Das eilt überhaupt nicht.", False), ("Es eilt, warte nicht.", True), ("Das hat keine hohe Priorität.", False), ("Es ist nicht wichtig, aber dringend.", True),
    ("Der Knopf soll nach oben.", False), ("Die Seite lädt nicht schnell genug.", False), ("", False)])
def test_eilig_ist_nur_was_der_nutzer_so_nennt(satz, erwartet):
    assert ob.eilig(satz) is erwartet


def test_nach_vorn_stellt_die_neue_aufgabe_vor_alle_anderen(tmp_path):
    from orbitdesk import issue_reihenfolge as ir
    datei = tmp_path / "folge.sqlite"
    board = {"issues": [{"nummer": n, "titel": f"X v0.0.{n}: a", "labels": ["projekt:orbitdesk"]} for n in (1, 2, 3, 9)]}
    assert ir.nach_vorn("orbitdesk", 9, datei) and ir.lesen(board, datei)["orbitdesk"] == [9, 1, 2, 3]
    ir.verschieben(board, 2, 1, datei)
    assert ir.nach_vorn("orbitdesk", 3, datei) and ir.lesen(board, datei)["orbitdesk"] == [3, 9, 2, 1]
    assert ir.nach_vorn("orbitdesk", 77, datei)      # das Board kennt 77 noch nicht, trotzdem übersteht ihr Platz ein Umordnen
    ir.verschieben(board, 1, 3, datei)
    neu = {"issues": [*board["issues"], {"nummer": 77, "titel": "X: a", "labels": ["projekt:orbitdesk"]}]}
    assert ir.lesen(neu, datei)["orbitdesk"] == [77, 1, 3, 9, 2]
    ir.verschieben(neu, 77, None, datei)
    assert ir.lesen(neu, datei)["orbitdesk"] == [1, 3, 9, 2, 77]
    ir.verschieben(board, 3, 1, datei)
    with closing(sqlite3.connect(datei)) as db, db:
        db.execute("CREATE TABLE folgestart (projekt TEXT, phase TEXT)")
        db.execute("INSERT INTO folgestart VALUES ('orbitdesk', 'versand')")
    assert not ir.nach_vorn("orbitdesk", 2, datei) and ir.lesen(board, datei)["orbitdesk"] == [3, 1, 9, 2]


def test_bei_mehreren_wuenschen_raet_orbi_nicht_welcher_draengt(gh):
    from orbitdesk import orbi_planer
    roh = [{"werkzeug": "aufgabe_anlegen", "args": {"thema": "orbitdesk", "titel": t}} for t in ("Anruf bricht ab", "Farbe ändern")]
    satz = "Der Anruf bricht ab, das ist dringend. Die Farbe kann warten."
    beide, einer = (orbi_planer.validieren(r, ["orbitdesk"], satz, nebenher=True) for r in (roh, roh[:1]))
    assert ["platz" in s.args for s in beide.schritte] == [False, False] and einer.schritte[0].args["platz"] == "vorn"


@pytest.mark.parametrize("a, rueck, satz", [({}, None, "gleich in der Warteschlange"), ({"platz": "vorn"}, True, "ganz vorn"), ({"platz": "vorn"}, False, "schon vergeben"), ({"platz": "vorn"}, OSError(), "ging nicht")])
def test_der_satz_nennt_den_wirklichen_platz(monkeypatch, a, rueck, satz):
    from orbitdesk import issue_reihenfolge as ir, orbi_planer

    def vorn(projekt, nummer):
        assert (projekt, nummer) == ("orbitdesk", 7) and rueck is not None
        if isinstance(rueck, Exception):
            raise rueck
        return rueck
    monkeypatch.setattr(ir, "nach_vorn", vorn)
    assert satz in orbi_planer.nach_vorn({"thema": "orbitdesk", **a}, 7)


@pytest.mark.parametrize("satz, anzahl, bleiben", [
    ("Ohne das zweite", 3, [0, 2]), ("Ja, aber ohne das zweite.", 2, [0]), ("Nur das erste", 3, [0]), ("Leg nur das erste und das dritte an", 3, [0, 2]),
    ("Nein, das letzte nicht", 3, [0, 1]), ("Ohne Nummer 2", 2, [0]), ("Ohne Nummer zwei", 2, [0]), ("Lass das erste weg", 2, [1]),
    ("Streich Nummer 1 und 3", 3, [1]), ("Nur das erste", 1, None), ("Ohne das vierte", 3, None), ("Ohne das erste und das zweite", 2, None),
    ("Nicht nur das erste", 3, None), ("Nein, nicht nur das erste", 3, None), ("Ohne nur das erste", 3, None), ("Lass das erste", 2, None),
    ("Nicht das erste weg", 2, None), ("Das erste nicht weglassen", 2, None), ("Nicht das zweite", 2, [0]),
    ("ja", 2, None), ("Nur zwei Farben bitte", 2, None), ("Ohne das zweite Fenster geht es nicht", 2, None), ("Das zweite soll nach typeFREE", 2, None),
])
def test_einzelne_wuensche_streichen(satz, anzahl, bleiben):      # 857
    from orbitdesk import orbi_bezug
    assert orbi_bezug.auswahl(satz, anzahl) == bleiben and (bleiben is None or orbi_bezug.ist_auswahl(satz))


@pytest.mark.parametrize("satz, ja", [
    ("Ohne Nummer 2", True), ("Nicht nur das erste", True), ("Lass das erste", True), ("Das erste nicht weglassen", True), ("Nur das erste und das dritte", True),
    ("ja", False), ("Das erste", False), ("Nur zwei Farben bitte", False), ("Das zweite soll nach typeFREE", False), ("Ohne das zweite Fenster geht es nicht", False),
    ("Nicht nur " * 400, False),
])
def test_auswahlsatz_erkennen(satz, ja):      # 857
    from orbitdesk import orbi_bezug
    assert orbi_bezug.ist_auswahl(satz) is ja
