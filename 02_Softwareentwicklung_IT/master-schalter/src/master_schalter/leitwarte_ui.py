"""Web-Leitwarte: Enterprise-Hangar-Orbit-Brücke & Dock-Kanban (Issue #92).

`/leitwarte` liefert das HTML-Gerüst, `/leitwarte.js` das Skript (CSP `script-src 'self'`, keine
Inline-Skripte, kein CDN, keine fremden URLs). Daten kommen aus `/api/board` (Bearer-Token aus
`sessionStorage` oder Einmal-Übergabe über das lokale URL-Fragment `#token=...`, das sofort wieder
aus der Adresszeile entfernt wird). Alle Texte werden per `textContent` gesetzt.

Aufbau (3-Spalten-LCARS-Brücke, ohne untere Querleiste):
- Oben: LCARS-Energieleiste mit Live-Kontingenten (Claude, Codex, Antigravity, Hermes),
  Ansichts-Umschalter (`Hangar-Orbit` / `Dock-Kanban`) und Orbi-Sprachknopf.
- Links: Aufklappbarer Flotten- & Projekt-Baum inkl. Labor- und Schaufenster-Repo-Stand.
- Mitte: Leichtgewichtige 3D-Perspektiv-Hangar-Ansicht (Planet-Horizont, Mutterschiff + Schutzschild,
  Harness-Shuttles mit Warnlampen und Transporter-Beam-Animation) oder 4-Spalten-Dock-Kanban
  inkl. 1-Klick-Prompt-/Beam-Leiste (`POST /api/prompt`).
- Rechts: Orbi-Bordcomputer mit Zeitstempeln (`HH:MM`) und Browser-Sprachmodus (Mikrofon + Vorlesen).
"""
from __future__ import annotations


def render_html() -> str:
    return """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="theme-color" content="#070b14">
  <link rel="manifest" href="/manifest.webmanifest">
  <title>OrbitDesk · Hangar-Brücke</title>
  <style>
    :root {
      --bg:#060912; --bg2:#0b1120; --panel:rgba(13,19,34,.84); --panel-solid:#0e1526;
      --line:#24304d; --line-hi:#3c5080; --text:#eaf0ff; --muted:#8c9bb8;
      --lcars-amber:#f5a64a; --lcars-cyan:#5cc8ff; --lcars-violet:#b68cff;
      --claude:#e8875b; --codex:#3fb950; --agy:#58a6ff; --hermes:#b083f0; --andere:#8b949e;
      --ok:#3fb950; --warn:#f0b429; --err:#f85149;
    }
    * { box-sizing:border-box; }
    html, body { margin:0; height:100%; background:var(--bg); color:var(--text);
      font-family:"Segoe UI", system-ui, sans-serif; overflow:hidden; font-size:13px; }
    .hidden { display:none !important; }
    #app { display:grid; grid-template-rows:54px 1fr; height:100vh; width:100vw; }

    /* --- Oben: LCARS-Energieleiste --- */
    #kopf {
      display:flex; align-items:center; gap:10px; padding:6px 12px;
      background:linear-gradient(90deg, #0d1426 0%, #090e1c 100%);
      border-bottom:2px solid var(--lcars-amber);
      box-shadow:0 4px 20px rgba(0,0,0,.45);
      z-index:5;
    }
    .lcars-pill {
      display:flex; align-items:center; gap:8px; padding:5px 12px;
      background:var(--lcars-amber); color:#090d16; font-weight:700;
      border-radius:16px 4px 4px 16px; letter-spacing:.06em; font-size:12px; white-space:nowrap;
    }
    #kontingente { display:flex; align-items:center; gap:8px; flex:1; overflow-x:auto; padding:2px 0; }
    .k-chip {
      display:flex; align-items:center; gap:6px; padding:4px 9px; border-radius:8px;
      background:rgba(20,28,48,.9); border:1px solid var(--line); min-width:128px;
    }
    .k-chip.warn { border-color:var(--warn); }
    .k-chip.kritisch { border-color:var(--err); }
    .k-dot { width:8px; height:8px; border-radius:50%; flex:0 0 auto; }
    .k-info { display:flex; flex-direction:column; gap:2px; flex:1; min-width:0; }
    .k-top { display:flex; justify-content:space-between; gap:6px; font-size:11px; white-space:nowrap; }
    .k-name { font-weight:600; color:var(--text); }
    .k-pct { color:var(--muted); font-variant-numeric:tabular-nums; }
    .k-bar { height:4px; border-radius:3px; background:#1b2540; overflow:hidden; }
    .k-fill { height:100%; border-radius:3px; transition:width .3s ease; }
    .kopf-aktionen { display:flex; align-items:center; gap:6px; flex:0 0 auto; }
    .btn {
      background:#151f38; color:var(--text); border:1px solid var(--line);
      border-radius:8px; padding:5px 10px; cursor:pointer; font-size:12px; white-space:nowrap;
    }
    .btn:hover { border-color:var(--lcars-cyan); background:#1c2948; }
    .btn.aktiv { background:var(--lcars-cyan); color:#07101f; border-color:var(--lcars-cyan); font-weight:600; }
    .btn.sprache-an { background:var(--err); color:#fff; border-color:var(--err); }
    .btn.mini { padding:3px 7px; font-size:11px; border-radius:6px; }

    /* --- Hauptbereich: 3 Spalten (Baum | Hangar/Kanban | Orbi) --- */
    #haupt {
      display:grid; grid-template-columns:250px 1fr 310px;
      height:100%; min-height:0; overflow:hidden;
    }
    .spalte { display:flex; flex-direction:column; min-height:0; overflow:hidden; }
    .spalte-kopf {
      display:flex; align-items:center; justify-content:space-between; gap:8px;
      padding:8px 10px; border-bottom:1px solid var(--line); background:rgba(12,18,32,.95);
      font-size:11px; text-transform:uppercase; letter-spacing:.08em; color:var(--lcars-amber);
      font-weight:700;
    }

    /* --- Links: Flotten- & Projekt-Baum --- */
    #baum-spalte { background:var(--bg2); border-right:1px solid var(--line); }
    #repo-box { padding:8px 10px; border-bottom:1px solid var(--line); display:flex; flex-direction:column; gap:5px; }
    .repo-zeile {
      display:flex; align-items:center; justify-content:space-between; gap:6px;
      padding:4px 7px; border-radius:6px; background:rgba(20,29,50,.75); border:1px solid #1d2a47;
      font-size:11px;
    }
    .repo-rolle { font-weight:600; color:var(--lcars-cyan); }
    .repo-meta { color:var(--muted); font-family:Consolas, monospace; font-size:10px; }
    #baum-liste { flex:1; overflow:auto; padding:8px; display:flex; flex-direction:column; gap:4px; }
    .baum-alle {
      display:flex; align-items:center; justify-content:space-between; width:100%;
      padding:6px 8px; border-radius:7px; border:1px solid transparent; background:transparent;
      color:var(--text); cursor:pointer; text-align:left; font-size:12px; font-weight:600;
    }
    .baum-alle:hover, .baum-alle.aktiv { background:#182442; border-color:var(--lcars-cyan); }
    .baum-gruppe { border:1px solid #1a2540; border-radius:8px; background:rgba(15,22,38,.7); overflow:hidden; }
    .baum-kopf {
      display:flex; align-items:center; gap:6px; width:100%; padding:6px 8px;
      background:transparent; border:0; color:var(--text); cursor:pointer; text-align:left; font-size:12px;
    }
    .baum-kopf:hover { background:rgba(92,200,255,.08); }
    .baum-kopf.aktiv { background:rgba(92,200,255,.16); }
    .baum-name { flex:1; font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .baum-badge { font-size:10px; color:var(--muted); background:#111a30; padding:1px 5px; border-radius:10px; }
    .baum-kinder { padding:0 6px 6px 18px; display:flex; flex-direction:column; gap:3px; }
    .baum-kind {
      display:flex; align-items:center; gap:6px; padding:4px 6px; border-radius:5px;
      background:transparent; border:0; color:var(--muted); cursor:pointer; text-align:left; font-size:11px;
      width:100%;
    }
    .baum-kind:hover, .baum-kind.aktiv { background:#182644; color:var(--text); }
    .baum-kind-text { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; flex:1; }

    /* --- Mitte: Hangar-Orbit & Dock-Kanban --- */
    #mitte-spalte { position:relative; background:radial-gradient(ellipse at 50% 100%, #101d3a 0%, #060912 68%); }
    #hangar-ansicht { position:relative; flex:1; min-height:0; overflow:hidden; }
    #hangar-canvas { display:block; width:100%; height:100%; cursor:pointer; }
    #hangar-status {
      position:absolute; top:10px; left:12px; padding:5px 10px; border-radius:8px;
      background:rgba(10,16,30,.78); border:1px solid var(--line); font-size:11px; color:var(--muted);
      backdrop-filter:blur(6px); pointer-events:none;
    }
    #hangar-legende {
      position:absolute; top:10px; right:12px; display:flex; gap:10px; padding:5px 10px; border-radius:8px;
      background:rgba(10,16,30,.78); border:1px solid var(--line); font-size:11px; color:var(--muted);
      backdrop-filter:blur(6px);
    }
    .leg-item { display:flex; align-items:center; gap:4px; }
    .leg-dot { width:8px; height:8px; border-radius:50%; display:inline-block; }

    /* Transluzente Hangar-Inspektor-Leiste unten in der Mitte */
    #inspektor {
      position:absolute; left:14px; right:14px; bottom:12px;
      background:rgba(10,16,32,.88); border:1px solid var(--line-hi); border-radius:12px;
      padding:10px 12px; backdrop-filter:blur(10px); box-shadow:0 8px 28px rgba(0,0,0,.55);
      display:flex; flex-direction:column; gap:8px;
    }
    .insp-kopf { display:flex; align-items:center; justify-content:space-between; gap:8px; }
    .insp-titel { font-weight:700; font-size:13px; color:var(--text); }
    .insp-sub { font-size:11px; color:var(--muted); }
    .beam-reihe { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
    .beam-form { display:flex; gap:6px; }
    .beam-form input {
      flex:1; background:#091020; color:var(--text); border:1px solid var(--line);
      border-radius:7px; padding:5px 8px; font-size:12px;
    }
    #beam-feedback { font-size:11px; color:var(--lcars-cyan); min-height:14px; }

    /* Dock-Kanban (4 Spalten) */
    #kanban-ansicht {
      flex:1; min-height:0; overflow:auto; padding:12px;
      display:grid; grid-template-columns:repeat(4, minmax(190px, 1fr)); gap:10px;
    }
    .kb-spalte {
      display:flex; flex-direction:column; gap:8px; min-height:0;
      background:rgba(12,18,34,.82); border:1px solid var(--line); border-radius:10px; padding:8px;
    }
    .kb-kopf {
      display:flex; justify-content:space-between; align-items:center;
      font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.05em;
      padding-bottom:6px; border-bottom:1px solid var(--line); color:var(--lcars-cyan);
    }
    .kb-liste { flex:1; overflow:auto; display:flex; flex-direction:column; gap:7px; }
    .kb-karte {
      background:#111a30; border:1px solid #223254; border-left:3px solid var(--lcars-cyan);
      border-radius:8px; padding:8px; display:flex; flex-direction:column; gap:5px;
    }
    .kb-karte-titel { font-weight:600; font-size:12px; color:var(--text); word-break:break-word; }
    .kb-karte-meta { font-size:11px; color:var(--muted); display:flex; flex-wrap:wrap; gap:6px; }
    .kb-karte-aktionen { display:flex; flex-wrap:wrap; gap:4px; margin-top:2px; }
    .kb-link { color:var(--lcars-cyan); text-decoration:none; font-size:11px; }
    .kb-link:hover { text-decoration:underline; }

    /* --- Rechts: Orbi-Bordcomputer (Chat mit Zeitstempeln + Sprache) --- */
    #orbi-spalte { background:var(--bg2); border-left:1px solid var(--line); }
    .orbi-reiter { display:flex; gap:6px; padding:6px 8px; border-bottom:1px solid var(--line); }
    .orbi-reiter button {
      flex:1; padding:4px 8px; border-radius:6px; border:1px solid var(--line);
      background:#121b31; color:var(--muted); cursor:pointer; font-size:11px;
    }
    .orbi-reiter button.an { background:#1d2c4d; color:var(--text); border-color:var(--lcars-cyan); }
    #orbi-liste, #orbi-log {
      flex:1; overflow:auto; padding:10px; display:flex; flex-direction:column; gap:8px;
    }
    .blase {
      padding:8px 10px; border-radius:10px; font-size:12px; line-height:1.42;
      white-space:pre-wrap; word-break:break-word; max-width:95%;
    }
    .blase.ich { align-self:flex-end; background:#1c3152; border:1px solid #2e4e80; }
    .blase.orbi { align-self:flex-start; background:#141e36; border:1px solid var(--line); }
    .blase.hinweis { border-color:var(--lcars-amber); }
    .blase-kopf {
      display:flex; justify-content:space-between; gap:8px;
      font-size:10px; color:var(--muted); margin-bottom:3px;
    }
    .blase-weg { font-size:10px; color:var(--muted); margin-top:4px; }
    .blase a { color:var(--lcars-cyan); display:inline-block; margin-top:4px; }
    .trace { font-size:11px; border-bottom:1px solid #1b2640; padding:6px 0; color:var(--muted); }
    .trace b { color:var(--text); }
    #orbi-sprache-status {
      padding:3px 10px; font-size:11px; color:var(--lcars-amber); min-height:18px;
    }
    #orbi-form {
      display:flex; gap:6px; padding:8px; border-top:1px solid var(--line); background:#0a1020;
    }
    #orbi-text {
      flex:1; background:#111a30; color:var(--text); border:1px solid var(--line);
      border-radius:8px; padding:6px 8px; font-size:12px; min-width:0;
    }

    /* --- Token-Dialog --- */
    #anmelden {
      position:fixed; inset:0; background:rgba(4,7,14,.84); display:flex;
      align-items:center; justify-content:center; z-index:20; backdrop-filter:blur(6px);
    }
    .anmelden-karte {
      width:min(420px, 92vw); padding:18px; border-radius:14px;
      background:var(--panel-solid); border:1px solid var(--lcars-amber);
      display:flex; flex-direction:column; gap:10px;
    }
    .anmelden-karte input {
      width:100%; padding:8px 10px; background:#091020; color:var(--text);
      border:1px solid var(--line); border-radius:8px;
    }

    @media (max-width: 1100px) {
      #haupt { grid-template-columns:210px 1fr 270px; }
      #kanban-ansicht { grid-template-columns:repeat(2, minmax(170px, 1fr)); }
    }
    @media (max-width: 820px) {
      #haupt { grid-template-columns:1fr; grid-template-rows:170px 1fr 220px; }
      #baum-spalte { border-right:0; border-bottom:1px solid var(--line); }
      #orbi-spalte { border-left:0; border-top:1px solid var(--line); }
    }
  </style>
</head>
<body>
  <div id="app">
    <header id="kopf">
      <div class="lcars-pill">ORBITDESK · HANGAR</div>
      <div id="kontingente" aria-label="Kontingente der Harnesses"></div>
      <div class="kopf-aktionen">
        <button id="ansicht-kanban" class="btn aktiv" type="button">📋 Dock-Kanban</button>
        <button id="ansicht-hangar" class="btn" type="button">🚀 Hangar-Orbit</button>
        <button id="erledigte-toggle" class="btn" type="button" title="Abgehakte Projekte ein-/ausblenden">👁️ Erledigte</button>
        <button id="sprache-vorlesen" class="btn" type="button" title="Orbi-Antworten vorlesen">🔊 Aus</button>
        <button id="kopf-sprache" class="btn" type="button" title="Per Sprache mit Orbi sprechen">🎙️ Orbi</button>
      </div>
    </header>

    <main id="haupt">
      <aside id="baum-spalte" class="spalte" aria-label="Flotten- und Projekt-Baum">
        <div class="spalte-kopf">
          <span>Flotten-Baum</span>
          <span id="baum-zaehler">–</span>
        </div>
        <div id="repo-box"></div>
        <div id="baum-liste"></div>
      </aside>

      <section id="mitte-spalte" class="spalte" aria-label="Hangar-Orbit und Dock-Kanban">
        <div id="hangar-ansicht" class="hidden">
          <canvas id="hangar-canvas" aria-label="Enterprise Hangar-Blick in den Orbit"></canvas>
          <div id="hangar-status">Initialisiere Hangar …</div>
          <div id="hangar-legende">
            <span class="leg-item"><span class="leg-dot" style="background:var(--claude)"></span>Claude</span>
            <span class="leg-item"><span class="leg-dot" style="background:var(--codex)"></span>Codex</span>
            <span class="leg-item"><span class="leg-dot" style="background:var(--agy)"></span>Antigravity</span>
            <span class="leg-item"><span class="leg-dot" style="background:var(--hermes)"></span>Hermes</span>
          </div>
          <div id="inspektor" class="hidden">
            <div class="insp-kopf">
              <div>
                <div id="insp-titel" class="insp-titel"></div>
                <div id="insp-sub" class="insp-sub"></div>
              </div>
              <button id="insp-zu" class="btn mini" type="button">✕</button>
            </div>
            <div class="beam-reihe">
              <button class="btn mini beam-vorlage" data-vorlage="weiter" type="button">⚡ Weiter (Ockham)</button>
              <button class="btn mini beam-vorlage" data-vorlage="debrief" type="button">🧠 Debrief</button>
              <button class="btn mini beam-vorlage" data-vorlage="uebergabe" type="button">🔀 Übergabe</button>
              <button class="btn mini beam-vorlage" data-vorlage="pruefen" type="button">🔍 Nur prüfen</button>
            </div>
            <form id="beam-form" class="beam-form">
              <input id="beam-text" autocomplete="off" maxlength="1000" placeholder="Aufgabe direkt ins Shuttle beamen …">
              <button class="btn mini" type="submit">✨ Beamen</button>
            </form>
            <div id="beam-feedback"></div>
          </div>
        </div>

        <div id="kanban-ansicht">
          <div class="kb-spalte">
            <div class="kb-kopf"><span>📡 Aufträge (Issues)</span><span id="kb-n-issues">0</span></div>
            <div id="kb-issues" class="kb-liste"></div>
          </div>
          <div class="kb-spalte">
            <div class="kb-kopf"><span>🛸 Im Flug (Worktrees)</span><span id="kb-n-worktrees">0</span></div>
            <div id="kb-worktrees" class="kb-liste"></div>
          </div>
          <div class="kb-spalte">
            <div class="kb-kopf"><span>🛡️ Prüfung (PRs)</span><span id="kb-n-prs">0</span></div>
            <div id="kb-prs" class="kb-liste"></div>
          </div>
          <div id="kb-spalte-main" class="kb-spalte">
            <div class="kb-kopf"><span>✅ Abgehakt (main)</span><span id="kb-n-main">0</span></div>
            <div id="kb-main" class="kb-liste"></div>
          </div>
        </div>
      </section>

      <aside id="orbi-spalte" class="spalte" aria-label="Orbi Bordcomputer">
        <div class="spalte-kopf">
          <span id="orbi-titel">💬 Orbi · Bordcomputer</span>
          <span id="orbi-uhr"></span>
        </div>
        <div class="orbi-reiter">
          <button id="reiter-chat" type="button" class="an">Chat</button>
          <button id="reiter-log" type="button">Orbit-Log</button>
        </div>
        <div id="orbi-liste"></div>
        <div id="orbi-log" class="hidden"></div>
        <div id="orbi-sprache-status"></div>
        <form id="orbi-form">
          <button id="orbi-mikro" class="btn mini" type="button" title="Spracheingabe starten">🎙️</button>
          <input id="orbi-text" autocomplete="off" maxlength="2000" placeholder="Orbi fragen oder steuern …">
          <button class="btn mini" type="submit">→</button>
        </form>
      </aside>
    </main>
  </div>

  <div id="anmelden" class="hidden">
    <div class="anmelden-karte">
      <div><strong>OrbitDesk · Lokale Verbindung</strong></div>
      <div style="font-size:12px;color:var(--muted)">Bearer-Token (aus <code>masterwechsel web --token-anzeigen</code>):</div>
      <input id="token" type="password" autocomplete="off" placeholder="Token einfügen …">
      <button id="token-ok" class="btn aktiv" type="button">Verbinden</button>
    </div>
  </div>

  <script src="/leitwarte.js"></script>
</body>
</html>
"""


def render_js() -> str:
    return r"""(function () {
  "use strict";
  var TOKEN_KEY = "orbitdesk_mobile_token";
  var FARBE = { claude: "#e8875b", codex: "#3fb950", agy: "#58a6ff", antigravity: "#58a6ff", hermes: "#b083f0" };
  var NAME = { claude: "Claude", codex: "Codex", agy: "Antigravity", hermes: "Hermes" };
  var VORLAGEN = {
    weiter: "Bitte selbst entscheiden nach Ockham's Razor (kleinster lauffähiger Vertical Slice) und direkt weitermachen.",
    debrief: "Bitte vor einer Komprimierung ein kurzes Debrief (Stand, offene Punkte, nächster Schritt) schreiben.",
    uebergabe: "Bitte eine knappe, prüfbare Übergabe für den nächsten Harness vorbereiten.",
    pruefen: "Bitte nur lesend prüfen: echte Blocker, Bugs oder Risiken melden – noch nichts umbauen."
  };

  var zustand = {
    board: null,
    ansicht: "kanban",
    zeigeErledigte: true,
    filterProjekt: "",
    gewaehlt: null,
    offeneGruppen: {},
    vorlesen: false,
    beams: [],
    treffer: [],
    sterne: []
  };

  function el(id) { return document.getElementById(id); }
  function knoten(tag, text, eltern, klasse) {
    var k = document.createElement(tag);
    if (text !== undefined && text !== null) { k.textContent = String(text); }
    if (klasse) { k.className = klasse; }
    if (eltern) { eltern.appendChild(k); }
    return k;
  }
  function leeren(container) {
    while (container.firstChild) { container.removeChild(container.firstChild); }
  }
  function uhrzeitJetzt() {
    var d = new Date();
    var h = String(d.getHours()).padStart(2, "0");
    var m = String(d.getMinutes()).padStart(2, "0");
    return h + ":" + m;
  }
  function token() {
    try { return sessionStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; }
  }
  function ticketAusHashEinloesen(danach) {
    var h = String(window.location.hash || "");
    if (h.indexOf("#ticket=") !== 0) {
      danach();
      return;
    }
    var code = decodeURIComponent(h.slice(8)).trim();
    try { window.history.replaceState(null, "", window.location.pathname + window.location.search); } catch (e2) {}
    if (!code) {
      danach();
      return;
    }
    fetch("/api/ticket-einloesen", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticket: code })
    })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && d.token) {
          try { sessionStorage.setItem(TOKEN_KEY, d.token); } catch (e) {}
        }
        danach();
      })
      .catch(function () { danach(); });
  }
  function harnessSchluessel(text) {
    var m = String(text || "").toLowerCase(), best = "", pos = 1e9;
    [["claude", "claude"], ["codex", "codex"], ["antigravity", "agy"], ["agy", "agy"], ["hermes", "hermes"]]
      .forEach(function (p) { var i = m.indexOf(p[0]); if (i >= 0 && i < pos) { pos = i; best = p[1]; } });
    return best;
  }
  function farbe(text) { return FARBE[harnessSchluessel(text)] || "#8b949e"; }
  function hash(text) {
    var h = 2166136261, s = String(text || "");
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) / 4294967295;
  }
  function projektNormal(name) {
    var n = String(name || "").toLowerCase().trim();
    if (n === "master-schalter" || n === "orbitdesk") { return "orbitdesk"; }
    if (n === "personal-ai" || n === "personal-ai-agent") { return "personal-ai-agent"; }
    return n;
  }
  function issueProjekt(issue, projekte) {
    var titel = String(issue.titel || "").toLowerCase();
    var labels = (issue.labels || []).join(" ").toLowerCase();
    for (var i = 0; i < projekte.length; i++) {
      var p = projekte[i];
      if (p && (titel.indexOf(p) >= 0 || labels.indexOf(p) >= 0)) { return p; }
    }
    return "allgemein";
  }

  // --- Kontingent-Energieleiste oben ------------------------------------------------------------
  function kontingenteZeichnen(liste) {
    var box = el("kontingente");
    leeren(box);
    if (!liste || !liste.length) {
      knoten("span", "Kontingente werden gelesen …", box, "insp-sub");
      return;
    }
    liste.forEach(function (k) {
      var fenster = (k.fenster || []).filter(function (f) { return f.bekannt && typeof f.prozent === "number"; });
      var minRest = null;
      var resetText = "";
      fenster.forEach(function (f) {
        var rest = Math.max(0, Math.min(100, Math.round(100 - f.prozent)));
        if (minRest === null || rest < minRest) {
          minRest = rest;
          resetText = f.reset ? " · " + f.reset : "";
        }
      });
      var cls = "k-chip";
      if (minRest !== null && minRest <= 10) { cls += " kritisch"; }
      else if (minRest !== null && minRest <= 25) { cls += " warn"; }
      var chip = knoten("div", undefined, box, cls);
      var dot = knoten("span", undefined, chip, "k-dot");
      var fCol = farbe(k.name);
      dot.style.background = fCol;
      var info = knoten("div", undefined, chip, "k-info");
      var top = knoten("div", undefined, info, "k-top");
      knoten("span", k.name, top, "k-name");
      knoten("span", minRest === null ? (k.fehler ? "Fehler" : "bereit") : (minRest + "% frei" + resetText), top, "k-pct");
      var bar = knoten("div", undefined, info, "k-bar");
      var fill = knoten("div", undefined, bar, "k-fill");
      fill.style.width = (minRest === null ? 100 : minRest) + "%";
      fill.style.background = minRest !== null && minRest <= 10 ? "#f85149" : (minRest !== null && minRest <= 25 ? "#f0b429" : fCol);
    });
  }

  // --- Repos (Labor & Schaufenster) + Flotten-Baum links ----------------------------------------
  function reposZeichnen(repos) {
    var box = el("repo-box");
    leeren(box);
    (repos || []).forEach(function (r) {
      var z = knoten("div", undefined, box, "repo-zeile");
      var titel = r.rolle === "schaufenster" ? "🏛️ Schaufenster" : "🧪 Labor";
      knoten("span", titel, z, "repo-rolle");
      var meta = r.verfuegbar
        ? (r.branch + " · " + r.head + (r.aenderungen ? " · " + r.aenderungen + "*" : " · sauber"))
        : "nicht lokal verknüpft";
      knoten("span", meta, z, "repo-meta");
    });
  }

  function datenGruppieren(board) {
    var map = {};
    function gruppe(name) {
      var key = projektNormal(name || "allgemein");
      if (!map[key]) {
        map[key] = { name: key, thema: null, worktrees: [], prs: [], issues: [] };
      }
      return map[key];
    }
    (board.themen || []).forEach(function (t) {
      var g = gruppe(t.thema);
      g.thema = t;
    });
    (board.worktrees || []).forEach(function (w) {
      if (w.branch === "main") { return; }
      gruppe(w.projekt || "allgemein").worktrees.push(w);
    });
    (board.prs || []).forEach(function (p) {
      gruppe(p.projekt || "allgemein").prs.push(p);
    });
    var bekannte = Object.keys(map);
    (board.issues || []).forEach(function (is) {
      gruppe(issueProjekt(is, bekannte)).issues.push(is);
    });
    return Object.keys(map).sort().map(function (k) { return map[k]; });
  }

  function baumZeichnen(board) {
    var liste = el("baum-liste");
    leeren(liste);
    var gruppen = datenGruppieren(board);
    el("baum-zaehler").textContent = gruppen.length + " Sektoren";

    var alleBtn = knoten("button", undefined, liste, "baum-alle" + (zustand.filterProjekt === "" ? " aktiv" : ""));
    alleBtn.type = "button";
    knoten("span", "🌌 Alle Sektoren", alleBtn);
    knoten("span", (board.worktrees || []).length + "W · " + (board.prs || []).length + "PR · " + (board.issues || []).length + "I", alleBtn, "baum-badge");
    alleBtn.addEventListener("click", function () {
      zustand.filterProjekt = "";
      allesRendern();
    });

    gruppen.forEach(function (g) {
      var box = knoten("div", undefined, liste, "baum-gruppe");
      var kopf = knoten("button", undefined, box, "baum-kopf" + (zustand.filterProjekt === g.name ? " aktiv" : ""));
      kopf.type = "button";
      var offen = zustand.offeneGruppen[g.name] !== false;
      knoten("span", offen ? "▾" : "▸", kopf);
      var dot = knoten("span", undefined, kopf, "leg-dot");
      dot.style.background = farbe(g.thema ? g.thema.master : "");
      knoten("span", g.name, kopf, "baum-name");
      knoten("span", g.worktrees.length + "/" + g.prs.length + "/" + g.issues.length, kopf, "baum-badge");
      kopf.addEventListener("click", function () {
        if (zustand.filterProjekt === g.name) {
          zustand.offeneGruppen[g.name] = !offen;
        } else {
          zustand.filterProjekt = g.name;
          zustand.offeneGruppen[g.name] = true;
        }
        allesRendern();
      });

      if (offen) {
        var kinder = knoten("div", undefined, box, "baum-kinder");
        g.worktrees.forEach(function (w) {
          var b = knoten("button", undefined, kinder, "baum-kind");
          b.type = "button";
          knoten("span", "🛸", b);
          knoten("span", w.name, b, "baum-kind-text");
          b.addEventListener("click", function () {
            shuttleWaehlen({ art: "shuttle", projekt: g.name, titel: w.name, unter: w.branch || "detached", thema: g.thema, worktree: w });
          });
        });
        g.prs.forEach(function (p) {
          var b = knoten("button", undefined, kinder, "baum-kind");
          b.type = "button";
          knoten("span", "🛡️", b);
          knoten("span", "#" + p.nummer + " " + p.titel, b, "baum-kind-text");
          b.addEventListener("click", function () {
            shuttleWaehlen({ art: "pr", projekt: g.name, titel: "PR #" + p.nummer + " · " + p.titel, unter: p.branch, thema: g.thema, pr: p });
          });
        });
        g.issues.slice(0, 6).forEach(function (is) {
          var b = knoten("button", undefined, kinder, "baum-kind");
          b.type = "button";
          knoten("span", "📡", b);
          knoten("span", "#" + is.nummer + " " + is.titel, b, "baum-kind-text");
          b.addEventListener("click", function () {
            shuttleWaehlen({ art: "issue", projekt: g.name, titel: "Issue #" + is.nummer + " · " + is.titel, unter: (is.labels || []).join(", ") || "Auftrag", thema: g.thema, issue: is });
          });
        });
      }
    });
  }

  // --- Inspektor & Beam-Aktionen ----------------------------------------------------------------
  function shuttleWaehlen(obj) {
    zustand.gewaehlt = obj;
    el("insp-titel").textContent = obj.titel || obj.projekt;
    var harnessTxt = obj.thema && obj.thema.master ? " · Harness: " + obj.thema.master : "";
    el("insp-sub").textContent = "Sektor: " + obj.projekt + (obj.unter ? " · " + obj.unter : "") + harnessTxt;
    el("beam-feedback").textContent = "";
    el("inspektor").classList.remove("hidden");
  }

  function beamStarten(zielObj, text) {
    var thema = (zielObj && zielObj.thema && zielObj.thema.thema) || (zielObj && zielObj.projekt) || "orbitdesk";
    el("beam-feedback").textContent = "✨ Beame Auftrag in Sektor " + thema + " …";
    if (zielObj && typeof zielObj.x === "number" && typeof zielObj.y === "number") {
      zustand.beams.push({ tx: zielObj.x, ty: zielObj.y, start: performance.now(), farbe: farbe(zielObj.thema ? zielObj.thema.master : "") });
    }
    fetch("/api/prompt", {
      method: "POST",
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
      body: JSON.stringify({ thema: thema, text: text })
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          el("beam-feedback").textContent = "Fehler beim Beamen: " + (res.d.fehler || "unbekannt");
          return;
        }
        el("beam-feedback").textContent = "✓ Gebeamt an " + thema + " (" + (res.d.weg || "zugestellt") + ")";
      })
      .catch(function (err) {
        el("beam-feedback").textContent = "Netzwerkfehler: " + err.message;
      });
  }

  // --- Dock-Kanban (4 Spalten) ------------------------------------------------------------------
  function kanbanZeichnen(board) {
    var gruppen = datenGruppieren(board);
    if (zustand.filterProjekt) {
      gruppen = gruppen.filter(function (g) { return g.name === zustand.filterProjekt; });
    }
    var cIss = el("kb-issues"), cWt = el("kb-worktrees"), cPr = el("kb-prs"), cMain = el("kb-main");
    leeren(cIss); leeren(cWt); leeren(cPr); leeren(cMain);
    var nIss = 0, nWt = 0, nPr = 0, nMain = 0;

    gruppen.forEach(function (g) {
      var hFarbe = farbe(g.thema ? g.thema.master : "");
      g.issues.forEach(function (is) {
        nIss += 1;
        var k = knoten("div", undefined, cIss, "kb-karte");
        k.style.borderLeftColor = "#f5a64a";
        knoten("div", "#" + is.nummer + " " + is.titel, k, "kb-karte-titel");
        knoten("div", g.name + ((is.labels && is.labels.length) ? " · " + is.labels.join(", ") : ""), k, "kb-karte-meta");
        var akt = knoten("div", undefined, k, "kb-karte-aktionen");
        if (is.url) {
          var a = knoten("a", "GitHub ↗", akt, "kb-link");
          a.href = is.url; a.target = "_blank"; a.rel = "noopener";
        }
      });
      g.worktrees.forEach(function (w) {
        nWt += 1;
        var k = knoten("div", undefined, cWt, "kb-karte");
        k.style.borderLeftColor = hFarbe;
        knoten("div", w.name, k, "kb-karte-titel");
        knoten("div", g.name + " · " + (w.branch || "detached") + (g.thema ? " · " + g.thema.master : ""), k, "kb-karte-meta");
        var akt = knoten("div", undefined, k, "kb-karte-aktionen");
        var bW = knoten("button", "⚡ Weiter", akt, "btn mini");
        bW.type = "button";
        bW.addEventListener("click", function () { beamStarten({ projekt: g.name, thema: g.thema }, VORLAGEN.weiter); });
        var bD = knoten("button", "🧠 Debrief", akt, "btn mini");
        bD.type = "button";
        bD.addEventListener("click", function () { beamStarten({ projekt: g.name, thema: g.thema }, VORLAGEN.debrief); });
        var bU = knoten("button", "🔀 Übergabe", akt, "btn mini");
        bU.type = "button";
        bU.addEventListener("click", function () { beamStarten({ projekt: g.name, thema: g.thema }, VORLAGEN.uebergabe); });
      });
      g.prs.forEach(function (p) {
        nPr += 1;
        var k = knoten("div", undefined, cPr, "kb-karte");
        k.style.borderLeftColor = p.entwurf ? "#f0b429" : "#3fb950";
        knoten("div", "PR #" + p.nummer + " · " + p.titel, k, "kb-karte-titel");
        knoten("div", g.name + " · " + (p.entwurf ? "Entwurf" : "Schildcheck bereit"), k, "kb-karte-meta");
        if (p.url) {
          var a = knoten("a", "PR auf GitHub ↗", k, "kb-link");
          a.href = p.url; a.target = "_blank"; a.rel = "noopener";
        }
      });
      if (g.thema) {
        nMain += 1;
        var k = knoten("div", undefined, cMain, "kb-karte");
        k.style.borderLeftColor = hFarbe;
        knoten("div", g.thema.thema, k, "kb-karte-titel");
        knoten("div", "Master: " + (g.thema.master || "–") + " · " + (g.thema.status || "bereit"), k, "kb-karte-meta");
      }
    });
    el("kb-n-issues").textContent = String(nIss);
    el("kb-n-worktrees").textContent = String(nWt);
    el("kb-n-prs").textContent = String(nPr);
    el("kb-n-main").textContent = String(nMain);
  }

  // --- Hangar-Orbit 3D-Perspektiv-Canvas (ressourcenschonend, ~30 FPS, pausiert im Hintergrund) -
  var cv = el("hangar-canvas");
  var cx = cv.getContext("2d");
  for (var si = 0; si < 110; si++) {
    zustand.sterne.push({ x: hash("sx" + si), y: hash("sy" + si), z: 0.25 + hash("sz" + si) * 0.75 });
  }

  function hangarElemente(board, W, H) {
    var gruppen = datenGruppieren(board);
    if (zustand.filterProjekt) {
      gruppen = gruppen.filter(function (g) { return g.name === zustand.filterProjekt; });
    }
    var liste = [];
    var nIss = 0, nWt = 0, nPr = 0;
    gruppen.forEach(function (g) {
      var hFarbe = farbe(g.thema ? g.thema.master : "");
      var warnung = g.thema && String(g.thema.status || "").toLowerCase().indexOf("wart") >= 0;
      g.issues.slice(0, 8).forEach(function (is) {
        liste.push({ art: "issue", idx: nIss++, projekt: g.name, titel: "#" + is.nummer + " " + is.titel,
          unter: "Auftrag", farbe: "#f5a64a", warn: false, thema: g.thema, issue: is });
      });
      g.worktrees.forEach(function (w) {
        liste.push({ art: "shuttle", idx: nWt++, projekt: g.name, titel: w.name,
          unter: w.branch || "detached", farbe: hFarbe, warn: warnung, thema: g.thema, worktree: w });
      });
      g.prs.forEach(function (p) {
        liste.push({ art: "pr", idx: nPr++, projekt: g.name, titel: "PR #" + p.nummer,
          unter: p.titel, farbe: p.entwurf ? "#f0b429" : "#3fb950", warn: !!p.entwurf, thema: g.thema, pr: p });
      });
    });
    liste.forEach(function (o) {
      if (o.art === "issue") {
        o.x = W * 0.12 + (o.idx % 2) * 34;
        o.y = H * 0.22 + ((o.idx / Math.max(nIss, 1)) * H * 0.52);
      } else if (o.art === "shuttle") {
        var frac = (o.idx + 0.5) / Math.max(nWt, 1);
        o.x = W * (0.34 + (hash(o.titel) * 0.28));
        o.y = H * (0.18 + frac * 0.58);
      } else {
        var pFrac = (o.idx + 0.5) / Math.max(nPr, 1);
        o.x = W * 0.74;
        o.y = H * (0.24 + pFrac * 0.46);
      }
    });
    return liste;
  }

  var letzterFrame = 0;
  function hangarZeichnen(ts) {
    requestAnimationFrame(hangarZeichnen);
    if (document.hidden || zustand.ansicht !== "hangar") { return; }
    if (ts - letzterFrame < 33) { return; }
    letzterFrame = ts;

    var rect = cv.getBoundingClientRect();
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var W = Math.max(1, Math.round(rect.width));
    var H = Math.max(1, Math.round(rect.height));
    if (cv.width !== W * dpr || cv.height !== H * dpr) {
      cv.width = W * dpr;
      cv.height = H * dpr;
    }
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cx.clearRect(0, 0, W, H);

    // 1. Tiefer Orbit + Sterne
    var t = ts * 0.001;
    zustand.sterne.forEach(function (s) {
      var sx = ((s.x * W + t * 4 * s.z) % W);
      var sy = s.y * H * 0.85;
      cx.fillStyle = "rgba(210,228,255," + (0.25 + 0.55 * s.z) + ")";
      cx.fillRect(sx, sy, 1.5 * s.z, 1.5 * s.z);
    });

    // 2. Planet-Horizont unten im Orbit (2.5D-Tiefe)
    var pGrad = cx.createRadialGradient(W * 0.52, H * 1.42, H * 0.35, W * 0.52, H * 1.42, H * 0.92);
    pGrad.addColorStop(0, "rgba(42,102,190,0.42)");
    pGrad.addColorStop(0.55, "rgba(20,56,120,0.20)");
    pGrad.addColorStop(1, "rgba(6,9,18,0)");
    cx.fillStyle = pGrad;
    cx.beginPath();
    cx.arc(W * 0.52, H * 1.42, H * 0.92, Math.PI, Math.PI * 2);
    cx.fill();
    cx.strokeStyle = "rgba(92,200,255,0.28)";
    cx.lineWidth = 1.5;
    cx.beginPath();
    cx.arc(W * 0.52, H * 1.42, H * 0.66, Math.PI * 1.12, Math.PI * 1.88);
    cx.stroke();

    // 3. Zonen-Beschriftung (Startrampe -> Orbit -> Mutterschiff/Schild)
    cx.font = "600 10px Segoe UI, sans-serif";
    cx.fillStyle = "rgba(140,155,184,0.65)";
    cx.fillText("STARTRAMPE · AUFTRÄGE", 18, H - 14);
    cx.fillText("ORBIT · SHUTTLES IM FLUG", W * 0.38, H - 14);
    cx.fillText("SCHUTZSCHILD · MAIN", W * 0.77, H - 14);

    // 4. Mutterschiff (Enterprise-Silhouette rechts) + animierter Schutzschild-Ring
    var mx = W * 0.87, my = H * 0.48, schildR = Math.min(W, H) * 0.13;
    var puls = 0.45 + 0.25 * Math.sin(t * 2.2);
    cx.strokeStyle = "rgba(92,200,255," + puls.toFixed(2) + ")";
    cx.lineWidth = 2;
    cx.beginPath();
    cx.arc(mx, my, schildR, 0, Math.PI * 2);
    cx.stroke();
    cx.fillStyle = "rgba(92,200,255,0.06)";
    cx.fill();
    // Untertassensektion
    cx.fillStyle = "#c8d6f0";
    cx.beginPath();
    cx.ellipse(mx, my - 4, 24, 10, 0, 0, Math.PI * 2);
    cx.fill();
    cx.fillStyle = "#5cc8ff";
    cx.fillRect(mx - 14, my + 8, 28, 3);
    cx.fillStyle = "#eaf0ff";
    cx.font = "700 11px Segoe UI, sans-serif";
    cx.fillText("MAIN", mx - 15, my + 24);

    // 5. Shuttles, Routen (Baum-Pfade) & Issues
    var board = zustand.board;
    if (!board) { return; }
    var objekte = hangarElemente(board, W, H);
    zustand.treffer = [];
    var startX = W * 0.08, startY = H * 0.5;

    objekte.forEach(function (o) {
      var schweif = Math.sin(t * 1.8 + o.idx) * 4;
      var ox = o.x, oy = o.y + schweif;
      o.x = ox; o.y = oy;

      // Flugroute von Startrampe über Shuttle zum Mutterschiff
      cx.strokeStyle = o.farbe + "55";
      cx.lineWidth = o.art === "shuttle" ? 1.6 : 1.0;
      cx.beginPath();
      if (o.art === "shuttle") {
        cx.moveTo(startX, startY);
        cx.quadraticCurveTo((startX + ox) * 0.5, oy, ox, oy);
        cx.stroke();
        cx.setLineDash([4, 5]);
        cx.beginPath();
        cx.moveTo(ox, oy);
        cx.quadraticCurveTo((ox + mx) * 0.5, (oy + my) * 0.5, mx - schildR, my);
        cx.stroke();
        cx.setLineDash([]);
      } else if (o.art === "pr") {
        cx.moveTo(ox, oy);
        cx.lineTo(mx - schildR, my);
        cx.stroke();
      }

      // Shuttle-Form / Missions-Kapsel
      var r = o.art === "shuttle" ? 13 : (o.art === "pr" ? 11 : 8);
      if (o.art === "shuttle") {
        cx.fillStyle = o.farbe;
        cx.beginPath();
        cx.moveTo(ox + 15, oy);
        cx.lineTo(ox - 11, oy - 8);
        cx.lineTo(ox - 7, oy);
        cx.lineTo(ox - 11, oy + 8);
        cx.closePath();
        cx.fill();
        // Status-/Warnlampe
        var lampeOn = o.warn ? (Math.sin(t * 7) > 0) : true;
        cx.fillStyle = o.warn ? (lampeOn ? "#f85149" : "#f0b429") : "#b8ffd0";
        cx.beginPath();
        cx.arc(ox + 3, oy, 2.8, 0, Math.PI * 2);
        cx.fill();
      } else {
        cx.fillStyle = o.farbe;
        cx.beginPath();
        cx.arc(ox, oy, r * 0.65, 0, Math.PI * 2);
        cx.fill();
      }
      // Label
      cx.fillStyle = "#eaf0ff";
      cx.font = "11px Segoe UI, sans-serif";
      var kurz = o.titel.length > 26 ? o.titel.slice(0, 25) + "…" : o.titel;
      cx.fillText(kurz, ox - 14, oy - 13);
      zustand.treffer.push({ x: ox, y: oy, r: r + 8, obj: o });
    });

    // 6. Aktive Beam-Strahlen (Transporter-Effekt)
    zustand.beams = zustand.beams.filter(function (b) { return ts - b.start < 900; });
    zustand.beams.forEach(function (b) {
      var alpha = 1 - (ts - b.start) / 900;
      cx.strokeStyle = "rgba(92,200,255," + alpha.toFixed(2) + ")";
      cx.lineWidth = 3 * alpha + 1;
      cx.beginPath();
      cx.moveTo(W * 0.5, H - 10);
      cx.lineTo(b.tx, b.ty);
      cx.stroke();
      cx.fillStyle = "rgba(180,235,255," + (alpha * 0.6).toFixed(2) + ")";
      cx.beginPath();
      cx.arc(b.tx, b.ty, 18 * (1 - alpha) + 4, 0, Math.PI * 2);
      cx.fill();
    });
  }

  cv.addEventListener("click", function (e) {
    var rect = cv.getBoundingClientRect();
    var x = e.clientX - rect.left, y = e.clientY - rect.top;
    for (var i = zustand.treffer.length - 1; i >= 0; i--) {
      var h = zustand.treffer[i];
      if (Math.hypot(h.x - x, h.y - y) <= h.r) {
        shuttleWaehlen(h.obj);
        return;
      }
    }
  });

  // --- Orbi-Bordcomputer (mit Zeitstempeln & Sprachmodus) ---------------------------------------
  var WEG_TEXT = { lokal: "lokal", planer: "Planer", bestaetigung: "Bestätigung", sperre: "Datenschutz", llm: "Sprachmodell" };
  function blase(text, wer, info) {
    var b = knoten("div", undefined, el("orbi-liste"), "blase " + wer);
    var kopf = knoten("div", undefined, b, "blase-kopf");
    knoten("span", wer === "ich" ? "Du" : "Orbi", kopf);
    knoten("span", uhrzeitJetzt(), kopf);
    knoten("div", text, b);
    if (info) { knoten("div", info, b, "blase-weg"); }
    el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
    return b;
  }
  function vorlesenFallsAktiv(text) {
    if (!zustand.vorlesen || !("speechSynthesis" in window)) { return; }
    try {
      window.speechSynthesis.cancel();
      var u = new SpeechSynthesisUtterance(String(text || "").slice(0, 600));
      u.lang = "de-DE";
      window.speechSynthesis.speak(u);
    } catch (e) {}
  }
  function orbiSenden(text) {
    var sauber = String(text || "").trim();
    if (!sauber) { return; }
    blase(sauber, "ich");
    var warte = blase("…", "orbi");
    fetch("/api/orbi/frage", {
      method: "POST",
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
      body: JSON.stringify({ text: sauber })
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (warte.parentNode) { warte.parentNode.removeChild(warte); }
        if (!x.ok) { blase("Fehler: " + (x.d.fehler || "unbekannt"), "orbi"); return; }
        var antwort = x.d.antwort || "(keine Antwort)";
        var weg = "Weg: " + (WEG_TEXT[x.d.weg] || x.d.weg || "?");
        blase(antwort, "orbi", weg);
        vorlesenFallsAktiv(antwort);
        if (!el("orbi-log").classList.contains("hidden")) { logLaden(); }
      })
      .catch(function (err) { warte.textContent = "Fehler: " + err.message; });
  }
  function logLaden() {
    fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var log = el("orbi-log");
        leeren(log);
        (d.traces || []).slice().reverse().forEach(function (t) {
          var z = knoten("div", undefined, log, "trace");
          knoten("b", String(t.zeit || "").slice(11, 16) + " ", z);
          z.appendChild(document.createTextNode([t.quelle, t.ergebnis, t.erkanntes_werkzeug || ""].filter(Boolean).join(" · ")));
        });
        if (!(d.traces || []).length) { knoten("div", "Noch keine Einträge.", log); }
      })
      .catch(function () {});
  }

  // Sprachmodus (Web Speech API)
  var erkenner = null, hoertZu = false;
  function spracheUmschalten() {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      el("orbi-sprache-status").textContent = "Spracheingabe in diesem Browser nicht verfügbar (Edge/Chrome nutzen).";
      return;
    }
    if (hoertZu && erkenner) {
      erkenner.stop();
      return;
    }
    erkenner = new SR();
    erkenner.lang = "de-DE";
    erkenner.interimResults = false;
    erkenner.maxAlternatives = 1;
    hoertZu = true;
    el("kopf-sprache").classList.add("sprache-an");
    el("orbi-mikro").classList.add("sprache-an");
    el("orbi-sprache-status").textContent = "🎙️ Hört zu … sprich jetzt.";
    erkenner.onresult = function (ev) {
      var gesagt = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : "";
      if (gesagt) {
        el("orbi-sprache-status").textContent = "Erkannt: " + gesagt;
        orbiSenden(gesagt);
      }
    };
    erkenner.onerror = function (ev) {
      el("orbi-sprache-status").textContent = "Mikrofon-Hinweis: " + (ev.error || "abgebrochen");
    };
    erkenner.onend = function () {
      hoertZu = false;
      el("kopf-sprache").classList.remove("sprache-an");
      el("orbi-mikro").classList.remove("sprache-an");
    };
    try { erkenner.start(); } catch (e) { hoertZu = false; }
  }

  // --- Gesamt-Rendering & Datenabruf ------------------------------------------------------------
  function allesRendern() {
    var b = zustand.board;
    if (!b) { return; }
    kontingenteZeichnen(b.kontingente || []);
    reposZeichnen(b.repos || []);
    baumZeichnen(b);
    kanbanZeichnen(b);
    var statusTxt = (b.themen || []).length + " Projekte · " + (b.worktrees || []).length + " Shuttles · " +
      (b.prs || []).length + " PRs · " + (b.issues || []).length + " Aufträge";
    if (b.gh_laedt) { statusTxt += " · GitHub lädt nach …"; }
    if (b.fehler && b.fehler.length) { statusTxt += " · Hinweis: " + b.fehler.join(", "); }
    el("hangar-status").textContent = statusTxt;
  }

  function laden() {
    if (!token()) { el("anmelden").classList.remove("hidden"); return; }
    fetch("/api/board", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) {
        if (r.status === 401) { el("anmelden").classList.remove("hidden"); throw new Error("401"); }
        return r.json();
      })
      .then(function (d) {
        zustand.board = d;
        allesRendern();
        if (d.gh_laedt) { setTimeout(laden, 3000); }
      })
      .catch(function (err) {
        el("hangar-status").textContent = "Laden fehlgeschlagen (" + err.message + ")";
      });
  }

  var gesehenHinweise = {};
  function hinweiseLaden() {
    if (!token()) { return; }
    fetch("/api/orbi/hinweise", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : { hinweise: [] }; })
      .then(function (d) {
        (d.hinweise || []).slice().reverse().forEach(function (h) {
          if (gesehenHinweise[h.kennung]) { return; }
          gesehenHinweise[h.kennung] = true;
          var b = blase(h.text, "orbi hinweis", "Hinweis · " + h.art);
          if (h.link) {
            var a = knoten("a", "auf GitHub öffnen ↗", b);
            a.href = h.link; a.target = "_blank"; a.rel = "noopener";
          }
        });
      })
      .catch(function () {});
  }

  // --- Ereignisse binden ------------------------------------------------------------------------
  el("ansicht-hangar").addEventListener("click", function () {
    zustand.ansicht = "hangar";
    el("hangar-ansicht").classList.remove("hidden");
    el("kanban-ansicht").classList.add("hidden");
    el("ansicht-hangar").classList.add("aktiv");
    el("ansicht-kanban").classList.remove("aktiv");
  });
  el("ansicht-kanban").addEventListener("click", function () {
    zustand.ansicht = "kanban";
    el("hangar-ansicht").classList.add("hidden");
    el("kanban-ansicht").classList.remove("hidden");
    el("ansicht-kanban").classList.add("aktiv");
    el("ansicht-hangar").classList.remove("aktiv");
  });
  el("erledigte-toggle").addEventListener("click", function () {
    zustand.zeigeErledigte = !zustand.zeigeErledigte;
    el("kb-spalte-main").classList.toggle("hidden", !zustand.zeigeErledigte);
    el("erledigte-toggle").textContent = zustand.zeigeErledigte ? "👁️ Erledigte" : "🙈 Erledigte";
  });
  el("sprache-vorlesen").addEventListener("click", function () {
    zustand.vorlesen = !zustand.vorlesen;
    el("sprache-vorlesen").textContent = zustand.vorlesen ? "🔊 An" : "🔊 Aus";
    el("sprache-vorlesen").classList.toggle("aktiv", zustand.vorlesen);
  });
  el("kopf-sprache").addEventListener("click", spracheUmschalten);
  el("orbi-mikro").addEventListener("click", spracheUmschalten);
  el("insp-zu").addEventListener("click", function () { el("inspektor").classList.add("hidden"); zustand.gewaehlt = null; });
  Array.prototype.forEach.call(document.querySelectorAll(".beam-vorlage"), function (btn) {
    btn.addEventListener("click", function () {
      var v = btn.getAttribute("data-vorlage");
      if (VORLAGEN[v]) { beamStarten(zustand.gewaehlt, VORLAGEN[v]); }
    });
  });
  el("beam-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var txt = el("beam-text").value.trim();
    if (!txt) { return; }
    el("beam-text").value = "";
    beamStarten(zustand.gewaehlt, txt);
  });
  el("orbi-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var txt = el("orbi-text").value.trim();
    if (!txt) { return; }
    el("orbi-text").value = "";
    orbiSenden(txt);
  });
  el("reiter-chat").addEventListener("click", function () {
    el("orbi-liste").classList.remove("hidden"); el("orbi-log").classList.add("hidden");
    el("reiter-chat").classList.add("an"); el("reiter-log").classList.remove("an");
  });
  el("reiter-log").addEventListener("click", function () {
    el("orbi-liste").classList.add("hidden"); el("orbi-log").classList.remove("hidden");
    el("reiter-log").classList.add("an"); el("reiter-chat").classList.remove("an");
    logLaden();
  });
  el("token-ok").addEventListener("click", function () {
    try { sessionStorage.setItem(TOKEN_KEY, el("token").value.trim()); } catch (e) {}
    el("anmelden").classList.add("hidden");
    laden();
    hinweiseLaden();
  });

  function uhrAktualisieren() { el("orbi-uhr").textContent = uhrzeitJetzt(); }
  uhrAktualisieren();
  setInterval(uhrAktualisieren, 15000);
  blase("OrbitDesk Hangar bereit. Wähle einen Sektor im Baum oder sprich direkt über 🎙️ mit mir.", "orbi");
  ticketAusHashEinloesen(function () {
    laden();
    hinweiseLaden();
  });
  setInterval(laden, 30000);
  setInterval(hinweiseLaden, 60000);
  requestAnimationFrame(hangarZeichnen);
})();
"""
