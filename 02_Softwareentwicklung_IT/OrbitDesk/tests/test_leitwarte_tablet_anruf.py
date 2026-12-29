"""#769: Anruf am Tablet. Zuhören, Satzende, Antwort, wieder zuhören, mit nachgestelltem Mikrofon."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _js(rest):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var RUF_PAUSE_MS"):js.index('  el("anruf-stand").addEventListener')]
    kopf = """
var ruf = null, anrufAktiv = false, anrufSpricht = false, diktat = null, liest = null, ANRUF_TEXT = { hoeren: "hört", aufgelegt: "aus" }, jetzt = 0;
Date.now = function () { return jetzt; };
var felder = {}, gemeldet = [], gefragt = [], gesprochen = [], sttStatus = 200, sttText = "Was machen alle?", antwort = { ok: true, d: { antwort: "Alle arbeiten.", nur_geraet: true } }, amEnde = null;
function el(n) { return felder[n] = felder[n] || { classList: { toggle: function () {}, remove: function () {} } }; }
var stand = []; function standAus() {} function standZeigen(art, text) { stand.push(art || text); el("anruf-stand").textContent = text; }
function setTimeout() { return 1; } function clearTimeout() {}
function blase(t) { gemeldet.push(t); } function diktatMelden(t) { gemeldet.push(t); } function lautMalen() {} function token() { return "x"; } function tonWecken() {}
function stille() { if (ruf && ruf.zustand === "sprechen") { rufHoeren(ruf); } }
function sprechen(t, _, fertig, nur) { if (ruf && !ruf.darf) { return false; } gesprochen.push([t, !!nur]); amEnde = fertig; return true; }
async function wavAus() { return "wav"; } async function fragen(t) { gefragt.push(t); return antwort; }
async function fetch() { return { status: sttStatus, ok: sttStatus === 200, json: async function () { return { text: sttText, fehler: "kaputt" }; } }; }
var spur = { enabled: true, gestoppt: false, stop: function () { this.gestoppt = true; } }, strom = { getTracks: function () { return [spur]; }, getAudioTracks: function () { return [spur]; } };
Object.defineProperty(globalThis, "navigator", { value: { mediaDevices: { getUserMedia: async function () { return strom; } } }, configurable: true });
var tonRaum = { createBuffer: function (_, n) { return { getChannelData: function () { return new Float32Array(n); } }; }, createMediaStreamSource: function () { return { connect: function () {}, disconnect: function () {} }; },
  createScriptProcessor: function () { return { connect: function () {}, disconnect: function () {} }; } };
function ton(pegel, ms) { for (var i = 0; i < ms / 100 && ruf; i++) { jetzt += 100; rufTon(ruf, new Float32Array(1600).fill(pegel), 16000); } }
async function ruhe() { for (var i = 0; i < 30; i++) { await null; } }
"""
    aus = subprocess.run(["node", "-"], input=kopf + teil + "\n(async function () { await rufStarten(); " + rest + " })();", capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    return json.loads(aus)


def test_ein_satz_geht_an_orbi_und_danach_hoert_er_wieder_zu():
    vorher, stumm, waehrend, gefragt, gesprochen, danach = _js("""
ton(0.001, 1000); ton(0.2, 900); ton(0.001, 900); var vorher = gefragt.length + ruf.zustand; ton(0.001, 400); var stumm = [ruf.zustand, spur.enabled]; await ruhe();
var waehrend = [ruf.zustand, spur.enabled]; ton(0.5, 3000); await ruhe(); amEnde();
console.log(JSON.stringify([vorher, stumm, waehrend, gefragt, gesprochen, [ruf.zustand, spur.enabled]]));""")
    assert vorher == "0hoeren" and stumm == ["verstehen", False], "erst die Pause beendet den Satz"
    assert waehrend == ["sprechen", False] and gefragt == ["Was machen alle?"], "Orbi hört sich nicht selbst"
    assert gesprochen == [["Alle arbeiten.", True]] and danach == ["hoeren", True]


def test_geraeusche_und_rauschen_loesen_nichts_aus_und_nach_langer_stille_ist_schluss():
    assert _js("""for (var i = 0; i < 20; i++) { ton(0.3, 100); ton(0.001, 300); } var a = gefragt.length; ton(0.008, 130000); await ruhe();
console.log(JSON.stringify([a, gefragt.length, ruf === null, spur.gestoppt, felder["anruf-stand"].textContent]));""") == [0, 0, True, True, "Anruf beendet, weil es lange still war"]


def test_auflegen_beendet_sofort_und_verwirft_den_satz():
    assert _js("""ton(0.2, 900); ton(0.001, 1300); rufEnde("Anruf beendet"); await ruhe();
console.log(JSON.stringify([gefragt.length, gesprochen.length, spur.gestoppt, ruf === null]));""") == [0, 0, True, True]


def test_antippen_unterbricht_und_ein_spaetes_ende_stoert_nicht():
    assert _js("""ton(0.2, 900); ton(0.001, 1300); await ruhe(); var alt = amEnde; stille(); var a = ruf.zustand; ton(0.001, 400); ton(0.2, 900); ton(0.001, 1300); await ruhe(); alt();
console.log(JSON.stringify([a, ruf.zustand, gefragt.length]));""") == ["hoeren", "sprechen", 2]


def test_nichts_verstanden_fragt_nicht_und_dreimal_gestoert_legt_auf():
    assert _js("""async function satz() { ton(0.001, 400); ton(0.2, 900); ton(0.001, 1300); await ruhe(); }
sttStatus = 422; await satz(); var a = [ruf.zustand, gemeldet.length]; sttStatus = 502; await satz(); await satz(); await satz();
console.log(JSON.stringify([a, gefragt.length, ruf === null, spur.gestoppt]));""") == [["hoeren", 0], 0, True, True]


def test_auflegen_per_sprache_und_sperre_beenden_den_anruf():
    for vor in ('sttText = "Auflegen.";', "sttStatus = 403;"):
        assert _js(vor + ' ton(0.2, 900); ton(0.001, 1300); await ruhe(); console.log(JSON.stringify([gefragt.length, ruf === null]));') == [0, True]


def test_seite_verlassen_legt_auf_und_neuladen_wartet():
    js = leitwarte_ui.render_js()
    assert 'if (document.hidden) { rufEnde(' in js and 'addEventListener("pagehide", function () { rufEnde(' in js
    assert "!anrufAktiv && !ruf && !diktat) { location.reload()" in js


def test_wer_beim_denken_auflegt_hoert_die_antwort_nicht_mehr():
    js = leitwarte_ui.render_js()
    teil = js[js.index('  var gezeigterVorschlag = "";'):js.index('  el("token-ok").addEventListener')]
    aus = subprocess.run(["node", "-"], input="""
var ruf = {}, gelesen = [], losgeht; function reiter() {} function wegInfo() {} function quellenZeigen() {} function planAlt() {} function planZeigen() {} function orbiZeigen() {} function laden() {} function token() {}
function blase() { return { lastChild: {}, classList: { add: function () {}, remove: function () {} } }; } function vorlesen(t) { gelesen.push(t); } function el() { return { removeChild: function () {}, classList: { contains: function () { return true; } } }; }
function fetch() { return new Promise(function (r) { losgeht = function () { r({ ok: true, json: async function () { return { antwort: "Hallo." }; } }); }; }); }
""" + teil + """
(async function () { var p = fragen("Was läuft?"); ruf = null; losgeht(); var x = await p; var a = gelesen.length; p = fragen("Und jetzt?"); losgeht(); await p; console.log(JSON.stringify([a, x.ok, gelesen])); process.exit(0); })();""",
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    assert json.loads(aus) == [0, True, ["Hallo."]]
    assert "b.appendChild(document.createTextNode(text))" in js and "satz.classList" not in js, "der Satz ist reiner Text ohne Klassen"
