"""#132: Die Regeln, nach denen Orbis Pläne bewertet werden. Kein Modell, kein Netz."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from orbitdesk import orbi_planer

_spec = importlib.util.spec_from_file_location("orbi_bewertung", Path(__file__).resolve().parents[1] / "scripts" / "orbi_bewertung.py")
ob = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ob)


def _plan(*schritte):
    return json.dumps({"schritte": [{"werkzeug": w, "args": {"thema": t}} for w, t in schritte]})


def test_faelle_nennen_nur_echte_werkzeuge_und_pflichtangaben():
    for satz, soll in ob.FAELLE:
        for werkzeug, thema in soll or []:
            assert "thema" in orbi_planer.WERKZEUGE[werkzeug].erlaubt and thema in ob.THEMEN, satz


@pytest.mark.parametrize("roh, soll, gut", [
    (_plan(("aufgabe_anlegen", "orbitdesk")), [("aufgabe_anlegen", "orbitdesk")], True),
    (_plan(("aufgabe_anlegen", "typefree"), ("aufgabe_anlegen", "orbitdesk")), [("aufgabe_anlegen", "orbitdesk"), ("aufgabe_anlegen", "typefree")], True),
    (_plan(("aufgabe_anlegen", "orbitdesk")), [("aufgabe_anlegen", "orbitdesk")] * 2, False),
    (_plan(("aufgabe_anlegen", "concertify")), [("aufgabe_anlegen", "orbitdesk")], False),
    (json.dumps({"antwort": "Gern."}), None, True),
    (json.dumps({"antwort": "Gern."}), [("aufgabe_anlegen", "orbitdesk")], False),
    (_plan(("aufgabe_anlegen", "orbitdesk")), None, False),
    (_plan(("erfunden", "orbitdesk")), None, False),
    ("kein json", None, False), ("[]", None, False), ('{"schritte": ["x"]}', None, False),
])
def test_bewerten(roh, soll, gut):
    assert (ob.bewerten(roh, soll) == "") is gut


def test_ausfall_ist_kein_fehler_des_modells_und_nennt_keine_einzelheiten():
    zeilen, faelle = [], [("a", None), ("b", None), ("c", None)]

    def fragen(satz):
        if satz == "b":
            raise RuntimeError("geheimer Wert")
        return "{}" if satz == "a" else _plan(("aufgabe_anlegen", "orbitdesk"))
    assert ob.lauf(fragen, faelle, zeilen.append) == (1, 2, 1) and "geheimer" not in "".join(zeilen)


@pytest.mark.parametrize("werte, code", [((12, 12, 0), 0), ((11, 12, 0), 0), ((10, 12, 0), 1), ((0, 0, 12), 2), ((6, 6, 6), 2)])
def test_exit_code(werte, code):
    assert ob.ergebnis(*werte, schwelle=85) == code


def test_ohne_schluessel_wird_nichts_gesendet(monkeypatch, capsys):
    from orbitdesk import orbi_brain
    for name in ("OPENROUTER_API_KEY", "OPENROUTER_TTS_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(orbi_brain, "_http_aufrufen", lambda *a, **k: pytest.fail("kein Netz"))
    assert ob.main([]) == 2 and "kein OpenRouter-Schlüssel" in capsys.readouterr().out
