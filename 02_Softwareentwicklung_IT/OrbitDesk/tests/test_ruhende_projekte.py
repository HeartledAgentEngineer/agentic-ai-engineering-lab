"""#854: Ein ruhendes Projekt zeigt auch frühere Chats und geschlossene Aufgaben. Die Sperren gelten dort genauso."""
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import urllib.error
import urllib.request
from threading import Thread

import pytest

from orbitdesk import (assistent_vorgaenge as av, chat_discovery, chat_inspektor, chat_mitlesen as cm, chat_verlauf as cv,
                       leitwarte_daten as ld, leitwarte_ui, leitwarte_verlauf as lv, mobile_server, tablet_zugang)

TOKEN = "ruhend-test-token-0123456789abcdef"  # pii-schranke: erlaubt


def _id(nr):
    return f"{nr:08d}-aaaa-bbbb-cccc-000000000001"


@pytest.fixture
def welt(tmp_path, monkeypatch):
    """Erfundene Chats: verbunden, früher übergeben oder nur aus der Chatliste von Codex bekannt."""
    monkeypatch.setattr(cm, "_PFADE", {})
    monkeypatch.setattr(cv, "_codex_liste", {"zeit": None, "chats": [], "alle": []})
    monkeypatch.setattr(cv, "_vermisst", {})
    monkeypatch.setattr(cv, "_sperre_zuletzt", {})
    monkeypatch.setattr(cv, "_zustaendig", lambda t: "")
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"status": "inaktiv"})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(chat_inspektor, "_ist_sensibler_kontext", lambda t: "geheim" in str(t or "").lower())

    class W:
        gebunden: list = []
        uebergaben: list = []
        codex: list = []
        dateien: dict = {}
        gesucht: list = []

        @staticmethod
        def chat(harness, sitzung, text, minute=0):
            zeit = f"2026-12-20T10:{minute:02d}:00Z"
            zeile = ({"type": "response_item", "timestamp": zeit, "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]}}
                     if harness == "codex" else {"type": "assistant", "timestamp": zeit, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}})
            datei = tmp_path / f"{harness}-{sitzung}.jsonl"
            datei.write_text(json.dumps(zeile) + "\n", encoding="utf-8")
            W.dateien[harness, sitzung] = datei

        @staticmethod
        def uebergabe(thema, von=None, nach=None):
            W.uebergaben.append(type("V", (), {"thema": thema, "von_chat": von and dict(zip(("werkzeug", "kennung"), von)),
                                               "nach_chat": nach and dict(zip(("werkzeug", "kennung"), nach))}))
    W.gebunden, W.uebergaben, W.codex, W.dateien, W.gesucht = [], [], [], {}, []

    def datei(h, sid):
        W.gesucht.append(sid)
        return W.dateien.get((h, sid))
    monkeypatch.setattr(cm, "_datei", datei)
    monkeypatch.setattr(av, "lesen_geprueft", lambda *a: W.uebergaben)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda thema=None, *, harness=None, **k: [b for b in W.gebunden if thema in (None, b[0]) and harness in (None, b[1])])
    db = tmp_path / "codex.sqlite"
    monkeypatch.setenv("ORBITDESK_CODEX_STATE", str(db))

    with sqlite3.connect(db) as con:
        con.execute("create table threads (id text, cwd text, title text, updated_at_ms integer, archived integer, thread_source text)")
    con.close()

    def liste():
        with sqlite3.connect(db) as con:
            con.executemany("insert into threads values (?,?,?,1,0,?)", W.codex)
        con.close()
    W.liste = liste
    return W


def texte(d):
    return [b["text"] for b in d["beitraege"]]


def test_ruhendes_projekt_zeigt_die_frueheren_chats_aller_programme(welt, tmp_path, monkeypatch):
    welt.gebunden.append(("probe", "claude", _id(1)))
    welt.chat("claude", _id(1), "verbunden", 9)
    welt.chat("codex", _id(2), "abgegeben", 2)
    welt.chat("agy", _id(3), "davor", 1)
    welt.chat("codex", _id(4), "aus dem Arbeitsordner", 3)
    welt.chat("codex", _id(5), "alter Ordner je Aufgabe", 4)
    welt.uebergabe("probe", ("codex", _id(2)), ("claude", _id(1)))
    welt.uebergabe("probe", ("hermes", "hermes-0001"), ("codex", _id(2)))
    monkeypatch.setitem(cm._LESER, "agy", cm._claude)
    welt.uebergabe("probe", ("agy", _id(3)), None)
    welt.codex += [(_id(4), "\\\\?\\C:\\arbeit\\wt-probe", "Knopf bauen", "user"), (_id(5), "/arbeit/wt-probe-knopf-12", "", "user"),
                   (_id(6), "C:\\arbeit", "Hauptordner", "user"), (_id(7), "C:\\arbeit\\wt-probe", "Automatik", "subagent"),
                   (_id(8), "C:\\arbeit\\wt-probe-anders", "Fremder Ordner", "user")]
    for nr in (6, 7, 8):
        welt.chat("codex", _id(nr), "FREMD")
    welt.liste()
    db = tmp_path / "hermes.db"
    with sqlite3.connect(db) as con:
        con.execute("create table messages (id integer primary key, session_id text, role text, content text, timestamp real)")
        con.execute("insert into messages (session_id, role, content, timestamp) values ('hermes-0001', 'assistant', 'von Hermes', 1.0)")
    con.close()
    monkeypatch.setattr(chat_discovery, "hermes_db_pfad", lambda: db)
    d = cv.stand("probe")
    assert texte(d) == ["davor", "abgegeben", "aus dem Arbeitsordner", "alter Ordner je Aufgabe", "verbunden"]
    assert d["programme"] == ["claude", "codex", "agy"]
    assert d["fehlend"] == [{"harness": "hermes", "grund": cv.HERMES_FRUEHER, "zahl": 1}]      # kann Persönliches enthalten
    assert (d["harness"], d["sitzung"]) == ("claude", _id(1)), "geschrieben wird weiter nur an den verbundenen Chat"
    assert texte(cv.stand("probe", "codex")) == ["abgegeben", "aus dem Arbeitsordner", "alter Ordner je Aufgabe"]


def test_frueherer_chat_ist_lesbar_aber_nie_empfaenger(welt, monkeypatch):
    welt.chat("codex", _id(2), "nur frueher")
    welt.uebergabe("probe", ("codex", _id(2)))
    d = cv.stand("probe")
    assert texte(d) == ["nur frueher"] and d["sitzung"] == "" and d["grund"] == cv.NUR_FRUEHER and d["marke"]
    assert cv.stand("probe", marke=d["marke"], seit=d["ab"])["unveraendert"]
    monkeypatch.setattr(cm.chat_nachricht, "senden", lambda *a, **k: pytest.fail("gesendet"))
    with pytest.raises(cm.NichtGesendet):
        cm.senden("probe", "codex", _id(2), "Hallo")
    welt.gebunden.append(("probe", "claude", _id(1)))
    welt.chat("claude", _id(1), "verbunden")
    assert cv.stand("probe", "codex")["sitzung"] == "", "der Filter macht aus einem früheren Chat kein Ziel"


def test_sensible_chats_bleiben_ueberall_zu_und_werden_nicht_geoeffnet(welt):
    for nr in range(1, 7):
        welt.chat("codex", _id(nr), f"INHALT {nr}")
    welt.uebergabe("probe", ("codex", _id(1)))
    welt.uebergabe("geheim", ("codex", _id(1)))                                    # derselbe Chat, auch am sensiblen Thema
    welt.uebergabe("probe", ("codex", _id(2)))
    welt.gebunden.append(("geheim", "codex", _id(2).upper()))                      # heute dort verbunden
    welt.uebergabe("probe", ("codex", _id(3)))
    welt.gebunden.append(("anderes", "codex", _id(3)))
    welt.codex += [(_id(4), "/a/wt-probe", "Etwas zu Geheim", "user"), (_id(5), "/a/wt-geheim", "Knopf", "user")]
    welt.liste()
    d = cv.stand("probe")
    assert "INHALT" not in json.dumps(d) and d["beitraege"] == [] and welt.gesucht == []
    assert {(f["harness"], f["grund"]): f["zahl"] for f in d["fehlend"]} == {("codex", cv.GESPERRT): 3, ("codex", cv.FREMD): 1}
    welt.uebergabe("geheim", ("codex", _id(6)))
    zu = cv.stand("geheim")
    assert zu["grund"] == cm.SENSIBEL and zu["beitraege"] == zu["fehlend"] == zu["programme"] == [] and welt.gesucht == []


def test_heute_verbundener_chat_bleibt_zu_wenn_er_je_zu_einem_sensiblen_thema_gehoerte(welt):
    welt.gebunden += [("probe", "codex", _id(1).upper()), ("probe", "claude", _id(2))]
    welt.chat("codex", _id(1).upper(), "INHALT")
    welt.chat("claude", _id(2), "harmlos")
    welt.uebergabe("geheim", None, ("codex", _id(1)))
    d = cv.stand("probe")
    assert texte(d) == ["harmlos"] and d["programme"] == ["claude"] and d["sitzung"] == _id(2)
    assert d["fehlend"] == [{"harness": "codex", "grund": cv.GESPERRT, "zahl": 1}]
    welt.gebunden.pop()
    d = cv.stand("probe")
    assert d["beitraege"] == [] and d["sitzung"] == d["marke"] == "" and d["grund"] == cv.GESPERRT


@pytest.mark.parametrize("ordner, titel", [("/a/wt-geheim", "Knopf"), ("C:\\a\\wt-geheim-knopf-12", "Knopf"), ("/a", "Etwas zu Geheim")])
@pytest.mark.parametrize("archiviert", [0, 1])
def test_sensibler_codex_chat_bleibt_auch_ueber_eine_uebergabe_zu(welt, monkeypatch, tmp_path, ordner, titel, archiviert):
    welt.chat("codex", _id(1), "INHALT")
    welt.uebergabe("probe", ("codex", _id(1)))
    welt.codex.append((_id(1), ordner, titel, "user"))
    welt.liste()
    with sqlite3.connect(tmp_path / "codex.sqlite") as con:
        con.execute("update threads set archived = ?", (archiviert,))
    con.close()
    d = cv.stand("probe")
    assert d["beitraege"] == [] and welt.gesucht == [] and d["fehlend"] == [{"harness": "codex", "grund": cv.GESPERRT, "zahl": 1}]


@pytest.mark.parametrize("fehlt", [True, False])
def test_unlesbare_codex_liste_haelt_fruehere_codex_chats_zu(welt, tmp_path, monkeypatch, fehlt):
    welt.chat("codex", _id(1), "INHALT")
    welt.uebergabe("probe", ("codex", _id(1)))
    (tmp_path / "codex.sqlite").write_text("keine Datenbank, nur Text " * 50, encoding="utf-8")
    if fehlt:
        monkeypatch.setenv("ORBITDESK_CODEX_STATE", str(tmp_path / "gibt-es-nicht.sqlite"))
    d = cv.stand("probe")
    assert d["beitraege"] == [] and d["fehlend"] == [{"harness": "codex", "grund": cv.CODEX_UNKLAR, "zahl": 1}]


def test_aeltere_beitraege_eines_gesperrten_chats_kommen_nicht_nachtraeglich_herein():
    """Der Abruf älterer Beiträge ist unterwegs, da wird der Chat gesperrt."""
    vorspann = """var f, mitlesenLauf = 1, mitlesenMarke = "a:9,b:9|x", antworten, verlauf = { alt: [], neu: [{ chat: "a" }, { chat: "b" }], ab: "alt", aelter: true, laedt: false };
      function verlaufZeichnen() {} function cfMalen() {} function token() { return ""; } function verlaufWeg() { return ""; } function cfWeg() { return ""; }
      function fetch() { return new Promise(function (fertig) { antworten = function () { fertig({ ok: true, json: async function () { return { beitraege: [{ chat: "a" }, { chat: "b" }], ab: "tief", aelter: false }; } }); }; }); }
      var oben = { scrollHeight: 900, scrollTop: 0, clientHeight: 100 }, d = { marke: "a:9|x", beitraege: [], ab: "neu" };
      """ + _teil("  function verlaufBereinigen(", "  function verlaufKnoten(")
    assert _js(vorspann + _teil("  async function verlaufAelter(", "  function verlaufWeg(") + """(async function () { var p = verlaufAelter();
      mitlesenUebernehmen(d, oben); antworten(); await p; console.log(JSON.stringify([verlauf.alt, verlauf.neu, verlauf.ab])); })();""") == [[{"chat": "a"}], [{"chat": "a"}], "tief"]
    assert _js(vorspann + _teil("  async function cfAelter(", "  function cfMalen(") + _teil("  function cfUebernehmen(", "  function cfStart(") + """
      f = { marke: mitlesenMarke, verlauf: verlauf, liste: oben }; (async function () { var p = cfAelter(f);
      cfUebernehmen(f, d); antworten(); await p; console.log(JSON.stringify([f.verlauf.alt, f.verlauf.neu, f.verlauf.ab])); })();""") == [[{"chat": "a"}], [{"chat": "a"}], "tief"]


def test_gesperrter_chat_verschwindet_auch_beim_lesen_weiter_oben():
    vorspann = """var gemalt = 0, f, mitlesenMarke = "a:9,b:9|x", verlauf = { alt: [{ chat: "a" }, { chat: "b" }], neu: [{ chat: "b" }], ab: "alt" };
      function verlaufZeichnen() { gemalt++; } function cfMalen() { gemalt++; }
      var oben = { scrollHeight: 900, scrollTop: 0, clientHeight: 100 }, d = { marke: "a:9|x", beitraege: [{ chat: "a" }], ab: "neu" };
      """ + _teil("  function verlaufBereinigen(", "  function verlaufKnoten(")
    assert _js(vorspann + """mitlesenUebernehmen(d, oben); console.log(JSON.stringify([verlauf.alt, verlauf.neu, verlauf.ab, gemalt]));""") == [
        [{"chat": "a"}], [], "alt", 1]
    assert _js(vorspann + _teil("  function cfUebernehmen(", "  function cfStart(") + """f = { marke: mitlesenMarke, verlauf: verlauf, liste: oben };
      cfUebernehmen(f, d); console.log(JSON.stringify([f.verlauf.alt, f.verlauf.neu, f.verlauf.ab, gemalt]));""") == [[{"chat": "a"}], [], "alt", 1]


def test_unlesbare_uebergaben_oeffnen_keinen_gesperrten_verbundenen_chat(welt, monkeypatch):
    welt.gebunden += [("probe", "codex", _id(1)), ("probe", "claude", _id(2))]
    welt.chat("codex", _id(1), "INHALT")
    welt.chat("claude", _id(2), "harmlos")
    welt.uebergabe("geheim", ("codex", _id(1)))

    def kaputt(*_a):
        raise av.AssistentFehler("x")
    with monkeypatch.context() as m:      # noch nie gelesen: Es ist nichts bekannt, also bleibt alles zu
        m.setattr(av, "lesen_geprueft", kaputt)
        d = cv.stand("probe")
        assert d["beitraege"] == [] and d["sitzung"] == d["marke"] == "" and d["grund"] == cv.UNKLAR_ALLE
    assert texte(cv.stand("probe")) == ["harmlos"]
    monkeypatch.setattr(av, "lesen_geprueft", kaputt)
    d = cv.stand("probe")
    assert texte(d) == ["harmlos"] and d["sitzung"] == _id(2), "der zuletzt gelesene Stand gilt weiter"


def test_unlesbare_uebergaben_halten_fruehere_chats_zu(welt, monkeypatch):
    def kaputt(*_a):
        raise av.AssistentFehler("x")
    monkeypatch.setattr(av, "lesen_geprueft", kaputt)
    welt.chat("codex", _id(4), "INHALT")
    welt.codex.append((_id(4), "/a/wt-probe", "Knopf", "user"))
    welt.liste()
    d = cv.stand("probe")
    assert d["beitraege"] == [] and d["fehlend"] == [{"harness": "", "grund": cv.UNKLAR, "zahl": 1}]


def test_fehlendes_protokoll_und_gesperrtes_hermes_nennen_den_grund(welt, tmp_path, monkeypatch):
    monkeypatch.setattr(chat_discovery, "hermes_db_pfad", lambda: tmp_path / "fehlt.db")
    welt.gebunden += [("probe", "claude", _id(1)), ("probe", "hermes", "hermes-0001")]
    welt.uebergabe("probe", ("claude", _id(2)))
    d = cv.stand("probe")
    assert {(f["harness"], f["grund"]): f["zahl"] for f in d["fehlend"]} == {("claude", cv.FEHLT): 2, ("hermes", cv.HERMES_ZU): 1}
    vorher = welt.gesucht.count(_id(2))
    cv.stand("probe")
    assert welt.gesucht.count(_id(2)) == vorher == 1, "die vergebliche Suche ist teuer und gilt eine Weile"


def test_hoechstens_die_neuesten_frueheren_chats(welt, monkeypatch):
    import os
    monkeypatch.setattr(cv, "FRUEHERE_MAX", 2)
    for nr in range(1, 5):
        welt.chat("codex", _id(nr), f"t{nr}", nr)
        os.utime(welt.dateien["codex", _id(nr)], (nr, nr))
        welt.uebergabe("probe", ("codex", _id(nr)))
    d = cv.stand("probe")
    assert texte(d) == ["t3", "t4"] and d["fehlend"] == [{"harness": "codex", "grund": cv.ZU_ALT, "zahl": 2}]


# --- Geschlossene Aufgaben ------------------------------------------------------------

def _issue(nr, zu, titel="", *etiketten):
    return {"number": nr, "title": titel or f"Titel {nr}", "labels": [{"name": e} for e in etiketten or ("projekt:probe",)], "closedAt": zu,
            "url": f"https://github.com/Wer/lab/issues/{nr}"}


@pytest.fixture
def github(tmp_path, monkeypatch):
    monkeypatch.setattr(lv, "_projektlisten", {})
    monkeypatch.setattr(ld, "_sensibel", lambda p: p == "geheim")
    monkeypatch.setattr(chat_inspektor, "_ist_sensibler_kontext", lambda t: "geheim" in str(t or "").lower())

    class G:
        issues: list = []
        rufe: list = []

        @staticmethod
        def lesen(name="probe", anzahl=100, zeit=0.0):
            def lauf(befehl, _repo):
                G.rufe.append(befehl)
                return json.dumps(G.issues[:int(befehl[befehl.index("--limit") + 1])])
            return lv.projekt_aufgaben(name, anzahl, tmp_path, runner=lauf, uhr=lambda: zeit)
    G.issues, G.rufe = [], []
    return G


def test_geschlossene_aufgaben_neueste_zuerst_mit_obergrenze(github, monkeypatch):
    github.issues = [_issue(1, "2026-12-01T10:00:00Z"), _issue(2, "2026-12-03T10:00:00Z"), _issue(3, "2026-12-02T10:00:00Z")]
    d = github.lesen()
    assert [a["nummer"] for a in d["aufgaben"]] == [2, 3, 1] and d["aufgaben"][0]["zeit"] and not d["mehr"] and d["grund"] == ""
    assert github.lesen(anzahl=2)["mehr"]
    github.lesen(zeit=30.0)
    assert len(github.rufe) == 2 and github.rufe[0][:5] == ["gh", "issue", "list", "--state", "closed"], "nur gelesen und kurz gemerkt"
    monkeypatch.setattr(lv, "PROJEKT_MAX", 2)
    d = github.lesen(anzahl=9999)
    assert len(d["aufgaben"]) == 2 and not d["mehr"] and "GitHub" in d["grund"]
    github.lesen("personal-ai", 1)
    assert '"projekt:personal-ai-agent"' in github.rufe[-1][8] and '"projekt:personal_ai_agent"' in github.rufe[-1][8]
    with pytest.raises(ValueError):
        github.lesen('x" is:open')


def test_sensible_projekte_etiketten_und_titel_bleiben_draussen(github, monkeypatch):
    github.issues = [_issue(1, "2026-12-01T10:00:00Z"), _issue(2, "2026-12-02T10:00:00Z", "Plan für Geheim"),
                     _issue(3, "2026-12-03T10:00:00Z", "Knopf", "projekt:probe", "projekt:geheim")]
    d = github.lesen()
    assert [a["nummer"] for a in d["aufgaben"]] == [1] and d["gesperrt"] == 2 and "Knopf" not in json.dumps(d)
    zu = github.lesen("geheim")
    assert zu["aufgaben"] == [] and zu["grund"].startswith("Sensibles Projekt") and len(github.rufe) == 1, "GitHub wird nicht gefragt"
    monkeypatch.setattr(ld, "_sensibel", lambda p: True)
    assert github.lesen()["aufgaben"] == [], "eine neue Sperre gilt auch für die gemerkte Liste"


def test_route_verlangt_token_und_prueft_die_eingabe(monkeypatch):
    monkeypatch.setattr(lv, "projekt_aufgaben", lambda p, n: {"p": p, "n": n} if p == "probe" else (_ for _ in ()).throw(ValueError(p)))
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def ruf(frage, token=TOKEN):
            r = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/projekt/erledigt?{frage}", headers={"Authorization": f"Bearer {token}"})
            try:
                with urllib.request.urlopen(r, timeout=5) as a:
                    return a.status, json.loads(a.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        assert ruf("projekt=probe", "falsch")[0] == 401
        assert ruf("projekt=probe&anzahl=200") == (200, {"p": "probe", "n": 200})
        assert ruf("projekt=probe&anzahl=viele")[0] == 400 and ruf("projekt=..")[0] == 400
    finally:
        srv.shutdown(); srv.server_close()
    assert "/api/projekt/erledigt" in tablet_zugang.DATEN and "/api/projekt/erledigt" not in tablet_zugang.STEUERN_SENDEN


def _js(code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def _teil(von, bis):
    js = leitwarte_ui.render_js()
    return js[js.index(von):js.index(bis, js.index(von))]


def test_abgeschlossen_laedt_aeltere_nach_und_oeffnet_die_aufgabe():
    e = _js("""var karten, zeilen, knoepfe, rufe = [], kaputt = false, fokusProjekt = "probe", details = [];
      var board = { gelandet: [{ projekt: "probe", nummer: 900, titel: "PR", branch: "fix/probe-x-3", gemergt: "2026-12-01" }, { projekt: "probe", nummer: 901, titel: "ohne", branch: "fix/probe-y", gemergt: "2027-01-01" }] };
      var alle = []; for (var i = 1; i <= 140; i++) { alle.push({ nummer: i, titel: "T" + i, zeit: String(5000 - i), url: "u" }); }
      function projektKey(p) { return p; } function token() { return ""; } function datum(z) { return z; } function aufgabeNr(p) { var m = /-(\\d+)$/.exec(p.branch); return m ? "#" + m[1] : "PR " + p.nummer; }
      function fokusKarte(sp, t, x, f, d) { karten.push(t + "|" + x); details.push(d); } function knoten(a, t) { zeilen.push(t); }
      function steuerKnopf(sp, t, f) { knoepfe[t] = f; return { classList: { add() {} } }; }
      function fokusBauen(p) { karten = []; zeilen = []; knoepfe = {}; fertigZeigen({}, p); }
      async function fetch(u) { rufe.push(u); var n = +/anzahl=(\\d+)/.exec(u)[1]; return { ok: !kaputt, json: async () => kaputt ? { fehler: "x" } : { aufgaben: alle.slice(0, n), mehr: n < 140, grund: "", gesperrt: 1 } }; }
      """ + _teil("  var FERTIG_SEITE", "  function fokusBauen(") + """
      var warte = () => new Promise(r => setTimeout(r, 5));
      (async function () {
        fokusBauen("probe"); var zuerst = zeilen.slice(); await warte();
        var eins = [karten.length, karten[0], karten[1], zeilen.length], auf = details[details.length - 1]();
        for (var i = 0; i < 7; i++) { knoepfe["Ältere Aufgaben zeigen"](); await warte(); }
        var viele = karten.length; while (knoepfe["Ältere Aufgaben zeigen"]) { knoepfe["Ältere Aufgaben zeigen"](); await warte(); }
        var ende = karten.length; kaputt = true; fertigStaende = {}; fokusBauen("probe"); await warte();
        console.log(JSON.stringify({ zuerst, eins, auf, viele, ende, rufe: rufe.length, fehler: [Object.keys(knoepfe), zeilen[0]] }));
      })();""")
    assert e["zuerst"] == ["Geschlossene Aufgaben werden geladen …"]
    assert e["eins"] == [15, "#1 T1|geschlossen 4999", "#2 T2|geschlossen 4998", 1]
    assert e["auf"]["beschreibung"]["art"] == "issue" and e["auf"]["url"] == "u"
    assert e["viele"] == 120 and e["ende"] == 141 and e["rufe"] == 3, "140 Aufgaben und der Pull Request ohne Aufgabe, #3 nicht doppelt"
    assert e["fehler"] == [["Noch einmal versuchen"], "Die geschlossenen Aufgaben lassen sich gerade nicht laden."]
    assert "fertigZeigen(sp4, projekt)" in _teil("  function fokusBauen(", "  function fokusZeigen(")
    assert ".fokus-mehr { min-height:36px" in leitwarte_ui.render_html()


def test_ansicht_zeichnet_fruehere_chats_ohne_empfaenger_und_nennt_luecken():
    e = _js("""var gemalt = [], zeilen = [], teile = {}, NAME = { codex: "Codex" }, mitlesenZiel = null, chatQuittung = null, mitlesenMarke = "", verlauf = { alt: [], neu: [] };
      function el(i) { return teile[i] = teile[i] || { value: "", classList: { toggle() {} } }; } function leeren() { gemalt.push("leer"); } function chatStatus() {} function verlaufFilter() {} function sprungZeigen() {}
      function verlaufZeichnen() { gemalt.push(verlauf.neu.length); } function knoten(a, t) { zeilen.push(t); }
      """ + _teil("  function mitlesenZeigen(", "  function verlaufKnoten(") + """
      mitlesenZeigen({ sitzung: "", grund: "Frueher", marke: "m", beitraege: [1, 2], ab: "a", fehlend: [{ harness: "codex", zahl: 2, grund: "Weg." }, { harness: "", zahl: 1, grund: "Zu." }] });
      var kopf = el("mitlesen-kopf").textContent, erst = gemalt.slice(); gemalt = [];
      mitlesenZeigen({ sitzung: "", grund: "Gesperrt", marke: "", beitraege: [] });
      console.log(JSON.stringify({ kopf, erst, dann: gemalt, zeilen, ziel: mitlesenZiel }));""")
    assert e == {"kopf": "Frueher", "erst": ["leer", 2], "dann": ["leer", "leer"], "ziel": None,
                 "zeilen": ["2 Chats aus Codex fehlen hier. Weg.", "Zu."]}
