"""#582: Orbis laufender Kurzbericht. Alle Projekte und Zeiten sind erfunden."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import leitwarte_ui, orbi_bericht

JETZT = datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)


def _vor(minuten: int) -> str:
    return (JETZT - timedelta(minutes=minuten)).isoformat()


def _board(**mehr):
    def baum(p, nr):
        return {"name": f"wt-{p}", "projekt": p, "branch": f"feat/{p}-x-{nr}", "ungesichert": 0, "ungepusht": 0, "commits": []}

    def aktiv(p, nr, art, **k):
        return {"status": "aktiv", "harness": "claude", "art": art, "zeit": _vor(1), "branch": f"feat/{p}-x-{nr}", **k}
    board = {
        "worktrees": [baum("alpha", 1), baum("beta", 2), baum("gamma", 3), baum("delta", 4)],
        "belegungen": {"alpha": aktiv("alpha", 1, "testen"), "beta": aktiv("beta", 2, "wartet", wartet_seit=_vor(9)),
                       "delta": {"status": "ruht", "zuletzt": {"harness": "codex", "zeit": _vor(600)}}},
        "issues": [{"nummer": n, "titel": f"X v1.0.0: Thema {n}", "kurz": {}} for n in (1, 2, 3, 4, 9)],
        "prs": [{"nummer": 30, "projekt": "gamma", "branch": "feat/gamma-x-3", "ci": "rot", "merge": "blockiert", "titel": "G"}],
        "gelandet": [{"nummer": 5, "projekt": "alpha", "branch": "feat/alpha-y-8", "titel": "Neu", "gemergt": _vor(30)},
                     {"nummer": 6, "projekt": "alpha", "branch": "feat/alpha-z-7", "titel": "Alt", "gemergt": _vor(60 * 30)}]}
    return dict(board, **mehr)


def _lagen(b):
    return {z["projekt"]: z["lage"] for z in b["zeilen"]}


def test_wartende_zuerst_und_ohne_signal_heisst_nicht_fertig():
    b = orbi_bericht.bericht(_board(), JETZT)
    assert [z["projekt"] for z in b["zeilen"]] == ["beta", "gamma", "alpha", "delta"]
    assert b["kopf"] == "1 wartet auf dich · 1 hakt · 1 in Arbeit · 1 ohne frisches Signal · 1 gelandet in 12 Stunden"
    satz = {z["projekt"]: z["satz"] for z in b["zeilen"]}
    assert "Claude Code testet" in satz["alpha"] and "Antwort von dir seit" in satz["beta"] and "niemand" in satz["gamma"]
    assert "keine Arbeit belegt" in satz["delta"] and "fertig" not in satz["delta"]
    assert [g["titel"] for g in b["gelandet"]] == ["Neu"], "ein alter Merge gehört nicht mehr in den Bericht"


def test_alte_rueckfrage_verdraengt_keine_frische_arbeit():
    b = orbi_bericht.bericht(_board(fragen=[{"projekt": "alpha", "frage": "A?"}, {"projekt": "delta", "frage": "B?"}]), JETZT)
    assert _lagen(b)["alpha"] == "arbeitet" and _lagen(b)["delta"] == "wartet"
    assert "B?" not in json.dumps(b, ensure_ascii=False), "Chattexte stehen nicht im Bericht"


def test_pruefung_steht_getrennt_von_der_arbeit_des_chats():
    board = _board()
    board["belegungen"]["gamma"] = {"status": "aktiv", "harness": "codex", "art": "schreiben", "zeit": _vor(1), "branch": "feat/gamma-x-3"}
    z = next(z for z in orbi_bericht.bericht(board, JETZT)["zeilen"] if z["projekt"] == "gamma")
    assert z["lage"] == "arbeitet" and "Codex schreibt Code" in z["satz"] and "Prüfung fehlgeschlagen" in z["pr"]


def test_arbeit_ohne_zweig_und_unbekanntes_werkzeug_ohne_namen():
    board = _board()
    board["belegungen"]["epsilon"] = {"status": "aktiv", "harness": "agy", "art": "werkzeug", "text": "nutzt geheimes_werkzeug", "zeit": _vor(1), "branch": ""}
    b = orbi_bericht.bericht(board, JETZT)
    z = next(z for z in b["zeilen"] if z["projekt"] == "epsilon")
    assert (z["lage"], z["thema"]) == ("arbeitet", "ohne zugeordnete Aufgabe") and "geheimes_werkzeug" not in json.dumps(b)


def test_sensibles_projekt_kommt_nicht_vor(monkeypatch):
    monkeypatch.setattr(orbi_bericht.chat_inspektor, "ist_sensibles_thema", lambda p: p == "beta")
    monkeypatch.setattr(orbi_bericht, "erlaubt", lambda p: False)
    assert "beta" not in json.dumps(orbi_bericht.bericht(_board(), JETZT))


@pytest.mark.parametrize("board", [{}, {"gelandet": [{"projekt": "alpha", "gemergt": "kaputt"}], "belegungen": {"alpha": None}}])
def test_leerer_oder_kaputter_stand_bricht_nichts(board):
    assert orbi_bericht.bericht(board, JETZT)["kopf"] == "gerade keine Arbeit belegt"


def test_karte_erneuert_sich_und_behaelt_aufgeklapptes():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function berichtZeigen("):js.index("  // #616: Was nach der laufenden Aufgabe kommt")]
    assert "feld.dataset.stand === stand" in teil and "berichtOffen[k]" in teil and "scrollTop" in teil
    assert "innerHTML" not in teil and "berichtZeigen();" in js and 'id="bericht"' in leitwarte_ui.render_html()
