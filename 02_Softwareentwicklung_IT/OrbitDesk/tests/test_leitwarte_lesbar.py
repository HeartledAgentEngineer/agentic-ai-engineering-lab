"""#587, #590, #586: Chat formatiert lesen, Kanban-Karten öffnen, nur aktive Projekte zeigen."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import chat_mitlesen as cm, leitwarte_ui


def _node(quelle):
    return json.loads(subprocess.run(["node", "-"], input=quelle, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout)


def _teil(von, bis):
    js = leitwarte_ui.render_js()
    return js[js.index(von):js.index(bis, js.index(von))]


def test_antigravity_zeigt_nur_die_nachricht_des_nutzers():
    text = "<USER_REQUEST>\nBitte prüfe das.\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nZeit: 12\n</ADDITIONAL_METADATA>"
    assert cm._ohne_huelle(text) == "Bitte prüfe das."
    assert cm._ohne_huelle("Los <b>jetzt</b>") == "Los <b>jetzt</b>" and cm._ohne_huelle("<USER_REQUEST>offen") == "offen"


def test_chat_wird_aus_knoten_gebaut_und_fuehrt_kein_html_aus():
    baum = _node("""
function knoten(tag, text, eltern) { var k = { tag: tag, text: text, kinder: [], get lastChild() { return this.kinder[this.kinder.length - 1]; } }; if (eltern) { eltern.kinder.push(k); } return k; }
""" + _teil("  function textTeile(", "  var beschrEntwurf") + """
var w = knoten("div"); textBauen(w, "### Titel\\n\\nEin **fetter** Satz\\n---\\n- eins\\n- zwei\\n\\n<img src=x onerror=alert(1)>\\n[böse](javascript:alert(1))");
console.log(JSON.stringify(w.kinder));""")
    assert [k["tag"] for k in baum] == ["h4", "p", "hr", "ul", "p"]
    assert baum[4]["kinder"][0]["tag"] == "span" and "<img" in baum[4]["kinder"][0]["text"] and all(k["tag"] != "a" for k in baum[4]["kinder"])
    assert "textBauen(" in _teil("  function mitlesenZeigen(", "  // #371: Enter sendet") and "innerHTML" not in _teil("  function mitlesenZeigen(", "  // #371")


def test_kanban_karte_oeffnet_die_auskunft_und_knoepfe_bleiben_knoepfe():
    assert _node("""
var gezeigt = [], orte = [], zu = { focus: function () {} };
function el() { return zu; }
function detailZeigen(d) { gezeigt.push(d); }
function knoten() { var h = {}; return { style: {}, classList: { add: function () {} }, setAttribute: function () {}, addEventListener: function (n, f) { h[n] = f; }, h: h }; }
""" + _teil("  function fokusKarte(", "  function fokusBauen(") + """
function detailOrt(o) { orte.push(o); }
function ziel(knopf) { return { closest: function () { return knopf; } }; }
var k = fokusKarte(null, "a", "", "", function () { return 7; }), stumm = fokusKarte(null, "b", "");
k.h.click({ target: ziel(null) }); k.h.click({ target: ziel(true) });
k.h.keydown({ target: k, key: "Enter", preventDefault: function () {} }); k.h.keydown({ target: {}, key: "Enter", preventDefault: function () {} });
console.log(JSON.stringify([gezeigt, orte, Object.keys(stumm.h)]));""") == [[7, 7], [True, True], []]


def test_escape_schliesst_zuerst_die_auskunft():
    taste = _teil('    if (e.key !== "Escape" || el("nachtrag")', "  // --- Projekt-Fokus (#160)")
    assert taste.index('contains("oben")') < taste.index("fokusSchliessen()")


def test_aktiv_ist_was_laeuft_oder_angefangen_ist():
    assert _node("""
function projektKey(p) { return p.toLowerCase(); } function inArbeit(w) { return w.a; }
""" + _teil("  function aktiveProjekte(", '  el("issue-aktive")') + """
console.log(JSON.stringify(Object.keys(aktiveProjekte({ belegungen: { Alpha: { status: "aktiv" }, beta: { status: "unbekannt" } },
  worktrees: [{ projekt: "Gamma", a: true }, { projekt: "delta", a: false }] }))));""") == ["alpha", "gamma"]
