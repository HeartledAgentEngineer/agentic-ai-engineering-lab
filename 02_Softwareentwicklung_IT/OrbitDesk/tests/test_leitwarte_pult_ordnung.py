"""#426: Rechte Spalte einklappen, Hinweise wegklicken, „Angekommen“ nach aufgeräumt trennen."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_ui


def _node(code: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def _js(von: str, bis: str) -> str:
    js = leitwarte_ui.render_js()
    return js[js.index(von):js.index(bis)]


SPEICHER = """var speicher = {}, localStorage = { getItem: k => k in speicher ? speicher[k] : null,
  setItem: (k, v) => { speicher[k] = String(v); }, removeItem: k => { delete speicher[k]; } };
"""


def test_rechte_spalte_klappt_samt_trenner_ein_und_merkt_ihre_breite():
    erg = _node(SPEICHER + """
speicher.orbitdesk_spalten = "[30,50,20]"; var fenster = {};
function teil() { return { style: {}, h: {}, a: {}, setAttribute(n, w) { this.a[n] = w; }, addEventListener(n, f) { this.h[n] = f; } }; }
var spalten = [teil(), teil(), teil()], knopf = teil(), links = teil(), kern, document = { createElement: teil };
var window = { addEventListener: (n, f) => { fenster[n] = f; }, removeEventListener: n => { delete fenster[n]; } };
function el(id) { return id === "gelandet-toggle" ? knopf : id === "links-toggle" ? links : kern; }
var pultDruck = 0, pultSpalten = null; function pultQuerZeigen() { pultSpalten.anwenden(); }
window.innerWidth = 1400; function neu() { knopf = teil(); links = teil(); kern = { children: spalten.slice(), getBoundingClientRect: () => ({ width: 1000 }), insertBefore(g, vor) { this.children.splice(this.children.indexOf(vor), 0, g); } }; layoutRegler(); }
function bild() { return kern.children.map(k => k.style.display === "none" ? "zu" : k.style.flex || "|"); }
""" + _js("  function layoutRegler(", "  // #368: Angeklickte Plätze") + """
var e = []; neu(); e.push(bild()); knopf.h.click(); e.push(bild(), knopf.textContent + knopf.title, knopf.a["aria-expanded"]);
var griff = kern.children[1]; griff.h.mousedown({ clientX: 0, preventDefault() {} }); fenster.mousemove({ clientX: 100 }); fenster.mouseup(); e.push(bild());
neu(); e.push(bild()); knopf.h.click(); e.push(bild(), "orbitdesk_rechts_zu" in speicher);
speicher.orbitdesk_spalten = "[30,50,20]"; neu(); links.h.click(); e.push(bild(), links.textContent + links.title, pultSpalten.zu()); neu(); e.push(bild()); links.h.click(); e.push(bild(), "orbitdesk_links_zu" in speicher);
console.log(JSON.stringify(e));""")
    def calc(p, a=14):
        return f"0 0 calc({p:.2f}% - {a}px)"
    offen = [calc(30), "|", calc(50), "|", calc(20, 0)]
    assert erg[0] == offen
    assert erg[1:4] == [[calc(37.5), "|", calc(62.5, 0), "zu", "zu"], "❮Angekommen einblenden", "false"]
    gezogen = [calc(47.5), "|", calc(52.5, 0), "zu", "zu"]      # 100 von 1000 px sind 10 % der sichtbaren Breite
    assert erg[4] == gezogen and erg[5] == gezogen              # gilt auch nach dem Neuladen
    assert erg[6] == [calc(38), "|", calc(42), "|", calc(20, 0)] and erg[7] is False
    nur_rechts = ["zu", "zu", calc(71.43), "|", calc(28.57, 0)]      # links geht genauso zu und bleibt nach dem Neuladen zu
    assert erg[8:11] == [nur_rechts, "❯Was noch kommt einblenden", {"links": 0.3, "rechts": 0}]
    assert erg[11] == nur_rechts and erg[12] == offen and erg[13] is False


def test_weggeklickter_hinweis_kommt_erst_bei_neuer_lage_wieder():
    erg = _node(SPEICHER + """
var kinder = []; function leeren() { kinder = []; } function el() { return {}; }
function knoten(art, text) { var k = { text, setAttribute() {}, addEventListener(n, f) { this.klick = f; } }; kinder.push(k); return k; }
""" + _js("  var hinweisZu = {};", "  // „Selbst wählen“ (#426)") + """
function da(text, lage) { fehlerZeigen(text, lage); return kinder.length > 0; }
var e = [da("Stand von 14:05", true)]; kinder[1].klick(); e.push(kinder.length > 0, da("Stand von 14:06", true), da("Quelle fehlt: prs", true));
fehlerZeigen("Stand von 14:07", true); e.push(kinder.length > 0); fehlerZeigen("", true); e.push(da("Stand von 14:08", true));
fehlerZeigen("Nicht gespeichert"); kinder[1].klick(); e.push(da("Nicht gespeichert")); console.log(JSON.stringify(e));""")
    #      erscheint, weg, nur neue Uhrzeit, andere Lage, weiter weggeklickt, nach Entwarnung neu, Antwort auf Klick immer
    assert erg == [True, False, False, True, False, True, True]


def test_angekommen_trennt_aufgeraeumt_von_offen():
    ld._cache.clear()
    pr = [{"number": n, "title": "T", "headRefName": b, "mergedAt": "2026-12-24T08:00:00Z", "url": ""}
          for n, b in ((1, "feat/a-1"), (2, "feat/b-2"), (3, "feat/c-3"))]

    def runner(befehl, cwd):
        if befehl[:2] == ["git", "worktree"]:
            return "worktree C:/x/wt-a\nbranch refs/heads/feat/a-1\n"
        if befehl[:2] == ["git", "for-each-ref"]:
            return "main\nfeat/b-2\n"
        return json.dumps(pr if "merged" in befehl else [])

    board = ld.board_daten(Path("."), runner=runner, themen_fn=lambda: [], gelandet=True)
    ld._cache.clear()
    assert {p["nummer"]: p["aufzuraeumen"] for p in board["gelandet"]} == {1: True, 2: True, 3: False}


def test_limithinweis_bleibt_bei_messluecken_und_teilantwort_ruhig():
    """#565: LIMIT -> x -> UNBEKANNT/leer/Teilantwort/Reload -> gleiches LIMIT bleibt zu; Entwarnung/neues Fenster/Mehrfachlimit öffnet."""
    erg = _node(SPEICHER + """
var NAME = { claude: "Claude Code", codex: "Codex", agy: "Antigravity" };
var limitAbgelehnt = {};
var zustandBox, kinder = [];
function resetDom() {
  kinder = [];
  var klassen = new Set(["hidden"]);
  zustandBox = {
    title: "",
    classList: {
      add: c => klassen.add(c),
      remove: c => klassen.delete(c),
      contains: c => klassen.has(c),
    },
  };
}
function el() { return zustandBox; }
function leeren() { kinder = []; }
function knoten(art, text) {
  var k = { art, text, setAttribute() {}, addEventListener(n, f) { if (n === "click") this.klick = f; } };
  kinder.push(k);
  return k;
}
function steuerKnopf(eltern, text, fn) { return knoten("button", text); }
function selbstWaehlen() {}
function steuerAktion() {}
function uhrzeit(iso) { return String(iso || "").slice(11, 16); }
var steuer = null, board = null;
""" + _js("  var hinweisZu = {};", "  // --- Karten & Spalten in GitHub-Sprache") + """
function sichtbar() { return !zustandBox.classList.contains("hidden"); }
function schliessen() { kinder[kinder.length - 1].klick(); }
function thema(name, wechselt, ziel, grund) {
  return { thema: name, aussicht: { von: "codex", wechselt, ziel, grund } };
}
var res = [];
resetDom();
steuer = { automatik: false, themen: [thema("alpha", false, "", "fester Master Codex")] };
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 0: erscheint initial
schliessen(); res.push(sichtbar());                                          // 1: nach × weg
// Messlücke UNBEKANNT -> gleiches LIMIT
board = { kontingente: [{ harness: "codex", zustand: "UNBEKANNT", reset: "" }] };
limitFrage();
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:01:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 2: bleibt trotz UNBEKANNT + 1-Min-Drift zu
// Leere Messung [] -> gleiches LIMIT
board = { kontingente: [] };
limitFrage();
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 3: bleibt trotz leerer Messung zu
// Teilantwort: Steuerung kurz ohne aussicht
steuer = { automatik: false, themen: [] };
limitFrage(); res.push(sichtbar());                                          // 4: bleibt bei Teilantwort zu
steuer = { automatik: false, themen: [thema("alpha", false, "", "Auto-Freigabe aus")] };
limitFrage(); res.push(sichtbar());                                          // 5: dauerhafte Sperre bleibt ruhig
// Neuladen aus localStorage (keine privaten Daten enthalten)
hinweisZu = JSON.parse(speicher.orbitdesk_hinweis_zu);
limitFrage(); res.push(sichtbar());                                          // 6: nach Neuladen weiter zu
// Mehrfachlimit: zweites Harness neu im LIMIT -> erscheint wieder
board = { kontingente: [
  { harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" },
  { harness: "claude", zustand: "LIMIT", reset: "2026-12-27T19:00:00+00:00" }
] };
limitFrage(); res.push(sichtbar());                                          // 7: Mehrfachlimit sichtbar
schliessen(); res.push(sichtbar());                                          // 8: Mehrfachlimit geschlossen
// Bestätigte Entwarnung nur für eins (anderes UNBEKANNT) -> noch kein Reset
board = { kontingente: [
  { harness: "codex", zustand: "FREI", reset: "" },
  { harness: "claude", zustand: "UNBEKANNT", reset: "" }
] };
limitFrage();
board = { kontingente: [
  { harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" },
  { harness: "claude", zustand: "LIMIT", reset: "2026-12-27T19:00:00+00:00" }
] };
limitFrage(); res.push(sichtbar());                                          // 9: Teil-Entwarnung reicht nicht
// Bestätigte Entwarnung für alle -> Reset -> nächstes LIMIT sichtbar
board = { kontingente: [
  { harness: "codex", zustand: "FREI", reset: "" },
  { harness: "claude", zustand: "FREI", reset: "" }
] };
limitFrage();
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 10: nach bestätigter Entwarnung wieder sichtbar
schliessen();
// Nachweislich neues Limitfenster (5h später) -> sichtbar
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T23:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 11: neues Limitfenster sichtbar
steuer.automatik = true;
limitFrage(); res.push(sichtbar());  // #968: schließt auch einen sichtbaren Kasten
resetDom();
board.kontingente.push({ harness: "agy", zustand: "LIMIT", reset: "" });
limitFrage(); res.push(sichtbar());  // keine neue Einblendung bei weiteren Limits
console.log(JSON.stringify([res, speicher.orbitdesk_hinweis_zu]));""")
    ergebnisse, gespeichert = erg
    assert ergebnisse == [True, False, False, False, False, False, False, True, False, False, True, True, False, False]
    assert "fester Master" not in gespeichert and "Auto-Freigabe" not in gespeichert



def test_kostenkarte_zeigt_nur_chatbetraege_des_aktuellen_zeitraums():
    js = _js("  function kostenKarteZeichnen(", "  function energieZeigen(")
    assert "budget_usd" not in js and "je_projekt" not in js
    erg = _node(_js("  var kostenKurz", "  function kostenKarteZeichnen(") + """
var anfragen = [], box = { kinder: [] }, token = () => "test", usd = v => "$" + v.toFixed(2);
function leeren(p) { p.kinder = []; }
function knoten(art, text, p) { var z = {text, kinder: []}; p.kinder.push(z); return z; }
function fetch(url) { return new Promise(resolve => anfragen.push({url, resolve})); }
function antwort(i, zeit, summe) {
  anfragen[i].resolve({ok:true, json:async () => ({zeitraum:zeit, summe:{usd:summe}, chats:[
    {titel:"Alpha", aufrufe:2, ohne_preis:0, usd:summe}, {titel:"Leer", aufrufe:0, usd:0}
  ]})});
}
(async () => {
  const alt = kostenKurzliste(box, "jahr");
  const neu = kostenKurzliste(box, "heute");
  const wieder = kostenKurzliste(box, "heute");
  antwort(1, "heute", 0.35);
  await Promise.all([neu, wieder]);
  antwort(0, "jahr", 20);
  await alt;
  const zeilen = box.kinder.map(z => z.kinder.map(k => k.text));
  const fehler = kostenKurzliste(box, "woche");
  anfragen[2].resolve({ok:false});
  await fehler;
  console.log(JSON.stringify([anfragen.map(a => a.url.split("=")[1]), zeilen, JSON.stringify(box).includes("Alpha")]));
})();
""")
    assert erg == [["jahr", "heute", "woche"], [["Alpha", "$0.35"]], False]


def test_fragen_bleiben_zu_und_erscheinen_nur_einmal_bei_orbi():
    assert 'id="geparkt"' not in leitwarte_ui.render_html()
    erg = _node(_js("  var parkZiel =", "  // #616: Was nach der laufenden Aufgabe") + """
var liste = [], kopf = {}, feld = {open:false, dataset:{}, classList:{toggle:(k,b)=>feld.zu=b},
  querySelector:k=>k==="div"?liste:kopf};
var board = {fragen:[{projekt:"alpha",art:"offen",issue:null,zeit:30,frage:"Welche **Farbe**?"}]}, fokus = false;
function fokusZeigen(projekt){fokus=projekt;}
function el(id) { return id==="fragen"?feld:{focus:()=>{fokus=true;}}; }
function leeren(k) { k.length=0; }
function knoten(art,text,p) { var z=[]; z.art=art; z.text=text; z.addEventListener=(e,f)=>z.klick=f; p.push(z); return z; }
chatFragenZeigen();
var res=[feld.open,liste.map(z=>z.art),liste[0][1].map(n=>[n.art,n.text]),liste[0][2].map(n=>n.text)];
feld.open=true;
liste[0][2][1].klick();
chatFragenZeigen();
res.push(feld.open, fokus);
board.fragen=[];
chatFragenZeigen();
console.log(JSON.stringify(res.concat([feld.zu,liste.length])));
""")
    assert erg == [False, ["div"], [["span", "Welche "], ["strong", "Farbe"], ["span", "?"]],
                   ["Im Chat antworten", "Projektchat öffnen"], False, "alpha", True, 0]


def test_parkfrage_im_orbifeld_entwurf_fehler_aktualisierung_und_doppelklick():
    js = leitwarte_ui.render_js()
    assert "if (parkZiel) { parkSenden(text, bild); return; }" in js
    erg = _node(_js("  var parkZiel =", "  // #971: Eine einklappbare") + """
const feld={value:"Entwurf",focus(){}}, k={classList:{toggle(){}}}, BILD_ORBI={};
function el(id){return id==="orbi-text"?feld:k;}
function knoten(){return {addEventListener(){}};}
function leeren(){} function blase(){}
var aufrufe=[], fertig;
function issueAktion(n,a,t,cb,q,z){aufrufe.push([n,a,t,q,z]); fertig=cb;}
var f={projekt:"alpha",issue:2,art:"geparkt",zeit:10,frage:"F?"};
var board={fragen:[{...f,issue:1},f]}, res=[];
parkWaehlen(f); res.push(feld.value,aufrufe.length);
parkAbbrechen(); res.push(feld.value);
parkWaehlen(f); feld.value="Ja";
board.fragen[1]={...f,zeit:11}; parkSenden("Ja"); res.push(aufrufe.length);
board.fragen[1]={...f}; parkSenden("Ja",true); res.push(aufrufe.length);
parkSenden("Ja"); parkSenden("Ja"); res.push(aufrufe.length,feld.readOnly);
fertig(false); res.push(feld.value,feld.readOnly);
parkSenden("Ja"); fertig(true); res.push(feld.value,parkZiel,aufrufe[1]);
console.log(JSON.stringify(res));
""")
    assert erg == ["", 0, "Entwurf", 0, 0, 1, True, "Ja", False, "Entwurf", None,
                   [2, "parkantwort", "Ja", "F?", {"projekt": "alpha", "zeit": 10}]]


@pytest.mark.parametrize("breite", [390, 1280])
def test_browser_parkfrage_nutzt_das_normale_chatfeld(tmp_path, breite):
    import os

    if os.environ.get("GITHUB_ACTIONS") != "true":
        pytest.skip("Browserprobe nur auf GitHub")
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")
    if not chrome:
        kandidat = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
        if not kandidat.is_file():
            pytest.skip("Kein Chromium-Browser installiert")
        chrome = str(kandidat)
    html = leitwarte_ui.render_html()
    formular = html[html.index('<div id="antwort-ziel"'):html.index("</form>", html.index('<form id="orbi-form">')) + 7]
    liste = html[html.index('<details id="fragen"'):html.index("</details>", html.index('<details id="fragen"')) + 10]
    js = (_js("  function knoten(", "  function hash(")
          + _js("  var parkZiel =", "  // #616: Was nach der laufenden Aufgabe")
          + _js('  el("orbi-form").addEventListener("submit"', "  // #475:"))
    probe = """
function el(id){return document.getElementById(id);}
function schnellZeigen(){} function diktatSenden(){return false;}
var BILD_ORBI={}, DIKTAT_ORBI={}, aufrufe=[];
function issueAktion(n,a,t,cb,q,z){aufrufe.push([n,a,t,q,z.projekt]);cb(true);}
const board={fragen:[1,2].map(n=>({art:"geparkt",projekt:"alpha",frage:"Frage "+n,issue:n,zeit:n}))};
const eingabe=el("orbi-text"), liste=el("fragen");
eingabe.value="Entwurf";chatFragenZeigen();chatFragenZeigen();liste.open=true;
const knoepfe=liste.querySelectorAll(".frage .frage-aktionen button:first-child");
if(knoepfe.length!==2 || !knoepfe[1].offsetHeight) throw Error("Fragen");
knoepfe[0].click();el("antwort-ziel").querySelector("button").click();
if(eingabe.value!=="Entwurf" || aufrufe.length) throw Error("Entwurf");
liste.open=true;knoepfe[1].click();
if(!el("antwort-ziel").innerText.includes("#2") || eingabe.value || aufrufe.length) throw Error("Ziel");
eingabe.value="Ja";el("orbi-form").requestSubmit();
if(eingabe.value!=="Entwurf" || JSON.stringify(aufrufe)!=='[[2,"parkantwort","Ja","Frage 2","alpha"]]') throw Error("Parken");
board.fragen=[{art:"offen",projekt:"beta",frage:"Soll ich **testen**?",issue:null,zeit:1700000000}];
chatFragenZeigen();liste.open=true;
const ja=[...liste.querySelectorAll("button")].find(b=>b.textContent==="Ja");
if(!ja || liste.querySelector("strong").textContent!=="testen" || !liste.querySelector("small").textContent.includes(":")) throw Error("Frage");
ja.click();
if(eingabe.value!=="Ja" || aufrufe.length!==1 || el("antwort-ziel").textContent.includes("#null")) throw Error("Auswahl");
el("orbi-form").requestSubmit();
if(eingabe.value==="Entwurf" && JSON.stringify(aufrufe[1])==='[0,"chatantwort","Ja","Soll ich **testen**?","beta"]') document.title="Antwort ok";
"""
    seite = tmp_path / "chat.html"
    seite.write_text("<meta charset=utf-8><title>Test</title><style>.hidden{display:none!important}</style>"
                      + '<main style="width:' + str(breite) + 'px">' + liste + formular + "</main><script>"
                      + js + probe + "</script>", encoding="utf-8")
    lauf = subprocess.run([chrome, "--headless=new", "--disable-background-networking", "--no-first-run",
                           "--window-size=" + str(breite) + ",820", "--user-data-dir=" + str(tmp_path / "profil"),
                           "--dump-dom", seite.as_uri()], capture_output=True, timeout=40, check=True)
    assert b"<title>Antwort ok</title>" in lauf.stdout
