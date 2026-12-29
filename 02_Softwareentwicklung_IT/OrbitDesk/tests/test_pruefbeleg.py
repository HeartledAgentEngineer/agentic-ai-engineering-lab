"""#559: Übersprungene Prüfungen, Sammelprüfungen und fremde Workflows sind kein Beleg für das Projekt."""
from __future__ import annotations

import subprocess

import pytest

from orbitdesk import cli, leitwarte_daten as ld, pruefbeleg as pb, signale


def c(name, ergebnis="SUCCESS", workflow="OrbitDesk CI/CD", status="COMPLETED"):
    return dict(name=name, conclusion=ergebnis, status=status, workflowName=workflow)


SAMMEL = [c("Betroffen?"), c("OrbitDesk ok")]


@pytest.mark.parametrize("rollup, ci, art", [
    ([], "", "ohne"),
    ([c("Tests", "SKIPPED")], "", "uebersprungen"),
    ([c("Tests", "NEUTRAL")], "", "uebersprungen"),
    ([*SAMMEL, c("Tests", "SKIPPED")], "gruen", "uebersprungen"),
    (SAMMEL, "gruen", "ohne"),
    ([*SAMMEL, c("pytest", workflow="concertify")], "gruen", "ohne"),
    ([*SAMMEL, c("Tests", "FAILURE")], "rot", "rot"),
    ([*SAMMEL, c("Tests", "", status="IN_PROGRESS")], "laeuft", "laeuft"),
    ([*SAMMEL, c("Tests (orbi)"), c("Tests (web)"), c("Paket"), c("Create GitHub Release", "SKIPPED"), c("pytest", "SKIPPED", "concertify")], "gruen", "belegt"),
])
def test_nur_ausgefuehrte_tests_des_projekts_zaehlen(rollup, ci, art):
    assert ld.ci_zustand(rollup) == ci and pb.github(rollup, "orbitdesk")["art"] == art


def test_uebersprungen_allein_gibt_keine_landung_frei():
    p = ld.pr_eintrag(dict(number=1, headRefName="fix/orbitdesk-x-5", statusCheckRollup=[c("Tests", "SKIPPED")], mergeStateStatus="CLEAN"))
    stand = ld.landestand(p)
    assert not stand["frei"] and "keine Prüfung gefunden" in stand["stand"]


def test_unbeteiligte_projekte_blockieren_nicht_und_der_text_nennt_was_lief():
    p = ld.pr_eintrag(dict(number=1, headRefName="fix/orbitdesk-x-5", mergeStateStatus="CLEAN",
                           statusCheckRollup=[*SAMMEL, c("Tests (orbi)"), c("Tests (web)"), c("Paket"), c("pytest", "SKIPPED", "concertify")]))
    assert ld.landestand(p)["frei"] and p["beleg"]["text"] == "GitHub: bestanden Tests (orbi), Tests (web) und 1 weitere"
    assert pb.github([c("pytest", workflow="personal_ai_agent")], "personal-ai")["art"] == "belegt"
    assert pb.github(SAMMEL, "")["text"] == ""


def test_ein_anders_benannter_prueflauf_gehoert_zum_projekt():
    lauf = [c("ESLint + node:test", workflow="document_automation")]
    assert pb.github(lauf, "docauto")["art"] == pb.github(lauf, "document-automation")["art"] == "belegt"
    assert pb.github(lauf, "orbitdesk")["art"] == "ohne"


ALT, NEU = "abcdef1" + "0" * 33, "abcdef1" + "1" * 33      # gleiche ersten sieben Zeichen


def test_abnahme_am_geraet_gilt_nur_fuer_ihren_commit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(signale, "daten_ordner", lambda: tmp_path)
    p = dict(projekt="alpha", merge="bereit", beleg=dict(art="ohne", text="GitHub: keine"))
    assert pb.zeilen(p, ALT)[1] == "Abnahme am Gerät: nicht nachgewiesen"
    assert cli.main(["abnahme", "alpha", ALT, "tablet", "bestanden"]) == 0
    assert pb.zeilen(p, ALT)[1] == "Abnahme am Tablet: bestanden"
    assert all("veraltet" in pb.zeilen(p, anderer)[1] for anderer in (NEU, "abcdef1", ""))
    assert pb.lokal("beta", ALT, False) == "" and pb.zeilen(dict(p, merge="gelandet"), ALT)[-1] == "Merge: in main bestätigt"
    pb.eintragen("alpha", ALT, "handy", False)
    assert pb.zeilen(p, ALT)[1] == "Abnahme am Handy: nicht bestanden", "das jüngste Ergebnis zählt"
    for falsch in (["abnahme", "alpha", "kein commit", "tablet", "bestanden"], ["abnahme", "alpha", ALT, "Omas Tablet", "bestanden"]):
        assert cli.main(falsch) == 2
    assert "Omas" not in (tmp_path / "abnahmen.json").read_text(encoding="utf-8")


def test_eine_kurzform_wird_nachgeschlagen_und_nie_geraten(tmp_path, monkeypatch):
    monkeypatch.setattr(signale, "daten_ordner", lambda: tmp_path)
    monkeypatch.setattr(ld, "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(ld, "_ausfuehren", lambda befehl, _wo: NEU + "\n" if "abcdef1^{commit}" in befehl else (_ for _ in ()).throw(
        subprocess.CalledProcessError(1, befehl)))
    assert cli.main(["abnahme", "alpha", "abcdef1", "pc", "bestanden"]) == 0 and pb._lesen()[-1]["commit"] == NEU
    assert cli.main(["abnahme", "alpha", "1234567", "pc", "bestanden"]) == 2 and len(pb._lesen()) == 1


def _lauf(ergebnis, start, name="Abnahme-Waechter ok", workflow="Abnahme-Waechter", status="COMPLETED"):
    return dict(c(name, ergebnis, workflow, status), startedAt=start)


FRUEHER, SPAETER = "2026-12-29T05:36:22Z", "2026-12-29T05:36:59Z"


@pytest.mark.parametrize("laeufe, ci", [
    ([_lauf("FAILURE", FRUEHER), _lauf("SUCCESS", SPAETER)], "gruen"),
    ([_lauf("SUCCESS", SPAETER), _lauf("CANCELLED", FRUEHER)], "gruen"),      # die Reihenfolge der Liste zählt nicht
    ([_lauf("SUCCESS", FRUEHER), _lauf("FAILURE", SPAETER)], "rot"),
    ([_lauf("CANCELLED", FRUEHER)], "rot"),                              # ohne Nachfolger bleibt es rot
    ([_lauf("FAILURE", FRUEHER), _lauf("", "", status="QUEUED")], "laeuft"),
    ([_lauf("SUCCESS", FRUEHER), _lauf("", "0001-01-01T00:00:00Z", status="QUEUED")], "laeuft"),
    ([_lauf("SUCCESS", FRUEHER), _lauf("FAILURE", FRUEHER)], "rot"),
    ([_lauf("FAILURE", FRUEHER, "Tests", "typeFREE"), _lauf("SUCCESS", SPAETER, "Tests", "readFREE")], "rot"),      # gleicher Name, andere Prüfung
    ([dict(status="COMPLETED", conclusion="FAILURE"), dict(status="COMPLETED", conclusion="SUCCESS")], "rot"),
    ([_lauf("FAILURE", None), _lauf("SUCCESS", SPAETER)], "rot"),      # ohne Startzeit ist nicht belegt, dass er überholt ist
    ([_lauf("SUCCESS", SPAETER), _lauf("FAILURE", "0001-01-01T00:00:00Z")], "rot"),
    ([_lauf("SUCCESS", None), _lauf("FAILURE", FRUEHER)], "rot"),
])
def test_je_pruefung_zaehlt_nur_der_juengste_lauf(laeufe, ci):
    assert ld.ci_zustand(laeufe) == ci and bool(ld.rote_pruefungen(laeufe)) == (ci == "rot")


def test_ueberholter_lauf_haelt_die_landung_nicht_auf():
    alt, neu = _lauf("FAILURE", FRUEHER, "Tests", "OrbitDesk CI/CD"), _lauf("SUCCESS", SPAETER, "Tests", "OrbitDesk CI/CD")
    p = ld.pr_eintrag(dict(number=1, headRefName="fix/orbitdesk-x-5", mergeStateStatus="CLEAN", statusCheckRollup=[alt, neu]))
    assert ld.landestand(p)["frei"] and p["beleg"]["art"] == "belegt" and pb.juengste(None) == [] and pb.juengste(["x"]) == []
