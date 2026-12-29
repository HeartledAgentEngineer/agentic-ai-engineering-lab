"""#804: Liegen gebliebene Pull Requests fallen auf, mit Zahl, Grund und nächstem Schritt."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone

from orbitdesk import leitwarte_daten as ld, leitwarte_ui, orbi_proaktiv, orbi_ueberblick


def _pr(nr, branch, tage, *, angefasst=None, **mehr):
    jetzt = datetime.now(timezone.utc)
    return {"nummer": nr, "branch": branch, "projekt": mehr.pop("projekt", "alpha"), "ci": "gruen", "merge": "nachziehen", "entwurf": False, "titel": f"T{nr}",
            "erstellt": (jetzt - timedelta(days=tage, hours=1)).isoformat(),
            "aktualisiert": (jetzt - timedelta(days=tage if angefasst is None else angefasst, hours=1)).isoformat(), **mehr}


ALLE = [_pr(1, "feat/alpha-x-1", 0), _pr(2, "dependabot/pip/a", 13, angefasst=0, ci="rot"), _pr(3, "dependabot/pip/b", 13, projekt=""),
        _pr(4, "feat/beta-y-4", 3, entwurf=True, projekt="beta")]


def test_updates_zaehlen_ab_dem_anlegen_eigene_arbeit_ab_der_letzten_aenderung():
    jetzt = datetime.now().timestamp()
    assert [ld.liegt_seit(p, jetzt) for p in ALLE] == [0, 13, 13, 3]
    assert ld.liegt_seit({**ALLE[1], "merge": "gelandet"}, jetzt) == 0 and ld.liegt_seit({"branch": "x"}, jetzt) == 0


def test_eine_meldung_am_tag_mit_grund_und_naechstem_schritt():
    h, = orbi_proaktiv.liegen_hinweise(ALLE)
    assert h["stufe"] == 2 and h["text"].startswith("3 Pull Requests liegen seit mehr als einem Tag, der älteste seit 13 Tagen: 2 automatische Updates, ein Entwurf.")
    assert "Bei 1 ist die Prüfung rot" in h["text"] and "beta (1)" in h["text"] and "Nächster Schritt" in h["text"]
    jetzt = datetime.now().astimezone()
    assert orbi_proaktiv.liegen_hinweise(ALLE, jetzt)[0]["kennung"] == orbi_proaktiv.liegen_hinweise(ALLE[::-1], jetzt)[0]["kennung"]
    assert orbi_proaktiv.liegen_hinweise(ALLE, jetzt)[0]["kennung"] != orbi_proaktiv.liegen_hinweise(ALLE, jetzt + timedelta(days=1))[0]["kennung"]
    assert orbi_proaktiv.liegen_hinweise(ALLE[:1]) == []


def test_sagt_fuer_welches_projekt_der_schalter_aus_ist(monkeypatch):
    from orbitdesk import projekt_folge
    monkeypatch.setattr(projekt_folge, "landen", lambda: {"alpha": "2026-12-01"})
    monkeypatch.setattr(projekt_folge.bindung, "chat_projekt", lambda n: n)
    satz = "„Pull Requests zu Ende bringen“ ist aus für beta."
    assert satz in orbi_proaktiv.liegen_hinweise(ALLE)[0]["text"]
    assert satz in orbi_ueberblick.antwort({"prs": [dict(p) for p in ALLE]}, "landung", None).text

    def kaputt():
        raise OSError
    monkeypatch.setattr(projekt_folge, "landen", kaputt)
    assert "ist aus für" not in orbi_proaktiv.liegen_hinweise(ALLE)[0]["text"], "ohne Beleg keine Behauptung"


def test_liegengebliebenes_kommt_nicht_noch_einmal_einzeln():
    arten = [h["art"] for h in orbi_proaktiv.pr_meldungen(ALLE, {})]
    assert arten == ["liegt", "pr"]
    klemmt = orbi_proaktiv.pr_meldungen(ALLE, {"2": {"phase": "schweigt", "text": "Chat meldet sich nicht"}})
    assert any("Chat meldet sich nicht" in h["text"] for h in klemmt), "eine Störung verschwindet nicht in der Sammelmeldung"


def test_orbi_trennt_eigene_arbeit_updates_und_entwuerfe():
    text = orbi_ueberblick.antwort({"prs": [dict(p) for p in ALLE]}, "landung", None).text
    assert text.startswith("4 offene Pull Requests: 1 aus eigener Arbeit, 2 automatische Updates von GitHub, 1 Entwurf.") and "3 liegen länger als einen Tag" in text


def test_die_zahl_steht_am_knopf_und_der_grund_an_der_karte():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function liegtTage(p)"):js.index("  // --- Orbit-Physik")]
    aus = subprocess.run(["node", "-"], input="function externBelegt() { return false; } function datum() { return \"heute\"; }" + teil
                         + f"var p = {json.dumps(ALLE)}; console.log(JSON.stringify([liegend(p), parkGrund(p[1]), parkGrund(p[0])]));",
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    assert json.loads(aus) == [3, "Automatisches Update · main fehlt · Prüfung rot · liegt seit 13 Tagen · zuletzt geändert heute", "main fehlt · zuletzt geändert heute"]
    assert '" liegen"' in js
