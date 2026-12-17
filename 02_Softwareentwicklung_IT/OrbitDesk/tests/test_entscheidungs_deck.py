"""Tests für das Desktop Decision Deck (`entscheidungs_deck.py`, M3c)."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path

import pytest

from master_schalter import entscheidungen, entscheidungs_deck, uebersicht_stil as st


@pytest.fixture()
def tk_wurzel():
    try:
        wurzel = tk.Tk()
    except tk.TclError:
        pytest.skip("Kein Tk-Display verfügbar")
    wurzel.withdraw()
    st.anwenden(wurzel)
    yield wurzel
    try:
        wurzel.destroy()
    except tk.TclError:
        pass


@pytest.fixture()
def daten_pfad(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    ordner = tmp_path / "daten"
    ordner.mkdir()
    monkeypatch.setattr("master_schalter.signale.daten_ordner", lambda: ordner)
    return ordner / "entscheidungen.json"


def _karte_anlegen(pfad: Path, **overrides):
    daten = dict(
        thema="orbitdesk",
        was="Decision Deck in OrbitDesk einschalten?",
        warum="Alle Agenten-Fragen gebündelt an einem Ort.",
        unveraendert="Bestehende Tabs bleiben unverändert.",
        risiko="Gering",
        vorschlag="Ja, direkt aktivieren.",
        kategorie="vorschlag",
        kontext_ref="https://github.com/HeartledAgentEngineer/agentic-engineering-playground/issues/309",
        absender_werkzeug=None,
        pfad=pfad,
    )
    daten.update(overrides)
    return entscheidungen.einreichen(**daten)


def test_leerzustand_und_laden(tk_wurzel: tk.Tk, daten_pfad: Path) -> None:
    zaehler: list[int] = []
    panel = entscheidungs_deck.EntscheidungsDeckPanel(
        tk_wurzel,
        on_anzahl_geaendert=zaehler.append,
        zustellen_async=False,
        pfad=daten_pfad,
    )
    assert panel.anzahl_offen() == 0
    assert panel.aktuelle_karte() is None
    assert str(panel.ja_knopf["state"]) == "disabled"
    assert zaehler[-1] == 0

    _karte_anlegen(daten_pfad, was="Erste Karte")
    # Interne sensible Karte darf im Desktop-Deck NICHT auftauchen!
    _karte_anlegen(daten_pfad, thema="personal-ai-agent", absender_werkzeug="hermes", erlaube_sensibel=True)

    assert panel.aktualisieren() == 1
    assert panel.aktuelle_karte() is not None
    assert panel.aktuelle_karte().was == "Erste Karte"
    assert str(panel.ja_knopf["state"]) == "normal"
    assert zaehler[-1] == 1


def test_ja_nein_anders_spaeter_und_tastenkuerzel(tk_wurzel: tk.Tk, daten_pfad: Path) -> None:
    k1, _ = _karte_anlegen(daten_pfad, was="Karte 1")
    k2, _ = _karte_anlegen(daten_pfad, was="Karte 2")
    k3, _ = _karte_anlegen(daten_pfad, was="Karte 3")

    panel = entscheidungs_deck.EntscheidungsDeckPanel(
        tk_wurzel,
        feedback_abfragen=lambda _k: "Bitte kleiner schneiden.",
        zustellen_async=False,
        pfad=daten_pfad,
    )
    assert panel.aktuelle_karte().karte_id == k1.karte_id

    # Später [S] schiebt k1 nach hinten -> k2 ist dran, k1 bleibt offen
    assert panel.tastenkuerzel_verarbeiten("s") is True
    assert panel.anzahl_offen() == 3
    assert panel.aktuelle_karte().karte_id == k2.karte_id
    assert entscheidungen.finden(k1.karte_id, pfad=daten_pfad).status == "offen"

    # Ja [J] auf k2
    assert panel.tastenkuerzel_verarbeiten("J") is True
    assert entscheidungen.finden(k2.karte_id, pfad=daten_pfad).entscheidung == "ja"
    assert panel.aktuelle_karte().karte_id == k3.karte_id

    # Anders [A] auf k3
    assert panel.tastenkuerzel_verarbeiten("a") is True
    k3_neu = entscheidungen.finden(k3.karte_id, pfad=daten_pfad)
    assert k3_neu.entscheidung == "anders"
    assert k3_neu.feedback == "Bitte kleiner schneiden."

    # Nein [N] auf k1 -> Deck ist danach leer
    assert panel.aktuelle_karte().karte_id == k1.karte_id
    assert panel.tastenkuerzel_verarbeiten("n") is True
    assert entscheidungen.finden(k1.karte_id, pfad=daten_pfad).entscheidung == "nein"
    assert panel.anzahl_offen() == 0
    assert panel.aktuelle_karte() is None


def test_kontext_link_sicherheits_whitelist(tk_wurzel: tk.Tk, daten_pfad: Path) -> None:
    geoeffnet: list[str] = []
    # Unsicherer Link darf niemals klickbar sein
    _karte_anlegen(daten_pfad, was="Unsicher", kontext_ref="javascript:alert(1)")
    panel = entscheidungs_deck.EntscheidungsDeckPanel(
        tk_wurzel,
        link_oeffnen=geoeffnet.append,
        zustellen_async=False,
        pfad=daten_pfad,
    )
    panel._kontext_klick()
    assert geoeffnet == []
    assert panel.kontext_label.cget("cursor") == ""
    assert "Kontext: javascript:alert(1)" in panel.kontext_label.cget("text")

    # Nach Entscheidung folgt eine Karte mit gültigem GitHub-Link -> klickbar!
    sicher_url = "https://github.com/HeartledAgentEngineer/agentic-engineering-playground/pull/307"
    _karte_anlegen(daten_pfad, was="Sicher", kontext_ref=sicher_url)
    panel.entscheiden("ja")
    assert panel.kontext_label.cget("cursor") == "hand2"
    panel._kontext_klick()
    assert geoeffnet == [sicher_url]
