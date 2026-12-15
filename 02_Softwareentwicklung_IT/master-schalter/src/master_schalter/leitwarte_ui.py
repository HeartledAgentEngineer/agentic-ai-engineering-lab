"""Web-Leitwarte: 3D-Kosmos aus Themen, Worktrees, PRs und Issues (Epic #383, Schritt W2 / Issue #402).

`/leitwarte` liefert das HTML-Gerüst, `/leitwarte.js` das Skript (CSP `script-src 'self'`, keine
Inline-Skripte, kein CDN). Daten kommen aus `/api/board` (Bearer-Token aus dem `sessionStorage`,
derselbe Schlüssel wie die Mobile-Ansicht). Alle Texte werden per `textContent` gesetzt, Links nur
mit `https://github.com/`-Adressen (prüft schon `leitwarte_daten`).

Darstellung: eigene Canvas-3D-Projektion. Themen und Projekte sind Planeten (Farbe = Master-Harness),
Worktrees und PRs ihre Monde, offene Issues ein Asteroidengürtel. Ziehen dreht, Mausrad zoomt,
Klick fliegt zum Objekt und zeigt Details samt Harness-Wechseln des Themas.
"""
from __future__ import annotations


def render_html() -> str:
    """Seite mit Namen „OrbitDesk <Version>“ (Sebastian 14.12.: die Weboberfläche heißt wie das Programm)."""
    from . import __version__
    return _SEITE.replace("__VERSION__", __version__)


_SEITE = """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>OrbitDesk __VERSION__</title>
  <style>
    :root { --bg:#05070d; --panel:rgba(18,22,34,.86); --line:#2a3148; --text:#e8ecf6; --muted:#8d96ad;
            --claude:#e8875b; --codex:#3fb950; --agy:#58a6ff; --hermes:#b083f0; --andere:#8b949e; }
    * { box-sizing:border-box; }
    html, body { margin:0; height:100%; background:var(--bg); color:var(--text);
                 font-family:"Segoe UI", system-ui, sans-serif; overflow:hidden; }
    #kosmos { position:fixed; inset:0; width:100%; height:100%; cursor:grab; }
    #kosmos.zieht { cursor:grabbing; }
    .glas { position:fixed; background:var(--panel); border:1px solid var(--line); border-radius:14px;
            backdrop-filter:blur(8px); }
    #kopf { top:14px; left:14px; padding:10px 14px; display:flex; gap:14px; align-items:center; }
    #kopf h1 { margin:0; font-size:1rem; letter-spacing:.04em; }
    #kopf .zahl { font-size:.82rem; color:var(--muted); }
    #legende { bottom:64px; right:14px; padding:8px 12px; font-size:.78rem; display:flex; gap:10px; }
    .punkt { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px; }
    #details { top:14px; right:14px; width:340px; max-height:calc(100% - 140px); overflow:auto; padding:14px; }
    #details h2 { margin:0 0 6px; font-size:1rem; }
    #details .unter { color:var(--muted); font-size:.82rem; margin-bottom:10px; }
    #details h3 { margin:12px 0 4px; font-size:.8rem; color:var(--muted); text-transform:uppercase; }
    #details ul { margin:0; padding-left:16px; font-size:.85rem; }
    #details li { margin:3px 0; }
    #details a { color:#79c0ff; }
    #zeitachse { left:14px; right:14px; bottom:14px; padding:8px 12px; display:flex; gap:8px;
                 overflow-x:auto; font-size:.78rem; white-space:nowrap; }
    .wechsel { padding:4px 8px; border-radius:8px; background:rgba(255,255,255,.06); }
    #hinweis { top:70px; left:14px; padding:8px 12px; font-size:.78rem; color:var(--muted); }
    #fehler { color:#f85149; }
    #anmelden { inset:0; margin:auto; width:340px; height:190px; padding:18px; }
    #anmelden input { width:100%; padding:9px; margin:10px 0; border-radius:8px; border:1px solid var(--line);
                      background:#0d1120; color:var(--text); }
    button { padding:8px 12px; border-radius:8px; border:1px solid var(--line); background:#1b2338;
             color:var(--text); cursor:pointer; font:inherit; }
    .hidden { display:none !important; }
    #orbi { left:14px; top:110px; bottom:70px; width:360px; display:flex; flex-direction:column; padding:10px; }
    #orbi .reiter { display:flex; gap:6px; margin-bottom:8px; }
    #orbi .reiter button.an { background:#2b3a63; }
    #orbi-liste, #orbi-log { flex:1; overflow:auto; font-size:.86rem; display:flex; flex-direction:column; gap:6px; }
    .blase { padding:7px 10px; border-radius:10px; max-width:92%; white-space:pre-wrap; }
    .blase.ich { align-self:flex-end; background:#1f3a66; }
    .blase.orbi { align-self:flex-start; background:rgba(255,255,255,.07); }
    .blase.hinweis { border-left:3px solid #f5b942; }
    .blase a { display:block; margin-top:4px; color:#8ecbff; }
    .weg { font-size:.72rem; color:var(--muted); margin-top:3px; }
    .trace { font-size:.74rem; color:var(--muted); border-bottom:1px solid var(--line); padding:3px 0; }
    .trace b { color:var(--text); font-weight:600; }
    #orbi form { display:flex; gap:6px; margin-top:8px; }
    #orbi-text { flex:1; padding:8px; border-radius:8px; border:1px solid var(--line); background:#0d1120;
                 color:var(--text); font:inherit; }
    @media (max-width: 1000px) { #details { width:min(340px, 92vw); } #orbi { width:min(360px, 92vw); } }
  </style>
</head>
<body>
  <canvas id="kosmos" aria-label="3D-Kosmos der Projekte"></canvas>
  <div id="kopf" class="glas">
    <h1>🪐 OrbitDesk __VERSION__</h1>
    <span id="zaehler" class="zahl">lädt …</span>
    <button id="uebersicht" type="button">Übersicht</button>
    <button id="orbi-knopf" type="button">💬 Orbi</button>
  </div>
  <div id="legende" class="glas">
    <span><span class="punkt" style="background:var(--claude)"></span>Claude Code</span>
    <span><span class="punkt" style="background:var(--codex)"></span>Codex</span>
    <span><span class="punkt" style="background:var(--agy)"></span>Antigravity</span>
    <span><span class="punkt" style="background:var(--hermes)"></span>Hermes</span>
  </div>
  <div id="hinweis" class="glas">Ziehen dreht · Mausrad zoomt · Klick fliegt hin <span id="fehler"></span></div>
  <aside id="details" class="glas hidden"></aside>
  <section id="orbi" class="glas hidden" aria-label="Orbi-Chat">
    <div class="reiter">
      <button id="reiter-chat" type="button" class="an">Chat</button>
      <button id="reiter-log" type="button">Log (Weg &amp; Werkzeuge)</button>
    </div>
    <div id="orbi-liste"></div>
    <div id="orbi-log" class="hidden"></div>
    <form id="orbi-form">
      <input id="orbi-text" autocomplete="off" maxlength="2000" placeholder="Orbi fragen oder beauftragen …">
      <button type="submit">Senden</button>
    </form>
  </section>
  <div id="zeitachse" class="glas"></div>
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
  var FARBE = { claude: "#e8875b", codex: "#3fb950", agy: "#58a6ff", antigravity: "#58a6ff",
                hermes: "#b083f0" };
  var NAME = { claude: "Claude Code", codex: "Codex", agy: "Antigravity", hermes: "Hermes" };
  var cv = document.getElementById("kosmos");
  var cx = cv.getContext("2d");
  var kam = { yaw: 0.6, pitch: 0.42, dist: 900, ziel: [0, 0, 0], sollZiel: [0, 0, 0], sollDist: 900 };
  var welt = { objekte: [], sterne: [], board: null, gewaehlt: null };
  var ziehen = null, getroffen = [], uhr = 0, letzterTakt = null, schwebtBis = 0;

  function el(id) { return document.getElementById(id); }
  function token() { try { return sessionStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; } }
  function harnessSchluessel(master) {
    // Master-Text wie „Claude (fest)“ oder „Hermes · DeepSeek … · Besitz Claude“: der zuerst genannte Harness zählt.
    var m = String(master || "").toLowerCase(), best = "", pos = 1e9;
    [["claude", "claude"], ["codex", "codex"], ["antigravity", "agy"], ["agy", "agy"], ["hermes", "hermes"]]
      .forEach(function (p) { var i = m.indexOf(p[0]); if (i >= 0 && i < pos) { pos = i; best = p[1]; } });
    return best;
  }
  function farbe(master) { return FARBE[harnessSchluessel(master)] || "#8b949e"; }
  function harness(master) { return String(master || "") || NAME[harnessSchluessel(master)] || "—"; }
  function hash(text) {
    var h = 2166136261; text = String(text);
    for (var i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) / 4294967295;
  }

  // --- Welt aus /api/board bauen --------------------------------------------------------------
  function weltBauen(board) {
    var planeten = {}, liste = [];
    function planet(name, thema) {
      if (!name) { name = "sonstige"; }
      if (!planeten[name]) {
        planeten[name] = { art: "planet", name: name, thema: thema || null, monde: [], winkel: 0, r: 16 };
        liste.push(planeten[name]);
      }
      if (thema && !planeten[name].thema) { planeten[name].thema = thema; }
      return planeten[name];
    }
    (board.themen || []).forEach(function (t) { planet(t.thema, t); });
    (board.worktrees || []).forEach(function (w) {
      if (w.branch === "main" || !w.projekt) { return; }
      planet(passend(w.projekt)).monde.push({ art: "worktree", name: w.name, daten: w });
    });
    (board.prs || []).forEach(function (p) {
      planet(passend(p.projekt)).monde.push({ art: "pr", name: "#" + p.nummer, daten: p });
    });
    function passend(projekt) {
      for (var k in planeten) {
        if (k === projekt || k.indexOf(projekt) === 0 || projekt.indexOf(k) === 0) { return k; }
      }
      return projekt;
    }
    var n = Math.max(liste.length, 1);
    liste.forEach(function (p, i) {
      p.bahn = 260 + 70 * (i % 3);
      p.winkel = (i / n) * Math.PI * 2;
      p.hoehe = (hash(p.name) - 0.5) * 90;
      p.r = 14 + Math.min(p.monde.length, 8) * 2.5;
      p.monde.forEach(function (m, j) {
        m.bahn = p.r + 22 + j * 9;
        m.winkel = hash(m.name) * Math.PI * 2;
        m.neigung = (hash(m.name + "n") - 0.5) * 1.4;
      });
    });
    var issues = (board.issues || []).map(function (is) {
      return { art: "issue", name: "#" + is.nummer, daten: is, bahn: 560 + hash(is.nummer) * 80,
               winkel: hash("w" + is.nummer) * Math.PI * 2, hoehe: (hash("h" + is.nummer) - 0.5) * 50 };
    });
    welt.objekte = liste.concat(issues);
    welt.board = board;
    el("zaehler").textContent = liste.length + " Themen · " + (board.worktrees || []).length + " Worktrees · " +
      (board.prs || []).length + " PRs · " + issues.length + " Issues" +
      (board.sensibel_anzahl ? " · " + board.sensibel_anzahl + " sensibel (ausgeblendet)" : "");
    el("fehler").textContent = (board.fehler || []).length ? " · Quelle fehlt: " + board.fehler.join(", ") : "";
    zeitachseZeigen(board.wechsel || []);
    if (welt.gewaehlt) { detailsZeigen(welt.gewaehlt); }
  }

  // --- 3D-Projektion ----------------------------------------------------------------------------
  function projizieren(x, y, z) {
    x -= kam.ziel[0]; y -= kam.ziel[1]; z -= kam.ziel[2];
    var cy = Math.cos(kam.yaw), sy = Math.sin(kam.yaw), cp = Math.cos(kam.pitch), sp = Math.sin(kam.pitch);
    var x1 = cy * x - sy * z, z1 = sy * x + cy * z;
    var y1 = cp * y - sp * z1, z2 = sp * y + cp * z1 + kam.dist;
    if (z2 < 20) { return null; }
    var f = Math.min(cv.width, cv.height) * 0.9 / z2;
    return { x: cv.width / 2 + x1 * f, y: cv.height / 2 + y1 * f, s: f, z: z2 };
  }
  function position(o, t) {
    if (o.art === "planet") {
      var w = o.winkel + t * 0.00004 * (300 / o.bahn);
      o.pos = [Math.cos(w) * o.bahn, o.hoehe, Math.sin(w) * o.bahn];
    } else if (o.art === "issue") {
      var wi = o.winkel + t * 0.00001;
      o.pos = [Math.cos(wi) * o.bahn, o.hoehe, Math.sin(wi) * o.bahn];
    }
    return o.pos;
  }

  function zeichnen(jetzt) {
    var dpr = window.devicePixelRatio || 1;
    // Eigene Uhr: steht still, solange die Maus über dem Kosmos ruht oder gezogen wird (Klicken trifft dann).
    var ruhig = ziehen || Date.now() < schwebtBis;
    if (letzterTakt !== null && !ruhig) { uhr += Math.min(jetzt - letzterTakt, 100); }
    letzterTakt = jetzt;
    var t = uhr;
    if (welt.gewaehlt && welt.gewaehlt.pos) { kam.sollZiel = welt.gewaehlt.pos.slice(); }
    if (cv.width !== innerWidth * dpr) { cv.width = innerWidth * dpr; cv.height = innerHeight * dpr; }
    for (var i = 0; i < 3; i++) { kam.ziel[i] += (kam.sollZiel[i] - kam.ziel[i]) * 0.06; }
    kam.dist += (kam.sollDist - kam.dist) * 0.06;
    if (!ruhig) { kam.yaw += 0.0006; }
    cx.fillStyle = "#05070d"; cx.fillRect(0, 0, cv.width, cv.height);
    welt.sterne.forEach(function (s) {
      var p = projizieren(s[0], s[1], s[2]);
      if (p) { cx.fillStyle = "rgba(255,255,255," + s[3] + ")"; cx.fillRect(p.x, p.y, 1.4 * dpr, 1.4 * dpr); }
    });
    var sonne = projizieren(0, 0, 0);
    if (sonne) {
      var g = cx.createRadialGradient(sonne.x, sonne.y, 0, sonne.x, sonne.y, 60 * sonne.s);
      g.addColorStop(0, "rgba(255,214,140,.95)"); g.addColorStop(1, "rgba(255,170,60,0)");
      cx.fillStyle = g; cx.beginPath(); cx.arc(sonne.x, sonne.y, 60 * sonne.s, 0, 7); cx.fill();
    }
    var zeichenListe = [];
    getroffen = [];
    welt.objekte.forEach(function (o) {
      var p = position(o, t);
      if (o.art === "planet") {
        bahnZeichnen(o.bahn, o.hoehe, "rgba(120,140,190,.10)");
        var pp = projizieren(p[0], p[1], p[2]);
        if (pp) { zeichenListe.push({ o: o, p: pp }); }
        o.monde.forEach(function (m) {
          var w = m.winkel + t * 0.0004 * (40 / m.bahn);
          var mx = p[0] + Math.cos(w) * m.bahn, mz = p[2] + Math.sin(w) * m.bahn;
          var my = p[1] + Math.sin(w) * m.bahn * m.neigung * 0.5;
          m.pos = [mx, my, mz];
          var mp = projizieren(mx, my, mz);
          if (mp) { zeichenListe.push({ o: m, p: mp, eltern: o }); }
        });
      } else {
        var ip = projizieren(p[0], p[1], p[2]);
        if (ip) { zeichenListe.push({ o: o, p: ip }); }
      }
    });
    zeichenListe.sort(function (a, b) { return b.p.z - a.p.z; });
    zeichenListe.forEach(objektZeichnen);
    requestAnimationFrame(zeichnen);
  }

  function bahnZeichnen(r, h, stil) {
    cx.strokeStyle = stil; cx.lineWidth = 1; cx.beginPath();
    for (var i = 0; i <= 64; i++) {
      var w = i / 64 * Math.PI * 2, p = projizieren(Math.cos(w) * r, h, Math.sin(w) * r);
      if (!p) { continue; }
      if (i === 0) { cx.moveTo(p.x, p.y); } else { cx.lineTo(p.x, p.y); }
    }
    cx.stroke();
  }

  function objektZeichnen(e) {
    var o = e.o, p = e.p, dpr = window.devicePixelRatio || 1, r;
    var gewaehlt = welt.gewaehlt === o;
    if (o.art === "planet") {
      var master = o.thema ? o.thema.master : "";
      r = o.r * p.s;
      var g = cx.createRadialGradient(p.x - r * 0.35, p.y - r * 0.35, r * 0.1, p.x, p.y, r);
      g.addColorStop(0, "#ffffff"); g.addColorStop(0.25, farbe(master)); g.addColorStop(1, "#0b0f1a");
      cx.fillStyle = g; cx.beginPath(); cx.arc(p.x, p.y, r, 0, 7); cx.fill();
      var aktiv = o.thema && /aktiv|läuft|arbeitet/i.test(String(o.thema.aktivitaet || ""));
      if (aktiv) {
        cx.strokeStyle = farbe(master); cx.globalAlpha = 0.35 + 0.35 * Math.sin(performance.now() / 300);
        cx.lineWidth = 2 * dpr; cx.beginPath(); cx.arc(p.x, p.y, r * 1.5, 0, 7); cx.stroke(); cx.globalAlpha = 1;
      }
      cx.fillStyle = "#e8ecf6"; cx.font = Math.round(12 * dpr) + "px Segoe UI";
      cx.fillText(o.name, p.x + r + 4, p.y + 4);
    } else if (o.art === "worktree") {
      r = Math.max(3, 6 * p.s);
      cx.fillStyle = "#c9d1d9"; cx.fillRect(p.x - r, p.y - r, 2 * r, 2 * r);
    } else if (o.art === "pr") {
      r = Math.max(3.5, 7 * p.s);
      cx.fillStyle = o.daten.entwurf ? "#6e7681" : "#f0b72f";
      cx.beginPath(); cx.moveTo(p.x, p.y - r); cx.lineTo(p.x + r, p.y); cx.lineTo(p.x, p.y + r);
      cx.lineTo(p.x - r, p.y); cx.closePath(); cx.fill();
    } else {
      r = Math.max(2, 4 * p.s);
      cx.fillStyle = "rgba(160,170,200,.75)"; cx.beginPath(); cx.arc(p.x, p.y, r, 0, 7); cx.fill();
    }
    if (gewaehlt) {
      cx.strokeStyle = "#ffffff"; cx.lineWidth = 1.5 * dpr; cx.beginPath();
      cx.arc(p.x, p.y, r + 6 * dpr, 0, 7); cx.stroke();
    }
    getroffen.push({ o: o, x: p.x, y: p.y, r: Math.max(r + 4 * dpr, 12 * dpr), z: p.z });
  }

  // --- Details und Zeitachse --------------------------------------------------------------------
  function knoten(tag, text, eltern) {
    var n = document.createElement(tag);
    if (text !== undefined) { n.textContent = text; }
    if (eltern) { eltern.appendChild(n); }
    return n;
  }
  function link(eltern, text, url) {
    var li = knoten("li", undefined, eltern);
    if (url) { var a = knoten("a", text, li); a.href = url; a.target = "_blank"; a.rel = "noopener"; }
    else { li.textContent = text; }
  }
  function detailsZeigen(o) {
    var d = el("details");
    while (d.firstChild) { d.removeChild(d.firstChild); }
    d.classList.remove("hidden");
    if (o.art === "planet") {
      var th = o.thema || {};
      knoten("h2", o.name, d);
      knoten("div", "Master: " + harness(th.master) + " · " + (th.aktivitaet || "keine Aktivität") +
        (th.auto ? " · Automatik an" : ""), d).className = "unter";
      var wt = o.monde.filter(function (m) { return m.art === "worktree"; });
      var pr = o.monde.filter(function (m) { return m.art === "pr"; });
      knoten("h3", "Worktrees (" + wt.length + ")", d);
      var ul = knoten("ul", undefined, d);
      wt.forEach(function (m) { link(ul, m.name + " · " + m.daten.branch); });
      knoten("h3", "Pull Requests (" + pr.length + ")", d);
      ul = knoten("ul", undefined, d);
      pr.forEach(function (m) { link(ul, "#" + m.daten.nummer + (m.daten.entwurf ? " (Entwurf) " : " ") +
        m.daten.titel, m.daten.url); });
      var wechsel = ((welt.board || {}).wechsel || []).filter(function (w) { return w.thema === o.name; });
      knoten("h3", "Harness-Wechsel (" + wechsel.length + ")", d);
      ul = knoten("ul", undefined, d);
      wechsel.slice(-12).reverse().forEach(function (w) {
        link(ul, zeit(w.zeit) + " · " + w.entscheidung + (w.grund ? " · " + w.grund : ""));
      });
    } else {
      var dat = o.daten || {};
      knoten("h2", (o.art === "issue" ? "Issue " : o.art === "pr" ? "Pull Request " : "Worktree ") + o.name, d);
      knoten("div", dat.titel || dat.branch || "", d).className = "unter";
      var u = knoten("ul", undefined, d);
      if (dat.branch) { link(u, "Branch: " + dat.branch); }
      if (dat.labels && dat.labels.length) { link(u, "Labels: " + dat.labels.join(", ")); }
      if (dat.aktualisiert) { link(u, "Aktualisiert: " + zeit(dat.aktualisiert)); }
      if (dat.url) { link(u, "Auf GitHub öffnen", dat.url); }
    }
  }
  function zeit(iso) {
    var t = new Date(iso);
    return isNaN(t) ? String(iso || "") : t.toLocaleString("de-DE", { day: "2-digit", month: "2-digit",
      hour: "2-digit", minute: "2-digit" });
  }
  function zeitachseZeigen(wechsel) {
    var z = el("zeitachse");
    while (z.firstChild) { z.removeChild(z.firstChild); }
    knoten("span", "Harness-Wechsel:", z);
    if (!wechsel.length) { knoten("span", "noch keine", z); return; }
    wechsel.slice(-25).reverse().forEach(function (w) {
      knoten("span", zeit(w.zeit) + " · " + w.thema + " · " + w.entscheidung, z).className = "wechsel";
    });
  }

  // --- Bedienung --------------------------------------------------------------------------------
  function waehlen(o) {
    welt.gewaehlt = o;
    if (o && o.pos) { kam.sollZiel = o.pos.slice(); kam.sollDist = o.art === "planet" ? 330 : 200; }
    if (o) { detailsZeigen(o); }
  }
  cv.addEventListener("pointerdown", function (e) {
    ziehen = { x: e.clientX, y: e.clientY, bewegt: 0 }; cv.classList.add("zieht"); cv.setPointerCapture(e.pointerId);
  });
  cv.addEventListener("pointermove", function (e) {
    schwebtBis = Date.now() + 2500;
    if (!ziehen) { return; }
    var dx = e.clientX - ziehen.x, dy = e.clientY - ziehen.y;
    ziehen.bewegt += Math.abs(dx) + Math.abs(dy); ziehen.x = e.clientX; ziehen.y = e.clientY;
    kam.yaw += dx * 0.005; kam.pitch = Math.max(-1.4, Math.min(1.4, kam.pitch + dy * 0.004));
  });
  cv.addEventListener("pointerup", function (e) {
    var klick = ziehen && ziehen.bewegt < 6;
    ziehen = null; cv.classList.remove("zieht");
    if (!klick) { return; }
    var dpr = window.devicePixelRatio || 1, x = e.clientX * dpr, y = e.clientY * dpr, best = null;
    getroffen.forEach(function (h) {
      var d = Math.hypot(h.x - x, h.y - y);
      if (d <= h.r && (!best || h.z < best.z)) { best = h; }
    });
    if (best) { waehlen(best.o); }
  });
  cv.addEventListener("wheel", function (e) {
    e.preventDefault();
    kam.sollDist = Math.max(120, Math.min(2400, kam.sollDist * (e.deltaY > 0 ? 1.12 : 0.89)));
  }, { passive: false });
  el("uebersicht").addEventListener("click", function () {
    welt.gewaehlt = null; kam.sollZiel = [0, 0, 0]; kam.sollDist = 900; el("details").classList.add("hidden");
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { el("uebersicht").click(); } });
  el("token-ok").addEventListener("click", function () {
    try { sessionStorage.setItem(TOKEN_KEY, el("token").value.trim()); } catch (e2) {}
    el("anmelden").classList.add("hidden"); laden();
  });

  function laden() {
    if (!token()) { el("anmelden").classList.remove("hidden"); return; }
    fetch("/api/board", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) {
        if (r.status === 401) { el("anmelden").classList.remove("hidden"); throw new Error("401"); }
        return r.json();
      })
      .then(weltBauen)
      .catch(function (err) { el("fehler").textContent = " · Laden fehlgeschlagen (" + err.message + ")"; });
  }

  for (var i = 0; i < 420; i++) {
    var w = hash("s" + i) * Math.PI * 2, v = (hash("v" + i) - 0.5) * Math.PI, r = 2600 + hash("r" + i) * 1800;
    welt.sterne.push([Math.cos(w) * Math.cos(v) * r, Math.sin(v) * r, Math.sin(w) * Math.cos(v) * r,
                      0.25 + hash("a" + i) * 0.6]);
  }
  // --- Orbi-Seitenchat (W3) ---------------------------------------------------------------------
  var WEG_TEXT = { lokal: "lokal gelesen", planer: "Planer", bestaetigung: "Bestätigung", sperre: "Datenschutz-Sperre",
                   llm: "Sprachmodell" };
  function blase(text, wer, info) {
    var b = knoten("div", text, el("orbi-liste"));
    b.className = "blase " + wer;
    if (info) { knoten("div", info, b).className = "weg"; }
    el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
    return b;
  }
  function wegInfo(d) {
    var teile = ["Weg: " + (WEG_TEXT[d.weg] || d.weg || "?") + (d.intent && d.intent !== "-" ? " (" + d.intent + ")" : "")];
    (d.schritte || []).forEach(function (s) { teile.push("Werkzeug " + s.werkzeug + (s.ergebnis ? ": " + s.ergebnis : "")); });
    return teile.join(" · ");
  }
  function logLaden() {
    fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var log = el("orbi-log");
        while (log.firstChild) { log.removeChild(log.firstChild); }
        (d.traces || []).slice().reverse().forEach(function (t) {
          var z = knoten("div", undefined, log); z.className = "trace";
          knoten("b", zeit(t.zeit) + " ", z);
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
  // --- Proaktive Hinweise (W6, #421): Neues erscheint als Orbi-Blase und als Zähler am Knopf ------------
  var gesehen = {}, ungelesen = 0;
  function zaehler() { el("orbi-knopf").textContent = "💬 Orbi" + (ungelesen ? " (" + ungelesen + ")" : ""); }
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
          if (el("orbi").classList.contains("hidden")) { ungelesen += 1; }
        });
        zaehler();
      })
      .catch(function () {});
  }
  el("orbi-knopf").addEventListener("click", function () {
    ungelesen = 0; zaehler();
    el("orbi").classList.toggle("hidden");
    if (!el("orbi").classList.contains("hidden")) { el("orbi-text").focus(); }
  });
  el("reiter-chat").addEventListener("click", function () { reiter(false); });
  el("reiter-log").addEventListener("click", function () { reiter(true); });
  el("orbi-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var text = el("orbi-text").value.trim();
    if (!text) { return; }
    el("orbi-text").value = "";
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
      })
      .catch(function (err) { warte.textContent = "Fehler: " + err.message; });
  });

  // Knopf „🌐 OrbitDesk Web“ (#440): Einmal-Code aus dem Fragment gegen das Token tauschen, Fragment sofort weg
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
  anmeldungAusCode(function () { el("anmelden").classList.add("hidden"); laden(); hinweiseLaden(); });
  setInterval(laden, 30000);
  setInterval(hinweiseLaden, 60000);
  requestAnimationFrame(zeichnen);
})();
"""
