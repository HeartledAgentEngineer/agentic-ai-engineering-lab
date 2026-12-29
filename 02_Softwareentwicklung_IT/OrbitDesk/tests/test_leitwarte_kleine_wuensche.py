"""#832, #833, #835: schlichte Aufnahme, Kanban in einer Reihe, Vorschläge erst am leeren Feld."""
from __future__ import annotations

import json
import re
import subprocess

from orbitdesk import leitwarte_ui


def test_vorschlaege_erscheinen_nur_am_leeren_feld_und_gehen_danach_weg():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert re.search(r'id="schnell" class="schnell hidden".*?<form id="orbi-form">', html, re.S), "anfangs ausgeblendet, direkt über dem Eingabefeld"
    teil = js[js.index('  Array.prototype.forEach.call(document.querySelectorAll("#schnell button")'):js.index('  el("orbi-form").addEventListener("submit"')]
    kopf = """
var felder = {}, gefragt = [];
function neu() { var k = { value: "", hoert: {}, klassen: { hidden: true } };
  k.classList = { toggle: function (n, an) { k.klassen[n] = an; }, contains: function (n) { return !!k.klassen[n]; } };
  k.addEventListener = function (a, f) { k.hoert[a] = f; }; return k; }
function el(n) { return felder[n] = felder[n] || neu(); }
var knopf = neu(); knopf.dataset = { frage: "Was machen alle gerade?" };
var document = { querySelectorAll: function () { return [knopf]; } };
function fragen(t) { gefragt.push(t); }
function weg() { return el("schnell").klassen.hidden; }
"""
    rest = """
var t = el("orbi-text"), a = [weg()]; t.hoert.click(); a.push(weg()); t.value = "Hallo"; t.hoert.input(); a.push(weg()); t.value = ""; t.hoert.input(); a.push(weg());
t.hoert.focusout({ relatedTarget: { closest: function () { return true; } } }); a.push(weg()); knopf.hoert.click(); a.push(weg());
t.hoert.focus(); t.hoert.focusout({ relatedTarget: null }); a.push(weg()); console.log(JSON.stringify([a, gefragt]));
"""
    aus = subprocess.run(["node", "-"], input=kopf + teil + rest, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    assert json.loads(aus) == [[True, False, True, False, False, True, True], ["Was machen alle gerade?"]]


def test_kanban_steht_immer_in_einer_reihe():
    regeln = re.findall(r"\.fokus-raster \{[^}]*\}", leitwarte_ui.render_html())
    assert len(regeln) == 1 and "repeat(4, minmax(min(250px, 74vw),1fr))" in regeln[0]


def test_die_aufnahme_zeigt_die_zeit_und_bleibt_bedienbar():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    for name in ("diktat", "chat-diktat"):
        assert re.search(rf'<button id="{name}" class="mik"[^>]*aria-label="[^"]+"><svg.*?</svg><span></span></button>', html)
    teil = js[js.index("  function diktatKnopf("):js.index("  // Ein Klick auf „Senden“ während der Aufnahme")]
    aus = subprocess.run(["node", "-"], input="""
var span = {}, an = null, wandelt = null, marke = "", k = { querySelector: function () { return span; }, classList: { toggle: function (n, w) { if (n === "an") { an = w; } else { wandelt = w; } } }, setAttribute: function (_, w) { marke = w; } };
function el() { return k; } var diktatOrt = { knopf: "diktat", name: "Nachricht sprechen", danach: function () {} };
""" + teil + """
function lage() { return [span.textContent, an, wandelt, marke]; }
diktatKnopf("0:07", true); var a = lage(); diktatKnopf("…", false, true); var b = lage(); diktatKnopf(""); console.log(JSON.stringify([a, b, lage()]));
""", capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    assert json.loads(aus) == [["0:07", True, False, "Aufnahme beenden, der Text kommt ins Feld"], ["…", False, True, "Aufnahme wird zu Text"],
                               ["", False, False, "Nachricht sprechen"]]


def test_aufnahme_traegt_ueberall_dieselben_vier_farben():      # #832: grau bereit, grün Aufnahme, orange wird zu Text, blau arbeitet
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert "#orbi, #mitlesen { --auf-bereit:" in html
    for regel in (".anruf-stand.versteht { background:rgba(232,150,58,.18); border-left-color:var(--auf-wandelt)", ".anruf-stand.denkt { background:rgba(74,163,236,.16); border-left-color:var(--auf-denkt)",
                  "#diktat.an, #chat-diktat.an {", "#diktat.wandelt, #chat-diktat.wandelt {"):
        assert regel in html
    assert 'st.classList.toggle("versteht", art === "versteht")' in js and "e87878" not in html
