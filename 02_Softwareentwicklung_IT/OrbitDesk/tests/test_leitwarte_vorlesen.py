"""#691: Jeden Beitrag einzeln vorlesen, Neues auf Wunsch ansagen. Nie während eines Anrufs oder Diktats."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _js(rest):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var vorlesenAn = false;"):js.index("  function ansagenZeigen(")]
    kopf = """
var gesagt = [], gestoppt = 0, anrufAktiv = false, diktat = null, board = null, knoepfe = [];
var localStorage = { getItem: function () { return null; }, setItem: function () {} };
var speechSynthesis = { cancel: function () { gestoppt++; }, getVoices: function () { return []; }, speak: function (s) { gesagt.push(s); } };
var window = { speechSynthesis: speechSynthesis };
function SpeechSynthesisUtterance(t) { this.text = t; }
var document = { querySelectorAll: function () { return knoepfe; } };
function el() { return { classList: { toggle: function () {} }, setAttribute: function () {}, addEventListener: function () {} }; }
function knoten(_, text) { var k = { textContent: text, classList: { add: function () {}, toggle: function (n, an) { k.an = an; } }, setAttribute: function () {},
  addEventListener: function (_, f) { k.klick = function () { f({ stopPropagation: function () {} }); }; } }; knoepfe.push(k); return k; }
function texte() { return gesagt.map(function (s) { return s.text; }); }
"""
    aus = subprocess.run(["node", "-"], input=kopf + teil + rest, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    return json.loads(aus)


def test_ein_tipp_liest_ganz_vor_der_zweite_stoppt():
    ganz, zeichen, ende, stopp = _js("""
var lang = "Ein Satz mit Inhalt. ".repeat(100);
lautKnopf(null, lang); var k = knoepfe[0]; k.klick();
var ganz = texte().join(" ").length, zeichen = [k.textContent];
gesagt[gesagt.length - 1].onend(); zeichen.push(k.textContent);
k.klick(); var vorher = gestoppt; k.klick(); zeichen.push(k.textContent);
console.log(JSON.stringify([ganz, zeichen, liest === null, gestoppt > vorher]));""")
    assert ganz > 2000 and zeichen == ["■", "🔈", "🔈"] and ende and stopp


def test_code_und_tabellen_werden_nicht_buchstabiert():
    text = _js("""console.log(JSON.stringify(sprechbar("Fertig, siehe [Bericht](docs/x.md).\\n```py\\nx = 1\\n```\\n| a | b |\\n|---|---|\\nEnde #12.")));""")
    assert "x = 1" not in text and "docs" not in text and "a" not in text.split() and "Bericht" in text and "Nummer 12" in text


def test_im_anruf_und_beim_diktat_bleibt_es_still():
    assert _js("""anrufAktiv = true; lautKnopf(null, "Hallo."); knoepfe[0].klick(); anrufAktiv = false; diktat = {}; knoepfe[0].klick();
ansagenAn = true; ansageStand = { zeilen: {}, da: {}, gesagt: {} };
ansagen({ kopf: "", zeilen: [{ projekt: "alpha", nummer: 3, lage: "wartet", satz: "Frage offen." }], gelandet: [] });
console.log(JSON.stringify([gesagt.length, knoepfe[0].textContent]));""") == [0, "🔈"]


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
    assert neu == ["alpha, Nummer 4 ist gestartet: Suche.", "alpha, Nummer 5 hakt. Bitte antworten.", "Gelandet, beta: Start klappt."]


def test_der_schalter_steht_in_der_reihe_ueber_dem_pult():
    html = leitwarte_ui.render_html()
    assert 'id="ansagen"' in html[html.index('<div id="pult-knoepfe">'):html.index('id="pult-klein"')]
