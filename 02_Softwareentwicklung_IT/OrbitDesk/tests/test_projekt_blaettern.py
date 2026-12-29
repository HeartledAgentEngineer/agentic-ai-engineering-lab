"""#848/#853: X statt „Zurück“, Sprünge im Projektchat, Blättern durch Projekte, Entwurf je Projekt. Alle Daten sind erfunden."""
import json
import re
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui

JS, HTML = leitwarte_ui.render_js(), leitwarte_ui.render_html()


def _teil(von, bis):
    start = JS.index(von)
    return JS[start:JS.index(bis, start)]


def _node(skript):
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    lauf = subprocess.run(["node", "-e", skript], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.stdout, lauf.stderr
    return json.loads(lauf.stdout)


WELT = """
var teile = {}, meldungen = [], ticker = [], tasten = [], gesendet = [], antworten = [];
function klassen() { var da = new Set(); return { add: k => da.add(k), remove: k => da.delete(k), contains: k => da.has(k), toggle: (k, an) => an ? da.add(k) : da.delete(k) }; }
function el(i) { return teile[i] = teile[i] || { id: i, value: "", textContent: "", classList: klassen(), scrollWidth: 10, clientWidth: 10, horcht: {}, appendChild() {}, addEventListener(a, f) { this.horcht[a] = f; } }; }
el("detailkarte").classList.add("hidden");
var window = { addEventListener: (a, f) => tasten.push(f) }, document = { body: { classList: klassen() }, querySelector: () => null };
var shuttles = [{ projekt: "Beta" }, { projekt: "alpha" }, { projekt: "beta" }, { projekt: "" }, { projekt: "alt", zustand: "gelandet" }, { projekt: "gamma" }];
var fokusProjekt = "", terminalId = "", spricht = false, DIKTAT_CHAT = {}, chatSendet = false, mitlesenLauf = 0, zielNeu = "", zielZuletzt = "", chatQuittung = null, mitlesenZiel = null, ziehen = null;
function projektKey(p) { return String(p || "").toLowerCase(); } function harnessVon() { return "claude"; } function diktatAn() { return spricht; } function diktatSenden() { return false; }
function terminalStoppen() {} function terminalZeigen() {} function terminalStatus() {} function detailZeigen() {} function detailOrt() {} function fokusBauen() { fokusPfeile(); } function fokusWer() {}
function leeren() {} function knoten() { return { setAttribute() {}, addEventListener() {} }; }
function chatKnopf() {} function chatStatus(t) { meldungen.push(t); } function tickerZeigen(t) { ticker.push(t); }
function mitlesenStart(p) { mitlesenLauf++; el("chat-text").value = zielNeu = zielZuletzt = ""; mitlesenZiel = { thema: p, harness: "claude", sitzung: "s-" + p, projekt: p }; zielZuletzt = "s-" + p; }
function mitlesenStop() { mitlesenLauf++; }
function chatPost(z, text) { gesendet.push([z.thema, text]); return new Promise(f => antworten.push(f)); }
function taste(key, ort, mehr) { var e = Object.assign({ key, target: { closest: s => ort && s.split(", ").includes(ort) ? {} : null }, preventDefault() {} }, mehr); tasten.forEach(f => f(e)); return fokusProjekt; }
var feld = el("chat-text");
"""


def _welt(skript):
    return _node(WELT + _teil("  function fokusZeigen(", "  // --- Laufenden Chat mitlesen (#360)") + _teil("  var entwuerfe = ", "  // #371: Enter sendet an")
                 + _teil("  async function chatSenden(", "  async function chatPost(") + _teil("  function fokusSchliessen(", '  el("fokus-zu").addEventListener')
                 + "(async function () { var a = [];" + skript + "console.log(JSON.stringify(a)); })();")


def test_pfeile_gehen_reihum_durch_die_laufenden_projekte():
    assert _welt("""fokusZeigen("Beta"); a.push(el("fokus-weiter").title);
      el("fokus-weiter").horcht.click(); a.push(fokusProjekt); a.push(taste("ArrowRight"), taste("ArrowRight"), taste("ArrowLeft"));
      fokusZeigen("alt"); a.push(taste("ArrowRight")); fokusZeigen("alt"); a.push(taste("ArrowLeft"));
      shuttles = [{ projekt: "gamma" }]; fokusPfeile(); a.push(el("fokus-vor").disabled, taste("ArrowRight"));""") == [
        "Nächstes laufendes Projekt: alpha", "alpha", "gamma", "Beta", "gamma", "Beta", "gamma", True, "gamma"]


def test_pfeiltasten_ruhen_beim_tippen_im_kanban_und_waehrend_der_aufnahme():
    assert _welt("""fokusZeigen("Beta"); a.push(taste("ArrowRight", "textarea"), taste("ArrowRight", "input"), taste("ArrowRight", "select"),
        taste("ArrowRight", "", { ctrlKey: true }), taste("ArrowRight", "", { defaultPrevented: true }), taste("ArrowRight", "", { repeat: true }));
      el("fokus-inhalt").scrollWidth = 99; a.push(taste("ArrowRight", "#fokus-inhalt"));
      spricht = true; a.push(taste("ArrowRight"), meldungen.pop()); spricht = false; terminalId = "t"; a.push(taste("ArrowRight"));
      terminalId = ""; fokusSchliessen(); a.push(taste("ArrowRight"));""") == ["Beta"] * 8 + [
        "Die Aufnahme läuft noch. Beende sie, dann kannst du blättern.", "Beta", ""]


def test_entwurf_bleibt_bei_seinem_projekt_samt_empfaenger():
    assert _welt("""fokusZeigen("Beta"); feld.value = "Für Beta"; zielZuletzt = "alte-sitzung"; zielNeu = "Codex";
      fokusBlaettern(1); a.push(feld.value, entwurfOffen()); feld.value = "Für Alpha"; fokusBlaettern(-1);
      a.push(feld.value, zielZuletzt, zielNeu); fokusSchliessen(); a.push(feld.value, entwurfOffen(), ticker.length);
      fokusZeigen("alpha"); a.push(feld.value); feld.value = ""; fokusSchliessen(); fokusZeigen("BETA"); a.push(feld.value, entwurfOffen());""") == [
        "", True, "Für Beta", "alte-sitzung", "Codex", "", True, 3, "Für Alpha", "Für Beta", False]


def test_bild_bleibt_bei_seinem_projekt_und_kehrt_nach_einem_fehler_zurueck():      # #839
    assert _welt("""var bild = { daten: "PNG", flaeche: {} }; fokusZeigen("Beta"); bildSetzen(BILD_CHAT, bild);
      fokusBlaettern(1); a.push(BILD_CHAT.daten, entwurfOffen()); fokusBlaettern(-1); a.push(BILD_CHAT.daten, entwurfOffen());
      var s = chatSenden(); fokusBlaettern(1); a.push(BILD_CHAT.daten);
      antworten.pop()({ gut: false, meldung: "Nicht gesendet.", daten: null }); await s; a.push(BILD_CHAT.daten); fokusBlaettern(-1); a.push(BILD_CHAT.daten);""") == [
        "", True, "PNG", False, "", "", "PNG"]


def test_text_der_gerade_hinausgeht_ist_kein_entwurf_und_kehrt_nur_nach_einem_fehler_zurueck():
    assert _welt("""async function weg(gut) { fokusZeigen("Beta"); feld.value = "Bitte bauen"; var s = chatSenden(); fokusBlaettern(1); a.push(entwurfOffen(), feld.value);
        antworten.pop()({ gut: gut, meldung: gut ? "Angekommen." : "Nicht gesendet.", daten: null }); await s; a.push(feld.value, entwurfOffen()); fokusSchliessen(); }
      await weg(true); await weg(false); a.push(ticker.pop()); fokusZeigen("Beta"); a.push(feld.value, zielZuletzt, gesendet.map(g => g[0]).join());""") == [
        False, "", "", False, False, "", "", True, "Beta: Nicht gesendet.", "Bitte bauen", "s-Beta", "Beta,Beta"]


def test_neuladen_wartet_auf_begonnene_texte_und_nichts_wird_gespeichert():
    assert "!entwurfOffen()" in _teil("  function versionPruefen(", "location.reload()")
    assert "localStorage" not in _teil("  var entwuerfe = ", "  // #371: Enter sendet an")


def test_sprung_zur_vorigen_und_naechsten_uebergabe():
    assert _node(_teil("  function uebergabeZiel(", "  async function uebergabeSpringen(") + """
      var l = [-300, 8, 200, 350];      // vier Trennzeilen, die zweite steht oben am Rand, sichtbar sind 400 Pixel
      console.log(JSON.stringify([uebergabeZiel(l, -1, 1, 400, false), uebergabeZiel(l, -1, -1, 400, false), uebergabeZiel(l, -1, -1, 400, true),
        uebergabeZiel(l, -1, 1, 400, true), uebergabeZiel(l, 3, -1, 400, true), uebergabeZiel(l, 3, 1, 400, true), uebergabeZiel(l, 0, -1, 400, false), uebergabeZiel([], -1, -1, 400, true)]));""") == [
        2, 0, 3, -1, 2, -1, -1, -1]


def test_knopf_zur_letzten_nachricht_nur_wenn_hochgescrollt():
    assert _node(WELT + "var verlauf = { aelter: false, filter: '' }, zeilen = []; Object.assign(el('mitlesen-liste'), { scrollHeight: 1000, clientHeight: 400, scrollTop: 600, querySelectorAll: () => zeilen });"
                 + _teil("  var sprungOrt = ", "  // lagen: Abstand") + """
      var a = [], zu = i => el(i).classList.contains("hidden"); sprungZeigen(); a.push(zu("chat-ende"), zu("uebergabe-sprung"));
      el("mitlesen-liste").scrollTop = 100; zeilen = [{ classList: klassen() }]; sprungZeigen(); a.push(zu("chat-ende"), zu("uebergabe-sprung"), el("uebergabe-stand").textContent);
      console.log(JSON.stringify(a));""") == [True, True, False, False, "1 Übergabe"]


def test_zurueck_ist_ein_x_und_der_weg_zu_den_fenstern_steht_da():
    knopf = re.search(r'<button id="fokus-zu"[^>]*>(.*?)</button>', HTML)
    assert knopf[1] == "✕" and 'aria-label="Zurück"' in knopf[0] and "Zurück · Esc" not in HTML
    assert re.search(r"#fokus-zu \{ position:absolute; top:\d+px; right:\d+px;", HTML)
    assert "führt zurück zu deinen Chatfenstern" in _teil("  function fokusBauen(", "  function fokusZeigen(")


def test_einstellungen_klappen_zu_und_die_rueckfrage_bleibt_sichtbar():
    teil = _teil("  function fokusWer(", "  function steuerungOeffnen(")
    assert 'knoten("details", undefined, ziel' in teil and "einstFelder(kasten, t)" in teil and "kasten.open = fokusEinstAuf" in teil
    assert teil.index('frage.id = "fokus-frage"') < teil.index('knoten("details"')      # steht außerhalb des Kastens


def test_erledigt_oeffnet_das_projekt_und_klappt_weiter_auf():
    a = _node("""
      function N(tag, text, klasse) { this.tag = tag; this.textContent = text || ""; this.k = klasse || ""; this.kinder = []; this.attr = {}; this.horcht = {}; }
      N.prototype.setAttribute = function (n, v) { this.attr[n] = v; }; N.prototype.addEventListener = function (n, f) { this.horcht[n] = f; };
      function knoten(t, x, e, k) { var n = new N(t, x, k); if (e) { e.kinder.push(n); } return n; }
      function steuerKnopf(e, t, f) { var b = knoten("button", t, e, "mini-knopf"); b.addEventListener("click", f); return b; }
      var liste = new N("div"), teile = {}, auf = [], neu = 0; function el(i) { return teile[i] = teile[i] || new N("div"); }
      function spalte(i, l, f) { liste = new N("div"); l.forEach(e => f(liste, e)); } function sichtbar() { return true; } function dockZeigen() { neu++; } function neuSeitZeigen() {} function gelandetKarte(l, p) { knoten("div", p.nummer, l, "karte"); }
      function projektKey(p) { return String(p).toLowerCase(); } function harnessVon() { return "codex"; } function fokusZeigen(p, h) { auf.push([p, h]); }
      var board = { themen: [{ thema: "doku" }, { thema: "Doku-Werkzeug" }] }, erledigtProjekt = "", erledigtFehler = false, erledigtDaten = {}, ERLEDIGT_KURZ = 5, erledigtAuf = {}, erledigtAlle = {};
      """ + _teil("  function erledigtZeigen(", '  [["ge-offen", "offen"]') + """
      var daten = [{ projekt: "doku-werkzeug", neu: 0, aufgaben: [{ nummer: 7 }] }, { projekt: "", neu: 0, aufgaben: [{ nummer: 8 }] }];
      erledigtZeigen(daten, []); var reihe = liste.kinder[0], ohne = liste.kinder[1];
      reihe.kinder[1].horcht.click(); var a = [auf, neu, ohne.kinder.length];
      reihe.kinder[0].horcht.click(); erledigtZeigen(daten, []); a.push(neu, liste.kinder.filter(n => n.k === "karte").map(n => n.textContent), auf.length);
      console.log(JSON.stringify(a));""")
    assert a == [[["Doku-Werkzeug", "codex"]], 0, 1, 1, [7], 1]
