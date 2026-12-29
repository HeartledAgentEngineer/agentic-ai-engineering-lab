  var themenListe = [];
  var TOKEN_KEY = "orbitdesk_mobile_token";
  var FARBE = { claude: "#f0905f", codex: "#46d17a", agy: "#5fb0ff", hermes: "#b98cf5" };
  var NAME = { claude: "Claude Code", codex: "Codex", agy: "Antigravity", hermes: "Hermes" };
  var REIHE = ["claude", "codex", "agy", "hermes"];
  // Sichtbarer Harness-Wechsel (#124): Antrieb runter → Farbwechsel → Antrieb hoch, dazu Ticker
  var UEBERGABE_MS = { runter: 1600, wechsel: 1400, hoch: 1800 };
  var LAUFENDE_ENTSCHEIDUNGEN = { angelegt: 1, kaskade_ausgeloest: 1, gesendet: 1 };
  var masterVorher = {}, uebergaben = {}, wechselLaeuft = {}, tickerUhr = null;
  function uebergabenErkennen(b, jetzt) {
    var limit = {};
    (b.kontingente || []).forEach(function (k) {
      if (String(k.zustand || "").toUpperCase() === "LIMIT") { limit[harnessSchluessel(k.name || k.harness)] = true; }
    });
    var neu = [];
    (b.themen || []).forEach(function (t) {
      var nach = harnessSchluessel(t.master), von = masterVorher[t.thema];
      if (von && nach && von !== nach) {
        uebergaben[t.thema] = { von: von, nach: nach, start: jetzt };
        neu.push("⚡ " + t.thema + ": " + NAME[von] + (limit[von] ? " im Limit – Batterie leer" : " gibt ab") +
          " → Übergabe an " + NAME[nach] + " · neue Energie geladen, Antrieb fährt hoch");
      }
      if (nach) { masterVorher[t.thema] = nach; }
    });
    var letzte = {};
    (b.wechsel || []).forEach(function (w) { if (w.thema) { letzte[w.thema] = w.entscheidung; } });
    var vorher = wechselLaeuft;
    wechselLaeuft = {};
    Object.keys(letzte).forEach(function (th) {
      if (LAUFENDE_ENTSCHEIDUNGEN[letzte[th]]) {
        wechselLaeuft[th] = true;
        if (!vorher[th] && !ersterTicker) { neu.push("⏳ " + th + ": Übergabe läuft (" + letzte[th] + ") – Shuttle wartet auf neue Energie"); }
      }
    });
    ersterTicker = false;
    if (neu.length) { tickerZeigen(neu.join("   ·   ")); }
  }
  var ersterTicker = true;
  function tickerPlatz(t, links, rechts, pult) {
    if (!links || !rechts || !pult || !pult.getBoundingClientRect) { return; }
    var fest = rechts.getBoundingClientRect().left - links.getBoundingClientRect().right < 260;
    t.classList.toggle("fest", fest);
    t.style.bottom = fest ? Math.max(8, Math.round(window.innerHeight - pult.getBoundingClientRect().top) + 40) + "px" : "";      // 40: die Knöpfe über dem Pult
  }
  function tickerZeigen(text) {
    var t = el("ticker"); leeren(t); knoten("span", text, t); t.classList.remove("hidden");
    tickerPlatz(t, el("leiste-links"), el("leiste-rechts"), el("konsole"));
    if (tickerUhr) { clearTimeout(tickerUhr); }
    tickerUhr = setTimeout(function () { t.classList.add("hidden"); leeren(t); }, 16500);
  }
  function mischFarbe(a, b, t) {
    function teile(h) { return [1, 3, 5].map(function (i) { return parseInt(h.substr(i, 2), 16); }); }
    var x = teile(a), y = teile(b);
    return "rgb(" + x.map(function (v, i) { return Math.round(v + (y[i] - v) * t); }).join(",") + ")";
  }
  // Liefert {farbe, antrieb (0..1.4)} für ein Shuttle während einer Übergabe, sonst null
  function uebergabeZustand(projekt, jetzt) {
    var th = themaZu(projekt), name = th ? th.thema : "", u = uebergaben[name];
    if (u) {
      var d = jetzt - u.start, r = UEBERGABE_MS.runter, w = UEBERGABE_MS.wechsel, h = UEBERGABE_MS.hoch;
      if (d < 0 || d > r + w + h) { delete uebergaben[name]; }
      else if (d < r) { return { farbe: farbe(u.von), antrieb: 1 - d / r }; }
      else if (d < r + w) { return { farbe: mischFarbe(farbe(u.von), farbe(u.nach), (d - r) / w), antrieb: 0.05 }; }
      else { return { farbe: farbe(u.nach), antrieb: 1.4 * Math.min(1, (d - r - w) / h) }; }
    }
    if (name && wechselLaeuft[name]) { return { farbe: null, antrieb: 0.25 + 0.6 * Math.abs(Math.sin(jetzt / 260)) }; }
    return null;
  }
  var board = null, filter = "", hervor = null, gelandetReiter = "fertig";      // #855: Aufzuräumen gibt es selten
  var anrufAktiv = false, anrufSpricht = false;

  function el(id) { return document.getElementById(id); }
  function token() { try { return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; } }
  function tokenMerken(wert) { try { localStorage.setItem(TOKEN_KEY, wert); } catch (e) {} try { sessionStorage.setItem(TOKEN_KEY, wert); } catch (e2) {} }
  // #199: Pulthöhe ziehen. #352: unter PULT_KLEIN_AB rastet das Pult auf die Überschriften ein.
  var PULT_KLEIN_AB = 170, pultBreiteZurueck = null;
  // #426: Symbole wie unter Windows. Gezeigt wird, was der Klick bewirkt: Strich, ein Quadrat, zwei versetzte Quadrate.
  function pultVeraendert() {
    var k = el("konsole");
    return k.classList.contains("klein") || !!k.style.height || !!k.style.width || !!k.style.left;
  }
  function pultSymbole() {
    var klein = el("konsole").classList.contains("klein"), zurueck = pultVeraendert();
    function setzen(id, zeichen, name, hilfe) {
      var b = el(id); b.textContent = zeichen; b.setAttribute("aria-label", name); b.title = name + ": " + hilfe;
    }
    setzen("pult-klein", klein ? "□" : "─", klein ? "Vergrößern" : "Minimieren",
      klein ? "Pult wieder öffnen" : "nur die Überschriften zeigen");
    setzen("pult-original", zurueck ? "❐" : "□", zurueck ? "Originalgröße" : "Vergrößern",
      zurueck ? "Höhe, Breite und Platz zurücksetzen" : "Pult bis unter die Kontingente");
  }
  function pultKleinSetzen(an) {
    var k = el("konsole"), knopf = el("pult-klein");
    if (!k || !knopf) { return; }
    k.classList.toggle("klein", an);
    knopf.setAttribute("aria-expanded", String(!an));
    pultSymbole();
    try { if (an) { localStorage.setItem("orbitdesk_pult_klein", "1"); } else { localStorage.removeItem("orbitdesk_pult_klein"); } }
    catch (e) {}
  }
  function pultHoeheSetzen(px, vorher) {
    var k = el("konsole");
    if (!k) { return; }
    if (px < PULT_KLEIN_AB) {
      if (vorher !== undefined) { pultHoeheMerken(vorher); }   // Wiederherstellen führt zur Größe vor dem Zug
      pultKleinSetzen(true); return;
    }
    pultKleinSetzen(false);
    pultHoeheMerken(Math.round(Math.min(window.innerHeight * 0.94, px)) + "px");
  }
  function pultHoeheMerken(wert) {
    el("konsole").style.height = wert;
    try { if (wert) { localStorage.setItem("orbitdesk_pult_hoehe", String(parseInt(wert, 10))); }
          else { localStorage.removeItem("orbitdesk_pult_hoehe"); } } catch (e) {}
    pultSymbole();
  }
  // #858: Abstand von der Mitte, nahe der Mitte rastet das Pult ein. Am Bildschirmrand ist Anschlag:
  // Wer weiter schiebt, macht die äußere Spalte schmaler (Druck), beim Zurückschieben wächst sie wieder.
  var PULT_RAST = 28, PULT_RAND = 8, SPALTE_MIN = 130, pultQuer = 0, pultDruck = 0, pultSpalten = null, pultBasis = 0;
  // versatz: Ist eine Seite eingeklappt, bleibt der andere Rand stehen, die Mitte rückt also mit.
  function pultLage(gewaehlt, breite, fenster, nachgiebig, versatz) {
    var ruht = Math.abs(gewaehlt) < PULT_RAST, px = (ruht ? 0 : gewaehlt) + (versatz || 0);
    if (!px) { return { quer: 0, left: 0, druck: 0 }; }
    var weit = Math.max(0, (fenster - breite) / 2 - PULT_RAND), seite = px < 0 ? -1 : 1;
    var druck = Math.round(Math.max(0, Math.min(nachgiebig, Math.abs(px) - weit)));
    return { quer: ruht ? 0 : Math.round(seite * Math.min(Math.abs(px), weit + druck) - (versatz || 0)), left: Math.round(seite * Math.min(Math.abs(px), weit + druck / 2)), druck: seite * druck };
  }
  function pultGrundbreite() {      // Breite ohne Druck
    var k = el("konsole");
    k.style.maxWidth = "";
    return pultBasis = k.getBoundingClientRect().width;
  }
  function pultQuerZeigen() {
    var k = el("konsole"), ganz = pultGrundbreite(), zu = pultSpalten && pultSpalten.zu ? pultSpalten.zu() : { links: 0, rechts: 0 };
    var breite = Math.round(ganz * (1 - zu.links - zu.rechts)), versatz = ganz * (zu.links - zu.rechts) / 2;
    var lage = pultLage(pultQuer, breite, window.innerWidth, pultSpalten ? pultSpalten.nachgiebig(pultQuer + versatz < 0 ? -1 : 1, breite) : 0, versatz);
    pultDruck = lage.druck;
    if (pultDruck || breite < Math.round(ganz)) { k.style.maxWidth = breite - Math.abs(pultDruck) + "px"; }
    k.style.left = lage.left ? lage.left + "px" : "";
    if (pultSpalten) { pultSpalten.anwenden(); }
    pultSymbole();
    return lage.quer;
  }
  function pultQuerSetzen(px) {
    pultQuer = px; pultQuer = pultQuerZeigen();
    try { if (pultQuer) { localStorage.setItem("orbitdesk_pult_quer", String(pultQuer)); } else { localStorage.removeItem("orbitdesk_pult_quer"); } } catch (e) {}
  }
  (function pultGriffDrahten() {
    var griff = el("pult-griff"), k = el("konsole");
    if (!griff || !k) { return; }
    try {
      var alt = parseInt(localStorage.getItem("orbitdesk_pult_hoehe") || "", 10);
      if (alt > 0) { k.style.height = Math.max(PULT_KLEIN_AB, alt) + "px"; }
      if (localStorage.getItem("orbitdesk_pult_klein") === "1") { pultKleinSetzen(true); }
      pultQuer = parseInt(localStorage.getItem("orbitdesk_pult_quer") || "", 10) || 0;
    } catch (e) {}
    pultQuerZeigen();
    window.addEventListener("resize", pultQuerZeigen);      // gemerkt bleibt der gewählte Platz, gezeigt wird, was passt
    var hoch = false, quer = false, startX = 0, startQuer = 0;
    var zieht = false, startY = 0, startH = 0, vorher = "";
    griff.addEventListener("mousedown", function (ev) {
      zieht = true; hoch = quer = false; startX = ev.clientX; startQuer = pultQuer; startY = ev.clientY; startH = k.getBoundingClientRect().height; vorher = k.style.height;
      ev.preventDefault(); griff.focus();
    });
    window.addEventListener("mousemove", function (ev) {
      if (!zieht) { return; }
      hoch = hoch || Math.abs(ev.clientY - startY) > 6; quer = quer || Math.abs(ev.clientX - startX) > 14;      // ein gerader Zug ändert nur eines
      if (hoch) { pultHoeheSetzen(startH - (ev.clientY - startY), vorher); }
      if (quer) { pultQuerSetzen(startQuer + ev.clientX - startX); }
    });
    window.addEventListener("mouseup", function () { zieht = false; });
    griff.addEventListener("keydown", function (ev) {
      var seite = ev.key === "ArrowRight" ? 40 : ev.key === "ArrowLeft" ? -40 : 0;
      if (seite) { ev.preventDefault(); pultQuerSetzen(pultQuer + seite); return; }
      var schritt = ev.key === "ArrowUp" ? 40 : ev.key === "ArrowDown" ? -40 : 0;
      if (!schritt) { return; }
      ev.preventDefault();
      if (k.classList.contains("klein")) { if (schritt > 0) { pultKleinSetzen(false); } return; }
      pultHoeheSetzen(k.getBoundingClientRect().height + schritt, k.style.height);
    });
    griff.addEventListener("dblclick", function () { pultKleinSetzen(false); pultHoeheMerken(""); pultQuerSetzen(0); });
    el("pult-klein").addEventListener("click", function () { pultKleinSetzen(!k.classList.contains("klein")); });
    el("pult-original").addEventListener("click", function () {
      if (!pultVeraendert()) { pultHoeheSetzen(window.innerHeight - 170); return; }      // Kontingentkarten bleiben frei
      pultKleinSetzen(false); pultHoeheMerken(""); pultQuerSetzen(0);
      if (pultBreiteZurueck) { pultBreiteZurueck(); }
    });
  })();
  // #348: Breite des ganzen Pults. Es steht mittig, deshalb zaehlt der Zug an einem Rand doppelt.
  var PULT_MIN = 640;
  function pultBreiteBegrenzen(px, platz) {
    return Math.round(Math.max(Math.min(PULT_MIN, platz), Math.min(platz, px)));
  }
  (function pultBreiteDrahten() {
    var k = el("konsole"), raender = [[el("pult-rand-links"), -1], [el("pult-rand-rechts"), 1]];
    if (!k || !raender[0][0] || !raender[1][0]) { return; }
    function platz() {
      var stil = getComputedStyle(k.parentElement);
      return k.parentElement.clientWidth - parseFloat(stil.paddingLeft) - parseFloat(stil.paddingRight);
    }
    function melden() {
      var p = platz();
      raender.forEach(function (r) {
        r[0].setAttribute("aria-valuemin", String(Math.round(Math.min(PULT_MIN, p))));
        r[0].setAttribute("aria-valuemax", String(Math.round(p)));
        r[0].setAttribute("aria-valuenow", String(Math.round(k.getBoundingClientRect().width)));
      });
      pultSymbole();
    }
    function setzen(px) {
      var breite = pultBreiteBegrenzen(px, platz());
      k.style.width = breite + "px";
      try { localStorage.setItem("orbitdesk_pult_breite", String(breite)); } catch (e) {}
      pultQuerZeigen(); melden();
    }
    try {
      var alt = parseInt(localStorage.getItem("orbitdesk_pult_breite") || "", 10);
      if (alt > 0) { k.style.width = Math.max(PULT_MIN, alt) + "px"; }   // max-width:100% begrenzt auf kleineren Fenstern
    } catch (e) {}
    pultBreiteZurueck = function () {
      k.style.width = "";
      try { localStorage.removeItem("orbitdesk_pult_breite"); } catch (e) {}
      pultQuerZeigen(); melden();
    };
    raender.forEach(function (r) {
      var griff = r[0], richtung = r[1], startX = null, startB = 0;
      griff.addEventListener("pointerdown", function (ev) {
        if (ev.button) { return; }
        startX = ev.clientX; startB = pultBasis || k.getBoundingClientRect().width;
        try { griff.setPointerCapture(ev.pointerId); } catch (e) {}
        ev.preventDefault(); griff.focus();
      });
      griff.addEventListener("pointermove", function (ev) {
        if (startX !== null) { setzen(startB + (ev.clientX - startX) * 2 * richtung); }
      });
      ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (art) {
        griff.addEventListener(art, function () { startX = null; });
      });
      griff.addEventListener("keydown", function (ev) {
        var schritt = ev.key === "ArrowRight" ? 40 : ev.key === "ArrowLeft" ? -40 : 0;
        if (!schritt) { return; }
        ev.preventDefault(); setzen((pultBasis || k.getBoundingClientRect().width) + schritt * richtung);
      });
      griff.addEventListener("dblclick", pultBreiteZurueck);
    });
    window.addEventListener("resize", melden);
    melden();
  })();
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
  function usd(wert) {
    var z = typeof wert === "number" && isFinite(wert) ? wert : 0;
    return "$" + z.toFixed(2);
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
  // Was der Chat am Shuttle gerade tut (#120): nur Werkzeug-Art, nie Inhalte
  // Symbol + Klartext (#153/#164): Emoji nur, wo es eines gibt; sonst nur der Text.
  var TAETIG_ICON = { suchen: "🔎", schreiben: "⌨", planen: "🗺", testen: "🧪", befehl: "💻",
                      recherche: "🌐", delegieren: "🤝", auswerten: "📥", wartet: "⏸", denkt: "💭", werkzeug: "🛠" };
  function taetigWort(a) {
    if (!a || !a.text) { return ""; }
    var text = a.text.charAt(0).toUpperCase() + a.text.slice(1);
    var symbol = TAETIG_ICON[a.art];
    return symbol ? symbol + " " + text : text;
  }
  function projektKey(name) {
    var key = String(name || "").trim().toLowerCase();
    return key === "personal-ai" || key === "personal_ai_agent" ? "personal-ai-agent" : key;
  }
  function belegung(projekt) {
    var liste = (board && board.belegungen) || {};
    var key = projektKey(projekt);
    return Object.prototype.hasOwnProperty.call(liste,key) ? liste[key] : null;
  }
  // #654: Lädt der Projektstand auf einem ausgelasteten PC langsam, bleiben Farbe und Programm stehen: Die Chats werden jede Sekunde
  // gemessen. Starts und andere Aktionen verlangen weiterhin einen Stand unter 60 Sekunden.
  function anzeigeAlt() { return !!board && board.stand_alter_s > 300; }
  function taetigkeitVon(projekt, worktree, branch) {      // #751: Mit Branch zählt nur Arbeit an genau diesem Shuttle, der Ordner kann schon weiter sein.
    var a = belegung(projekt);
    if (anzeigeAlt()) { return null; }
    if (a) {
      return a.status === "aktiv" && (!worktree || a.worktree === worktree) && (!branch || !a.branch || a.branch === branch) ? a : null;
    }
    var treffer = ((board && board.aktivitaet) || []).filter(function(e) {
      return !e.worker && projektKey(e.thema) === projektKey(projekt) && (!worktree || e.worktree === worktree);
    });
    return treffer.length === 1 ? treffer[0] : null;
  }
  function signalZeit(a) {
    var zeit = Date.parse(a && a.zeit);
    if (!Number.isFinite(zeit)) { return "Zeit unbekannt"; }
    var d = new Date(zeit);
    return (d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString("de-DE") + " ") +
      d.toLocaleTimeString("de-DE", {hour:"2-digit", minute:"2-digit", second:"2-digit"});
  }
  function taetigText(a) {
    if (!a) { return ""; }
    var seit = a.art === "wartet" && a.wartet_seit ? " seit " + signalZeit({zeit:a.wartet_seit}) : "";
    return (a.quelle ? "Chat " + a.quelle + " · " : "") + taetigWort(a) + seit + " (" + (NAME[harnessSchluessel(a.harness)] || a.harness) + ") · Signal " + signalZeit(a);
  }
  function zeitKurz(iso) {
    var d = new Date(iso);
    if (!iso || isNaN(d)) { return ""; }
    return (d.toDateString() === new Date().toDateString() ? "" :
      d.toLocaleDateString("de-DE", {day:"2-digit", month:"2-digit"}) + " ") +
      d.toLocaleTimeString("de-DE", {hour:"2-digit", minute:"2-digit"});
  }
  function vorZeit(iso) {
    var s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
    if (!iso || isNaN(s)) { return ""; }
    if (s < 60) { return "gerade eben"; }
    if (s < 3600) { return "vor " + Math.floor(s / 60) + " Min."; }
    if (s < 86400) { return "vor " + Math.floor(s / 3600) + " Std."; }
    var tage = Math.floor(s / 86400);
    return "vor " + tage + (tage === 1 ? " Tag" : " Tagen");
  }
  // #369, #444: Was sich getan hat, in Klartext. Ist nichts geändert oder nichts gemessen, steht nichts da.
  function gitStand(w) {
    if (!w || !Number.isInteger(w.ungesichert) || !Number.isInteger(w.ungepusht)) { return ""; }
    var teile = [];
    if (w.ungesichert) { teile.push(w.ungesichert + (w.ungesichert === 1 ? " Datei" : " Dateien") + " geändert"); }
    var commits = Math.max(w.eigene || 0, w.ungepusht);
    if (commits) {
      teile.push(commits + (commits === 1 ? " Commit" : " Commits") + (!w.ungepusht ? "" :
        w.ungepusht === commits ? ", nur auf dem PC" : ", " + w.ungepusht + " nur auf dem PC"));
    }
    if (w.ungesichert && Date.now() - Date.parse(w.geaendert) > 86400000) { teile.push("zuletzt " + vorZeit(w.geaendert)); }
    return teile.join(" · ") + (teile.length && w.git_zeit ? " (Stand " + zeitKurz(w.git_zeit) + ")" : "");
  }
  // #343: letzter eindeutig zugeordneter Hauptchat je Projekt, Issue und Arbeitszweig - nie als aktiv
  function letzterChatBeleg(w) {
    var a = belegung(w.projekt);
    if (a && a.branch === w.branch && a.worktree === w.name && a.zuletzt) { return a.zuletzt; }
    // #751: Landung und Pull Request fliegen ohne Ordner weiter. Dann gilt der letzte Stand des Branches, sonst der des Projekts, und der wird
    // auch so benannt: Wer im Projekt zuletzt gearbeitet hat, war vielleicht nicht an diesem Branch.
    var letzte = (board && board.letzte) || {}, amBranch = (letzte.branches || {})[w.branch];
    if (amBranch) { return amBranch; }
    var imProjekt = /^dependabot\//.test(w.branch || "") ? null : (letzte.projekte || {})[projektKey(w.projekt)] || (a && a.zuletzt);
    return imProjekt ? Object.assign({}, imProjekt, { projektweit: true }) : null;
  }
  function zuletztWort(z) { return z.projektweit ? "im Projekt zuletzt " : "zuletzt "; }
  // #647, #654: Kein Shuttle ist farblos. Arbeitet gerade niemand, trägt es die Farbe des Programms, das zuletzt daran war.
  function letzterHarness(w) {
    var z = letzterChatBeleg(w);
    return z ? harnessSchluessel(z.harness) : "";
  }
  // #369: „Belegt“ gibt es nicht. Entweder arbeitet jemand daran, oder die Arbeit treibt und zeigt, warum.
  function arbeitsLage(w) {
    var z = board && letzterChatBeleg(w);
    if (!board || anzeigeAlt()) {     // #444: Der letzte Stand bleibt mit seiner Zeit stehen, bis der neue da ist.
      var seit = board ? new Date(Date.now() - board.stand_alter_s * 1000).toISOString() : "";
      return { wort: "STAND ALT", art: "warn", text: (z ? zuletztWort(z) + (NAME[harnessSchluessel(z.harness)] || z.harness) + " " + vorZeit(z.zeit) + " · " : "") +
        (seit ? "Stand " + vorZeit(seit) : "Stand wird geladen") };
    }
    var a = belegung(w.projekt), eigen = a && a.branch === w.branch && a.worktree === w.name;
    if (eigen && (a.status === "wechsel" || a.status === "mehrdeutig")) {
      return { wort: "PRÜFT", art: "warn", text: a.status === "wechsel" ? "Projekt wechselt gerade" : "mehrere Chats, Zuordnung offen" };
    }
    var ta = taetigkeitVon(w.projekt, w.name, w.branch);
    var frei = (board.weiterfrei || {})[w.projekt], ueber = (board.uebergaben || {})[w.projekt];      // #279
    var plus = ueber && ueber.stufe !== "arbeitet" ? " · " + ueber.text : frei ? " · " + frei.text : "";
    if (ta) {
      var h = harnessSchluessel(ta.harness);
      if (ohneTreibstoff(h)) { return { wort: "IM LIMIT", art: "rot", text: (NAME[h] || ta.harness) + " ist im Limit" + plus }; }
      return { wort: ta.art === "wartet" ? "WARTET AUF DICH" : "ARBEITET", art: ta.art === "wartet" ? "warn" : "blau", text: taetigText(ta) };
    }
    if (brauchtNutzer(w)) { return { wort: "WARTET AUF DICH", art: "warn", text: "braucht deine Entscheidung" }; }
    if (!z) { return { wort: "TREIBT", art: "ruht", text: "liegt bereit · Programm noch nicht bekannt" + plus }; }
    var letzter = harnessSchluessel(z.harness), name = NAME[letzter] || z.harness;
    return { wort: "TREIBT", art: "ruht", text: "treibt · " + (ohneTreibstoff(letzter) ? name + " ist im Limit" + (z.zeit ? " · " + zuletztWort(z) + vorZeit(z.zeit) : "") :
      (z.projektweit ? zuletztWort(z) : z.gestartet ? "gestartet von " : z.uebernommen ? "übernommen von " : "zuletzt ") + name + (z.quelle ? " · Chat " + z.quelle : "") + " · " + vorZeit(z.zeit) + dateienSeit(z)) + plus };
  }
  function dateienSeit(z) {      // #579: Lebenszeichen im Chat und letzter Schreibzugriff sind zweierlei
    return z.geschrieben && Date.parse(z.zeit) - Date.parse(z.geschrieben) > 600000 ? " · Dateien zuletzt " + vorZeit(z.geschrieben) : "";
  }
  function brauchtNutzer(w) {      // #632: Orbi hat die Frage nicht selbst beantwortet
    var a = (board.anstoesse || {})[w.projekt];
    return a && a.phase === "nutzer" ? a : null;
  }
  // #677: Welche Prüfung rot ist und welcher Test, in einem Satz.
  function rotSatz(pr) {
    var g = (board.ci_gruende || {})[pr.nummer];
    if (!g || g.lage !== "rot") { return "Eine Prüfung auf GitHub ist fehlgeschlagen."; }
    return "Die Prüfung „" + g.pruefung + "“ ist fehlgeschlagen" + (g.weitere_pruefungen ? " (und " + g.weitere_pruefungen + " weitere)" : "") + "." +
      (g.test ? " Gescheitert ist der Test „" + testName(g.test) + "“" + (g.weitere ? " und " + g.weitere + " weitere" : "") + "." : "");
  }
  function testName(t) { return t.replace(/^test_/, "").replace(/_/g, " "); }
  // #868: Was GitHub gerade prüft, Schritt für Schritt. Dieselben Punkte trägt das Shuttle vor dem Tor.
  var PRUEF_WORT = { gut: "bestanden", rot: "fehlgeschlagen", laeuft: "läuft", wartet: "wartet" };
  function pruefZahl(pr) { var p = pr && pr.pruefungen; return p && p.liste.length ? p.fertig + " von " + p.liste.length : ""; }
  function pruefDauer(s) { return s == null ? "" : s < 60 ? s + " s" : (s / 60).toFixed(1).replace(".", ",") + " min"; }
  function pruefDetail(ziel, pr) {
    if (!pruefZahl(pr)) { return; }
    var auf = knoten("details", undefined, ziel, "pruefliste");
    auf.open = pr.ci !== "gruen";
    knoten("summary", "Prüfungen auf GitHub: " + pruefZahl(pr) + " bestanden", auf);
    pr.pruefungen.liste.forEach(function (p) {
      var z = knoten(p.link ? "a" : "div", undefined, auf, "pruefung " + p.stand);
      if (p.link) { z.href = p.link; z.target = "_blank"; z.rel = "noopener"; }
      knoten("i", undefined, z); knoten("span", p.name, z);
      knoten("small", [PRUEF_WORT[p.stand], pruefDauer(p.dauer), p.versuch > 1 ? p.versuch + ". Versuch" : ""].filter(Boolean).join(" · "), z);
    });
    if (pr.pruefungen.unnoetig) { knoten("div", "Nicht nötig: " + pr.pruefungen.unnoetig + (pr.pruefungen.unnoetig === 1 ? " anderes Projekt" : " andere Projekte"), auf, "detail-zeile"); }
  }
  function rotDetail(ziel, pr) {
    var g = pr && ((board && board.ci_gruende) || {})[pr.nummer];
    if (!g) { return; }
    if (g.lage !== "rot") {
      knoten("div", "Die Prüfung war rot wegen „" + (g.test ? testName(g.test) : g.pruefung) + "“ und ist jetzt grün.", ziel, "detail-zeile");
      return;
    }
    var auf = knoten("details", undefined, ziel, "rotgrund");
    knoten("summary", "Warum ist die Prüfung rot?", auf);
    knoten("div", g.pruefung + (g.test ? " · " + (g.datei ? g.datei + " · " : "") + g.test : ""), auf);
    if (g.zeilen && g.zeilen.length) { knoten("pre", g.zeilen.join("\n"), auf); }
    else { knoten("div", g.zeilen ? "Das Protokoll nennt keine Fehlerzeile." : "Das Protokoll wird noch gelesen.", auf); }
    if (g.link) { var a = knoten("a", "Protokoll auf GitHub öffnen", auf); a.href = g.link; a.target = "_blank"; a.rel = "noopener"; }
  }
  // #526: Dieselbe Lage in ganzen Sätzen: was passiert, was als Nächstes kommt, ob du etwas tun musst.
  function lageSatz(w) {
    var lage = arbeitsLage(w).wort, pr = prVon(w), ta = taetigkeitVon(w.projekt, w.name, w.branch), wer = ta ? NAME[harnessSchluessel(ta.harness)] || ta.harness : "";
    var extra = [(board.uebergaben || {})[w.projekt], (board.weiterfrei || {})[w.projekt]]
      .map(function (x) { return (x && x.satz) || ""; }).filter(Boolean)[0] || "";
    if (lage === "STAND ALT") { return "OrbitDesk hat gerade keinen frischen Stand. Die Anzeige aktualisiert sich von allein."; }
    if (lage === "PRÜFT") { return "OrbitDesk ordnet gerade zu, welcher Chat daran arbeitet. Du musst nichts tun."; }
    if (lage === "IM LIMIT") { return wer + " hat sein Kontingent aufgebraucht. " + (extra || "Du kannst warten oder die Aufgabe an ein anderes Programm geben."); }
    if (lage === "WARTET AUF DICH" && !ta) {
      var offen = brauchtNutzer(w);
      return offen.text + (offen.frage ? " Frage: " + offen.frage : "") + " Antworte bitte im Chat.";
    }
    if (lage === "WARTET AUF DICH") { return wer + " hat eine Frage oder braucht deine Zustimmung. Antworte bitte im Chat."; }
    if (lage === "ARBEITET" && pr && pr.ci === "rot") { return rotSatz(pr) + " " + wer + " arbeitet gerade in diesem Projekt."; }
    if (lage === "ARBEITET") { return wer + " arbeitet daran. Du musst nichts tun."; }
    if (extra) { return extra; }
    if (!pr) { return "Die Arbeit ist angefangen und geht weiter, sobald der Chat weitermacht."; }
    if (pr.merge === "gelandet") { return "Die Arbeit ist fertig und schon im Hauptstand. Es fehlt nur noch das Aufräumen."; }
    if (pr.entwurf || pr.merge === "entwurf") { return "Die Arbeit ist noch als Entwurf markiert."; }
    if (pr.merge === "konflikt") { return "Dieselbe Stelle wurde auch im Hauptstand geändert. Der Projektchat muss beides zusammenführen."; }
    if (pr.ci === "rot") { return rotSatz(pr) + " Der Projektchat muss es beheben."; }
    if (pr.ci === "laeuft") { return "GitHub prüft die Arbeit gerade. Du musst nichts tun."; }
    if (pr.freigabe_fehlt) { return "Auf GitHub fehlt noch eine Freigabe."; }
    if (pr.merge === "nachziehen") { return "Der Hauptstand hat sich geändert. Der Projektchat muss ihn übernehmen, danach prüft GitHub neu."; }
    if (pr.merge === "blockiert") { return "Eine vorgeschriebene Prüfung auf GitHub ist noch nicht gelaufen."; }
    if (pr.merge === "bereit" && pr.ci === "gruen") { return "Alles ist geprüft und darf landen. Das macht der Projektchat."; }
    return "GitHub hat den Stand noch nicht gemeldet. OrbitDesk fragt gleich noch einmal nach.";
  }
  // Ein leerer Orbit nennt den Grund und die nächste Aufgabe.
  function leerSatz(b) {
    if (!b || b.stand_alter_s > 60) { return "Der Stand wird geladen."; }
    var folge = b.reihenfolge || {}, p = Object.keys(folge).filter(function (n) { return (folge[n] || []).length; })[0];
    return "Keine Aufgabe ist gestartet" + (p ? ". Als Nächstes steht #" + folge[p][0] + " in " + p + " an." : ", und in der Warteschlange steht nichts.");
  }
  function ohneTreibstoff(harness) {
    return ((board && board.kontingente) || []).some(function (k) { return k.harness === harness && k.zustand === "LIMIT"; });
  }
  function issueProjekt(is) {
    return kartenStatus(is, board).projekt;
  }

