"""#559: Übersprungene Prüfungen, Sammelprüfungen und fremde Workflows sind kein Beleg für das Projekt."""
from __future__ import annotations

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


def test_abnahme_am_geraet_gilt_nur_fuer_ihren_commit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(signale, "daten_ordner", lambda: tmp_path)
    p = dict(projekt="alpha", pr_commit="abcdef1", merge="bereit", beleg=dict(art="ohne", text="GitHub: keine"))
    assert pb.zeilen(p)[1] == "Abnahme am Gerät: nicht nachgewiesen"
    assert cli.main(["abnahme", "alpha", "abcdef1234", "tablet", "bestanden"]) == 0
    assert pb.zeilen(p)[1] == "Abnahme am Tablet: bestanden" and "veraltet" in pb.zeilen(dict(p, pr_commit="1234567"))[1]
    assert pb.lokal("beta", "abcdef1", False) == "" and pb.zeilen(dict(p, merge="gelandet"))[-1] == "Merge: in main bestätigt"
    pb.eintragen("alpha", "abcdef1234", "handy", False)
    assert pb.zeilen(p)[1] == "Abnahme am Handy: nicht bestanden", "das jüngste Ergebnis zählt"
    for falsch in (["abnahme", "alpha", "kein commit", "tablet", "bestanden"], ["abnahme", "alpha", "abcdef1", "Omas Tablet", "bestanden"]):
        assert cli.main(falsch) == 2
    assert "Omas" not in (tmp_path / "abnahmen.json").read_text(encoding="utf-8")
