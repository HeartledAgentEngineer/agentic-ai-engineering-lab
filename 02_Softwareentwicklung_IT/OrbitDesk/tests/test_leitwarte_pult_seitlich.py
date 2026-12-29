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
var hoehen = [], maxB = "", PULT_KLEIN_AB = 170, pultBreiteZurueck = null, felder = {};
function gebe(n) { return function () { pultSpalten = { anwenden: function () {}, nachgiebig: function () { return n; } }; }(); }
function el(n) { return felder[n] = felder[n] || { style: {}, hoert: {}, classList: { contains: function () { return false; } }, focus: function () {},
  addEventListener: function (a, f) { this.hoert[a] = f; }, getBoundingClientRect: function () { return { width: parseInt(this.style.maxWidth, 10) || 1000, height: 400 }; } }; }
var window = { innerWidth: 1180, innerHeight: 780, hoert: {}, addEventListener: function (a, f) { this.hoert[a] = f; } };
function pultSymbole() {} function pultKleinSetzen() {} function pultHoeheMerken() {} function pultHoeheSetzen(h) { hoehen.push(h); } function pultVeraendert() { return true; }
""" + teil + """
var g = el("pult-griff"), k = el("konsole"), aus = [];
function zug(dx, dy) { g.hoert.mousedown({ clientX: 500, clientY: 300, preventDefault: function () {} }); window.hoert.mousemove({ clientX: 500 + dx, clientY: 300 + dy }); window.hoert.mouseup(); aus.push([k.style.left, hoehen.splice(0).length]); }
""" + schritte + "console.log(JSON.stringify([aus, speicher]));")


def test_schieben_grenzen_einrasten_und_gerader_zug():
    aus, speicher = _ziehen("zug(60, 0); zug(5000, 0); zug(-70, 3); zug(0, 40); g.hoert.dblclick();")
    assert aus == [["60px", 0], ["82px", 0], ["", 0], ["", 1]], "Anschlag am Bildschirmrand, nahe der Mitte rastet es ein, ein Zug nach unten ändert nur die Höhe"
    assert speicher == {}


def test_platz_wird_gemerkt_und_doppelklick_stellt_zurueck():
    assert _ziehen("zug(-70, 0);") == [[["-70px", 0]], {"orbitdesk_pult_quer": "-70"}]
    aus, speicher = _ziehen("zug(-150, 0); g.hoert.dblclick(); aus.push([k.style.left, 0]);")
    assert aus[-1] == ["", 0] and speicher == {}


def test_am_anschlag_wird_die_aeussere_spalte_schmaler_und_waechst_zurueck():
    aus, speicher = _ziehen("""gebe(200); function mass() { var l = parseInt(k.style.left, 10) || 0, b = k.getBoundingClientRect().width; return [590 + l - b / 2, 590 + l + b / 2, pultDruck]; }
        zug(182, 0); aus.push(mass()); zug(-100, 0); aus.push(mass()); zug(-900, 0); aus.push(mass()); pultQuerSetzen(0); aus.push(mass());""")
    assert [a for a in aus if len(a) == 3] == [[272, 1172, 100], [172, 1172, 0], [8, 808, -200], [90, 1090, 0]], "ein Rand bleibt stehen, der andere folgt der Hand"
    assert speicher == {}


def test_eingeklappt_wird_die_konsole_schmaler_und_der_andere_rand_bleibt():
    aus, _ = _ziehen("""function rand() { var l = parseInt(k.style.left, 10) || 0, b = k.getBoundingClientRect().width; return [590 + l - b / 2, 590 + l + b / 2, pultQuer]; }
        var zu = { links: 0, rechts: 0 }; pultSpalten = { anwenden: function () {}, nachgiebig: function () { return 100; }, zu: function () { return zu; } };
        function mit(l, r) { zu = { links: l, rechts: r }; pultQuerZeigen(); aus.push(rand()); }
        mit(0, 0.3); mit(0.3, 0); mit(0.3, 0.3); zug(-60, 0); aus.push(rand()); mit(0, 0);""")
    assert [a for a in aus if len(a) == 3] == [[90, 790, 0], [390, 1090, 0], [390, 790, 0], [330, 730, -60], [30, 1030, -60]]


def test_erledigt_ist_voreingestellt_und_die_konsole_laesst_den_hangar_durch():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'gelandetReiter = "fertig"' in js and re.search(r'id="ge-fertig"[^>]*aria-selected="true"', html)
    flaeche = re.search(r"#konsole \{\s*pointer-events:auto.*?background:linear-gradient\(180deg, rgba\([^)]*,(\.\d+)\) 0%", html, re.S)
    assert float(flaeche[1]) <= .4
