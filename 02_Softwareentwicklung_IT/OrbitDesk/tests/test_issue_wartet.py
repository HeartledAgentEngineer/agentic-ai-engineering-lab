"""Tests für #926: Folgeaufträge überspringen Issues, die auf Antwort oder Messung warten."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from orbitdesk import (
    folge_dienst as fd,
    folgestart as fs,
    geparkt,
    issue_reihenfolge as ir,
    issue_wartet,
    klartext,
    leitwarte_ui,
    mobile_server,
    orbi_fragen,
    tablet_zugang,
)


@pytest.fixture
def isolierte_db(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "reihenfolge.sqlite")
    return tmp_path / "reihenfolge.sqlite"


def test_markieren_freigeben_und_label_erkennung(isolierte_db):
    eintrag = issue_wartet.markieren("orbitdesk", 857, "messung", "Alltagsbeleg fehlt")
    assert eintrag["art"] == "messung"
    assert eintrag["text"] == "Wartet auf Messung · Alltagsbeleg fehlt"
    assert 857 in issue_wartet.offene("orbitdesk")

    issues = [
        {"number": 857, "labels": [{"name": "projekt:orbitdesk"}]},
        {"number": 929, "labels": [{"name": "projekt:orbitdesk"}, {"name": "wartet:antwort"}]},
        {"number": 960, "labels": [{"name": "projekt:orbitdesk"}]},
    ]
    startbar, uebersprungen = issue_wartet.ohne_wartende("orbitdesk", issues)
    assert [i["number"] for i in startbar] == [960]
    assert uebersprungen == [
        (857, "Wartet auf Messung · Alltagsbeleg fehlt"),
        (929, "Wartet auf Antwort"),
    ]

    assert issue_wartet.freigeben("orbitdesk", 857) is True
    assert issue_wartet.freigeben("orbitdesk", 857) is False
    assert 857 not in issue_wartet.offene("orbitdesk")


def test_geschlossene_issues_werden_bereinigt_und_ungueltiges_abgelehnt(isolierte_db):
    issue_wartet.markieren("orbitdesk", 474, "messung")
    startbar, uebersprungen = issue_wartet.ohne_wartende("orbitdesk", [{"number": 960, "labels": []}])
    assert [i["number"] for i in startbar] == [960]
    assert uebersprungen == []
    assert issue_wartet.offene("orbitdesk") == {}

    with pytest.raises(ValueError):
        issue_wartet.markieren("orbitdesk", 960, "unbekannt")
    with pytest.raises(ValueError):
        issue_wartet.markieren("orbitdesk", 0, "antwort")
    with pytest.raises(ValueError):
        issue_wartet.markieren("", 960, "antwort")


def test_status_filtert_sensible_und_geschlossene_issues(isolierte_db, monkeypatch):
    monkeypatch.setattr(issue_wartet.chat_inspektor, "ist_sensibles_thema", lambda p: p == "privat")
    issue_wartet.markieren("orbitdesk", 857, "messung")
    issue_wartet.markieren("orbitdesk", 999, "antwort")
    issue_wartet.markieren("privat", 12, "antwort")

    offene_board_issues = [
        {"nummer": 857, "projekt": "orbitdesk", "labels": ["projekt:orbitdesk"]},
        {"nummer": 929, "projekt": "orbitdesk", "labels": ["projekt:orbitdesk", "wartet:antwort"]},
    ]
    st = issue_wartet.status(offene_board_issues)
    assert set(st) == {"857", "929"}
    assert st["857"]["quelle"] == "lokal"
    assert st["929"]["quelle"] == "label"
    assert st["929"]["text"] == "Wartet auf Antwort"


def test_folge_dienst_ueberspringt_wartende_und_meldet_grund(isolierte_db, monkeypatch, tmp_path):
    issue_wartet.markieren("orbitdesk", 857, "messung")
    alle = [
        {"number": 857, "title": "Messung", "labels": [{"name": "projekt:orbitdesk"}], "body": ""},
        {"number": 960, "title": "Übergabe", "labels": [{"name": "projekt:orbitdesk"}], "body": ""},
    ]
    eigene, startbar, uebersprungen = fd._des_projekts_mit_grund(alle, "orbitdesk")
    assert [i["number"] for i in eigene] == [857, 960]
    assert [i["number"] for i in startbar] == [960]
    assert uebersprungen == [(857, "Wartet auf Messung")]

    # Wenn nur noch wartende Issues offen sind, meldet _stand den klaren Grund.
    nur_wartend = [alle[0]]
    monkeypatch.setattr(fd, "_bindung", lambda repo, thema: ("agy", "s1"))
    monkeypatch.setattr(fd.ld, "worktrees_lesen", lambda repo: [{"name": "wt-orbitdesk", "projekt": "orbitdesk", "branch": ""}])
    monkeypatch.setattr(fd.leitwarte_aktivitaet, "aktivitaeten", lambda: [])
    monkeypatch.setattr(fd.leitwarte_aktivitaet, "worktree_zuordnen", lambda a, n: [])
    monkeypatch.setattr(fd, "_bereit", lambda ziel, thema: None)
    monkeypatch.setattr(fd, "_ordner", lambda thema, baeume: tmp_path)
    monkeypatch.setattr(fd, "_fertiger_zweig", lambda repo, wt, run: ("", ""))
    monkeypatch.setattr(fd, "_offene_issues", lambda repo, run: nur_wartend)
    monkeypatch.setattr(fd.rechner, "speicher_frei_gb", lambda: 8.0)

    r = {"projekt": "orbitdesk", "pr": fs.RUHE_AB + 1, "issue": 0, "phase": "offen", "erlaubt": "[]"}
    with pytest.raises(fs.Warten, match="Alle offenen Aufgaben warten auf Antwort oder Messung"):
        fd._stand(tmp_path, r)
    assert klartext.bekannt("Alle offenen Aufgaben warten auf Antwort oder Messung")

    # _senden nennt übersprungene Issues samt Grund in der Startnachricht.
    gesendet = []
    monkeypatch.setattr(fd, "_vor_dem_senden", lambda repo, auftrag: (("agy", "s1"), tmp_path / "wt-orbitdesk"))
    monkeypatch.setattr(
        fd.chat_nachricht,
        "senden",
        lambda *args, **kwargs: (gesendet.append(args[3]), SimpleNamespace(ok=True, status="zugestellt"))[1],
    )
    r_mit = {**r, "uebersprungen": [(857, "Wartet auf Messung")]}
    assert fd._senden(tmp_path, r_mit, 960) == "zugestellt"
    assert "Übersprungen: #857 (Wartet auf Messung)." in gesendet[0]


def test_antwort_reiht_wartendes_issue_automatisch_wieder_ein(isolierte_db, monkeypatch):
    # Weg 1: Geparktes Issue wird beantwortet -> Wartemarkierung wird automatisch entfernt.
    issue_wartet.markieren("orbitdesk", 857, "antwort")
    geparkt._merken(
        dict(projekt="orbitdesk", issue=857, branch="feat/orbitdesk-test-857", frage="Option A oder B?", antwort="", phase="geparkt", zeit=1.0)
    )
    geparkt.antworten("orbitdesk", 857, "Option A")
    assert 857 not in issue_wartet.offene("orbitdesk")

    # Weg 2: Offene Chat-Frage wird über orbi_fragen beantwortet -> Wartemarkierung wird automatisch entfernt.
    issue_wartet.markieren("orbitdesk", 929, "antwort")
    frage = {"projekt": "orbitdesk", "issue": 929, "frage": "Soll ich starten?", "zeit": 1.0, "art": "chat"}
    monkeypatch.setattr(orbi_fragen, "liste", lambda: [frage])
    monkeypatch.setattr(orbi_fragen.fd, "_bindung", lambda repo, p, freigegeben=True: ("agy", "s1"))
    monkeypatch.setattr(orbi_fragen.orbi_anstoss, "beantwortet", lambda p, f: True)
    monkeypatch.setattr(orbi_fragen.chat_nachricht, "senden", lambda *a, **k: SimpleNamespace(ok=True))
    orbi_fragen.antworten(frage, "Ja, bitte starten.")
    assert 929 not in issue_wartet.offene("orbitdesk")


def test_geparkte_abhaengigkeit_loescht_wartemarkierung_nicht(isolierte_db):
    """Blocker-1-Regression: vorübergehend durch geparkt ausgeschlossene offene Issues behalten ihre Wartemarkierung."""
    geparkt._merken(
        dict(projekt="orbitdesk", issue=800, branch="feat/orbitdesk-alt-800", frage="Frage?", antwort="", phase="geparkt", zeit=1.0)
    )
    issue_wartet.markieren("orbitdesk", 801, "antwort")
    alle = [
        {"number": 800, "title": "Geparkt", "labels": [{"name": "projekt:orbitdesk"}], "body": ""},
        {"number": 801, "title": "Baut auf 800", "labels": [{"name": "projekt:orbitdesk"}], "body": "Baut auf #800"},
        {"number": 802, "title": "Frei", "labels": [{"name": "projekt:orbitdesk"}], "body": ""},
    ]
    _, startbar, _ = fd._des_projekts_mit_grund(alle, "orbitdesk")
    assert [i["number"] for i in startbar] == [802]
    # 801 ist noch offen und muss seine Wartemarkierung behalten haben!
    assert 801 in issue_wartet.offene("orbitdesk")


def test_antwort_ueberstimmt_auch_github_wartelabel(isolierte_db, monkeypatch):
    """Blocker-2-Regression: Antwort hebt auch ein GitHub-Label `wartet:antwort` wirksam auf."""
    label_issue = {"number": 930, "nummer": 930, "projekt": "orbitdesk", "labels": [{"name": "projekt:orbitdesk"}, {"name": "wartet:antwort"}]}
    assert "930" in issue_wartet.status([{"nummer": 930, "projekt": "orbitdesk", "labels": ["projekt:orbitdesk", "wartet:antwort"]}])

    frage = {"projekt": "orbitdesk", "issue": 930, "frage": "Passt das?", "zeit": 1.0, "art": "chat"}
    monkeypatch.setattr(orbi_fragen, "liste", lambda: [frage])
    monkeypatch.setattr(orbi_fragen.fd, "_bindung", lambda repo, p, freigegeben=True: ("agy", "s1"))
    monkeypatch.setattr(orbi_fragen.orbi_anstoss, "beantwortet", lambda p, f: True)
    monkeypatch.setattr(orbi_fragen.chat_nachricht, "senden", lambda *a, **k: SimpleNamespace(ok=True))
    orbi_fragen.antworten(frage, "Ja, passt.")

    startbar, uebersprungen = issue_wartet.ohne_wartende("orbitdesk", [label_issue], alle_offen=[label_issue])
    assert [i["number"] for i in startbar] == [930]
    assert uebersprungen == []
    assert "930" not in issue_wartet.status([{"nummer": 930, "projekt": "orbitdesk", "labels": ["projekt:orbitdesk", "wartet:antwort"]}])

    # Wenn das Label entfernt wird und später ein neues Label `wartet:messung` gesetzt wird, greift es wieder!
    ohne_label = {"number": 930, "labels": [{"name": "projekt:orbitdesk"}]}
    issue_wartet.ohne_wartende("orbitdesk", [ohne_label], alle_offen=[ohne_label])
    messung_issue = {"number": 930, "nummer": 930, "projekt": "orbitdesk", "labels": [{"name": "projekt:orbitdesk"}, {"name": "wartet:messung"}]}
    startbar2, uebersprungen2 = issue_wartet.ohne_wartende("orbitdesk", [messung_issue], alle_offen=[messung_issue])
    assert startbar2 == []
    assert uebersprungen2 == [(930, "Wartet auf Messung")]
    assert "930" in issue_wartet.status([{"nummer": 930, "projekt": "orbitdesk", "labels": ["projekt:orbitdesk", "wartet:messung"]}])


def test_api_issue_wartet_und_tablet_allowlist(isolierte_db):
    assert "/api/issue/wartet" in tablet_zugang.STEUERN_SENDEN
    token = "test-token-926-" + "0" * 24
    server = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=token)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        def post(payload):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/issue/wartet",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{port}",
                },
                method="POST",
            )
            with opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        code, daten = post({"projekt": "orbitdesk", "nummer": 857, "art": "messung", "grund": "Alltag"})
        assert code == 200
        assert daten["ok"] is True
        assert daten["wartet"] is True
        assert "857" in daten["wartende_issues"]

        code2, daten2 = post({"projekt": "orbitdesk", "nummer": 857, "art": ""})
        assert code2 == 200
        assert daten2["ok"] is True
        assert daten2["wartet"] is False
        assert "857" not in daten2["wartende_issues"]

        with pytest.raises(urllib.error.HTTPError) as exc:
            post({"projekt": "orbitdesk", "nummer": 857, "art": "falsch"})
        assert exc.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_ui_zeigt_wartestatus_in_warteschlange_und_shuttle():
    js = leitwarte_ui.render_js()
    assert "WARTET · MESSUNG" in js
    assert "WARTET · ANTWORT" in js
    assert "▶ Einreihen" in js
    assert "issueWartetSetzen" in js
    assert "wartetInfo.text" in js
