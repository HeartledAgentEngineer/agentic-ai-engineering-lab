"""Tests: Mini-Gesichter aussortieren (Sebastians Wort 12.11.2026).

Synthetisch, erfundene Dateien in ``tmp_path``. Prüft: nur „klein UND unsicher"
wird entfernt, unlesbare/kaputte Zeilen bleiben immer, Trockenlauf ändert
nichts, Schreiben macht eine Sicherung, ``zurueckholen`` stellt wieder her.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from app.services import gesichter_nachpruefung as gn  # noqa: E402
from app.services import gruppen_quiz as gq  # noqa: E402


def _zeile(i, bbox=None, score=None, kennung="Person_0001"):
    z = {"bild_id": str(1000 + i), "index": 0, "kennung": kennung}
    if bbox is not None:
        z["bbox"] = bbox
    if score is not None:
        z["score"] = score
    return json.dumps(z)


@pytest.fixture
def basis(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gq._CACHE.clear()
    ordner = tmp_path / gq.UNTERORDNER
    ordner.mkdir()
    datei = ordner / gq.ZUORDNUNG_DATEINAME
    datei.write_text("\n".join([
        _zeile(1, bbox=[10, 20, 300, 400], score=0.9),        # groß + sicher -> bleibt
        _zeile(2, bbox=[1, 2, 30, 40], score=0.5),            # klein + unsicher -> WEG
        _zeile(3, bbox=[1, 2, 40, 30], score=0.95),           # klein, aber sicher -> bleibt
        _zeile(4, bbox=[1, 2, 300, 400], score=0.3),          # groß, aber unsicher -> bleibt
        _zeile(5, score=0.1),                                 # ohne bbox -> bleibt (nie anfassen)
        _zeile(6, bbox=[1, 2, 30, 40], score=0.65),           # klein + unsicher -> WEG
        "kaputte zeile ohne json",                            # bleibt
    ]) + "\n", encoding="utf-8")
    yield tmp_path
    gq._CACHE.clear()


def test_trockenlauf_zaehlt_nur_und_aendert_nichts(basis):
    datei = basis / gq.UNTERORDNER / gq.ZUORDNUNG_DATEINAME
    vorher = datei.read_text(encoding="utf-8")
    ergebnis = gn.kandidaten_aussortieren()
    assert ergebnis["ok"] and ergebnis["geschrieben"] is False
    assert ergebnis["gesamt"] == 6 and ergebnis["entfernt"] == 2
    assert ergebnis["verbleibend"] == 4 and ergebnis["sicherung"] is None
    assert datei.read_text(encoding="utf-8") == vorher


def test_schreiben_entfernt_genau_die_kandidaten_mit_sicherung(basis):
    datei = basis / gq.UNTERORDNER / gq.ZUORDNUNG_DATEINAME
    ergebnis = gn.kandidaten_aussortieren(schreiben=True)
    assert ergebnis["ok"] and ergebnis["geschrieben"] and ergebnis["entfernt"] == 2
    assert ergebnis["sicherung"] and os.path.isfile(ergebnis["sicherung"])
    inhalt = datei.read_text(encoding="utf-8")
    assert "1002" not in inhalt and "1006" not in inhalt          # die zwei Kandidaten weg
    for bleibt in ("1001", "1003", "1004", "1005"):
        assert bleibt in inhalt
    assert "kaputte zeile" in inhalt                              # nie angefasst
    gesamt_neu = sum(1 for z in inhalt.splitlines() if z.strip())
    assert gesamt_neu == 5                                        # 4 gültige + die kaputte


def test_schwellen_wirken(basis):
    # Beide Kandidaten haben die längere Kante 40: mit max_px=35 ist keiner „klein".
    assert gn.kandidaten_aussortieren(max_px=35)["entfernt"] == 0
    # Score genau auf der Schwelle zählt NICHT als unsicher (unter, nicht bis).
    assert gn.kandidaten_aussortieren(score_unter=0.5)["entfernt"] == 0
    # Strenger: nur die 0,5er-Zeile fällt (die 0,65er bleibt).
    assert gn.kandidaten_aussortieren(score_unter=0.6)["entfernt"] == 1


def test_zurueckholen_stellt_wieder_her(basis):
    datei = basis / gq.UNTERORDNER / gq.ZUORDNUNG_DATEINAME
    vorher = datei.read_text(encoding="utf-8")
    ergebnis = gn.kandidaten_aussortieren(schreiben=True)
    assert "1002" not in datei.read_text(encoding="utf-8")
    zurueck = gn.zurueckholen(ergebnis["sicherung"])
    assert zurueck["ok"]
    assert datei.read_text(encoding="utf-8") == vorher
    assert os.path.isfile(zurueck["sicherung_des_zwischenstands"])


def test_ohne_bestand_ehrlicher_fehler(tmp_path, monkeypatch):
    monkeypatch.setenv("GRUPPEN_QUIZ_BASIS", str(tmp_path))
    gq._CACHE.clear()
    ergebnis = gn.kandidaten_aussortieren(schreiben=True)
    assert ergebnis["ok"] is False and "fehler" in ergebnis
