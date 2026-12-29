"""#842: Tabellen im Projektchat, bei Orbi und in Issue-Texten."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _baum(text, bauer="textBauen"):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function textTeile("):js.index("  var beschrEntwurf")]
    kopf = """
function knoten(tag, text, eltern, klasse) { var k = { tag: tag, kinder: [], get lastChild() { return this.kinder[this.kinder.length - 1]; }, appendChild: function (n) { this.kinder.push(n); } };
  if (text !== undefined) { k.text = text; } if (klasse) { k.klasse = klasse; } if (eltern) { eltern.kinder.push(k); } return k; }
var document = { createTextNode: function (t) { return { tag: "#text", text: t }; } };
"""
    rest = f"var w = knoten('div'); {bauer}(w, {json.dumps(text)}); console.log(JSON.stringify(w.kinder));"
    return json.loads(subprocess.run(["node", "-"], input=kopf + teil + rest, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout)


def _zellen(kasten):
    def text(k):
        return k.get("text", "") + "".join(text(x) for x in k.get("kinder", []))
    return [[text(z) for z in tr["kinder"]] for teil in kasten["kinder"][0]["kinder"] for tr in teil["kinder"]]


def test_tabelle_mit_auszeichnung_und_text_davor_und_danach():
    baum = _baum("Übersicht:\n| Teil | Zahl |\n|---|---:|\n| **fett** | `1` |\n| a \\| b | |\n\nDanach")
    assert [k["tag"] for k in baum] == ["p", "div", "p"] and baum[1]["klasse"] == "tabelle"
    assert _zellen(baum[1]) == [["Teil", "Zahl"], ["fett", "1"], ["a | b", ""]]
    zeile = baum[1]["kinder"][0]["kinder"][1]["kinder"][0]["kinder"]
    assert zeile[0]["kinder"][0]["tag"] == "strong" and zeile[1]["klasse"] == "rechts" and zeile[1]["kinder"][0]["tag"] == "code"


def test_was_keine_tabelle_ist_bleibt_text():
    assert [k["tag"] for k in _baum("a | b\nnur ein Satz")] == ["p"]
    assert [k["tag"] for k in _baum("| a | b |\n|---|")] == ["p"], "Kopf und Striche passen nicht zusammen"
    assert [k["tag"] for k in _baum("```\n| a | b |\n|---|---|\n```")] == ["pre"]
    assert [k["tag"] for k in _baum("Titel\n---\nText")] == ["p", "hr", "p"]


def test_html_in_zellen_wird_nie_ausgefuehrt():
    baum = _baum("| a | b |\n|---|---|\n| <img src=x> | [x](javascript:1) |")
    assert _zellen(baum[0])[1] == ["<img src=x>", "[x](javascript:1)"] and '"tag": "a"' not in json.dumps(baum)


def test_orbis_blase_behaelt_den_text_und_baut_die_tabelle():
    baum = _baum("Stand **heute**\n\n| a | b |\n|---|---|\n| 1 | 2 |\nEnde", "textMitTabellen")
    assert [k["tag"] for k in baum] == ["#text", "div"] or [k["tag"] for k in baum] == ["#text", "div", "#text"]
    assert baum[0]["text"].startswith("Stand **heute**") and _zellen(baum[1])[1] == ["1", "2"]
    assert _baum("nur Text\nzweite Zeile", "textMitTabellen") == [{"tag": "#text", "text": "nur Text\nzweite Zeile"}]
