"""OrbitDesk Web: Hangar-Ansicht (Slice 3 der 2D-Oberfläche, Übernahme aus dem Antigravity-Chat 15.12.2026).

`/leitwarte` liefert das HTML-Gerüst, `/leitwarte.js` das Skript (CSP `script-src 'self'`, keine
Inline-Skripte, kein CDN). Daten kommen aus `/api/board` (Bearer-Token aus dem `sessionStorage`,
derselbe Schlüssel wie die Mobile-Ansicht). Alle Texte werden per `textContent` gesetzt, Links nur
mit `https://github.com/`-Adressen (prüft schon `leitwarte_daten`).

Aufbau (eigenes Sci-Fi-Design, keine Nachbildung einer bestehenden Vorlage):
* Hintergrund (Canvas, gedrosselt auf ~30 Bilder/s, ruht bei verdecktem Fenster): Blick aus einem
  Hangar in den Orbit. Jeder Worktree ist ein Shuttle in der Farbe des Harness seines Themas; er fliegt
  auf seiner Flugbahn vom Hangar (links) hinaus, mit offenem Pull Request steht er vor dem Schild
  (rechts), gemergte Arbeit leuchtet als gelandet am Dock.
* Vorne die durchscheinende Anzeige: Energieleiste (Kontingente der vier Harnesses mit Prozent und
  Reset), Flotten-Baum (Projekte, Klick filtert), Dock mit vier Spalten
  Aufträge (Issues) → Im Flug (Worktrees) → Schildcheck (PRs) → Gelandet (gemergt), rechts der
  Orbi-Bordcomputer mit Zeitstempeln, Hinweisen und Harness-Wechseln.
"""
from __future__ import annotations


def render_html() -> str:
    """Seite mit Namen „OrbitDesk <Version>“ (die Weboberfläche heißt wie das Programm)."""
    from . import __version__
    return _SEITE.replace("__VERSION__", __version__)


_SEITE = """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>OrbitDesk __VERSION__</title>
  <style>
    :root { --text:#e6f1ff; --muted:#8fb3d9; --glas:rgba(14,42,78,.42); --rand:rgba(120,190,255,.38);
            --glanz:rgba(120,190,255,.16); --claude:#f0905f; --codex:#46d17a; --agy:#5fb0ff; --hermes:#b98cf5;
            --andere:#8b97a8; --warn:#f5b942; --rot:#ff6b6b; --akzent1:#f2a65a; --akzent2:#9f8cf0; --akzent3:#5fb0ff; }
    * { box-sizing:border-box; }
    html, body { margin:0; height:100%; color:var(--text); background:#02040a;
                 font-family:"Segoe UI", system-ui, sans-serif; overflow:hidden; }
    #orbit { position:fixed; inset:0; width:100%; height:100%; z-index:0; }
    #ui { position:fixed; inset:0; z-index:1; display:grid; gap:10px; padding:10px; pointer-events:none;
          grid-template-columns:minmax(0,1fr) minmax(0,2fr) minmax(0,1fr);
          grid-template-rows:auto minmax(0,1.05fr) minmax(0,1fr);
          grid-template-areas:"energie energie energie" "baum fenster orbi" "start dock lande"; }
    #ui > * { pointer-events:auto; }
    #ui > #fenster, #ui > .bucht { pointer-events:none; }
    .bucht { display:flex; align-items:flex-end; justify-content:center; padding:6px; font-size:.7rem;
             letter-spacing:.18em; text-transform:uppercase; color:rgba(160,205,255,.6); }
    #bucht-start { grid-area:start; } #bucht-lande { grid-area:lande; }
    .glas { background:var(--glas); border:1px solid var(--rand); border-radius:16px;
            box-shadow:0 0 24px var(--glanz), inset 0 0 18px rgba(120,190,255,.07); backdrop-filter:blur(7px); }
    .kappe { display:flex; align-items:center; gap:8px; margin:0 0 8px; font-size:.72rem; letter-spacing:.14em;
             text-transform:uppercase; color:var(--muted); }
    .kappe::before { content:""; width:26px; height:10px; border-radius:6px; background:var(--akzent1); }
    .kappe.b::before { background:var(--akzent2); } .kappe.c::before { background:var(--akzent3); }
    #energie { grid-area:energie; display:flex; align-items:center; gap:14px; padding:8px 14px; }
    #energie h1 { margin:0; font-size:1.02rem; letter-spacing:.08em; white-space:nowrap; }
    #energie h1 span { color:var(--muted); font-weight:400; }
    #leiste { display:flex; gap:10px; flex:1; flex-wrap:wrap; }
    .kont { min-width:150px; flex:1; max-width:240px; font-size:.76rem; }
    .kont .kopfzeile { display:flex; justify-content:space-between; gap:6px; }
    .kont .balken { height:8px; border-radius:5px; background:rgba(255,255,255,.08); margin-top:4px; overflow:hidden; }
    .kont .fuellung { height:100%; border-radius:5px; }
    .kont .unter { color:var(--muted); font-size:.68rem; margin-top:2px; white-space:nowrap; overflow:hidden;
                   text-overflow:ellipsis; }
    #stand { font-size:.72rem; color:var(--muted); white-space:nowrap; }
    #fehler { color:var(--rot); }
    #baum { grid-area:baum; padding:12px; overflow:auto; }
    .ast { display:flex; justify-content:space-between; gap:6px; padding:6px 8px; border-radius:9px; cursor:pointer;
           font-size:.86rem; border-left:3px solid transparent; }
    .ast:hover { background:rgba(255,255,255,.06); }
    .ast.an { background:rgba(95,176,255,.18); }
    .ast .zahlen { color:var(--muted); font-size:.72rem; white-space:nowrap; }
    #fenster { grid-area:fenster; display:flex; align-items:flex-start; justify-content:space-between;
               padding:4px 6px; font-size:.7rem; letter-spacing:.18em; text-transform:uppercase; color:rgba(160,205,255,.55); }
    #dock { grid-area:dock; padding:12px; display:grid; gap:10px; grid-template-columns:repeat(4, minmax(0,1fr));
            min-height:0; }
    .spalte { display:flex; flex-direction:column; min-height:0; }
    .spalte .liste { overflow:auto; display:flex; flex-direction:column; gap:7px; padding-right:2px; }
    .karte { padding:8px 10px; border-radius:11px; background:rgba(6,18,36,.55); border:1px solid rgba(120,190,255,.22);
             border-left:4px solid var(--andere); font-size:.8rem; }
    .karte .titel { font-weight:600; }
    .karte .unter { color:var(--muted); font-size:.72rem; margin-top:3px; }
    .karte a { color:#9fd2ff; font-size:.72rem; display:inline-block; margin-top:4px; }
    .karte.leuchtet { box-shadow:0 0 0 2px #fff, 0 0 18px rgba(255,255,255,.35); }
    .leer { color:var(--muted); font-size:.78rem; font-style:italic; }
    .gruppe { font-size:.68rem; letter-spacing:.12em; text-transform:uppercase; color:var(--muted); margin-top:4px; }
    #orbi { grid-area:orbi; display:flex; flex-direction:column; padding:12px; min-height:0; }
    #orbi .reiter { display:flex; gap:6px; margin-bottom:8px; }
    #anruf { margin-left:auto; }
    #anruf.an { background:rgba(220,60,60,.55); border-color:#ff8a8a; }
    .anruf-stand { font-size:.76rem; margin:-2px 0 8px; padding:5px 9px; border-radius:8px;
                   background:rgba(90,200,140,.12); border-left:3px solid #6fdc9c; }
    .anruf-stand.spricht { background:rgba(95,176,255,.14); border-left-color:#5fb0ff; }
    .schnell { display:flex; gap:5px; flex-wrap:wrap; margin-bottom:8px; }
    .start { display:flex; gap:5px; margin-top:6px; flex-wrap:wrap; }
    .start select { flex:1; min-width:0; font-size:.72rem; padding:3px 4px; border-radius:7px; color:inherit;
                    background:rgba(4,14,30,.8); border:1px solid var(--rand); }
    .start button { font-size:.72rem; padding:3px 8px; }
    .schnell button { font-size:.72rem; padding:4px 8px; }
    button { padding:7px 11px; border-radius:9px; border:1px solid var(--rand); background:rgba(30,70,120,.45);
             color:var(--text); cursor:pointer; font:inherit; font-size:.82rem; }
    button.an { background:rgba(95,176,255,.35); }
    #orbi-liste, #orbi-log { flex:1; overflow:auto; font-size:.84rem; display:flex; flex-direction:column; gap:6px;
                             min-height:0; }
    .blase { padding:7px 10px; border-radius:11px; max-width:94%; white-space:pre-wrap; }
    .blase .zeit { display:block; font-size:.66rem; color:var(--muted); margin-bottom:2px; }
    .blase.ich { align-self:flex-end; background:rgba(40,100,180,.55); }
    .blase.orbi { align-self:flex-start; background:rgba(255,255,255,.08); }
    .blase.hinweis { border-left:3px solid var(--warn); }
    .blase.wechsel { border-left:3px solid var(--akzent2); background:rgba(159,140,240,.12); font-size:.78rem; }
    .blase a { display:block; margin-top:4px; color:#9fd2ff; }
    .weg { font-size:.7rem; color:var(--muted); margin-top:3px; }
    .trace { font-size:.72rem; color:var(--muted); border-bottom:1px solid rgba(120,190,255,.2); padding:3px 0; }
    .trace b { color:var(--text); font-weight:600; }
    #orbi form { display:flex; gap:6px; margin-top:8px; }
    #orbi-text { flex:1; padding:8px; border-radius:9px; border:1px solid var(--rand); background:rgba(4,14,30,.7);
                 color:var(--text); font:inherit; }
    #anmelden { position:fixed; z-index:2; inset:0; margin:auto; width:340px; height:190px; padding:18px; }
    #anmelden input { width:100%; padding:9px; margin:10px 0; border-radius:8px; border:1px solid var(--rand);
                      background:rgba(4,14,30,.8); color:var(--text); }
    .hidden { display:none !important; }
    @media (max-width: 1100px) {
      #ui { grid-template-columns:minmax(0,1fr); grid-template-rows:auto auto 160px auto auto;
            grid-template-areas:"energie" "baum" "fenster" "dock" "orbi"; overflow:auto; }
      .bucht { display:none; }
      #dock { grid-template-columns:repeat(2, minmax(0,1fr)); }
      #orbi { min-height:420px; }
    }
  </style>
</head>
<body>
  <canvas id="orbit" aria-hidden="true"></canvas>
  <div id="ui">
    <header id="energie" class="glas">
      <h1>OrbitDesk <span>__VERSION__</span></h1>
      <div id="leiste" aria-label="Kontingente der Harnesses"></div>
      <div id="stand">lädt … <span id="fehler"></span></div>
    </header>
    <nav id="baum" class="glas" aria-label="Flotte">
      <div class="kappe">Flotte</div>
      <div id="aeste"></div>
    </nav>
    <div id="fenster"><span>Orbit</span><span>Schild · CI</span></div>
    <div id="bucht-start" class="bucht">Startrampe · Hangar</div>
    <div id="bucht-lande" class="bucht">Landedeck · main</div>
    <main id="dock" class="glas">
      <section class="spalte"><div class="kappe">Aufträge · Issues</div><div id="sp-auftraege" class="liste"></div></section>
      <section class="spalte"><div class="kappe b">Im Flug · Worktrees</div><div id="sp-flug" class="liste"></div></section>
      <section class="spalte"><div class="kappe c">Schildcheck · PRs</div><div id="sp-schild" class="liste"></div></section>
      <section class="spalte"><div class="kappe">Gelandet · main</div><div id="sp-gelandet" class="liste"></div></section>
    </main>
    <aside id="orbi" class="glas" aria-label="Orbi-Bordcomputer">
      <div class="kappe b">Orbi · Bordcomputer</div>
      <div class="reiter">
        <button id="reiter-chat" type="button" class="an">Chat</button>
        <button id="reiter-log" type="button">Log (Weg &amp; Werkzeuge)</button>
        <button id="anruf" type="button" title="Live-Anruf über Mikrofon und Lautsprecher am PC (Telefonmodus)">📞 Anruf</button>
      </div>
      <div id="anruf-stand" class="anruf-stand hidden" role="status" aria-live="polite"></div>
      <div id="schnell" class="schnell">
        <button type="button" data-frage="Welche Chats arbeiten gerade?">🛸 Welche Missionen laufen?</button>
        <button type="button" data-frage="Wer hat noch Kontingent?">⛽ Wer hat Treibstoff?</button>
        <button type="button" data-frage="Welche Chats warten auf mich?">📨 Was wartet auf mich?</button>
      </div>
      <div id="orbi-liste"></div>
      <div id="orbi-log" class="hidden"></div>
      <form id="orbi-form">
        <input id="orbi-text" autocomplete="off" maxlength="2000" placeholder="Orbi fragen oder beauftragen …">
        <button type="submit">Senden</button>
      </form>
    </aside>
  </div>
  <div id="anmelden" class="glas hidden">
    <div>Bearer-Token (aus <code>masterwechsel web --token-anzeigen</code>):</div>
    <input id="token" type="password" autocomplete="off">
    <button id="token-ok" type="button">Verbinden</button>
  </div>
  <script src="/leitwarte.js"></script>
</body>
</html>
"""


def render_js() -> str:
    return r"""(function () {
  "use strict";
  var TOKEN_KEY = "orbitdesk_mobile_token";
  var FARBE = { claude: "#f0905f", codex: "#46d17a", agy: "#5fb0ff", hermes: "#b98cf5" };
  var NAME = { claude: "Claude Code", codex: "Codex", agy: "Antigravity", hermes: "Hermes" };
  var REIHE = ["claude", "codex", "agy", "hermes"];
  var board = null, filter = "", hervor = null;

  function el(id) { return document.getElementById(id); }
  function token() { try { return sessionStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; } }
  function knoten(tag, text, eltern, klasse) {
    var n = document.createElement(tag);
    if (text !== undefined && text !== null) { n.textContent = text; }
    if (klasse) { n.className = klasse; }
    if (eltern) { eltern.appendChild(n); }
    return n;
  }
  function leeren(n) { while (n.firstChild) { n.removeChild(n.firstChild); } }
  function hash(text) {
    var h = 2166136261; text = String(text);
    for (var i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) / 4294967295;
  }
  function harnessSchluessel(master) {
    // „Claude (fest)“ oder „Hermes · DeepSeek … · Besitz Claude“: der zuerst genannte Harness zählt.
    var m = String(master || "").toLowerCase(), best = "", pos = 1e9;
    [["claude", "claude"], ["codex", "codex"], ["antigravity", "agy"], ["agy", "agy"], ["hermes", "hermes"]]
      .forEach(function (p) { var i = m.indexOf(p[0]); if (i >= 0 && i < pos) { pos = i; best = p[1]; } });
    return best;
  }
  function farbe(schluessel) { return FARBE[schluessel] || "#8b97a8"; }
  function uhrzeit(iso) {
    var t = iso ? new Date(iso) : new Date();
    return isNaN(t) ? "" : t.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  }
  function datum(iso) {
    var t = new Date(iso);
    return isNaN(t) ? String(iso || "") : t.toLocaleString("de-DE", { day: "2-digit", month: "2-digit",
      hour: "2-digit", minute: "2-digit" });
  }
  function passt(projekt, kandidat) {
    projekt = String(projekt || ""); kandidat = String(kandidat || "");
    return !!projekt && !!kandidat && (projekt === kandidat || projekt.indexOf(kandidat) === 0 ||
      kandidat.indexOf(projekt) === 0);
  }
  function themaZu(projekt) {
    var themen = (board && board.themen) || [];
    for (var i = 0; i < themen.length; i++) { if (passt(projekt, themen[i].thema)) { return themen[i]; } }
    return null;
  }
  function harnessVon(projekt) { var t = themaZu(projekt); return t ? harnessSchluessel(t.master) : ""; }
  function ohneTreibstoff(harness) {
    return ((board && board.kontingente) || []).some(function (k) { return k.harness === harness && k.zustand === "LIMIT"; });
  }
  function issueProjekt(is) {
    var text = (String(is.titel || "") + " " + (is.labels || []).join(" ")).toLowerCase();
    var namen = projekte().map(function (p) { return p.name; });
    for (var i = 0; i < namen.length; i++) { if (text.indexOf(namen[i].toLowerCase()) >= 0) { return namen[i]; } }
    return "";
  }

  // --- Energieleiste: Kontingente ----------------------------------------------------------------
  function energieZeigen(liste) {
    var l = el("leiste"); leeren(l);
    var nach = {}; (liste || []).forEach(function (k) { nach[k.harness] = k; });
    REIHE.forEach(function (h) {
      var k = nach[h] || { zustand: "UNBEKANNT" }, box = knoten("div", undefined, l, "kont");
      var kopf = knoten("div", undefined, box, "kopfzeile");
      knoten("b", NAME[h], kopf);
      var prozent = typeof k.prozent === "number" ? Math.round(k.prozent) : null;
      knoten("span", prozent === null ? "?" : prozent + " %", kopf);
      var balken = knoten("div", undefined, box, "balken"), f = knoten("div", undefined, balken, "fuellung");
      f.style.width = (prozent === null ? 100 : Math.max(3, Math.min(100, prozent))) + "%";
      f.style.background = k.zustand === "LIMIT" ? "var(--rot)" : prozent === null ? "rgba(255,255,255,.18)" :
        prozent >= 80 ? "var(--warn)" : farbe(h);
      var unter = k.zustand === "LIMIT" ? "Limit" : k.zustand === "FREI" ? "frei" : "Messung fehlt";
      if (k.reset) { unter += " · Reset " + datum(k.reset); }
      knoten("div", unter, box, "unter").title = k.grund || "";
    });
  }

  // --- Flotten-Baum ------------------------------------------------------------------------------
  function projekte() {
    var p = {}, liste = [];
    function dazu(name, art) {
      if (!name) { return; }
      if (!p[name]) { p[name] = { name: name, wt: 0, pr: 0 }; liste.push(p[name]); }
      if (art) { p[name][art] += 1; }
    }
    ((board && board.themen) || []).forEach(function (t) { dazu(t.thema); });
    ((board && board.worktrees) || []).forEach(function (w) { if (w.branch !== "main") { dazu(w.projekt, "wt"); } });
    ((board && board.prs) || []).forEach(function (pr) { dazu(pr.projekt, "pr"); });
    return liste;
  }
  function baumZeigen() {
    var a = el("aeste"); leeren(a);
    var alle = knoten("div", undefined, a, "ast" + (filter ? "" : " an"));
    knoten("span", "Alle Projekte", alle);
    alle.addEventListener("click", function () { filter = ""; zeigen(); });
    projekte().forEach(function (p) {
      var z = knoten("div", undefined, a, "ast" + (filter === p.name ? " an" : ""));
      z.style.borderLeftColor = farbe(harnessVon(p.name));
      knoten("span", p.name, z);
      knoten("span", p.wt + " 🛸 · " + p.pr + " 🛡", z, "zahlen");
      z.addEventListener("click", function () { filter = filter === p.name ? "" : p.name; zeigen(); });
    });
  }

  // --- Dock-Spalten ------------------------------------------------------------------------------
  function karte(liste, titel, unter, url, harness, kennung) {
    var k = knoten("div", undefined, liste, "karte");
    if (harness !== undefined) { k.style.borderLeftColor = farbe(harness); }
    knoten("div", titel, k, "titel");
    if (unter) { knoten("div", unter, k, "unter"); }
    if (url) { var a = knoten("a", "auf GitHub öffnen", k); a.href = url; a.target = "_blank"; a.rel = "noopener"; }
    if (kennung) { k.dataset.kennung = kennung; if (hervor === kennung) { k.classList.add("leuchtet"); } }
    return k;
  }
  // --- #103: Auftrag starten – Treibstoff wählen, Orbi bereitet vor, „ja“ schickt ab -----------------------
  var startWahl = {};
  function treibstoffText(h) {
    var k = ((board && board.kontingente) || []).filter(function (x) { return x.harness === h; })[0];
    if (!k) { return NAME[h]; }
    if (k.zustand === "LIMIT") { return NAME[h] + " · Limit"; }
    return NAME[h] + (k.prozent !== null && k.prozent !== undefined ? " · " + Math.round(k.prozent) + " %" : "");
  }
  function themaFuer(issue, themen) {
    // wie leitwarte_orbi.thema_fuer_issue: Themenname im Titel oder in den Labels, längster Name zuerst
    var text = (String(issue.titel || "") + " " + (issue.labels || []).join(" ")).toLowerCase();
    var sortiert = themen.slice().sort(function (a, b) { return b.length - a.length; });
    for (var i = 0; i < sortiert.length; i++) {
      if (sortiert[i] && text.indexOf(String(sortiert[i]).toLowerCase()) >= 0) { return sortiert[i]; }
    }
    return "";
  }
  // ende themaFuer
  function startLeiste(k, nummer) {
    var zeile = knoten("div", undefined, k, "start");
    var wahl = knoten("select", undefined, zeile);
    wahl.setAttribute("aria-label", "Treibstoff für #" + nummer);
    var auto = knoten("option", "⚡ Automatisch (Kapazität)", wahl); auto.value = "auto";
    REIHE.forEach(function (h) { var o = knoten("option", treibstoffText(h), wahl); o.value = h; });
    wahl.value = startWahl[nummer] || "auto";
    wahl.addEventListener("change", function () { startWahl[nummer] = wahl.value; });
    var los = knoten("button", "🚀 Starten", zeile); los.type = "button";
    los.addEventListener("click", function () { auftragStarten(nummer, wahl.value); });
  }
  function auftragStarten(nummer, harness) {
    reiter(false);
    blase("🚀 Starte #" + nummer + " · " + (harness === "auto" ? "automatisch" : NAME[harness]), "ich");
    var warte = blase("…", "orbi");
    fetch("/api/orbi/starten", { method: "POST", body: JSON.stringify({ issue: nummer, harness: harness }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        el("orbi-liste").removeChild(warte);
        if (!x.ok) { blase("Start: " + (x.d.fehler || "nicht möglich"), "orbi hinweis"); return; }
        var b = blase(x.d.antwort || "(keine Antwort)", "orbi", "Auftrag · " + (x.d.thema || ""));
        if (x.d.wartet) { bestaetigen(b); }
      })
      .catch(function (err) { warte.lastChild.textContent = "Fehler: " + err.message; });
  }
  function bestaetigen(b) {
    // Erst „ja“ schickt den Auftrag ab (bestehender Bestätigungsweg der Orbi-Sitzung)
    var zeile = knoten("div", undefined, b, "start");
    var ja = knoten("button", "✅ Ja, starten", zeile), nein = knoten("button", "✖ Nein", zeile);
    ja.type = nein.type = "button";
    function weg(text) { b.removeChild(zeile); fragen(text); }
    ja.addEventListener("click", function () { weg("ja"); });
    nein.addEventListener("click", function () { weg("nein"); });
  }
  function spalte(id, eintraege, bauen, leerText) {
    var l = el(id); leeren(l);
    if (!eintraege.length) { knoten("div", leerText, l, "leer"); return; }
    eintraege.forEach(function (e) { bauen(l, e); });
  }
  function sichtbar(projekt) { return !filter || passt(filter, projekt); }
  function dockZeigen() {
    var b = board || {};
    var issues = (b.issues || []).filter(function (i) { return !filter || issueProjekt(i) === filter; });
    var flug = (b.worktrees || []).filter(function (w) { return w.branch !== "main" && sichtbar(w.projekt); });
    var schild = (b.prs || []).filter(function (p) { return sichtbar(p.projekt); });
    var gelandet = (b.gelandet || []).filter(function (p) { return sichtbar(p.projekt); });
    // Aufträge nach Projekt gruppiert (ohne erkennbares Projekt zuletzt)
    issues = issues.map(function (i) { return { i: i, p: issueProjekt(i) }; })
      .sort(function (a, b) { return (a.p || "~").localeCompare(b.p || "~") || a.i.nummer - b.i.nummer; });
    var gruppe = null;
    spalte("sp-auftraege", issues, function (l, e) {
      if (e.p !== gruppe) { gruppe = e.p; knoten("div", e.p || "ohne Projekt", l, "gruppe"); }
      var k = karte(l, "#" + e.i.nummer + " " + e.i.titel, (e.i.labels || []).join(", "), e.i.url, harnessVon(e.p),
                    "i" + e.i.nummer);
      // Start nur mit Orbi-Thema – dieselbe Regel wie im Server (leitwarte_orbi.thema_fuer_issue, #107)
      var thema = themaFuer(e.i, ((b.themen) || []).map(function (t) { return t.thema; }).filter(Boolean));
      if (thema) { startLeiste(k, e.i.nummer); }
    }, "keine offenen Aufträge");
    spalte("sp-flug", flug, function (l, w) {
      var h = harnessVon(w.projekt), z = zustandVon(w);
      karte(l, w.name, w.branch + (h ? " · " + NAME[h] : "") + (z === "gelandet" ? " · gelandet, noch aufräumen" :
            z === "schild" ? " · PR am Schild" : "") + (ohneTreibstoff(h) ? " · kein Treibstoff (Limit)" : ""),
            "", h, "w" + w.name);
    }, "kein Shuttle unterwegs");
    spalte("sp-schild", schild, function (l, p) {
      karte(l, "#" + p.nummer + " " + p.titel, (p.entwurf ? "Entwurf · " : "") + p.branch +
            (CI_TEXT[p.ci] ? " · " + CI_TEXT[p.ci] : ""), p.url, harnessVon(p.projekt), "p" + p.nummer);
    }, "kein Pull Request am Schild");
    spalte("sp-gelandet", gelandet, function (l, p) {
      karte(l, "#" + p.nummer + " " + p.titel, "gelandet " + datum(p.gemergt), p.url, harnessVon(p.projekt),
            "g" + p.nummer);
    }, "noch nichts gelandet");
  }

  function zeigen() {
    if (!board) { return; }
    baumZeigen(); dockZeigen(); shuttlesBauen();
  }
  function boardUebernehmen(b) {
    board = b;
    energieZeigen(b.kontingente || []);
    var alter = typeof b.stand_alter_s === "number" ? " · Stand vor " + Math.round(b.stand_alter_s) + " s" : "";
    el("stand").firstChild.textContent = (b.worktrees || []).length + " Worktrees · " + (b.prs || []).length +
      " PRs · " + (b.issues || []).length + " Issues" + (b.sensibel_anzahl ? " · " + b.sensibel_anzahl +
      " sensibel ausgeblendet" : "") + alter + " ";
    el("fehler").textContent = (b.fehler || []).length ? "Quelle fehlt: " + b.fehler.join(", ") : "";
    wechselMelden(b.wechsel || []);
    zeigen();
  }

  function laden() {
    if (!token()) { el("anmelden").classList.remove("hidden"); return; }
    fetch("/api/board", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) {
        if (r.status === 401) { el("anmelden").classList.remove("hidden"); throw new Error("401"); }
        return r.json();
      })
      .then(boardUebernehmen)
      .catch(function (err) { el("fehler").textContent = "Laden fehlgeschlagen (" + err.message + ")"; });
  }

  // --- Hintergrund: Hangar und Orbit -------------------------------------------------------------
  var cv = el("orbit"), cx = cv.getContext("2d"), sterne = [], shuttles = [], letztes = 0, start = performance.now();
  var maus = { x: -1, y: -1 }, ersterBau = true;
  for (var s = 0; s < 260; s++) {
    sterne.push({ x: hash("x" + s), y: hash("y" + s), t: 1 + Math.floor(hash("t" + s) * 3), h: 0.3 + hash("h" + s) * 0.7 });
  }
  function prVon(w) { return ((board && board.prs) || []).filter(function (p) { return p.branch === w.branch; })[0]; }
  function zustandVon(w) {
    // Ein Worktree = ein Flug: im Orbit (Arbeit), am Schild (PR offen), gelandet (gemergt, noch aufräumen).
    var b = board || {};
    if ((b.gelandet || []).some(function (p) { return p.branch === w.branch; })) { return "gelandet"; }
    if (prVon(w)) { return "schild"; }
    return "orbit";
  }
  var CI_TEXT = { gruen: "CI grün, frei zur Landung", rot: "CI rot, dreht noch eine Runde", laeuft: "CI läuft, wartet am Schild" };
  function shuttlesBauen() {
    var neu = [], jeProjekt = {};
    ((board && board.worktrees) || []).forEach(function (w) {
      if (w.branch === "main" || !sichtbar(w.projekt)) { return; }
      var z = zustandVon(w), n = jeProjekt[w.projekt] = (jeProjekt[w.projekt] || 0) + 1;
      // Eine Bahn je Projekt; parallele Shuttles desselben Projekts fliegen leicht versetzt darauf.
      var pr = prVon(w);
      neu.push({ kennung: "w" + w.name, name: w.name, harness: harnessVon(w.projekt), zustand: z, ci: pr ? pr.ci : "",
                 // Ziel bleibt immer im Orbit (0,25–0,7); parallele Shuttles verteilen sich entlang der Bahn
                 // Schild: CI läuft = wartet davor, rot = dreht eine Runde, grün = durch und bereit zur Landung
                 ziel: z === "gelandet" ? 1 : z !== "schild" ? 0.25 + ((hash(w.name) + (n - 1) * 0.37) % 1) * 0.5 :
                       pr && pr.ci === "gruen" ? 0.86 : 0.8,
                 bahn: (hash(w.projekt || w.name) + (n - 1) * 0.07) % 1, phase: hash(w.name + "p") * 6.28 });
    });
    neu.forEach(function (n) {
      var alt = shuttles.filter(function (s) { return s.kennung === n.kennung; })[0];
      // Beim ersten Laden steht jedes Shuttle schon an seinem Ort; nur neue Worktrees starten sichtbar im Hangar.
      n.fort = alt ? alt.fort : ersterBau ? n.ziel : 0;
    });
    shuttles = neu;
    ersterBau = false;
  }
  function rechteck(id) {
    var r = el(id).getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    return { x: r.left * dpr, y: r.top * dpr, w: r.width * dpr, h: r.height * dpr };
  }
  function bereich() {
    // Tor = oberes Mittelfeld (Blick hinaus in den Orbit), Rampe/Deck = untere Seitenviertel, Pult = unter der Glasscheibe.
    var o = rechteck("fenster"), a = rechteck("bucht-start"), z = rechteck("bucht-lande"), d = rechteck("dock");
    if (o.w < 50 || a.w < 10) {          // schmales Layout: Rampe und Deck am Rand des Tor-Streifens
      a = { x: 0, y: o.y + o.h * 0.7, w: o.w * 0.15, h: o.h * 0.3 }; z = { x: o.x + o.w * 0.85, y: a.y, w: a.w, h: a.h };
    }
    return { x: o.x, y: o.y, w: o.w, h: o.h, start: a, lande: z, dock: d };
  }
  function weich(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }
  function mische(p, q, t) { return { x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t }; }
  // Flug in fünf Abschnitten (fort 0–1):
  //   0–0,12 Startprozedur in der Halle bis zum Plasmafeld · 0,12–0,2 hinaus auf die Bahn
  //   0,2–0,8 Arbeit im Orbit · 0,8–0,88 Anflug aufs Feld (= CI-Schild, PR wartet bei 0,84)
  //   0,88–1 Landeprozedur in der Halle bis aufs Landedeck. Größe folgt der Tiefe (nah = groß).
  var FELD_AUS = 0.12, FELD_EIN = 0.88;
  function bahnPunkt(b, s, fort) {
    var A = { x: b.start.x + b.start.w * 0.5, y: b.start.y + b.start.h * 0.68 };
    var D = { x: b.lande.x + b.lande.w * 0.5, y: b.lande.y + b.lande.h * 0.68 };
    var B = { x: b.x + b.w * 0.16, y: b.y + b.h * 0.9 }, C = { x: b.x + b.w * 0.84, y: b.y + b.h * 0.9 };
    var hoehe = b.y + b.h * (0.12 + 0.52 * s.bahn);
    var L0 = { x: b.x + b.w * 0.1, y: hoehe }, L1 = { x: b.x + b.w * 0.9, y: hoehe };
    var p, gr;
    if (fort <= FELD_AUS) {
      var t = weich(fort / FELD_AUS);
      p = { x: A.x + (B.x - A.x) * t, y: A.y + (B.y - A.y) * (t < 0.25 ? t * 0.4 : 0.1 + (t - 0.25) / 0.75 * 0.9) - Math.sin(t * Math.PI) * b.h * 0.05 };
      gr = 1.9 - 1.0 * t;
    } else if (fort <= 0.2) {
      var u = weich((fort - FELD_AUS) / (0.2 - FELD_AUS)); p = mische(B, L0, u); gr = 0.9 - 0.3 * u;
    } else if (fort <= 0.8) {
      var v = (fort - 0.2) / 0.6; p = { x: L0.x + (L1.x - L0.x) * v, y: hoehe - Math.sin(v * Math.PI) * b.h * 0.07 }; gr = 0.6;
    } else if (fort <= FELD_EIN) {
      var x = weich((fort - 0.8) / (FELD_EIN - 0.8)); p = mische(L1, C, x); gr = 0.6 + 0.3 * x;
    } else {
      var y = weich((fort - FELD_EIN) / (1 - FELD_EIN));
      p = { x: C.x + (D.x - C.x) * y, y: C.y + (D.y - C.y) * (y < 0.75 ? y / 0.75 * 0.9 : 0.9 + (y - 0.75) / 0.25 * 0.1) - Math.sin(y * Math.PI) * b.h * 0.05 };
      gr = 0.9 + 1.0 * y;
    }
    p.gr = gr; p.draussen = fort > FELD_AUS && fort < FELD_EIN;
    return p;
  }

  var blitz = 0;                         // Aufleuchten des Plasmafelds beim Durchflug
  var probe = /[?&]probeflug\b/.test(location.search) ?
    { kennung: "probe", name: "Probeflug", harness: "claude", zustand: "orbit", ci: "", fort: 0, bahn: 0.5, phase: 1 } : null;
  var probeFest = (/[?&]probeflug=([0-9.]+)/.exec(location.search) || [0, -1])[1] * 1;   // ?probeflug=0.05 hält an
  function hallePolygon(punkte, stil) {
    cx.fillStyle = stil; cx.beginPath(); cx.moveTo(punkte[0][0], punkte[0][1]);
    for (var i = 1; i < punkte.length; i++) { cx.lineTo(punkte[i][0], punkte[i][1]); }
    cx.closePath(); cx.fill();
  }
  function weltraumZeichnen(b, w, h, dpr, jetzt) {
    cx.fillStyle = "#02040a"; cx.fillRect(0, 0, w, h);
    sterne.forEach(function (st) {
      var x = ((st.x * w - (jetzt - start) * 0.002 * st.t * dpr) % w + w) % w;
      cx.fillStyle = "rgba(220,235,255," + (st.h * 0.85) + ")";
      cx.fillRect(x, st.y * h * 0.7, st.t * 0.7 * dpr, st.t * 0.7 * dpr);
    });
    var px = b.x + b.w * 0.62, py = b.y + b.h * 2.1, pr = b.h * 1.55;   // Planet hinter dem Tor
    var atm = cx.createRadialGradient(px, py, pr * 0.96, px, py, pr * 1.1);
    atm.addColorStop(0, "rgba(90,170,255,.6)"); atm.addColorStop(1, "rgba(90,170,255,0)");
    cx.fillStyle = atm; cx.beginPath(); cx.arc(px, py, pr * 1.1, 0, 7); cx.fill();
    var pl = cx.createRadialGradient(px - pr * 0.3, py - pr * 0.55, pr * 0.2, px, py, pr);
    pl.addColorStop(0, "#2e6699"); pl.addColorStop(0.6, "#12304f"); pl.addColorStop(1, "#050d18");
    cx.fillStyle = pl; cx.beginPath(); cx.arc(px, py, pr, 0, 7); cx.fill();
  }
  function halleZeichnen(b, w, h, dpr, jetzt, betrieb) {
    var o = { l: b.x, r: b.x + b.w, o: b.y, u: b.y + b.h };
    // Decke, Wände, Boden als Flächen zwischen Bildrand und Tor (Fluchtpunkt im Tor)
    var decke = cx.createLinearGradient(0, 0, 0, o.o);
    decke.addColorStop(0, "#0b1322"); decke.addColorStop(1, "#141f33");
    hallePolygon([[0, 0], [w, 0], [o.r, o.o], [o.l, o.o]], decke);
    var wandL = cx.createLinearGradient(0, 0, o.l, 0);
    wandL.addColorStop(0, "#070c17"); wandL.addColorStop(1, "#16223a");
    hallePolygon([[0, 0], [o.l, o.o], [o.l, o.u], [0, h]], wandL);
    var wandR = cx.createLinearGradient(w, 0, o.r, 0);
    wandR.addColorStop(0, "#070c17"); wandR.addColorStop(1, "#16223a");
    hallePolygon([[w, 0], [o.r, o.o], [o.r, o.u], [w, h]], wandR);
    var boden = cx.createLinearGradient(0, o.u, 0, h);
    boden.addColorStop(0, "#1a2840"); boden.addColorStop(1, "#0c1526");
    hallePolygon([[o.l, o.u], [o.r, o.u], [w, h], [0, h]], boden);
    // Spanten an Wänden und Decke, Fugen im Boden
    cx.strokeStyle = "rgba(120,170,230,.12)"; cx.lineWidth = 1.5 * dpr;
    [0.18, 0.38, 0.58, 0.78].forEach(function (f) {
      var xl = o.l * f, xr = w - (w - o.r) * f, yo = o.o * f, yu = h - (h - o.u) * f;
      cx.beginPath(); cx.moveTo(xl, yo); cx.lineTo(xl, yu); cx.lineTo(xr, yu); cx.lineTo(xr, yo); cx.lineTo(xl, yo); cx.stroke();
    });
    for (var k = 0; k <= 8; k++) {
      var bx = w * k / 8, ox = o.l + (o.r - o.l) * k / 8;
      cx.beginPath(); cx.moveTo(bx, h); cx.lineTo(ox, o.u); cx.stroke();
    }
    // Deckenlichter (warm) entlang der Spanten
    [0.18, 0.38, 0.58, 0.78].forEach(function (f, i) {
      var y = o.o * f, x0 = o.l * f, x1 = w - (w - o.r) * f;
      for (var j = 1; j < 6; j++) {
        var x = x0 + (x1 - x0) * j / 6, r = (6 - i) * 1.1 * dpr;
        var g = cx.createRadialGradient(x, y + r, 0, x, y + r, r * 5);
        g.addColorStop(0, "rgba(255,214,160,.55)"); g.addColorStop(1, "rgba(255,214,160,0)");
        cx.fillStyle = g; cx.beginPath(); cx.arc(x, y + r, r * 5, 0, 7); cx.fill();
      }
    });
    // Leitlichter am Boden: zwei Reihen zur Toröffnung, Lauflicht während Start oder Landung
    var mitte = (o.l + o.r) / 2;
    [-1, 1].forEach(function (seite) {
      for (var n = 0; n < 14; n++) {
        var f = n / 14, x = w / 2 + seite * w * 0.36 * (1 - f) + (mitte - w / 2) * f + seite * (o.r - o.l) * 0.36 * f;
        var y = h - (h - o.u) * f;
        var an = betrieb ? Math.max(0, Math.sin((f * 14 - jetzt / 90) * 0.7)) : 0.25;
        cx.fillStyle = "rgba(95,176,255," + (0.15 + 0.75 * an) + ")";
        cx.beginPath(); cx.arc(x, y, (2.6 - 1.6 * f) * dpr, 0, 7); cx.fill();
      }
    });
  }
  function feldZeichnen(b, dpr, jetzt) {
    // Plasma-Schutzfeld im Tor: zugleich der CI-Schild. Schimmert ruhig, blitzt beim Durchflug auf.
    var a = 0.06 + 0.03 * Math.sin(jetzt / 700) + blitz * 0.25;
    cx.fillStyle = "rgba(110,180,255," + a + ")"; cx.fillRect(b.x, b.y, b.w, b.h);
    cx.strokeStyle = "rgba(150,210,255," + (0.08 + blitz * 0.3) + ")"; cx.lineWidth = 1 * dpr;
    for (var i = 0; i < 9; i++) {
      var y = b.y + ((i / 9 + jetzt / 9000) % 1) * b.h;
      cx.beginPath(); cx.moveTo(b.x, y); cx.lineTo(b.x + b.w, y + Math.sin(jetzt / 500 + i) * 3 * dpr); cx.stroke();
    }
    var rand = cx.createLinearGradient(b.x, 0, b.x + b.w, 0);       // Feldemitter am Torrahmen
    rand.addColorStop(0, "rgba(140,200,255,.85)"); rand.addColorStop(0.5, "rgba(140,200,255,.25)");
    rand.addColorStop(1, "rgba(140,200,255,.85)");
    cx.strokeStyle = rand; cx.lineWidth = 3 * dpr; cx.strokeRect(b.x, b.y, b.w, b.h);
    blitz *= 0.92;
  }
  function plattformZeichnen(q, farbe, dpr) {
    if (q.w < 10) { return; }
    var mx = q.x + q.w * 0.5, my = q.y + q.h * 0.72;
    var ring = cx.createRadialGradient(mx, my, 0, mx, my, q.w * 0.34);
    ring.addColorStop(0, farbe.replace("A", ".28")); ring.addColorStop(1, "rgba(0,0,0,0)");
    cx.fillStyle = ring; cx.beginPath(); cx.ellipse(mx, my, q.w * 0.34, q.h * 0.13, 0, 0, 7); cx.fill();
    cx.strokeStyle = farbe.replace("A", ".7"); cx.lineWidth = 2 * dpr;
    cx.beginPath(); cx.ellipse(mx, my, q.w * 0.26, q.h * 0.09, 0, 0, 7); cx.stroke();
    cx.setLineDash([6 * dpr, 6 * dpr]);
    cx.beginPath(); cx.ellipse(mx, my, q.w * 0.18, q.h * 0.06, 0, 0, 7); cx.stroke(); cx.setLineDash([]);
  }
  function pultZeichnen(b, h, dpr) {
    // Das Pult, aus dem die Glasscheibe ragt (Ich-Perspektive am Schreibtisch)
    var d = b.dock; if (d.w < 10) { return; }
    var oben = d.y + d.h - 10 * dpr;
    var g = cx.createLinearGradient(0, oben, 0, h);
    g.addColorStop(0, "#1c2a44"); g.addColorStop(1, "#070c16");
    hallePolygon([[d.x - 30 * dpr, oben], [d.x + d.w + 30 * dpr, oben], [d.x + d.w + 110 * dpr, h], [d.x - 110 * dpr, h]], g);
    cx.strokeStyle = "rgba(120,190,255,.55)"; cx.lineWidth = 2 * dpr;
    cx.beginPath(); cx.moveTo(d.x - 30 * dpr, oben); cx.lineTo(d.x + d.w + 30 * dpr, oben); cx.stroke();
  }
  function shuttleZeichnen(p, s, t, dpr, winkel) {
    // Eigene Shuttle-Form: kantige Raumfähre (Seitenansicht von oben) mit zwei Triebwerksgondeln
    var f = s.bereit ? "#8b97a8" : farbe(s.harness), g = 1.25 * dpr * p.gr;
    cx.save(); cx.translate(p.x, p.y); cx.rotate(winkel);
    var basis = cx.globalAlpha;
    if (!s.bereit) {
      var glut = cx.createRadialGradient(-17 * g, 0, 0, -17 * g, 0, 15 * g);
      glut.addColorStop(0, f); glut.addColorStop(1, "rgba(0,0,0,0)");
      cx.globalAlpha = basis * (s.zustand === "gelandet" ? 0.15 : 0.55 + 0.25 * Math.sin(t / 120 + s.phase));
      cx.fillStyle = glut; cx.beginPath(); cx.arc(-17 * g, 0, 15 * g, 0, 7); cx.fill(); cx.globalAlpha = basis;
    }
    cx.fillStyle = "#cdd8e6";                                   // Rumpf
    cx.beginPath(); cx.moveTo(13 * g, -3 * g); cx.lineTo(9 * g, -6 * g); cx.lineTo(-11 * g, -6 * g);
    cx.lineTo(-13 * g, -4 * g); cx.lineTo(-13 * g, 4 * g); cx.lineTo(-11 * g, 6 * g); cx.lineTo(9 * g, 6 * g);
    cx.lineTo(13 * g, 3 * g); cx.closePath(); cx.fill();
    cx.fillStyle = "#9aa8ba"; cx.fillRect(-11 * g, -1 * g, 20 * g, 2 * g);   // Rückenlinie
    cx.fillStyle = "#b8c4d4";                                   // Gondeln
    cx.fillRect(-14 * g, -10 * g, 16 * g, 3.4 * g); cx.fillRect(-14 * g, 6.6 * g, 16 * g, 3.4 * g);
    cx.fillStyle = f;                                           // Gondel-Leuchtstreifen in Harness-Farbe
    cx.fillRect(-14 * g, -9.2 * g, 14 * g, 1.6 * g); cx.fillRect(-14 * g, 7.6 * g, 14 * g, 1.6 * g);
    cx.fillStyle = "rgba(25,45,80,.95)"; cx.fillRect(8 * g, -4 * g, 3.4 * g, 8 * g);   // Cockpitfenster
    cx.restore();
    if (hervor === s.kennung || (Math.abs(maus.x - p.x) < 22 * dpr * p.gr && Math.abs(maus.y - p.y) < 22 * dpr * p.gr)) {
      cx.fillStyle = "#e6f1ff"; cx.font = Math.round(11 * dpr) + "px Segoe UI";
      cx.fillText(s.bereit ? "bereit für den nächsten Auftrag" : s.name, p.x + 18 * dpr * p.gr, p.y - 10 * dpr * p.gr);
    }
    if (ohneTreibstoff(s.harness) && !s.bereit && Math.sin(t / 250) > 0) {
      cx.strokeStyle = "rgba(255,107,107,.85)"; cx.lineWidth = 1.5 * dpr;
      cx.beginPath(); cx.arc(p.x, p.y, 20 * dpr * p.gr, 0, 7); cx.stroke();
    }
  }
  function zeichnen(jetzt) {
    requestAnimationFrame(zeichnen);
    if (document.hidden || jetzt - letztes < 33) { return; }      // ~30 Bilder/s, ruht im Hintergrund
    letztes = jetzt;
    var dpr = window.devicePixelRatio || 1;
    if (cv.width !== Math.round(innerWidth * dpr) || cv.height !== Math.round(innerHeight * dpr)) {
      cv.width = Math.round(innerWidth * dpr); cv.height = Math.round(innerHeight * dpr);
    }
    var w = cv.width, h = cv.height, b = bereich();
    // Bewegung fortschreiben; Durchflug durchs Feld lässt es aufblitzen
    var betrieb = false;
    // Probeflug (Adresse mit ?probeflug): ein Shuttle fliegt in Schleife Start → Orbit → Schild → Landung
    var alle = shuttles;
    if (probe) {
      var vorher = probe.fort; probe.fort = probeFest >= 0 ? probeFest : ((jetzt - start) / 26000) % 1;
      if (probe.fort < vorher) { vorher = 0; }
      if ((vorher < FELD_AUS) !== (probe.fort < FELD_AUS) || (vorher < FELD_EIN) !== (probe.fort < FELD_EIN)) { blitz = 1; }
      if (probe.fort < FELD_AUS || probe.fort > FELD_EIN) { betrieb = true; }
      alle = shuttles.concat([probe]);
    }
    shuttles.forEach(function (s) {
      var leer = ohneTreibstoff(s.harness);
      var ziel = s.ci === "rot" ? 0.62 + 0.16 * (0.5 + 0.5 * Math.sin(jetzt / 2500 + s.phase)) : s.ziel;
      var vorher = s.fort;
      if (!leer) { s.fort += (ziel - s.fort) * 0.02; if (Math.abs(ziel - s.fort) < 0.0005) { s.fort = ziel; } }
      if ((vorher < FELD_AUS) !== (s.fort < FELD_AUS) || (vorher < FELD_EIN) !== (s.fort < FELD_EIN)) { blitz = 1; }
      if ((s.fort < FELD_AUS || s.fort > FELD_EIN) && Math.abs(ziel - s.fort) > 0.002) { betrieb = true; }
    });
    weltraumZeichnen(b, w, h, dpr, jetzt);
    // Draußen: Flugbahnen und Shuttles im Orbit (hinter dem Feld)
    cx.save(); cx.beginPath(); cx.rect(b.x, b.y, b.w, b.h); cx.clip();
    alle.forEach(function (s) {
      cx.strokeStyle = farbe(s.harness); cx.globalAlpha = 0.25; cx.lineWidth = 1.2 * dpr;
      cx.setLineDash([4 * dpr, 6 * dpr]); cx.beginPath();
      for (var k = 0; k <= 30; k++) {
        var q = bahnPunkt(b, s, 0.12 + 0.76 * k / 30);
        if (k === 0) { cx.moveTo(q.x, q.y); } else { cx.lineTo(q.x, q.y); }
      }
      cx.stroke(); cx.setLineDash([]); cx.globalAlpha = 1;
    });
    alle.forEach(function (s) { if (s.fort > FELD_AUS && s.fort < FELD_EIN) { shuttleMalen(s, b, jetzt, dpr); } });
    cx.restore();
    halleZeichnen(b, w, h, dpr, jetzt, betrieb);
    feldZeichnen(b, dpr, jetzt);
    plattformZeichnen(b.start, "rgba(242,166,90,A)", dpr);
    plattformZeichnen(b.lande, "rgba(140,230,170,A)", dpr);
    // Startrampe: liegen offene Aufträge bereit, wartet dort ein graues Shuttle auf den nächsten Start
    if (((board && board.issues) || []).length && !alle.some(function (s) { return s.fort < FELD_AUS; })) {
      shuttleZeichnen(bahnPunkt(b, { bahn: 0 }, 0), { bereit: true, kennung: "bereit", phase: 0 }, jetzt, dpr, -0.35);
    }
    // Drinnen: startende und landende Shuttles vor der Halle; gelandete stehen nebeneinander auf dem Deck
    var gelandet = 0;
    alle.forEach(function (s) {
      if (s.fort <= FELD_AUS || s.fort >= FELD_EIN) {
        if (s.fort >= 0.999) { s.platz = gelandet++; }
        shuttleMalen(s, b, jetzt, dpr);
      }
    });
    pultZeichnen(b, h, dpr);
  }
  function shuttleMalen(s, b, jetzt, dpr) {
    var p = bahnPunkt(b, s, s.fort), p2 = bahnPunkt(b, s, Math.min(s.fort + 0.01, 1));
    if (s.fort >= 0.999) {                // geparkt auf dem Landedeck, nebeneinander, gedimmt
      var pl = s.platz || 0, q = b.lande;
      p.gr = 0.85; p.x = q.x + q.w * (0.2 + 0.2 * (pl % 4)); p.y = q.y + q.h * (0.42 + 0.17 * Math.floor(pl / 4));
      cx.globalAlpha = 0.55;
    } else if (s.fort > FELD_AUS && s.fort < FELD_EIN) {
      p.y += Math.sin(jetzt / 700 + s.phase) * 2.5 * dpr;
    }
    var winkel = s.fort >= 0.999 ? Math.PI : Math.atan2(p2.y - p.y, p2.x - p.x);
    shuttleZeichnen(p, s, jetzt, dpr, winkel);
    cx.globalAlpha = 1;
    s.px = p.x; s.py = p.y;
  }
  window.addEventListener("mousemove", function (e) {
    var dpr = window.devicePixelRatio || 1; maus.x = e.clientX * dpr; maus.y = e.clientY * dpr;
  });
  window.addEventListener("click", function (e) {
    // Klick auf ein Shuttle hebt seine Karte im Dock hervor
    if (e.target.closest && e.target.closest(".glas")) { return; }   // Klicks in Panels gehören den Panels
    var dpr = window.devicePixelRatio || 1, x = e.clientX * dpr, y = e.clientY * dpr, treffer = null;
    shuttles.forEach(function (s) { if (Math.hypot(s.px - x, s.py - y) < 24 * dpr) { treffer = s; } });
    hervor = treffer ? treffer.kennung : null;
    dockZeigen();
    if (treffer) {
      var k = document.querySelector('[data-kennung="' + treffer.kennung.replace(/"/g, "") + '"]');
      if (k) { k.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    }
  });

  // --- Orbi-Bordcomputer ------------------------------------------------------------------------
  var WEG_TEXT = { lokal: "lokal gelesen", planer: "Planer", bestaetigung: "Bestätigung", sperre: "Datenschutz-Sperre",
                   llm: "Sprachmodell" };
  function blase(text, wer, info, zeitIso) {
    var b = knoten("div", undefined, el("orbi-liste"), "blase " + wer);
    knoten("span", uhrzeit(zeitIso), b, "zeit");
    b.appendChild(document.createTextNode(text));
    if (info) { knoten("div", info, b, "weg"); }
    el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
    return b;
  }
  function wegInfo(d) {
    var teile = ["Weg: " + (WEG_TEXT[d.weg] || d.weg || "?") + (d.intent && d.intent !== "-" ? " (" + d.intent + ")" : "")];
    (d.schritte || []).forEach(function (s) { teile.push("Werkzeug " + s.werkzeug + (s.ergebnis ? ": " + s.ergebnis : "")); });
    return teile.join(" · ");
  }
  var wechselGesehen = {}, ersterWechsel = true;
  function wechselMelden(liste) {
    // Harness-Wechsel und Übergaben erscheinen als eigene Blasen (beim ersten Laden nur die letzten fünf).
    var neu = liste.filter(function (w) {
      var k = w.zeit + "|" + w.thema + "|" + w.entscheidung + "|" + w.vorgang;
      if (wechselGesehen[k]) { return false; }
      wechselGesehen[k] = true; return true;
    });
    if (ersterWechsel) { neu = neu.slice(-5); ersterWechsel = false; }
    neu.forEach(function (w) {
      blase("⇄ " + w.thema + " · " + w.entscheidung + (w.grund ? " · " + w.grund : ""), "orbi wechsel", "", w.zeit);
    });
  }
  function logLaden() {
    fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var log = el("orbi-log"); leeren(log);
        (d.traces || []).slice().reverse().forEach(function (t) {
          var z = knoten("div", undefined, log, "trace");
          knoten("b", datum(t.zeit) + " ", z);
          z.appendChild(document.createTextNode([t.quelle, (t.brain_provider || "-") + "/" + (t.brain_modell || "-"),
            "Ergebnis " + (t.ergebnis || "-"), t.erkanntes_werkzeug ? "Werkzeug " + t.erkanntes_werkzeug : "",
            t.brain_ms != null ? "Denken " + t.brain_ms + " ms" : "", "Zeichen " + (t.zeichen_eingabe || 0) + "→" +
            (t.zeichen_ausgabe || 0)].filter(Boolean).join(" · ")));
        });
        if (!(d.traces || []).length) { knoten("div", "Noch keine Einträge.", log); }
      })
      .catch(function () {});
  }
  function reiter(log) {
    el("orbi-liste").classList.toggle("hidden", log); el("orbi-log").classList.toggle("hidden", !log);
    el("reiter-chat").classList.toggle("an", !log); el("reiter-log").classList.toggle("an", log);
    if (log) { logLaden(); }
  }
  var gesehen = {};
  function hinweiseLaden() {
    if (!token()) { return; }
    fetch("/api/orbi/hinweise", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : { hinweise: [] }; })
      .then(function (d) {
        (d.hinweise || []).slice().reverse().forEach(function (h) {
          if (gesehen[h.kennung]) { return; }
          gesehen[h.kennung] = true;
          var b = blase(h.text, "orbi hinweis", "Hinweis · " + h.art);
          if (h.link) {   // nur GitHub-Links, geprüft im Server (orbi_proaktiv)
            var a = knoten("a", "auf GitHub öffnen", b); a.href = h.link; a.target = "_blank"; a.rel = "noopener";
          }
        });
      })
      .catch(function () {});
  }
  el("reiter-chat").addEventListener("click", function () { reiter(false); });
  el("reiter-log").addEventListener("click", function () { reiter(true); });
  Array.prototype.forEach.call(document.querySelectorAll("#schnell button"), function (k) {
    k.addEventListener("click", function () { fragen(k.dataset.frage); });
  });
  el("orbi-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var text = el("orbi-text").value.trim();
    if (!text) { return; }
    el("orbi-text").value = "";
    fragen(text);
  });
  function fragen(text) {
    reiter(false);
    blase(text, "ich");
    var warte = blase("…", "orbi");
    fetch("/api/orbi/frage", { method: "POST", body: JSON.stringify({ text: text }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        el("orbi-liste").removeChild(warte);
        if (!x.ok) { blase("Fehler: " + (x.d.fehler || "unbekannt"), "orbi"); return; }
        blase(x.d.antwort || "(keine Antwort)", "orbi", wegInfo(x.d));
        if (!el("orbi-log").classList.contains("hidden")) { logLaden(); }
        laden();
      })
      .catch(function (err) { warte.lastChild.textContent = "Fehler: " + err.message; });
  }
  el("token-ok").addEventListener("click", function () {
    try { sessionStorage.setItem(TOKEN_KEY, el("token").value.trim()); } catch (e2) {}
    el("anmelden").classList.add("hidden"); laden(); hinweiseLaden();
  });

  // Einmal-Code aus dem Fragment gegen das Token tauschen (#94), Fragment sofort weg
  function anmeldungAusCode(weiter) {
    var m = /[#&]code=([0-9a-f]{32})/.exec(location.hash || "");
    if (!m) { weiter(); return; }
    try { history.replaceState(null, "", location.pathname); } catch (e) {}
    fetch("/api/anmelden", { method: "POST", body: JSON.stringify({ code: m[1] }),
      headers: { "Content-Type": "application/json" } })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (d) {
        if (d.token) { try { sessionStorage.setItem(TOKEN_KEY, d.token); } catch (e2) {} }
        weiter();
      })
      .catch(function () { weiter(); });
  }
  // --- Live-Anruf (#101): Mikrofon und Lautsprecher am PC, Telefonmodus im Sprachagenten ---------------
  var ANRUF_TEXT = { verbinden: "📞 Verbinde …", verbunden: "🟢 Verbunden", hoeren: "🟢 Orbi hört zu",
                     denken: "💭 Orbi denkt nach", sprechen: "🔊 Orbi spricht – hört sich dabei nicht selbst",
                     unterbrochen: "✋ Unterbrochen – Orbi hört zu", aufgelegt: "Anruf beendet", bereit: "" };
  var anrufAb = 0, anrufTakt = null;
  function anrufZeigen(d) {
    var an = !!d.aktiv, st = el("anruf-stand");
    el("anruf").classList.toggle("an", an);
    el("anruf").textContent = an ? "🔴 Auflegen" : "📞 Anruf";
    st.classList.toggle("hidden", !an && d.zustand !== "aufgelegt");
    st.classList.toggle("spricht", d.zustand === "sprechen");
    st.textContent = (ANRUF_TEXT[d.zustand] || d.zustand || "") + (d.info && !ANRUF_TEXT[d.zustand] ? " · " + d.info : "");
    (d.zeilen || []).forEach(function (z) {
      anrufAb = Math.max(anrufAb, z.nr);
      blase(z.text, z.wer === "du" ? "ich" : "orbi", z.wer === "du" ? "🎙 gesprochen" : "🔊 Anruf", z.zeit);
    });
    if (an && !anrufTakt) { anrufTakt = setInterval(anrufAbholen, 1000); }
    if (!an && anrufTakt) { clearInterval(anrufTakt); anrufTakt = null; laden(); }
  }
  function anrufAbholen() {
    fetch("/api/orbi/anruf?ab=" + anrufAb, { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d) { anrufZeigen(d); } })
      .catch(function () {});
  }
  el("anruf").addEventListener("click", function () {
    reiter(false);
    var aktion = el("anruf").classList.contains("an") ? "ende" : "start";
    fetch("/api/orbi/anruf", { method: "POST", body: JSON.stringify({ aktion: aktion }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (!x.ok) { blase("Anruf: " + (x.d.fehler || "nicht möglich"), "orbi hinweis"); return; }
        anrufZeigen(x.d);
      })
      .catch(function (err) { blase("Anruf: " + err.message, "orbi hinweis"); });
  });

  energieZeigen([]);
  anmeldungAusCode(function () { el("anmelden").classList.add("hidden"); laden(); hinweiseLaden(); anrufAbholen(); });
  setInterval(laden, 30000);
  setInterval(hinweiseLaden, 60000);
  requestAnimationFrame(zeichnen);
})();
"""
