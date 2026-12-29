"""#855, #856, #858: Konsole seitlich schieben, durchsichtiger, „Erledigt“ zuerst."""
from __future__ import annotations

import json
import re
import subprocess

from orbitdesk import leitwarte_ui


def _node(quelle):
    return json.loads(subprocess.run(["node", "-"], input=quelle, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout)


def _ziehen(schritte):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var PULT_RAST = 28"):js.index("  // #348: Breite des ganzen Pults")]
    return _node("""
var speicher = {}, localStorage = { getItem: function (k) { return k in speicher ? speicher[k] : null; }, setItem: function (k, w) { speicher[k] = w; }, removeItem: function (k) { delete speicher[k]; } };
var hoehen = [], PULT_KLEIN_AB = 170, pultBreiteZurueck = null, felder = {};
function el(n) { return felder[n] = felder[n] || { style: {}, hoert: {}, classList: { contains: function () { return false; } }, focus: function () {},
  addEventListener: function (a, f) { this.hoert[a] = f; }, getBoundingClientRect: function () { return { width: 1000, height: 400 }; } }; }
var window = { innerWidth: 1180, innerHeight: 780, hoert: {}, addEventListener: function (a, f) { this.hoert[a] = f; } };
function pultSymbole() {} function pultKleinSetzen() {} function pultHoeheMerken() {} function pultHoeheSetzen(h) { hoehen.push(h); } function pultVeraendert() { return true; }
""" + teil + """
var g = el("pult-griff"), k = el("konsole"), aus = [];
function zug(dx, dy) { g.hoert.mousedown({ clientX: 500, clientY: 300, preventDefault: function () {} }); window.hoert.mousemove({ clientX: 500 + dx, clientY: 300 + dy }); window.hoert.mouseup(); aus.push([k.style.left, hoehen.splice(0).length]); }
""" + schritte + "console.log(JSON.stringify([aus, speicher]));")


def test_schieben_grenzen_einrasten_und_gerader_zug():
    aus, speicher = _ziehen("zug(200, 0); zug(5000, 0); zug(-420, 3); zug(0, 40); g.hoert.dblclick();")
    assert aus == [["200px", 0], ["430px", 0], ["", 0], ["", 1]], "Grenze 1000/2 - 70, nahe der Mitte rastet es ein, ein Zug nach unten ändert nur die Höhe"
    assert speicher == {}


def test_platz_wird_gemerkt_und_doppelklick_stellt_zurueck():
    assert _ziehen("zug(-150, 0);") == [[["-150px", 0]], {"orbitdesk_pult_quer": "-150"}]
    aus, speicher = _ziehen("zug(-150, 0); g.hoert.dblclick(); aus.push([k.style.left, 0]);")
    assert aus[-1] == ["", 0] and speicher == {}


def test_erledigt_ist_voreingestellt_und_die_konsole_laesst_den_hangar_durch():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'gelandetReiter = "fertig"' in js and re.search(r'id="ge-fertig"[^>]*aria-selected="true"', html)
    flaeche = re.search(r"#konsole \{\s*pointer-events:auto.*?background:linear-gradient\(180deg, rgba\([^)]*,(\.\d+)\) 0%", html, re.S)
    assert float(flaeche[1]) <= .4
