"""Tests: Starter oeffnet die Web-Leitwarte, nicht die alte Tk-Uebersicht (#208)."""
from pathlib import Path

from master_schalter import orbitdesk_starter


def _quelle() -> str:
    return Path(orbitdesk_starter.__file__).read_text(encoding="utf-8")


def test_starter_oeffnet_die_web_leitwarte():
    text = _quelle()
    assert "leitwarte_start.oeffnen()" in text
    assert "uebersicht.main()" not in text


def test_gui_starter_meldet_fehler_statt_abzustuerzen(monkeypatch):
    from master_schalter import leitwarte_start
    monkeypatch.setattr(leitwarte_start, "oeffnen",
                        lambda: leitwarte_start.Ergebnis(False, "Server antwortet nicht"))
    orbitdesk_starter._gui_starter()          # darf nicht werfen
