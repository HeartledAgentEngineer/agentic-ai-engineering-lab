"""#868: Die Prüfungen auf GitHub Schritt für Schritt, ohne Sammelprüfungen und ohne fremde Projekte."""
from __future__ import annotations

from orbitdesk import leitwarte_technik as lt, leitwarte_ui, pruefbeleg as pb

A, B = "2026-12-29T05:36:00Z", "2026-12-29T05:38:06Z"


def c(name, ergebnis="SUCCESS", ablauf="OrbitDesk CI/CD", status="COMPLETED", von=A, bis=B):
    return dict(name=name, conclusion=ergebnis, status=status, workflowName=ablauf, startedAt=von, completedAt=bis, detailsUrl="x")


def _schritte(rollup):
    return pb.schritte(rollup, lambda u: "link:" + str(u))


def test_nur_was_wirklich_laeuft_mit_dauer_und_alltagsnamen():
    s = _schritte([c("Betroffen?"), c("Tests (uebersicht_github, Windows, Python 3.12)"), c("Web unter Linux", "", status="IN_PROGRESS", bis="0001-01-01T00:00:00Z"),
                   c("OrbitDesk ok", "", status="QUEUED"), c("Create GitHub Release", "SKIPPED"), c("PII-Schranke ok", ablauf="pii-schranke"),
                   c("Betroffen?", ablauf="concertify"), c("pytest", "SKIPPED", "concertify"), c("concertify ok", ablauf="concertify")])
    assert [(z["name"], z["stand"], z["dauer"]) for z in s["liste"]] == [("Tests: uebersicht und github", "gut", 126), ("Web unter Linux", "laeuft", None), ("Datenschutz", "gut", 126)]
    assert s["fertig"] == 2 and s["unnoetig"] == 1 and s["liste"][0]["link"] == "link:x"


def test_neuer_versuch_ersetzt_den_abgebrochenen():
    s = _schritte([c("Skript-Tests (.github/scripts)", "CANCELLED", "W"), c("W ok", "FAILURE", "W"),
                   c("Skript-Tests (.github/scripts)", "", "W", "QUEUED", von=B), c("W ok", "", "W", "QUEUED", von=B)])
    assert [(z["name"], z["stand"], z["versuch"]) for z in s["liste"]] == [("Hilfsskripte", "wartet", 2)]


def test_rote_sammelpruefung_steht_nur_allein_da():
    assert [z["name"] for z in _schritte([c("Tests", "FAILURE"), c("OrbitDesk ok", "FAILURE")])["liste"]] == ["Tests"]
    assert [(z["name"], z["stand"]) for z in _schritte([c("Tests"), c("OrbitDesk ok", "FAILURE")])["liste"]] == [("Tests", "gut"), ("OrbitDesk ok", "rot")]
    assert _schritte(None) == _schritte([]) == dict(liste=[], fertig=0, unnoetig=0) and "pruefungen" in lt.PR


def test_karte_und_shuttle_zeigen_dieselben_schritte():
    js = leitwarte_ui.render_js()
    assert "pruefDetail(inh, daten.pr)" in js and "s.pr.pruefungen.liste" in js


def test_shuttle_pruefbalken_berechnet_anteile_statt_einzelpunkten():
    import json
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node fehlt")
    js = leitwarte_ui.render_js()
    assert "pruefBalkenTeile(schritte)" in js and "je Prüfung ein Punkt" not in js
    fn = js[js.index("  function pruefBalkenTeile("):js.index("  function shuttleZeichnen(")]
    probe = """
    const leer = pruefBalkenTeile([]);
    const mix = pruefBalkenTeile([
      {stand: 'gut'}, {stand: 'gut'}, {stand: 'rot'}, {stand: 'laeuft'}, {stand: 'wartet'}
    ]);
    console.log(JSON.stringify({leer, mix}));
    """
    r = subprocess.run([node, "-"], input=fn + probe, capture_output=True, encoding="utf-8", timeout=15)
    assert r.returncode == 0, r.stderr
    aus = json.loads(r.stdout)
    assert aus["leer"] == {"gut": 0, "rot": 0, "laeuft": 0, "wartet": 0}
    assert aus["mix"] == {"gut": 0.4, "rot": 0.2, "laeuft": 0.2, "wartet": 0.2}
