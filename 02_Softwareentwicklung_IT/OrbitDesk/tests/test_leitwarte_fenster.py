"""#852: Chats als Fenster. Rechnen, Senden und Laden mit erfundenen Daten."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_fenster, leitwarte_ui, orbi_app


def _js(rest):
    if not shutil.which("node"):
        pytest.skip("Node fehlt")
    kopf = """
var window = { innerWidth: 1180, innerHeight: 780, matchMedia: function () { return { matches: false }; }, addEventListener: function () {} };
var document = { hidden: false, activeElement: null }, fokusProjekt = "", board = null, NAME = { claude: "Claude Code", codex: "Codex" }, MITLESEN_STATUS = { bereit: "wartet auf Eingabe" };
var gesendet = [], antwort = { ok: true, meldung: "Angekommen.", zeit: "2026-12-29T08:00:00Z" }, gemalt = 0;
function el() { return { addEventListener: function () {} }; } function token() { return "x"; } function farbe() { return "#fff"; } function chatZeit() { return "08:00"; }
function leeren(n) { n.kinder = []; } function verlaufMalen() { gemalt += 1; } function projektKey(p) { return String(p).toLowerCase(); } function harnessVon() { return "claude"; }
function knoten() { return {}; } function inArbeit(w) { return w.an; }
async function fetch(_, o) { gesendet.push(JSON.parse(o.body)); return { ok: true, json: async function () { return antwort; } }; }
function fenster() { return { projekt: "alpha", klein: false, sendet: false, neu: "", zuletzt: "", gesendet: "", marke: "", ziel: null, verlauf: { wahl: "", alt: [], neu: [] },
  box: { style: { setProperty: function () {} } }, lage: {}, an: {}, los: {}, wahl: { dataset: { marke: "|" } }, liste: { scrollHeight: 0, scrollTop: 0, clientHeight: 0 },
  stand: { classList: { toggle: function (_, w) { this.warn = w; } } }, feld: { value: "", setAttribute: function () {} } }; }
function chat(sitzung, mehr) { return Object.assign({ thema: "alpha", harness: "claude", sitzung: sitzung, status: "bereit", programme: [], beitraege: [], marke: "m" }, mehr); }
"""
    js = leitwarte_ui.render_js()
    post = js[js.index("  async function chatPost("):js.index("  el(\"chat-senden\").addEventListener")]
    aus = subprocess.run(["node", "-"], input=kopf + post + js[js.index("  function verlaufBereinigen("):js.index("  function mitlesenUebernehmen(")] + leitwarte_fenster.JS + "\n(async function () {" + rest + "})();", capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert aus.returncode == 0, aus.stderr
    return json.loads(aus.stdout)


def test_raster_fuellt_die_flaeche_ohne_luecke_und_ueberlappung():
    plan = _js("console.log(JSON.stringify([1,2,3,4,5,7,8].map(function (n) { return cfRaster(n, 1180, 780); }).concat([cfRaster(3, 800, 1100)])));")
    assert [(p["x"], p["b"]) for p in plan[1]] == [(0, 0.5), (0.5, 0.5)]
    assert len({p["y"] for p in plan[2]}) == 1 and plan[0][0]["b"] == 0.5
    assert len({p["y"] for p in plan[7]}) == 2      # hochkant passen drei nicht nebeneinander
    for teile in plan[1:]:
        assert sum(p["b"] * p["h"] for p in teile) == pytest.approx(1)


def test_fenster_bleibt_im_bild_auch_bei_kaputter_ablage():
    a, b, c = _js("""console.log(JSON.stringify([cfPassend({ x: 5, y: -3, b: 0.5, h: 0.5 }), cfPassend(null), cfPassend({ x: "a", y: NaN, b: 0.001, h: 99 })]));""")
    assert (a["x"], a["y"]) == (0.5, 0)
    for o in (a, b, c):
        assert 0 <= o["x"] <= 1 - o["b"] and 0 <= o["y"] <= 1 - o["h"] and o["b"] * 1180 >= 259


def test_ein_hohes_fenster_laesst_sich_nach_unten_schieben_und_wird_wieder_gross():
    runter, zurueck, tief = _js("""var o = { x: 0, y: 0, b: 0.5, h: 1 };
console.log(JSON.stringify([cfPassend(cfSchieben(o, 0.1, 0.25)), cfPassend(cfSchieben(o, 0.1, 0)), cfPassend(cfSchieben(o, 0, 5))]));""")
    assert runter == {"x": 0.1, "y": 0.25, "b": 0.5, "h": 0.75} and zurueck["h"] == 1
    assert tief["y"] + tief["h"] == pytest.approx(1) and tief["h"] * 722 >= 199


def test_senden_geht_an_den_gezeigten_chat_und_nie_still_an_einen_anderen():
    zahl, status, erneut, feld = _js("""
var f = fenster(); cfZeigen(f, chat("s1")); f.feld.value = "Hallo";
cfZeigen(f, chat("s2", { harness: "codex" }));
await cfSenden(f); var zahl = gesendet.length, status = f.stand.textContent;
await cfSenden(f);
console.log(JSON.stringify([zahl, status, gesendet, f.feld.value]));""")
    assert zahl == 0 and "Codex" in status and feld == ""
    assert erneut == [{"thema": "alpha", "harness": "codex", "sitzung": "s2", "text": "Hallo"}]


def test_nicht_gesendeter_text_bleibt_stehen_und_ohne_chat_geht_nichts():
    zahl, text, warn = _js("""
var f = fenster(); f.feld.value = "Hallo"; await cfSenden(f); var zahl = gesendet.length;
cfZeigen(f, chat("s1")); antwort = { fehler: "Chat ist gesperrt." }; await cfSenden(f);
console.log(JSON.stringify([zahl, f.feld.value, f.stand.textContent]));""")
    assert zahl == 0 and text == "Hallo" and warn == "Chat ist gesperrt."


def test_es_laedt_nur_was_zu_sehen_ist():
    assert _js("""var f = fenster(), aus = [cfSichtbar(f)]; f.klein = true; aus.push(cfSichtbar(f)); f.klein = false; fokusProjekt = "x"; aus.push(cfSichtbar(f));
fokusProjekt = ""; document.hidden = true; aus.push(cfSichtbar(f)); console.log(JSON.stringify(aus));""") == [True, False, False, False]


def test_aktive_projekte_einmal_und_nur_mit_laufender_arbeit():
    assert _js("""board = { worktrees: [{ projekt: "beta", an: 1 }, { projekt: "Alpha", an: 1 }, { projekt: "beta", an: 1 }, { projekt: "ruht" }] };
console.log(JSON.stringify(cfProjekte()));""") == ["Alpha", "beta"]


def test_seite_enthaelt_fenster_und_merkt_sich_keinen_text():
    js, html = leitwarte_ui.render_js(), leitwarte_ui.render_html()
    assert "__FENSTER" not in js + html and 'id="cf-ebene"' in html and "#cf-ebene" in html and "function cfOeffnen(" in js
    merken = leitwarte_fenster.JS[leitwarte_fenster.JS.index("function cfMerken("):leitwarte_fenster.JS.index("function cfNachVorn(")]
    assert "feld" not in merken and "beitraege" not in merken
    assert "chatPost(" in leitwarte_fenster.JS and not re.findall(r'fetch\("', leitwarte_fenster.JS)      # nur der eine Sendeweg


@pytest.mark.parametrize("satz", ["Zeig mir alle aktiven Chats", "Öffne alle Chats", "Zeig mir die laufenden Chats nebeneinander"])
def test_orbi_oeffnet_alle_aktiven_chats(satz):
    assert orbi_app.erkennen(satz) == {"werkzeug": "ansicht_oeffnen", "args": {"ansicht": "chats"}}


def test_eine_frage_nach_den_chats_oeffnet_keine_fenster():
    assert orbi_app.erkennen("Zeig mir die Chats") is None and orbi_app.erkennen("Was machen alle Chats?") is None


def test_sendefehler_wird_nicht_von_alter_zustellmeldung_ueberschrieben():
    stand, warn = _js("""
var f = fenster(); cfZeigen(f, chat("s1")); f.feld.value = "Wichtig";
fetch = async function () { throw new Error("offline"); };
await cfSenden(f);
cfZeigen(f, chat("s1", { auftrag: { meldung: "Frueher angekommen.", status: "zugestellt", zeit: "2026-12-29T07:00:00Z" } }));
console.log(JSON.stringify([f.stand.textContent, !!f.stand.classList.warn]));""")
    assert "Verbindung unterbrochen" in stand and warn is True


def test_ungesendeter_entwurf_blockiert_automatisches_neuladen():
    ohne, mit, sendend = _js("""
var f = fenster(); cfAlle.push(f);
var ohne = cfUngesendet();
f.feld.value = "Entwurf"; var mit = cfUngesendet();
f.feld.value = ""; f.sendet = true; var sendend = cfUngesendet();
console.log(JSON.stringify([ohne, mit, sendend]));""")
    assert (ohne, mit, sendend) == (False, True, True)
    js = leitwarte_ui.render_js()
    assert "!cfUngesendet() && !chatSendet && !(fokusProjekt && el(\"chat-text\").value.trim())" in js


def test_wechsel_zu_als_fenster_uebernimmt_entwurf():
    js = leitwarte_fenster.JS
    assert 'var p = fokusProjekt, entwurf = el("chat-text").value, wahl = verlauf.wahl;' in js
    assert 'if (!f.feld.value) { f.feld.value = entwurf; }' in js
    assert 'el("chat-text").value = "";' in js
