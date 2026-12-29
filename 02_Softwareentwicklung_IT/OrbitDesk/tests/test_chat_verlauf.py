"""#600: Ein Projektverlauf über alle Programme. Zeitfolge, Filter, Nachladen und der Empfänger des Schreibfelds."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import chat_discovery, chat_inspektor, chat_mitlesen as cm, chat_verlauf as cv, leitwarte_ui

CLAUDE, CODEX = "11111111-aaaa-bbbb-cccc-000000000001", "22222222-aaaa-bbbb-cccc-000000000002"
START = datetime(2026, 12, 28, 10, tzinfo=timezone.utc)


def _wann(minute):
    return (START + timedelta(minutes=minute)).isoformat().replace("+00:00", "Z")


def cl(minute, text, rolle="assistant"):
    return {"type": rolle, "timestamp": _wann(minute), "message": {"role": rolle, "content": [{"type": "text", "text": text}]}}


def tool(minute, name="Bash"):
    return {"type": "assistant", "timestamp": _wann(minute), "message": {"content": [{"type": "tool_use", "name": name, "input": {"x": "GEHEIM"}}]}}


def cx(minute, text):
    return {"type": "response_item", "timestamp": _wann(minute), "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]}}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "_PFADE", {})
    dateien = {"claude": tmp_path / "cl.jsonl", "codex": tmp_path / "cx.jsonl"}
    bindungen = [("probe", "claude", CLAUDE), ("probe", "codex", CODEX)]
    monkeypatch.setattr(cm, "_datei", lambda h, s: dateien.get(h))
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda thema=None, *, harness=None, **k: [b for b in bindungen if b[0] == thema and harness in (None, b[1])])
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"status": "bereit"})
    monkeypatch.setattr(cv, "_zustaendig", lambda t: "")

    class W:
        chats = bindungen

        @staticmethod
        def schreiben(harness, *objekte):
            with dateien[harness].open("a", encoding="utf-8") as f:
                f.write("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in objekte))
    return W


def texte(d):
    return [(b["harness"], b["text"]) for b in d["beitraege"]]


def test_alle_programme_in_einer_zeitfolge(welt):
    welt.schreiben("claude", cl(1, "a1", "user"), cl(4, "a2 ü"))
    welt.schreiben("codex", cx(2, "b1"), cx(3, "b2"), cx(5, "b3"))
    d = cv.stand("probe")
    assert texte(d) == [("claude", "a1"), ("codex", "b1"), ("codex", "b2"), ("claude", "a2 ü"), ("codex", "b3")]
    assert d["programme"] == ["claude", "codex"] and not d["aelter"] and all(b["zeit"] for b in d["beitraege"])
    assert len({b["id"] for b in d["beitraege"]}) == 5


def test_filter_zeigt_ein_programm_und_unbekanntes_zaehlt_als_alle(welt):
    welt.schreiben("claude", cl(1, "a"))
    welt.schreiben("codex", cx(2, "b"))
    d = cv.stand("probe", "claude")
    assert texte(d) == [("claude", "a")] and d["filter"] == "claude" and d["programme"] == ["claude", "codex"]
    assert cv.stand("probe", "agy")["filter"] == "" and len(cv.stand("probe", "agy")["beitraege"]) == 2


def test_aeltere_teile_kommen_lueckenlos_und_ohne_dopplung(welt, monkeypatch):
    monkeypatch.setattr(cv, "SEITE", 7)
    welt.schreiben("claude", *[cl(3 * i, f"c{i} " + "ü" * (i * 50)) for i in range(25)])
    welt.schreiben("codex", *[cx(3 * i + 1, f"x{i}") for i in range(9)])
    d = cv.stand("probe")
    alles, runden = d["beitraege"], 0
    while d["aelter"]:
        d = cv.stand("probe", vor=d["ab"])
        alles, runden = d["beitraege"] + alles, runden + 1
    assert runden == 4 and len(alles) == 34 == len({b["id"] for b in alles})
    assert [b["zeit"] for b in alles] == sorted(b["zeit"] for b in alles)


def test_offene_ansicht_behaelt_ihren_anfang(welt, monkeypatch):
    monkeypatch.setattr(cv, "SEITE", 3)
    welt.schreiben("claude", *[cl(i, f"c{i}") for i in range(5)])
    welt.schreiben("codex", cx(0, "x"))
    d = cv.stand("probe")
    welt.schreiben("codex", *[cx(10 + i, f"neu{i}") for i in range(6)])
    neu = cv.stand("probe", marke=d["marke"], seit=d["ab"])
    assert neu["fort"] and neu["ab"] == d["ab"]
    assert neu["beitraege"][:3] == d["beitraege"] and len(neu["beitraege"]) == 9
    monkeypatch.setattr(cv, "FENSTER_MAX", 4)
    frisch = cv.stand("probe", seit=d["ab"])
    assert "fort" not in frisch and len(frisch["beitraege"]) == 3 and frisch["aelter"], "zu viel Neues: von vorn am Ende"


def test_unveraendert_kommt_kein_inhalt(welt):
    welt.schreiben("claude", cl(1, "a"))
    welt.schreiben("codex", cx(2, "b"))
    d = cv.stand("probe")
    zweit = cv.stand("probe", marke=d["marke"], seit=d["ab"])
    assert zweit["unveraendert"] and "beitraege" not in zweit and zweit["sitzung"] == d["sitzung"]


def test_werkzeuge_werden_zusammengefasst_ohne_inhalt(welt):
    welt.schreiben("claude", cl(1, "los"), *[tool(2 + i, n) for i, n in enumerate(["Bash", "Read", "Edit"])])
    welt.schreiben("codex", cx(0, "x"))
    d = cv.stand("probe", "claude")
    assert texte(d)[-1] == ("claude", "Bash, Read, Edit") and "GEHEIM" not in json.dumps(d)


def test_halb_geschriebene_zeile_und_gekuerzte_datei(welt, tmp_path):
    welt.schreiben("claude", cl(1, "a"), cl(2, "b"))
    welt.schreiben("codex", cx(0, "x"))
    d = cv.stand("probe", "claude")
    with (tmp_path / "cl.jsonl").open("a", encoding="utf-8") as f:
        f.write('{"type": "assist')
    assert texte(cv.stand("probe", "claude", seit=d["ab"]))[-1] == ("claude", "b")
    (tmp_path / "cl.jsonl").write_text(json.dumps(cl(3, "neu")) + "\n", encoding="utf-8")
    weit = ",".join(f"{s.split(':')[0]}:999999" for s in d["ab"].split(","))
    assert texte(cv.stand("probe", "claude", seit=weit)) == [("claude", "neu")]
    assert texte(cv.stand("probe", "claude", vor=weit)) == [("claude", "neu")]


def test_zeilen_ueber_blockgrenzen(tmp_path):
    zeilen = [("z%d" % i) * (i * 7 % 40 + 1) for i in range(60)]
    datei = tmp_path / "x"
    datei.write_bytes(("\n".join(zeilen) + "\n").encode())
    roh = datei.read_bytes()
    for block in (1, 2, 5, 16, 1000):
        gelesen = list(cv._zeilen_vor(datei, len(roh), block))
        assert [z.decode() for _p, z in reversed(gelesen)] == zeilen
        assert all(roh[p:p + len(z)] == z and (p == 0 or roh[p - 1:p] == b"\n") for p, z in gelesen)
        mitte = gelesen[30][0]
        assert list(cv._zeilen_vor(datei, mitte, block)) == gelesen[31:]


def test_lange_strecke_ohne_beitraege_verliert_keine_zeile(welt, monkeypatch):
    monkeypatch.setattr(cv, "ZEILEN_MAX", 4)
    welt.schreiben("claude", cl(1, "alt"), *[{"type": "progress"}] * 9, cl(9, "neu"))
    welt.schreiben("codex", cx(0, "x"))
    d, alles = cv.stand("probe", "claude"), []
    for _ in range(6):
        alles = texte(d) + alles
        if not d["aelter"]:
            break
        d = cv.stand("probe", "claude", vor=d["ab"])
    assert alles == [("claude", "alt"), ("claude", "neu")]


def test_empfaenger_ist_der_zustaendige_chat_oder_der_des_filters(welt, tmp_path, monkeypatch):
    welt.schreiben("claude", cl(1, "a"))
    welt.schreiben("codex", cx(2, "b"))
    os.utime(tmp_path / "cl.jsonl", (1, 1))
    assert cv.stand("probe")["harness"] == "codex", "ohne Besitzdatei der zuletzt benutzte"
    assert cv.stand("probe", bevorzugt="claude")["harness"] == "claude"
    monkeypatch.setattr(cv, "_zustaendig", lambda t: "claude")
    assert (cv.stand("probe")["harness"], cv.stand("probe")["sitzung"]) == ("claude", CLAUDE)
    assert cv.stand("probe", "codex")["sitzung"] == CODEX
    monkeypatch.setattr(cv, "_zustaendig", lambda t: "agy")
    assert cv.stand("probe")["harness"] == "codex"


def test_hermes_steht_mit_im_verlauf(welt, tmp_path, monkeypatch):
    welt.chats.append(("probe", "hermes", "hermes-0001"))
    db = tmp_path / "state.db"
    con = sqlite3.connect(db)
    con.execute("create table messages (id integer primary key, session_id text, role text, content text, timestamp real)")
    t = START.timestamp()
    con.executemany("insert into messages (session_id, role, content, timestamp) values (?,?,?,?)",
                    [("hermes-0001", "user", "h1", t + 90), ("hermes-0001", "tool", "ROH", t + 91), ("fremd", "assistant", "FREMD", t + 92),
                     ("hermes-0001", "assistant", "h2", t + 200)])
    con.commit()
    con.close()
    monkeypatch.setattr(chat_discovery, "hermes_db_pfad", lambda: db)
    monkeypatch.setattr(cv, "SEITE", 2)
    welt.schreiben("claude", cl(1, "a"), cl(2, "b"))
    welt.schreiben("codex", cx(0, "x"))
    d = cv.stand("probe")
    assert texte(d) == [("claude", "b"), ("hermes", "h2")]
    assert texte(cv.stand("probe", vor=d["ab"])) == [("claude", "a"), ("hermes", "h1")]


def test_leere_hermes_zeilen_beenden_den_verlauf_nicht_und_eine_kaputte_datenbank_auch_nicht(welt, tmp_path, monkeypatch):
    welt.chats.append(("probe", "hermes", "hermes-0001"))
    db = tmp_path / "state.db"
    con = sqlite3.connect(db)
    con.execute("create table messages (id integer primary key, session_id text, role text, content text, timestamp real)")
    con.executemany("insert into messages (session_id, role, content, timestamp) values (?,?,?,?)",
                    [("hermes-0001", "user", "alt", 1.0), *[("hermes-0001", "assistant", "", 2.0)] * 900, ("hermes-0001", "assistant", "neu", 3.0)])
    con.commit()
    con.close()
    monkeypatch.setattr(chat_discovery, "hermes_db_pfad", lambda: db)
    welt.schreiben("claude", cl(1, "a"))
    welt.schreiben("codex", cx(0, "x"))
    d = cv.stand("probe", "hermes")
    assert texte(d) == [("hermes", "alt"), ("hermes", "neu")] and d["zeit"].startswith("1970")
    db.write_bytes(b"kaputt" * 500)
    assert texte(cv.stand("probe")) == [("codex", "x"), ("claude", "a")]

    def zu(*_a, **_k):
        raise sqlite3.OperationalError("unable to open database file")
    monkeypatch.setattr(cv.sqlite3, "connect", zu)
    assert texte(cv.stand("probe")) == [("codex", "x"), ("claude", "a")]


def test_angefangene_zeile_eines_ruhigen_chats_fehlt_spaeter_nicht(welt, tmp_path, monkeypatch):
    monkeypatch.setattr(cv, "SEITE", 3)
    welt.schreiben("claude", cl(1, "alt"))
    welt.schreiben("codex", *[cx(5 + i, f"x{i}") for i in range(5)])
    zeile = json.dumps(cl(20, "NEUESTE")) + "\n"
    with (tmp_path / "cl.jsonl").open("a", encoding="utf-8") as f:
        f.write(zeile[:40])
    d = cv.stand("probe")
    with (tmp_path / "cl.jsonl").open("a", encoding="utf-8") as f:
        f.write(zeile[40:])
    neu = cv.stand("probe", marke=d["marke"], seit=d["ab"])
    assert neu["fort"] and texte(neu)[-1] == ("claude", "NEUESTE")


def test_lange_strecke_ohne_beitraege_verdeckt_andere_chats_nicht(welt, monkeypatch):
    monkeypatch.setattr(cv, "ZEILEN_MAX", 4)
    welt.schreiben("claude", cl(1, "a"), *[{"type": "progress", "timestamp": _wann(2)}] * 9)
    welt.schreiben("codex", cx(5, "x"))
    d = cv.stand("probe")
    assert texte(d) == [("codex", "x")] and d["aelter"]
    assert texte(cv.stand("probe", vor=d["ab"])) == [("claude", "a")]
    welt.schreiben("claude", {"type": "progress", "timestamp": _wann(6)})
    assert cv.stand("probe", marke=d["marke"], seit=d["ab"])["fort"]


def test_nebenthema_bestimmt_den_empfaenger_nicht(welt, monkeypatch):
    chats = [(9.0, "claude", "neben-0001", None, "a-neben", 0), (5.0, "claude", CLAUDE, None, "probe", 0), (3.0, "codex", CODEX, None, "probe", 0)]
    monkeypatch.setattr(cv, "_zustaendig", lambda t: {"probe": "codex", "a-neben": "claude"}[t])
    assert cv._empfaenger(chats, "probe", "", "claude")[2] == CODEX
    assert cv._empfaenger(chats, "probe", "claude", "")[2] == CLAUDE, "der eigene Chat vor dem neueren des Nebenthemas"
    ohne_eigenen = [(9.0, "codex", "neben-0002", None, "a-neben", 0), chats[1]]
    assert cv._empfaenger(ohne_eigenen, "probe", "", "")[2] == CLAUDE, "der Besitzer hat nur im Nebenthema einen Chat"
    assert cv._empfaenger(ohne_eigenen, "probe", "codex", "")[2] == "neben-0002"
    gesendet = []
    monkeypatch.setattr(cm, "_chats_finden", lambda t, h: [c for c in chats if c[1] == h])
    monkeypatch.setattr(cm.chat_nachricht, "senden", lambda h, s, *a, **k: gesendet.append(s) or type("E", (), {"ok": True, "status": "zugestellt"}))
    assert cm.senden("probe", "claude", CLAUDE, "Hallo")["ok"] and gesendet == [CLAUDE]


def test_sensibles_projekt_bleibt_zu(welt, monkeypatch):
    welt.schreiben("claude", cl(1, "a"))
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: True)
    for weg in ({}, {"vor": "0123456789:99"}):
        d = cv.stand("probe", **weg)
        assert d["beitraege"] == [] and not d["sitzung"] and "Hermes" in d["grund"]


def test_oberflaeche_nennt_den_empfaenger_und_merkt_den_filter():
    js, html = leitwarte_ui.render_js(), leitwarte_ui.render_html()
    teil = js[js.index("  var verlauf = {"):js.index("  // #371: Enter sendet")]
    assert '"Du schreibst an "' in teil and '"Nachricht an "' in teil and '"Weiter mit "' in teil and "innerHTML" not in teil
    assert teil.count('"orbitdesk_verlauf"') == 2 and 'id="mitlesen-filter"' in html


def test_entwurf_geht_nie_still_an_ein_anderes_programm():
    """Wechselt der Empfänger beim Schreiben, ist das erste Senden nur eine Rückfrage."""
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    teil = js[js.index("  async function chatSenden("):js.index('  el("chat-senden").addEventListener')]
    lauf = subprocess.run(["node", "-e", """
var DIKTAT_CHAT = {}, diktatAn = function () { return false; }, diktatSenden = diktatAn;
var gesendet = [], meldungen = [], feld = { value: "Bitte bauen", addEventListener: function () {}, classList: { add: function () {}, remove: function () {}, toggle: function () {} } }, zielNeu = "Codex", chatQuittung = null, chatSendet = false, mitlesenLauf = 1;
var mitlesenZiel = { thema: "p", harness: "codex", sitzung: "s" };
function leeren() {} function el() { return feld; } function chatStatus(t) { meldungen.push(t); } function chatKnopf() {} function token() { return ""; }
async function fetch(u, o) { gesendet.push(JSON.parse(o.body).harness); return { ok: true, json: async function () { return { ok: true, meldung: "Angekommen." }; } }; }
""" + teil + """
(async function () { await chatSenden(); var erst = gesendet.length; await chatSenden(); console.log(JSON.stringify([erst, gesendet, meldungen[0], feld.value])); })();"""],
        capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.stdout.strip(), lauf.stderr
    assert json.loads(lauf.stdout) == [0, ["codex"], "Empfänger ist jetzt Codex. Passt das, sende noch einmal.", ""], lauf.stderr
    assert "if (chatSendet) { return; }" in js[js.index("  function verlaufFilter("):js.index("  function mitlesenZeigen(")]


def test_filterwechsel_mit_entwurf_fragt_nach_und_ein_wechsel_beim_senden_leert_das_feld():
    """Der ganze Ablauf mit dem echten Skript: Entwurf an Claude, Filter auf Codex, erst das zweite Senden geht hinaus."""
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    zeigen = js[js.index("  function mitlesenZeigen("):js.index("  function verlaufKnoten(")]
    senden = js[js.index("  async function chatSenden("):js.index('  el("chat-senden").addEventListener')]
    start = next(z for z in js.splitlines() if "mitlesenZiel = null; if (!entwurfBehalten)" in z)
    lauf = subprocess.run(["node", "-e", """
var gesendet = [], meldung = "", teile = {}, dazwischen = null;
function leer() { return { value: "", textContent: "", classList: { add: function () {}, remove: function () {}, toggle: function () {} }, setAttribute: function () {},
  appendChild: function () {}, addEventListener: function () {}, scrollHeight: 0, scrollTop: 0, clientHeight: 0 }; }
function el(i) { return teile[i] = teile[i] || leer(); }
var document = { createTextNode: function () { return {}; } }, NAME = { claude: "Claude Code", codex: "Codex" }, MITLESEN_STATUS = {};
var DIKTAT_CHAT = {}, spricht = false, diktatAn = function () { return spricht; }, diktatSenden = function () { return false; };
var mitlesenLauf = 1, mitlesenMarke = "", mitlesenZiel = null, chatSendet = false, chatQuittung = null, zielNeu = "", zielZuletzt = "", verlauf = { alt: [], neu: [] };
function leeren() {} function knoten() {} function chatZeit() { return ""; } function verlaufFilter() {} function verlaufZeichnen() {}
function chatStatus(t) { meldung = t; } function chatKnopf() {} function token() { return ""; }
async function fetch(u, o) { gesendet.push(JSON.parse(o.body).harness); if (dazwischen) { dazwischen(); }
  return { ok: true, json: async function () { return { ok: true, meldung: "Angekommen." }; } }; }
function kommt(h) { mitlesenZeigen({ thema: "p", harness: h, sitzung: "s-" + h, beitraege: [], marke: h }); }
function neustart(entwurfBehalten) { mitlesenLauf++; mitlesenMarke = "";
""" + start + "}" + zeigen + senden + """
(async function () {
  var aus = [], feld = el("chat-text");
  kommt("claude"); feld.value = "Entwurf"; neustart(true); kommt("codex"); aus.push(meldung);
  await chatSenden(); aus.push(gesendet.length); await chatSenden(); aus.push(gesendet.join(), feld.value);
  feld.value = "Zwei"; dazwischen = function () { kommt("claude"); }; await chatSenden(); aus.push(gesendet.join(), feld.value, meldung, zielNeu);
  neustart(false); kommt("codex"); feld.value = "Drei"; dazwischen = null; await chatSenden(); aus.push(gesendet.join());
  spricht = true; kommt("claude"); spricht = false; feld.value = "Gesprochen"; await chatSenden(); aus.push(gesendet.length, feld.value);      // #780: Wechsel beim Sprechen
  await chatSenden(); aus.push(gesendet[3]);
  console.log(JSON.stringify(aus));
})();"""], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.stdout.strip(), lauf.stderr
    assert json.loads(lauf.stdout) == ["Der Empfänger hat gewechselt. Deine Nachricht ginge jetzt an Codex.", 0, "codex", "",
                                       "codex,codex", "", "Angekommen.", "", "codex,codex,codex",
                                       3, "Gesprochen", "claude"]
