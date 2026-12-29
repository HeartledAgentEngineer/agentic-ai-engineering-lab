"""#852: Chats als verschiebbare Fenster in der Leitwarte. Teil der Seite aus `leitwarte_ui`, dort eingesetzt.

Die Fenster lesen und senden über dieselben Wege wie der Chat im Projekt (`/api/chat/mitlesen`, `/api/chat/senden`), also
mit denselben Sperren. Es lädt nur, was gerade zu sehen ist.
"""
from __future__ import annotations

CSS = """
    #cf-ebene { position:fixed; inset:0; z-index:24; pointer-events:none; }
    body.fokus #cf-ebene, body.fokus #cf-leiste { display:none; }      /* im großen Projekt warten die Fenster dahinter */
    .cf { position:absolute; display:flex; flex-direction:column; pointer-events:auto; min-width:260px; min-height:200px; border-radius:12px; overflow:hidden;
      background:rgba(5,15,29,.95); border:1px solid var(--rand-weich); box-shadow:0 10px 34px rgba(0,0,0,.5); }
    .cf.vorn { border-color:var(--rand); }
    .cf.klein { display:none; }
    .cf-kopf { display:flex; align-items:center; gap:6px; padding:5px 6px 5px 11px; cursor:move; touch-action:none; user-select:none; border-top:3px solid var(--cf-farbe,#8b97a8); }
    .cf-kopf b { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:.86rem; }
    .cf-lage { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--muted); font-size:.72rem; }
    .cf-kopf button, #cf-leiste button, #cf-leiste select { font:inherit; font-size:.8rem; min-height:36px; min-width:36px; padding:3px 9px; color:var(--text);
      background:rgba(110,205,255,.08); border:1px solid transparent; border-radius:8px; cursor:pointer; }
    .cf-kopf button:hover, .cf-kopf button:focus-visible, #cf-leiste button:hover { border-color:var(--rand); }
    .cf-an { display:flex; align-items:center; gap:8px; padding:0 10px 5px; font-size:.72rem; color:var(--muted); }
    .cf-an select { font:inherit; color:var(--text); background:#0b1c2a; border:1px solid var(--rand-weich); border-radius:7px; min-height:30px; max-width:46%; }
    .cf-an span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .cf-liste { flex:1; min-height:0; overflow:auto; position:relative; padding:9px 10px; background:#04080f; font-size:.82rem; line-height:1.45; overscroll-behavior:contain; }
    .cf form { display:flex; gap:6px; align-items:flex-end; padding:6px 22px 6px 8px; }
    .cf textarea { flex:1; min-width:0; height:44px; resize:none; font:inherit; font-size:16px; line-height:1.3; color:var(--text); background:#04080f;
      border:1px solid var(--rand-weich); border-radius:9px; padding:7px 9px; }
    .cf form button { font:inherit; font-size:.8rem; min-height:44px; padding:0 13px; color:var(--text); background:rgba(110,205,255,.16); border:1px solid var(--rand); border-radius:9px; }
    .cf form button:disabled { opacity:.5; }
    .cf-stand { padding:0 10px 5px; font-size:.72rem; color:var(--muted); } .cf-stand:empty { display:none; } .cf-stand.warn { color:var(--warn); }
    .cf-ecke { position:absolute; right:0; bottom:0; width:26px; height:26px; cursor:nwse-resize; touch-action:none; background:linear-gradient(135deg,transparent 55%,var(--rand) 56%,transparent 64%,transparent 72%,var(--rand) 73%,transparent 81%); }
    #cf-leiste { position:fixed; left:50%; bottom:6px; transform:translateX(-50%); z-index:25; display:flex; gap:5px; align-items:center; max-width:calc(100vw - 16px); overflow-x:auto;
      padding:4px 6px; border-radius:12px; background:rgba(5,15,29,.82); border:1px solid var(--rand-weich); }
    #cf-leiste[hidden] { display:none; }
    #cf-leiste button, #cf-leiste select { white-space:nowrap; flex:none; } #cf-leiste .liegt { border-color:var(--rand-weich); background:rgba(110,205,255,.2); }
    @media (max-width:699px) {      /* am Handy eins zur Zeit, seitlich zu wischen */
      #cf-ebene { display:flex; overflow-x:auto; scroll-snap-type:x mandatory; }
      #cf-ebene:has(.cf:not(.klein)) { pointer-events:auto; background:rgba(2,7,14,.8); }
      .cf { position:relative; flex:0 0 100vw; left:0 !important; top:0 !important; width:100vw !important; height:calc(100% - 54px) !important; border-radius:0; scroll-snap-align:start; }
      .cf-kopf { cursor:default; touch-action:auto; } .cf-ecke { display:none; }
    }
"""

HTML = """  <div id="cf-ebene" aria-label="Chatfenster"></div>
  <div id="cf-leiste" role="toolbar" aria-label="Chatfenster" hidden></div>
"""

JS = r"""
  // --- #852: Chats als Fenster ---------------------------------------------------------------------
  var CF_MAX = 8, cfAlle = [], cfVorn = 24, cfSchmal = window.matchMedia("(max-width:699px)");
  function cfRaster(zahl, breite, hoehe) {      // Anteile der Fläche: zwei links und rechts, drei nebeneinander, mehr als Raster
    var platz = Math.max(1, Math.floor(breite / 300)), spalten = Math.min(platz, zahl <= 3 ? Math.max(2, zahl) : Math.ceil(Math.sqrt(zahl))), zeilen = Math.ceil(zahl / spalten), aus = [];
    for (var i = 0; i < zahl; i++) {
      var zeile = Math.floor(i / spalten), hier = zahl > 1 && zeile === zeilen - 1 ? zahl - zeile * spalten : spalten;      // die letzte Zeile füllt die Breite
      aus.push({ x: (i - zeile * spalten) / hier, y: zeile / zeilen, b: 1 / hier, h: 1 / zeilen });
    }
    return aus;
  }
  function cfPassend(o) {      // bleibt immer ganz im Bild, auch nach dem Drehen
    function zahl(w, sonst) { return typeof w === "number" && isFinite(w) ? w : sonst; }
    var kb = Math.min(1, 260 / window.innerWidth), kh = Math.min(1, 200 / (window.innerHeight - 58));
    var b = Math.min(1, Math.max(kb, zahl(o && o.b, 0.4))), h = Math.min(1, Math.max(kh, zahl(o && o.h, 0.6)));
    return { x: Math.min(1 - b, Math.max(0, zahl(o && o.x, 0.3))), y: Math.min(1 - h, Math.max(0, zahl(o && o.y, 0.2))), b: b, h: h };
  }
  function cfLegen(f) {
    f.ort = cfPassend(f.ort);
    var h = window.innerHeight - 58, s = f.box.style;
    s.left = "calc(" + f.ort.x * 100 + "% + 3px)"; s.width = "calc(" + f.ort.b * 100 + "% - 6px)";
    s.top = Math.round(6 + f.ort.y * h) + "px"; s.height = Math.round(f.ort.h * h - 6) + "px";
  }
  function cfMerken() {      // nur Projekt, Programm und Platz, nie Text
    try { localStorage.setItem("orbitdesk_fenster", JSON.stringify(cfAlle.map(function (f) { return { p: f.projekt, w: f.verlauf.wahl, ort: f.ort, klein: f.klein }; }))); } catch (e) {}
  }
  function cfNachVorn(f) {
    if (cfVorn > 900) { cfAlle.slice().sort(function (a, b) { return a.box.style.zIndex - b.box.style.zIndex; }).forEach(function (g, i) { g.box.style.zIndex = i + 1; }); cfVorn = cfAlle.length; }
    f.box.style.zIndex = ++cfVorn;
    cfAlle.forEach(function (g) { g.box.classList.toggle("vorn", g === f); });
  }
  function cfSichtbar(f) {      // nur was zu sehen ist, lädt
    if (document.hidden || f.klein || fokusProjekt) { return false; }
    if (!cfSchmal.matches) { return true; }
    var r = f.box.getBoundingClientRect(); return r.right > 20 && r.left < window.innerWidth - 20;
  }
  function cfWeg(f) {
    return "/api/chat/mitlesen?verlauf=1&thema=" + encodeURIComponent(f.projekt) + "&harness=" + encodeURIComponent(harnessVon(f.projekt)) + "&filter=" + encodeURIComponent(f.verlauf.wahl);
  }
  async function cfAelter(f) {
    var v = f.verlauf, ab = v.ab;
    if (v.laedt || !v.aelter) { return; }
    v.laedt = true; cfMalen(f);
    try {
      var r = await fetch(cfWeg(f) + "&vor=" + encodeURIComponent(ab), { headers: { Authorization: "Bearer " + token() } }), d = await r.json();
      if (r.ok && v === f.verlauf && v.ab === ab) { v.alt = verlaufErlaubt(v, d.beitraege).concat(v.alt); v.ab = d.ab; v.aelter = !!d.aelter; }
    } catch (e) { /* der Knopf bleibt stehen */ }
    v.laedt = false;
    if (v === f.verlauf) { cfMalen(f); }
  }
  function cfMalen(f, erstes) { verlaufMalen(f.liste, f.verlauf, function () { cfAelter(f); }, erstes); }
  function cfStatus(f, text, warn) { f.stand.textContent = text; f.stand.classList.toggle("warn", !!warn); }
  function cfKnopf(f) { f.los.disabled = f.sendet || !f.ziel || !f.feld.value.trim(); }
  function cfWahlZeigen(f, programme) {
    var marke = programme.join() + "|" + f.verlauf.wahl;
    if (f.wahl.dataset.marke === marke || document.activeElement === f.wahl) { return; }      // nicht unter dem Finger neu bauen
    f.wahl.dataset.marke = marke; leeren(f.wahl);
    [""].concat(programme).forEach(function (h) { knoten("option", h ? NAME[h] || h : "Alle Programme", f.wahl).value = h; });
    f.wahl.value = f.verlauf.wahl; f.wahl.hidden = programme.length < 2;
  }
  function cfZeigen(f, d) {
    var name = NAME[d.harness] || d.harness;
    f.ziel = d.sitzung ? { thema: d.thema, harness: d.harness, sitzung: d.sitzung } : null;
    cfWahlZeigen(f, d.programme || []);
    f.box.style.setProperty("--cf-farbe", farbe(d.harness));
    if (!f.ziel) { f.lage.textContent = d.grund || d.fehler || "Kein Chat gefunden."; f.an.textContent = ""; cfKnopf(f); if (d.marke) { cfUebernehmen(f, d); } else { f.marke = ""; f.verlauf = { alt: [], neu: [], seit: "", ab: "", aelter: false, laedt: false, wahl: f.verlauf.wahl }; leeren(f.liste); } return; }
    if (f.zuletzt && f.zuletzt !== d.sitzung && f.feld.value.trim()) {      // mitten im Schreiben nie still an einen anderen Chat
      f.neu = name; cfStatus(f, "Der Empfänger hat gewechselt. Deine Nachricht ginge jetzt an " + name + ".", true);
    }
    f.zuletzt = d.sitzung;
    f.lage.textContent = name + " · " + (MITLESEN_STATUS[d.status] || "Zustand unbekannt"); f.lage.title = "Zuletzt " + (chatZeit(d.zeit) || "unbekannt");
    f.an.textContent = "Du schreibst an " + name;
    f.feld.placeholder = "Nachricht an " + name + " …"; f.feld.setAttribute("aria-label", "Nachricht an " + name + ", " + f.projekt);
    var a = d.auftrag;
    if (a && a.meldung && !f.neu && !f.sendet && !f.fehler && (!f.gesendet || Date.parse(a.zeit) >= Date.parse(f.gesendet))) { cfStatus(f, a.meldung, a.status === "unklar" || a.status === "wartet_auf_weckung"); }
    cfKnopf(f);
    cfUebernehmen(f, d);
  }
  function cfUebernehmen(f, d) {
    var v = f.verlauf;
    if (d.unveraendert) { return; }
    if (verlaufBereinigen(v, d.marke) && f.marke) { cfMalen(f); }
    if (!d.fort && f.marke && f.liste.scrollHeight - f.liste.scrollTop - f.liste.clientHeight >= 40) { return; }      // liest gerade weiter oben
    v.neu = d.beitraege;
    if (!d.fort) { v.alt = []; v.seit = v.ab = d.ab; v.aelter = d.aelter; }
    var erstes = !f.marke;
    f.marke = d.marke;
    cfMalen(f, erstes);
  }
  function cfStart(f, wahl) {
    var lauf = ++f.lauf;
    f.verlauf = { alt: [], neu: [], seit: "", ab: "", aelter: false, laedt: false, wahl: wahl || "" };
    f.marke = ""; f.ziel = null; f.lage.textContent = "Chat wird geladen …"; leeren(f.liste); cfKnopf(f);
    (async function () {
      while (lauf === f.lauf) {
        var takt = 700;      // unsichtbar: nur nachsehen, ob das Fenster wieder da ist
        if (cfSichtbar(f)) {
          takt = 5000;
          try {
            var r = await fetch(cfWeg(f) + "&marke=" + encodeURIComponent(f.marke) + "&seit=" + encodeURIComponent(f.verlauf.seit), { headers: { Authorization: "Bearer " + token() } }), d = await r.json();
            if (lauf !== f.lauf) { return; }
            if (r.ok) { if (d.status === "rechnet") { takt = f.box.classList.contains("vorn") ? 2000 : 4000; } cfZeigen(f, d); } else { f.lage.textContent = d.fehler || "Chat nicht lesbar."; }
          } catch (e) { if (lauf === f.lauf) { f.lage.textContent = "Verbindung unterbrochen, neuer Versuch …"; } }
        }
        await new Promise(function (weiter) { setTimeout(weiter, takt); });
      }
    })();
  }
  async function cfSenden(f) {
    var text = f.feld.value, ziel = f.ziel, d = null, gut = false, meldung;
    if (f.sendet || !ziel || !text.trim()) { return; }
    if (f.neu) { cfStatus(f, "Empfänger ist jetzt " + f.neu + ". Passt das, sende noch einmal.", true); f.neu = ""; return; }
    f.sendet = true; f.feld.readOnly = true; cfKnopf(f); cfStatus(f, "Wird gesendet …");
    var y = await chatPost(ziel, text); d = y.daten; gut = y.gut; meldung = y.meldung;
    f.sendet = false; f.feld.readOnly = false;
    f.fehler = !gut;
    if (gut) { f.feld.value = f.neu = ""; }
    f.gesendet = (d && d.zeit) ? d.zeit : new Date().toISOString();
    cfStatus(f, meldung, !gut || !!(d && d.status === "wartet_auf_weckung")); cfKnopf(f);
  }
  function cfSchieben(o, dx, dy) {      // nach unten geschoben wird ein hohes Fenster kürzer, statt festzuhängen
    var y = Math.max(0, o.y + dy);
    return { x: o.x + dx, y: y, b: o.b, h: Math.min(o.h, 1 - y) };
  }
  function cfZiehen(f, griff, bewegen) {      // ein Weg für Maus, Finger und Pfeiltasten
    griff.addEventListener("pointerdown", function (ev) {
      if (ev.button || cfSchmal.matches || ev.target.closest("button,select")) { return; }
      var x = ev.clientX, y = ev.clientY, vorher = f.ort, zeiger = ev.pointerId;
      ev.preventDefault();
      try { griff.setPointerCapture(zeiger); } catch (e) {}
      function zug(e) { if (e.pointerId === zeiger) { f.ort = bewegen(vorher, (e.clientX - x) / window.innerWidth, (e.clientY - y) / (window.innerHeight - 58)); cfLegen(f); } }
      function ende(e) {
        if (e.pointerId !== zeiger) { return; }
        ["pointermove", "pointerup", "pointercancel"].forEach(function (n) { griff.removeEventListener(n, n === "pointermove" ? zug : ende); });
        cfMerken();
      }
      griff.addEventListener("pointermove", zug); griff.addEventListener("pointerup", ende); griff.addEventListener("pointercancel", ende);
    });
    griff.addEventListener("keydown", function (ev) {
      var d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key];
      if (!d || ev.target !== griff) { return; }
      ev.preventDefault(); f.ort = bewegen(f.ort, d[0] * 0.03, d[1] * 0.03); cfLegen(f); cfMerken();
    });
  }
  function cfKlein(f, klein) {
    f.klein = klein; f.box.classList.toggle("klein", klein);
    if (!klein) { cfNachVorn(f); if (cfSchmal.matches) { f.box.scrollIntoView({ inline: "start", block: "nearest" }); } }
    cfLeiste(); cfMerken();
  }
  function cfSchliessen(f) {
    ++f.lauf; f.box.remove(); cfAlle = cfAlle.filter(function (g) { return g !== f; });
    cfLeiste(); cfMerken();
  }
  function cfOeffnen(projekt, wahl, ort, klein) {
    var da = cfAlle.filter(function (f) { return projektKey(f.projekt) === projektKey(projekt); })[0];
    if (da) { cfKlein(da, false); return da; }
    if (cfAlle.length >= CF_MAX) { tickerZeigen("Mehr als " + CF_MAX + " Chatfenster gleichzeitig gehen nicht. Schließe zuerst eins."); return null; }
    var f = { projekt: projekt, lauf: 0, klein: false, ort: ort || { x: 0.12 + 0.06 * (cfAlle.length % 6), y: 0.08 + 0.05 * (cfAlle.length % 6), b: 0.42, h: 0.7 }, sendet: false, fehler: false, neu: "", zuletzt: "", gesendet: "" };
    f.box = knoten("section", undefined, el("cf-ebene"), "cf"); f.box.setAttribute("aria-label", "Chat " + projekt);
    var kopf = knoten("header", undefined, f.box, "cf-kopf"); kopf.tabIndex = 0; kopf.setAttribute("role", "group"); kopf.setAttribute("aria-label", "Fenster " + projekt + ", Pfeiltasten verschieben");
    knoten("b", projekt, kopf); f.lage = knoten("span", "", kopf, "cf-lage"); f.lage.setAttribute("role", "status");
    [["⤢", "Projekt groß öffnen, mit Kanban", function () { fokusZeigen(projekt, harnessVon(projekt)); }], ["–", "In die Leiste legen", function () { cfKlein(f, true); }],
      ["×", "Fenster schließen, der Chat läuft weiter", function () {
        if (f.feld.value.trim() && !f.sicher) { f.sicher = true; cfStatus(f, "Dein Text ist noch nicht gesendet. Noch ein Tipp auf × verwirft ihn.", true); return; }
        cfSchliessen(f);
      }]].forEach(function (k) {
      var b = knoten("button", k[0], kopf); b.type = "button"; b.title = k[1]; b.setAttribute("aria-label", k[1]); b.addEventListener("click", k[2]);
    });
    var reihe = knoten("div", undefined, f.box, "cf-an"); f.an = knoten("span", "", reihe);
    f.wahl = knoten("select", undefined, reihe); f.wahl.hidden = true; f.wahl.setAttribute("aria-label", "Programm in " + projekt);
    f.wahl.addEventListener("change", function () { if (f.sendet) { f.wahl.value = f.verlauf.wahl; return; } cfStart(f, f.wahl.value); cfMerken(); f.wahl.blur(); });
    f.liste = knoten("div", undefined, f.box, "cf-liste"); f.liste.tabIndex = 0; f.liste.setAttribute("aria-label", "Verlauf " + projekt);
    f.liste.addEventListener("scroll", function () { if (f.liste.scrollTop < 80 && f.marke) { cfAelter(f); } });
    f.stand = knoten("div", "", f.box, "cf-stand"); f.stand.setAttribute("role", "status");
    var form = knoten("form", undefined, f.box); f.feld = knoten("textarea", undefined, form); f.feld.maxLength = 2000; f.feld.rows = 1; f.feld.title = "Enter sendet, Umschalt+Enter macht eine neue Zeile";
    f.los = knoten("button", "Senden", form); f.los.type = "submit";
    f.feld.addEventListener("input", function () { f.sicher = false; cfKnopf(f); });
    f.feld.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!e.repeat) { cfSenden(f); } } });
    form.addEventListener("submit", function (e) { e.preventDefault(); cfSenden(f); });
    var ecke = knoten("div", undefined, f.box, "cf-ecke"); ecke.setAttribute("aria-hidden", "true");
    cfZiehen(f, kopf, cfSchieben);
    cfZiehen(f, ecke, function (o, dx, dy) { return { x: o.x, y: o.y, b: Math.min(1 - o.x, o.b + dx), h: Math.min(1 - o.y, o.h + dy) }; });
    f.box.addEventListener("pointerdown", function () { cfNachVorn(f); }, true);
    f.box.addEventListener("focusin", function () { if (!f.box.classList.contains("vorn")) { cfNachVorn(f); } });
    cfAlle.push(f); cfLegen(f); cfStart(f, wahl);
    if (klein) { cfKlein(f, true); } else { cfNachVorn(f); cfLeiste(); cfMerken(); }
    return f;
  }
  function cfOrdnen() {
    var offen = cfAlle.filter(function (f) { return !f.klein; }), plaetze = cfRaster(offen.length, window.innerWidth, window.innerHeight);
    offen.forEach(function (f, i) { f.ort = plaetze[i]; cfLegen(f); });
    cfMerken();
  }
  function cfProjekte() {      // Projekte mit laufender Arbeit
    var da = {};
    ((board && board.worktrees) || []).filter(inArbeit).forEach(function (w) { if (w.projekt) { da[projektKey(w.projekt)] = da[projektKey(w.projekt)] || w.projekt; } });
    return Object.keys(da).sort().map(function (k) { return da[k]; });
  }
  function cfAktive() {
    if (!board) { tickerZeigen("Der Stand lädt noch. Versuch es gleich noch einmal."); return; }
    var liste = cfProjekte();
    if (!liste.length) { tickerZeigen("Gerade arbeitet kein Projekt. Über „+ Chat“ öffnest du jedes andere."); cfLeiste(true); return; }
    if (fokusProjekt) { fokusSchliessen(); }
    liste.slice(0, CF_MAX).forEach(function (p) { cfOeffnen(p); });
    if (liste.length > CF_MAX) { tickerZeigen("Gezeigt sind " + CF_MAX + " von " + liste.length + " aktiven Chats."); }
    cfOrdnen();
  }
  function cfLeiste(auf) {
    var box = el("cf-leiste"); leeren(box); box.hidden = !cfAlle.length && !auf;
    if (box.hidden) { return; }
    cfAlle.forEach(function (f) {
      var b = knoten("button", f.projekt, box, f.klein ? "liegt" : ""); b.type = "button"; b.title = f.klein ? "Fenster zurückholen" : "Fenster nach vorn";
      b.addEventListener("click", function () { cfKlein(f, false); });
    });
    var wahl = knoten("select", undefined, box); wahl.setAttribute("aria-label", "Weiteren Chat öffnen"); knoten("option", "+ Chat", wahl).value = "";
    var offen = cfAlle.map(function (f) { return projektKey(f.projekt); });
    ((board && board.themen) || []).map(function (t) { return t.thema; }).concat(cfProjekte()).filter(function (p, i, alle) {
      return p && offen.indexOf(projektKey(p)) < 0 && alle.map(projektKey).indexOf(projektKey(p)) === i;
    }).sort().forEach(function (p) { knoten("option", p, wahl).value = p; });
    wahl.addEventListener("change", function () { if (wahl.value) { cfOeffnen(wahl.value); } });
    [["▦ Raster", "Offene Fenster ordnen", cfOrdnen], ["Ablegen", "Alle Fenster in die Leiste legen", function () { cfAlle.forEach(function (f) { cfKlein(f, true); }); }], ["Alle aktiven", "Alle Projekte mit laufender Arbeit zeigen", cfAktive],
      ["×", "Alle Chatfenster schließen", function () {
        cfAlle.slice().forEach(function (f) { if (f.feld.value.trim()) { cfKlein(f, false); cfStatus(f, "Hier steht noch ein ungesendeter Text.", true); } else { cfSchliessen(f); } });
        if (!cfAlle.length) { cfLeiste(); }
      }]].forEach(function (k) {
      var b = knoten("button", k[0], box); b.type = "button"; b.title = k[1]; b.setAttribute("aria-label", k[1]); b.addEventListener("click", k[2]);
    });
  }
  function cfUngesendet() {      // #852: Auto-Reload nie bei offenem Entwurf oder laufendem Senden
    return cfAlle.some(function (f) { return f.sendet || !!(f.feld && f.feld.value.trim()); });
  }
  function cfHolen() {      // Auswahl und Anordnung vom letzten Mal
    var alt;
    try { alt = JSON.parse(localStorage.getItem("orbitdesk_fenster") || "[]"); } catch (e) { return; }
    if (!Array.isArray(alt) || cfAlle.length) { return; }
    alt.slice(0, CF_MAX).forEach(function (a) { if (a && typeof a.p === "string" && a.p) { cfOeffnen(a.p, typeof a.w === "string" ? a.w : "", a.ort, a.klein === true); } });
  }
  window.addEventListener("resize", function () { cfAlle.forEach(cfLegen); });
  el("cf-knopf").addEventListener("click", cfAktive);
  el("fokus-fenster").addEventListener("click", function () {
    var p = fokusProjekt, entwurf = el("chat-text").value, wahl = verlauf.wahl;
    var f = cfOeffnen(p, wahl);
    if (!f) { return; }
    if (entwurf) {
      if (!f.feld.value) { f.feld.value = entwurf; }
      else if (entwurf.trim()) { f.feld.value += "\n" + entwurf; }
      cfKnopf(f);
    }
    el("chat-text").value = "";
    fokusSchliessen();
  });
"""
