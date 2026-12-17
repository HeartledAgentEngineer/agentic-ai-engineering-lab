"""Tests für vollständige Harness- und Modellauswahl (Master, Prüfer, Ausführer/Modell, v0.7.15)."""
from __future__ import annotations

import tkinter as tk
import pytest

from master_schalter import cli, kurz, modi, pruefer_wahl, rollen_anzeige
from master_schalter import uebersicht_modell as um
from master_schalter.uebersicht import Fenster
from master_schalter.uebersicht_tabelle import SPALTEN


THEMA = "engineering"


def test_pruefer_wahl_erlaubt_alle_harnesse_und_modellkennungen(umgebung, capsys):
    for wert in ("agy", "claude", "agy:gemini-4-neon-high", "codex:gpt-6-luna", "claude:opus"):
        assert pruefer_wahl.setzen(THEMA, wert) is True
        assert pruefer_wahl.wahl(THEMA) == wert

    # CLI pruefer-setzen + profil dürfen bei <provider>:<modell> keinen KeyError werfen
    assert cli.main(["pruefer-setzen", THEMA, "agy:gemini-4-argon-high"]) == 0
    out = capsys.readouterr().out
    assert "Antigravity · Gemini 4 Argon (High)" in out

    umgebung.marke_setzen("codex 2026-11-20T12:00:00+00:00 modus engineering")
    assert cli.main(["profil", THEMA]) == 0
    prof_out = capsys.readouterr().out
    assert "Prüfer Antigravity · Gemini 4 Argon (High)" in prof_out

    # Unzulässige Werte bleiben blockiert (inkl. Hermes mit fremdem Modell)
    for kaputt in ("gpt", "hermes:gpt-6-luna", "agy:", "agy:bad\nline"):
        with pytest.raises(pruefer_wahl.PrueferWahlFehler, match="Unbekannter Prüfer"):
            pruefer_wahl.setzen(THEMA, kaputt)


def test_rollen_anzeige_loest_agy_claude_und_modell_pruefer_auf():
    m, p, a = rollen_anzeige.aufloesen(
        modi.Profil("agy", "agy", "gemini-4-neon-high"),
        "1", "agy", "agy:gemini-4-argon-high", "protokoll", "agy",
    )
    assert "Antigravity" in m
    assert p == "Antigravity · Gemini 4 Argon (High) (gewählt) – gleiche Familie wie Master"
    assert a == "Antigravity · gemini-4-neon-high"
    assert rollen_anzeige.gleiche_familie("agy", "agy:gemini-4-argon-high", "protokoll") is True
    assert rollen_anzeige.gleiche_familie("codex", "agy:gemini-4-argon-high", "protokoll") is False


def test_modi_erlaubt_antigravity_modelle_und_lehnt_unbekannte_ab(umgebung):
    modi.worker_setzen(THEMA, "agy", repo=umgebung.repo)
    for modell_id in ("gemini-4-argon-high", "gemini-4-neon-xhigh", "gemini-4-hydrogen-high",
                      "claude-opus-5-5-high", "claude-sonnet-5-5-low", "gpt-oss-120b-medium",
                      "gemini-3.8-flash"):
        prof = modi.modell_setzen(THEMA, modell_id, repo=umgebung.repo)
        assert prof.worker == "agy" and prof.modell == modell_id

    with pytest.raises(modi.ModusFehler, match="Antigravity-Katalog"):
        modi.modell_setzen(THEMA, "unbekanntes-modell", repo=umgebung.repo)


def test_tabelle_zeigt_modell_spalte_und_aktiviert_speichern_knopf():
    spalten_keys = [k for k, _, _ in SPALTEN]
    assert "modell" in spalten_keys
    assert spalten_keys.index("modell") == spalten_keys.index("ausfuehrer") + 1

    try:
        root = tk.Tk()
    except tk.TclError as fehler:
        pytest.skip(f"keine Tk-Anzeige verfügbar: {str(fehler)[:100]}")
    root.withdraw()
    try:
        fenster = Fenster(root, starten=False)
        zeile = um.ThemaZeile(
            thema="orbitdesk", master="Antigravity", besitz="agy",
            pruefer="Codex · App-Standard", ausfuehrer="Antigravity · Standard",
            auto="Auto an", master_wert="agy", worker_wert="agy",
            pruefer_wert="automatisch", paar_aktiv=True, modell_wert=None,
            auto_zustand="wirksam",
        )
        snap = um.Uebersicht(
            zeit="16:00", lage="1", lage_text="Lage 1", automatik=True, schwelle=80,
            abos=(), themen=(zeile,), wartet=(), sitzungen=(), hinweise=(), repo=None,
            schreiben=True, schreib_hinweis="",
            kataloge=(um.KatalogAnsicht("codex", True, (("gpt-6-luna", "GPT-6-Luna"),)),),
            wechsel_themen=(), wechsel_pruefbar=True,
        )
        fenster.snapshot_anwenden(snap)
        root.update_idletasks()
        row = fenster.themen_tabelle.zeilen["orbitdesk"]
        # Modell-Spalte ist sichtbar gegriddet und entsperrt
        assert row.felder["modell"].grid_info() != {}
        assert str(row.felder["modell"]["state"]) == "readonly"
        assert "Gemini 4 Neon (High)" in tuple(row.felder["modell"]["values"])

        # Änderung an Prüfer aktiviert den Speichern-Knopf in der Zeile
        fenster._themenwert_aendern("orbitdesk", "pruefer", "agy:gemini-4-neon-high")
        assert row.aktion_knopf is not None
        assert row.aktion_knopf.cget("text") == "Speichern …"
        assert str(row.aktion_knopf.cget("state")) == "normal"
    finally:
        root.destroy()
