"""#881: Neue Issues und eine geänderte Reihenfolge stehen mit Uhrzeit im Orbi-Chat."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from orbitdesk import orbi_chronik as oc

T = datetime(2026, 12, 29, 7, 0, tzinfo=timezone.utc)


def _issue(nr, thema="Karte", projekt="orbitdesk"):
    return dict(nummer=nr, titel=f"OrbitDesk v0.1.{nr}: {thema}", labels=[f"projekt:{projekt}"], erstellt=(T + timedelta(seconds=nr)).isoformat())


def _stand(*folge, sekunden=0, issues=None, **rest):
    oc.fortschreiben(dict(issues=issues or [_issue(n) for n in sorted(folge)], reihenfolge={"orbitdesk": list(folge)}, **rest), T + timedelta(seconds=sekunden))
    return [e["text"] for e in oc.alle()]


def test_neues_issue_mit_titel_und_uhrzeit():
    assert _stand(1, 2) == []      # beim ersten Mal ist nichts davon neu
    assert _stand(1, 2, 3, sekunden=60) == ["orbitdesk: Neues Issue, #3 Karte."]
    assert oc.alle()[0]["zeit"] == "2026-12-29T07:00:03+00:00" and oc.alle()[0]["art"] == "ablauf"
    assert len(_stand(1, 2, sekunden=70)) == 1 and len(_stand(1, 2, 3, sekunden=80)) == 1      # wieder geöffnet oder nachgeladen ist nicht neu
    assert _stand(1, 2, 3, 4, 5, 6, 7, sekunden=90)[-1] == "orbitdesk: 4 neue Issues, #4 Karte; #5 Karte; #6 Karte und 1 weitere."


def test_geschuetztes_projekt_bleibt_still(monkeypatch):
    monkeypatch.setattr(oc.orbi_bericht, "_offen", lambda projekt: projekt != "orbitdesk")
    _stand(1, 2)
    assert _stand(3, 2, 1, sekunden=60) == [] and _stand(3, 2, 1, sekunden=120) == []


def test_reihenfolge_wird_erst_gemeldet_wenn_sie_ruht():
    _stand(1, 2, 3, 4)
    assert _stand(1, 4, 2, 3, sekunden=10) == []
    assert _stand(4, 1, 2, 3, sekunden=20) == [] and _stand(4, 1, 2, 3, sekunden=30) == []
    assert _stand(4, 1, 2, 3, sekunden=45) == ["orbitdesk: Reihenfolge geändert, #4 Karte, jetzt Platz 1."]
    assert oc.alle()[0]["zeit"] == "2026-12-29T07:00:20+00:00" and len(_stand(4, 1, 2, 3, sekunden=90)) == 1
    _stand(3, 2, 1, 4, sekunden=100)
    assert _stand(3, 2, 1, 4, sekunden=130)[-1] == "orbitdesk: Reihenfolge geändert, neu sortiert, zuerst #3, #2, #1."


def test_abgang_zurueckgenommen_und_lesefehler_melden_nichts():
    _stand(1, 2, 3)
    assert _stand(2, 3, sekunden=10) == [] and _stand(1, 2, 3, sekunden=60) == []
    _stand(3, 1, 2, sekunden=70)
    assert _stand(1, 2, 3, sekunden=80) == [] and _stand(1, 2, 3, sekunden=200) == []
    assert _stand(3, 2, 1, 9, sekunden=210, fehler=["issues: Zeit abgelaufen"]) == []
