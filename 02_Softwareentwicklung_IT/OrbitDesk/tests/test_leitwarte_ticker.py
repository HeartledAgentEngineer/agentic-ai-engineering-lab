"""#692: Die Meldung über eine Landung ist auch lesbar, wenn oben Limits und Kosten die Zeile füllen."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def test_ohne_luecke_steht_die_meldung_fest_ueber_dem_pult():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function tickerPlatz("):js.index("  function tickerZeigen(")]
    erg = subprocess.run(["node", "-"], input=teil + """
var window = { innerHeight: 1100 };
function kasten(r) { return { getBoundingClientRect: function () { return r; } }; }
function lauf(rechts) { var t = { style: {}, classList: { toggle: function (_, an) { t.fest = an; } } };
  tickerPlatz(t, kasten({ right: 320 }), kasten({ left: rechts }), kasten({ top: 1000 })); return [t.fest, t.style.bottom]; }
console.log(JSON.stringify([lauf(328), lauf(1200)]));""", capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    assert json.loads(erg) == [[True, "140px"], [False, ""]]


def test_feste_meldung_laeuft_nicht_und_faengt_keine_klicks():
    html = leitwarte_ui.render_html()
    fest = html[html.index("#ticker.fest {"):html.index("@keyframes ticker-lauf")]
    assert "animation:none" in fest and "white-space:normal" in fest and "pointer-events:none" in html[html.index("#ticker {"):html.index("#ticker span")]
