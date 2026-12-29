"""#794: Im Gespräch ist immer zu sehen, ob Orbi zuhört, versteht, denkt oder spricht. Dieselbe Frage läuft nicht doppelt."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _node(kopf, teil, rest):
    aus = subprocess.run(["node", "-"], input=kopf + teil + "\n(async function () { " + rest + " })();", capture_output=True, text=True,
                         encoding="utf-8", check=True, timeout=30).stdout
    return json.loads(aus)


def _teil(js, von, bis):
    return js[js.index(von):js.index(bis, js.index(von))]


KOPF = """
var jetzt = 0, takte = [], klassen = {}, st = { textContent: "", classList: { toggle: function (k, an) { klassen[k] = !!an; }, remove: function (k) { klassen[k] = false; }, add: function (k) { klassen[k] = true; } } };
Date.now = function () { return jetzt; }; function el() { return st; }
function setInterval(f) { takte.push(f); return takte.length; } function clearInterval(n) { takte[n - 1] = null; }
function weiter(s) { jetzt += s * 1000; takte.forEach(function (f) { if (f) { f(); } }); return st.textContent; }
"""


def test_denken_zaehlt_sichtbar_mit_und_der_satz_wechselt():
    js = leitwarte_ui.render_js()
    a, b, c, d, ende, offen = _node(KOPF, _teil(js, "  function denkText(", "  var ANRUF_TEXT"), """standZeigen("denkt"); var a = st.textContent, b = weiter(3);
standZeigen("denkt"); var c = weiter(9), d = weiter(30); standZeigen("", "🟢 Orbi hört zu"); weiter(5);
console.log(JSON.stringify([a, b, c, d, [st.textContent, klassen.denkt], takte.filter(Boolean).length]));""")
    assert a == "💭 Orbi denkt nach" and b == "💭 Orbi denkt nach · 3 s", "eine zweite Meldung setzt die Uhr nicht zurück"
    assert "deine Frage ist angekommen · 12 s" in c and "dauert länger" in d
    assert ende == ["🟢 Orbi hört zu", False] and offen == 0


def test_der_anruf_am_pc_unterscheidet_hoeren_verstehen_und_denken():
    js = leitwarte_ui.render_js()
    teil = _teil(js, "  function denkText(", "  var anrufAb") + _teil(js, "  function anrufZeigen(", "\n  }\n") + "\n  }\n"
    kopf = KOPF + "var anrufAktiv = false, anrufSpricht = false, ruf = null, AM_PC = false, anrufAb = 0, anrufTakt = 1, verlaufTexte = {}; function stille() {} function orbiZeigen() {} function blase() {} function laden() {}"
    assert _node(kopf, teil, """var aus = []; [["hoeren", "Orbi hört zu …"], ["hoeren", "🎙️ Sprache erkannt – Klaus hört dir zu …"], ["denken", "Klaus verarbeitet Sprache …"], ["denken", "Orbi denkt nach …"], ["sprechen", ""]]
.forEach(function (z) { anrufZeigen({ aktiv: true, zustand: z[0], info: z[1] }); aus.push(st.textContent.split(" · ")[0]); }); var spaeter; setTimeout = function (f, ms) { spaeter = [f, ms]; };
klassen.hidden = false; anrufZeigen({ aktiv: false, zustand: "aufgelegt" }); aus.push(klassen.hidden); spaeter[0](); aus.push(klassen.hidden, spaeter[1]); console.log(JSON.stringify(aus));""") == [
        "🟢 Orbi hört zu", "🎙 Orbi hört dich gerade", "✍ Orbi versteht noch, was du gesagt hast", "💭 Orbi denkt nach",
        "🔊 Orbi spricht – hört sich dabei nicht selbst", False, True, 5000]


def test_dieselbe_frage_laeuft_nur_einmal_ja_bleibt_moeglich():
    teil = _teil(leitwarte_ui.render_js(), "  var fragtGerade", "  function frageSenden(")
    assert _node("""var los = [], offen = [], hinweise = []; function reiter() {} function blase(t) { hinweise.push(t); }
function frageSenden(t) { los.push(t); return new Promise(function (f) { offen.push(f); }); }""", teil, """var a = fragen("Was machen alle?"), b = fragen("was machen alle"); fragen("ja"); fragen("Ja");
var gleich = a === b; offen.forEach(function (f) { f(1); }); await a; await new Promise(function (f) { setTimeout(f, 5); }); fragen("Was machen alle?");
console.log(JSON.stringify([los, gleich, hinweise.length]));""") == [["Was machen alle?", "ja", "Ja", "Was machen alle?"], True, 1]
