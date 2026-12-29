"""#691: Jeden Beitrag einzeln vorlesen, Neues auf Wunsch ansagen. Nie während eines Anrufs oder Diktats."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _js(rest):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var vorlesenAn = false;"):js.index("  function ansagenZeigen(")]
    kopf = """
var fokusProjekt = "", gesagt = [], gestoppt = 0, anrufAktiv = false, diktat = null, board = null, knoepfe = [];
var localStorage = { getItem: function () { return null; }, setItem: function () {} };
var speechSynthesis = { cancel: function () { gestoppt++; }, getVoices: function () { return []; }, speak: function (s) { gesagt.push(s); } };
var window = { speechSynthesis: speechSynthesis };
function SpeechSynthesisUtterance(t) { this.text = t; }
var document = { querySelectorAll: function () { return knoepfe; } };
function el() { return { content: { cloneNode: function () {} }, classList: { toggle: function () {} }, setAttribute: function () {}, addEventListener: function () {} }; }
function knoten(_, text) { var k = { textContent: text, replaceChildren: function () {}, classList: { contains: function () { return !!k.an; }, toggle: function (n, an) { k.an = an; } }, setAttribute: function () {},
  addEventListener: function (_, f) { k.klick = function () { f({ stopPropagation: function () {} }); }; } }; knoepfe.push(k); return k; }
var gemeldet = [], geholt = [], gespielt = [], dienst = "gut", Stopp = null;
function setTimeout(f) { if (dienst === "echt") { f(); } }
function blase(t) { gemeldet.push(t); }
function token() { return "x"; }
async function fetch(_, o) { var d = JSON.parse(o.body); geholt.push(d); if (dienst === "aus") { return { ok: false, json: async function () { return { fehler: "Der Sprachdienst antwortet gerade nicht." }; } }; }
  return { ok: true, arrayBuffer: async function () { return new ArrayBuffer(4); } }; }
window.AudioContext = function () { this.state = "running"; this.createBuffer = function () { return { getChannelData: function () { return []; } }; };
  this.createBufferSource = function () { var q = { connect: function () {}, start: function () { gespielt.push(1); if (dienst === "haengt") { Stopp = q; } else { q.onended(); } }, stop: function () { if (q.onended) { q.onended(); } } }; return q; }; };
function texte() { return gesagt.map(function (s) { return s.text; }); }
"""
    aus = subprocess.run(["node", "-"], input=kopf + teil + "\nstimmeWahl = 'geraet';\n" + rest, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    return json.loads(aus)


def test_ein_tipp_liest_ganz_vor_der_zweite_stoppt():
    ganz, zeichen, ende, stopp = _js("""
var lang = "Ein Satz mit Inhalt. ".repeat(100);
lautKnopf(null, lang); var k = knoepfe[0]; k.klick();
var ganz = texte().join(" ").length, zeichen = [k.an];
gesagt[gesagt.length - 1].onend(); zeichen.push(k.an);
k.klick(); var vorher = gestoppt; k.klick(); zeichen.push(k.an);
console.log(JSON.stringify([ganz, zeichen, liest === null, gestoppt > vorher]));""")
    assert ganz > 2000 and zeichen == [True, False, False] and ende and stopp


def test_code_und_tabellen_werden_nicht_buchstabiert():
    text = _js("""console.log(JSON.stringify(sprechbar("Fertig, siehe [Bericht](docs/x.md).\\n```py\\nx = 1\\n```\\n| a | b |\\n|---|---|\\nEnde #12.")));""")
    assert "x = 1" not in text and "docs" not in text and "a" not in text.split() and "Bericht" in text and "Nummer 12" in text


def test_im_anruf_und_beim_diktat_bleibt_es_still():
    assert _js("""anrufAktiv = true; lautKnopf(null, "Hallo."); knoepfe[0].klick(); anrufAktiv = false; diktat = {}; knoepfe[0].klick();
ansagenAn = true; ansageStand = { zeilen: {}, da: {}, gesagt: {} };
ansagen({ kopf: "", zeilen: [{ projekt: "alpha", nummer: 3, lage: "wartet", satz: "Frage offen." }], gelandet: [] });
console.log(JSON.stringify([gesagt.length, !!knoepfe[0].an]));""") == [0, False]


def test_ansagen_nennen_nur_neues_und_wiederholen_nichts():
    erst, neu, flackern = _js("""
function z(nr, lage) { return { projekt: "alpha", nummer: nr, lage: lage, satz: "Bitte antworten.", thema: "Suche" }; }
var p = { projekt: "alpha", titel: "feat(alpha): Suche geht schneller (#7)", zeit: "t1" }, r, erst, neu;
r = ansagenNeu(null, { zeilen: [z(3, "wartet")], gelandet: [p] }, 0); erst = r.saetze;
r = ansagenNeu(r.stand, { zeilen: [z(3, "wartet"), z(4, "arbeitet"), z(5, "hakt")], gelandet: [p, { projekt: "beta", titel: "fix(beta): Start klappt", zeit: "t2" }] }, 1000); neu = r.saetze;
r = ansagenNeu(r.stand, { zeilen: [z(5, "still")], gelandet: [] }, 2000);
r = ansagenNeu(r.stand, { zeilen: [z(5, "hakt")], gelandet: [p] }, 3000);
console.log(JSON.stringify([erst, neu, r.saetze]));""")
    assert erst == [] and flackern == []
    assert neu == ["alpha, Nummer 4 ist gestartet: Suche.", "alpha, Nummer 5 hakt. Bitte antworten.", "Gelandet, beta: Start klappt. Der Merge ist durch."]


def test_der_schalter_steht_in_der_reihe_ueber_dem_pult():
    html = leitwarte_ui.render_html()
    assert 'id="ansagen"' in html[html.index('<div id="pult-knoepfe">'):html.index('id="pult-klein"')]


def test_stimme_vom_pc_spielt_der_reihe_nach_und_meldet_das_ende():
    stimmen, saetze, spiele, ende, meldung, geraet = _js("""stimmeWahl = "erinome"; var ende = 0;
(async function () { sprechen("Eins. Zwei. Drei.", 900, function () { ende++; }); sprechen("Danach.", 900); await tonKette;
console.log(JSON.stringify([geholt.map(function (g) { return g.stimme; }), geholt.map(function (g) { return g.text; }), gespielt.length, ende, gemeldet, gesagt.length])); })();""")
    assert set(stimmen) == {"erinome"} and sorted(saetze) == ["Danach.", "Eins.", "Zwei. Drei."] and (spiele, ende, meldung, geraet) == (3, 1, [], 0)


def test_faellt_die_stimme_aus_steht_der_grund_da_und_das_geraet_liest_weiter():
    meldung, text = _js("""stimmeWahl = "klaus"; dienst = "aus";
(async function () { sprechen("Eins. Zwei.", 900); await tonKette; sprechen("Drei.", 900); await tonKette;
console.log(JSON.stringify([gemeldet, texte()])); })();""")
    assert len(meldung) == 1 and "Klaus ist gerade nicht zu hören: Der Sprachdienst" in meldung[0] and text == ["Eins.", "Zwei.", "Drei."]


def test_anhalten_beendet_auch_die_stimme_vom_pc():
    assert _js("""stimmeWahl = "klaus"; dienst = "haengt"; var ende = 0;
(async function () { sprechen("Eins. Zwei. Drei.", 900, function () { ende++; }); while (!Stopp) { await null; } stille(); await tonKette;
console.log(JSON.stringify([gespielt.length, ende, gemeldet.length, gesagt.length])); })();""") == [1, 0, 0, 0]


def test_jede_antwort_hat_einen_knopf_und_hermes_liest_klaus():
    assert _js("""stimmeWahl = "erinome"; window.speechSynthesis = null; lautKnopf(null, "Von Hermes.", true); lautKnopf(null, "Aus dem Projektchat.", false);
(async function () { knoepfe[0].klick(); await tonKette; knoepfe[1].klick(); await tonKette;
console.log(JSON.stringify([geholt.map(function (g) { return [g.stimme, g.text]; }), gespielt.length])); })();""") == [[["klaus", "Von Hermes."], ["erinome", "Aus dem Projektchat."]], 2]


def test_stummes_geraet_wird_gemeldet():
    assert "keine nutzbare eigene Stimme" in _js("""dienst = "echt"; sprechen("Hallo.", 100); console.log(JSON.stringify(gemeldet));""")[0]


def test_offene_frage_aus_dem_chat_liest_klaus():
    pc = _js("""stimmeWahl = "erinome"; ansagenAn = true; ansageStand = { zeilen: {}, da: {}, gesagt: {} };
(async function () { ansagen({ kopf: "", zeilen: [{ projekt: "beta", nummer: 4, lage: "hakt", thema: "Suche", satz: "Die Prüfung ist rot." }, { projekt: "alpha", nummer: 3, lage: "wartet", satz: "Soll es lila sein?" }], gelandet: [] });
await tonKette; console.log(JSON.stringify(geholt.map(function (g) { return [g.stimme, g.text.trim()]; }))); })();""")
    assert sorted(pc) == [["erinome", "Die Prüfung ist rot."], ["erinome", "alpha, Nummer 3 wartet auf dich."], ["erinome", "beta, Nummer 4 hakt."], ["klaus", "Soll es lila sein?"]]


def test_startansage_kommt_erst_wenn_das_shuttle_im_orbit_ist():
    assert _js("""ansagenAn = true; ansageStand = { zeilen: {}, da: {}, gesagt: {} }; var shuttles = [], pruefen = null, aus = [];
setInterval = function (f) { pruefen = f; return 1; }; clearInterval = function () { pruefen = null; };
ansagen({ kopf: "", zeilen: [{ projekt: "beta", nummer: 4, lage: "arbeitet", thema: "Suche", satz: "" }], gelandet: [] });
stimmeWahl = "geraet"; pruefen(); aus.push(texte().length); shuttles = [{ branch: "feat/beta-suche-4", startZeit: 5 }]; pruefen(); aus.push(texte().length);
shuttles[0].startZeit = null; pruefen(); console.log(JSON.stringify([aus, texte().join(" "), pruefen]));""") == [[0, 0], "beta, Nummer 4 ist gestartet: Suche.", None]


def test_startansage_entfaellt_wenn_nichts_fliegt():
    assert _js("""ansagenAn = true; var shuttles = [], jetzt = 0; Date.now = function () { return jetzt; }; clearInterval = function () {};
startAnsagen = [{ satz: "alpha ist gestartet.", projekt: "alpha", nummer: 4, bis: 300000 }]; startTakt = 1; jetzt = 299000; startAnsagenPruefen(); var a = startAnsagen.length;
jetzt = 301000; startAnsagenPruefen(); console.log(JSON.stringify([a, startAnsagen.length, startTakt, texte()]));""") == [1, 0, None, []]
