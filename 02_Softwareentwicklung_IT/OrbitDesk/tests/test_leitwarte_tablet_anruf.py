"""#769: Anruf am Tablet. Zuhören, Satzende, Antwort, wieder zuhören, mit nachgestelltem Mikrofon."""
from __future__ import annotations

import json
import subprocess

import pytest

from orbitdesk import leitwarte_ui


def _js(rest):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var RUF_PAUSE_MS"):js.index('  el("anruf-stand").addEventListener')]
    kopf = """
var window = {}, tonOffen = 0, gezeigterVorschlag = "", uhren = [], PC_STIMMEN = {}, stimmeWahl = "geraet", ruf = null, anrufAktiv = false, anrufSpricht = false, diktat = null, liest = null, ANRUF_TEXT = { hoeren: "hört", aufgelegt: "aus" }, jetzt = 0;
Date.now = function () { return jetzt; };
var felder = {}, gemeldet = [], gefragt = [], gesprochen = [], sttStatus = 200, sttText = "Was machen alle?", antwort = { ok: true, d: { antwort: "Alle arbeiten.", nur_geraet: true } }, amEnde = null;
function el(n) { return felder[n] = felder[n] || { classList: { toggle: function () {}, remove: function () {} } }; }
var stand = []; function standAus() {} function standZeigen(art, text) { stand.push(art || text); el("anruf-stand").textContent = text; }
function setTimeout(f, ms) { uhren.push([f, ms]); return uhren.length; } function clearTimeout() {}
function blase(t) { gemeldet.push(t); } function diktatMelden(t) { gemeldet.push(t); } function lautMalen() {} function token() { return "x"; } function tonWecken() {}
function stille() { if (ruf && ruf.zustand === "sprechen") { rufHoeren(ruf); } }
function sprechen(t, _, fertig, nur) { if (ruf && !ruf.darf) { return false; } gesprochen.push([t, !!nur]); amEnde = fertig; return true; }
async function wavAus() { return "wav"; } var gilt = [], bremse = null; async function fragen(t, v) { gefragt.push(t); gilt.push(v); if (bremse) { await bremse; } return antwort; }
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
ton(0.001, 1000); ton(0.2, 900); ton(0.001, 700); var vorher = gefragt.length + ruf.zustand; ton(0.001, 400); var stumm = [ruf.zustand, spur.enabled]; await ruhe();
var waehrend = [ruf.zustand, spur.enabled]; ton(0.05, 3000); await ruhe(); amEnde();
console.log(JSON.stringify([vorher, stumm, waehrend, gefragt, gesprochen, [ruf.zustand, spur.enabled]]));""")
    assert vorher == "0hoeren" and stumm == ["verstehen", True], "erst die Pause beendet den Satz"
    assert waehrend == ["sprechen", True] and gefragt == ["Was machen alle?"], "Orbi hört sich nicht selbst"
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


SATZ = "async function satz() { ton(0.001, 400); ton(0.2, 900); ton(0.001, 1300); await ruhe(); }\n"


def test_dazwischenreden_unterbricht_orbi_und_der_satz_kommt_an():
    assert _js(SATZ + """await satz(); var a = ruf.zustand; ton(0.005, 1000); ton(0.2, 400); var b = [ruf.zustand, ruf.ohr.spricht, ruf.stuecke.length > 3];
sttText = "Und was ist mit gestern?"; ton(0.2, 600); ton(0.001, 1000); await ruhe(); console.log(JSON.stringify([a, b, gefragt]));""") == [
        "sprechen", ["hoeren", True, True], ["Was machen alle?", "Und was ist mit gestern?"]]


def test_orbi_hoert_sich_nicht_selbst_und_nach_zwei_fehlgriffen_gilt_antippen():
    assert _js(SATZ + """await satz(); ton(0.05, 5000); var a = [ruf.zustand, gefragt.length]; async function echo() { ton(0.005, 1000); ton(0.3, 900); sttText = "alle arbeiten"; ton(0.001, 1000); await ruhe(); }
await echo(); var b = [gefragt.length, !!ruf.nurTippen]; sttText = "Neu?"; await satz(); await echo(); sttText = "Weiter?"; await satz(); var c = [ruf.zustand, ruf.nurTippen, spur.enabled]; ton(0.005, 1000); ton(0.4, 2000);
console.log(JSON.stringify([a, b, c, ruf.zustand, gefragt]));""") == [["sprechen", 1], [1, False], ["sprechen", True, False], "sprechen", ["Was machen alle?", "Neu?", "Weiter?"]]


def test_nachgeschobenes_beim_denken_kommt_nach_der_frage_dran_und_wird_nicht_uebertoent():
    assert _js(SATZ + """var los; bremse = new Promise(function (r) { los = r; }); await satz(); var a = ruf.zustand; sttText = "Und seit wann?"; ton(0.2, 900); los(); await ruhe();
var b = [ruf.zustand, gesprochen.length, gefragt.length]; ton(0.001, 1000); await ruhe(); console.log(JSON.stringify([a, b, gefragt, gesprochen, gilt]));""") == [
        "denken", ["denken", 0, 1], ["Was machen alle?", "Und seit wann?"], [["Alle arbeiten.\nAlle arbeiten.", True]], ["keiner", "keiner"]], "beide Antworten sind zu hören"


NACHSCHUB = SATZ + """var los; bremse = new Promise(function (r) { los = r; }); await satz(); ton(0.2, 900); los(); await ruhe(); bremse = null; """


def test_wer_sich_verbessert_hoert_die_alte_antwort_nicht_mehr():
    assert _js(NACHSCHUB + """sttText = "Nein, ich meine gestern."; antwort = { ok: true, d: { antwort: "Gestern lief alles.", nur_geraet: false } }; ton(0.001, 1000); await ruhe();
console.log(JSON.stringify(gesprochen));""") == [["Gestern lief alles.", False]]


def test_ein_ueberholter_vorschlag_wird_nicht_mehr_vorgelesen():
    ablauf = """antwort = { ok: true, d: { antwort: "Soll ich A?", nur_geraet: false, wartet: true, vorschlag: "a" } };""" + NACHSCHUB
    assert _js(ablauf + """antwort = { ok: true, d: { antwort: "Soll ich B?", nur_geraet: false, wartet: true, vorschlag: "b", plan_offen: "b" } }; ton(0.001, 1000); await ruhe();
console.log(JSON.stringify(gesprochen));""") == [["Soll ich B?", False]]
    assert _js(ablauf + """antwort = { ok: true, d: { antwort: "Seit heute.", nur_geraet: false, plan_offen: "a" } }; ton(0.001, 1000); await ruhe();
console.log(JSON.stringify(gesprochen));""") == [["Soll ich A?\nSeit heute.", False]]


def test_scheitert_das_nachgeschobene_kommt_die_fertige_antwort_trotzdem():
    assert _js(NACHSCHUB + """sttStatus = 502; ton(0.001, 1000); await ruhe(); console.log(JSON.stringify([gesprochen, gefragt.length]));""") == [[["Alle arbeiten.", True]], 1]


def test_ein_geraeusch_beim_denken_verschluckt_die_antwort_nicht():
    assert _js(SATZ + """var los; bremse = new Promise(function (r) { los = r; }); await satz(); ton(0.2, 900); los(); await ruhe(); sttStatus = 422; ton(0.001, 1000); await ruhe();
console.log(JSON.stringify([gefragt.length, gesprochen, ruf.zustand]));""") == [1, [["Alle arbeiten.", True]], "sprechen"]


def test_ja_mitten_im_vorlesen_fuehrt_nichts_aus():
    gefragt, gesagt, gilt = _js(SATZ + """antwort.d.antwort = "Soll ich das Projekt schieben?"; await satz(); gezeigterVorschlag = "v1"; ton(0.005, 1000); sttText = "Ja, mach das."; ton(0.2, 900); ton(0.001, 1000); await ruhe();
var zuerst = gefragt.length; amEnde(); await satz(); console.log(JSON.stringify([[zuerst, gefragt[1]], gesprochen[1][0], gilt]));""")
    assert gefragt == [1, "Ja, mach das."] and "noch nicht fertig" in gesagt and gilt == ["keiner", "v1"]


def test_ja_beim_denken_gilt_nie_einem_vorschlag_den_niemand_gehoert_hat():
    assert _js(SATZ + """var los; bremse = new Promise(function (r) { los = r; }); await satz(); ton(0.2, 900); gezeigterVorschlag = "neu"; sttText = "Ja."; los(); await ruhe(); ton(0.001, 1000); await ruhe();
console.log(JSON.stringify([gefragt.length, gesprochen[0][0].indexOf("noch nicht fertig") > 0]));""") == [1, True]


def test_stopp_macht_still_und_fragt_nichts():
    assert _js(SATZ + """await satz(); ton(0.005, 1000); sttText = "Stopp."; ton(0.2, 900); ton(0.001, 1000); await ruhe(); console.log(JSON.stringify([gefragt.length, ruf.zustand]));""") == [1, "hoeren"]


def test_dauert_es_laenger_meldet_sich_orbi_sofort():
    assert _js(SATZ + """var los; bremse = new Promise(function (r) { los = r; }); await satz(); var u = uhren.filter(function (x) { return x[1] === 1000; }); u[0][0](); var a = gesprochen.slice(); los(); await ruhe(); u[0][0]();
console.log(JSON.stringify([u.length, a.length, gesprochen[1], gesprochen.length, ruf.zustand]));""") == [1, 1, ["Alle arbeiten.", True], 2, "sprechen"]


SILBEN = "for (var k = 0; k < 8; k++) { ton(0.04, 200); ton(0.012, 100); } ton(0.001, 1500); await ruhe();"


@pytest.mark.parametrize("haengt", ["globalThis.speechSynthesis = window.speechSynthesis = { speaking: true };", "tonOffen = 1;"])
def test_haengende_meldung_es_spricht_etwas_macht_nicht_taub(haengt):
    """#834: Manche Browser melden dauerhaft, dass sie sprechen. Beim Zuhören zählt trotzdem normale Lautstärke."""
    assert _js(haengt + "ton(0.001, 1500);" + SILBEN + "console.log(JSON.stringify([gefragt.length, ruf.zustand]));") == [1, "sprechen"]


def test_ein_stummes_mikrofon_wird_gemeldet_und_die_meldung_verschwindet_mit_dem_ersten_ton():
    stumm, da, ruhig = _js("""ton(0, 6000); var a = felder["anruf-stand"].textContent; ton(0.001, 300); var b = felder["anruf-stand"].textContent;
ton(0.0009, 9000); console.log(JSON.stringify([a, b, felder["anruf-stand"].textContent]));""")
    assert "Mikrofon liefert keinen Ton" in stumm
    assert da == "hört" and ruhig == "hört", "ein ruhiger Raum ist kein stummes Mikrofon"


def test_haelt_der_browser_den_ton_an_steht_das_da():
    assert _js("""var geweckt = 0; tonWecken = function () { geweckt++; }; uhren.filter(function (u) { return u[1] === 5000; })[0][0]();
console.log(JSON.stringify([geweckt, felder["anruf-stand"].textContent]));""") == [1, "⚠ Der Browser hält das Mikrofon an. Lege auf und rufe noch einmal an."]


def test_der_kurze_zwischensatz_verstummt_bevor_orbi_wieder_zuhoert():
    assert _js("""ton(0.2, 900); ton(0.001, 1300); await ruhe(); amEnde(); var still = 0, alt = stille; stille = function () { still++; alt(); };
tonOffen = 1; ruf.zustand = "denken"; rufHoeren(ruf); console.log(JSON.stringify([still, ruf.zustand]));""") == [1, "hoeren"]


@pytest.mark.parametrize("ruhe, sprache", [(0.0005, 0.005), (0.001, 0.008), (0.001, 0.012), (0.004, 0.03), (0.015, 0.09)])
def test_auch_leise_sprache_kommt_an_und_raeume_mit_grundgeraeusch(ruhe, sprache):
    """#834: Vorher blieb der Anruf unter einer festen Lautstärke taub und lernte leises Sprechen als Rauschen."""
    assert _js("""function rede() { for (var i = 0; i < 25; i++) { ton(%s * (i %% 6 === 5 ? 0.3 : 0.7 + 0.12 * (i * 7 %% 5)), 100); } }
ton(%s, 2500); for (var n = 0; n < 3; n++) { rede(); ton(%s, 1300); await ruhe(); amEnde(); ton(%s, 1200); }
console.log(JSON.stringify([gefragt.length, ruf.ohr.saetze]));""" % (sprache, ruhe, ruhe, ruhe)) == [3, 3]


def test_ein_luefter_geht_nie_an_die_umwandlung():
    assert _js("""ton(0.001, 2000); ton(0.02, 30000); ton(0.001, 3000); ton(0.02, 30000); await ruhe(); console.log(JSON.stringify([gefragt.length, ruf.zustand]));""") == [0, "hoeren"]


def test_messwerte_sind_nur_zahlen(tmp_path, monkeypatch):
    from orbitdesk import orbi_diktat, orbi_log
    gemerkt = []
    monkeypatch.setattr(orbi_log, "ereignis", lambda name, **w: gemerkt.append((name, w)))
    orbi_diktat.mikro_merken(dict(hoechst=812, grund=-3, saetze=True, rate="48000", text="geheim", dauer_ms=10**12))
    orbi_diktat.mikro_merken(["x"])
    assert gemerkt == [("mikro", dict(hoechst=812, grund=0, dauer_ms=10_000_000))]
