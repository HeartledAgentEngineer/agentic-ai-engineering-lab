  // --- Auslastung von PC und GitHub (#598): Anzeige mit Empfehlung, sie sperrt nichts -------------
  function lastZeilen(a) {
    var pc = a.pc || {}, g = a.github, z = [a.satz];
    if (pc.cpu !== null && pc.cpu !== undefined) { z.push("Prozessor: " + pc.cpu + " % (Mittel der letzten Minute)"); }
    if (pc.frei_gb !== null && pc.frei_gb !== undefined) {
      z.push("Arbeitsspeicher: " + String(pc.frei_gb).replace(".", ",") + " von " + String(pc.gesamt_gb).replace(".", ",") + " GB frei");
    }
    if (g) {
      z.push("GitHub: " + g.laufend + " laufende und " + g.wartend + " wartende Prüfläufe" + (g.alt ? " (älterer Stand)" : "") + " · gelesen " + g.zeit);
      z.push("Heute auf GitHub: " + g.heute + " Prüfläufe, zusammen " + (g.minuten >= 120 ? Math.round(g.minuten / 60) + " Stunden" : g.minuten + " Minuten") +
        (g.erfasst < g.heute - g.laufend - g.wartend ? " aus " + g.erfasst + " erfassten" : ""));
    } else { z.push("GitHub: noch kein Stand von heute"); }
    z.push("Das ist eine Empfehlung. Starten kannst du immer.");
    return z;
  }
  function lastZeigen(a) {
    var k = el("last-knopf"); k.hidden = !a;
    if (!a) { return; }
    var mehr = el("mehr-knopf");
    mehr.className = a.farbe; mehr.title = a.farbe === "gruen" ? "Weitere Knöpfe" : "Weitere Knöpfe · " + a.satz;
    k.className = a.farbe; k.lastChild.textContent = "PC" + (a.pc && a.pc.cpu !== null ? " " + a.pc.cpu + " %" : "");
    k.title = a.satz; k.setAttribute("aria-label", "Auslastung: " + a.satz);
  }
  function mehrZeigen(auf) { el("mehr-menue").hidden = !auf; el("mehr-knopf").setAttribute("aria-expanded", String(auf)); }
  el("mehr-knopf").addEventListener("click", function () { mehrZeigen(el("mehr-menue").hidden); });
  document.addEventListener("click", function (ev) { if (!ev.target.closest("#mehr-knopf")) { mehrZeigen(false); } });      // auch nach der Wahl eines Punkts
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && !el("mehr-menue").hidden) { ev.stopImmediatePropagation(); mehrZeigen(false); el("mehr-knopf").focus(); }
  }, true);
  el("last-knopf").addEventListener("click", function () {
    if (board && board.auslastung) { detailZeigen({ titel: "Auslastung", zeilen: lastZeilen(board.auslastung) }); }
  });
  // --- Projekt-Fokus (#160): Projekt gross auf dem Desk, die Spalten treten zurueck ---------------
  var fokusProjekt = "";
  // #590: Die Auskunft liegt im Kanban über allem. Sonst gehört sie zum Pult, das dahinter verschwimmt.
  var detailHeim = el("detailkarte").parentNode;
  function detailOrt(oben) {
    var d = el("detailkarte"), ziel = oben ? document.body : detailHeim;
    d.classList.toggle("oben", oben);
    if (d.parentNode !== ziel) { ziel.appendChild(d); }
  }
  function fokusKarte(eltern, titel, text, randfarbe, detail) {
    var k = knoten("div", undefined, eltern, "fokus-karte");
    if (detail) {
      var oeffnen = function () { detailOrt(true); detailZeigen(detail()); el("detail-zu").focus(); };
      k.tabIndex = 0; k.setAttribute("role", "button"); k.classList.add("offenbar"); k.title = "Beschreibung und Stand zeigen";
      k.addEventListener("click", function (ev) { if (!ev.target.closest("button, a, select")) { oeffnen(); } });
      k.addEventListener("keydown", function (ev) { if (ev.target === k && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); oeffnen(); } });
    }
    knoten("div", titel, k, "fokus-karte-titel");
    if (text) { knoten("div", text, k, "fokus-karte-text"); }
    if (randfarbe) { k.style.borderLeftColor = randfarbe; }
    return k;
  }
  // #854: `board.gelandet` kennt nur die letzten Pull Requests aller Projekte zusammen, ein ruhendes fehlt darin. Deshalb eigene Abfrage.
  var FERTIG_SEITE = 15, fertigStaende = Object.create(null);
  function fertigLaden(projekt, anzahl) {
    var key = projektKey(projekt), s = fertigStaende[key];
    if (!s) { s = fertigStaende[key] = { aufgaben: [], zeigen: FERTIG_SEITE, anzahl: 100, zeit: 0, fehler: "", grund: "", gesperrt: 0 }; }
    anzahl = anzahl || s.anzahl;
    if (s.laedt || (anzahl === s.anzahl && Date.now() - s.zeit < 300000)) { return s; }
    s.laedt = true;
    fetch("/api/projekt/erledigt?projekt=" + encodeURIComponent(key) + "&anzahl=" + anzahl, { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) { throw new Error(d.fehler); } return d; }); })
      .then(function (d) { s.aufgaben = d.aufgaben; s.mehr = d.mehr; s.grund = d.grund; s.gesperrt = d.gesperrt; s.anzahl = anzahl; s.fehler = ""; })
      .catch(function () { s.fehler = "Die geschlossenen Aufgaben lassen sich gerade nicht laden."; })
      .then(function () { s.laedt = false; s.zeit = Date.now(); if (fokusProjekt && projektKey(fokusProjekt) === key) { fokusBauen(fokusProjekt); } });
    return s;
  }
  function fertigZeigen(sp, projekt) {
    var s = fertigLaden(projekt), nummern = {};
    s.aufgaben.forEach(function (a) { nummern["#" + a.nummer] = true; });
    var liste = s.aufgaben.map(function (a) { return { zeit: a.zeit, a: a }; });
    (board.gelandet || []).forEach(function (p) {      // Pull Requests ohne eigene Aufgabe in der Liste
      if (projektKey(p.projekt) === projektKey(projekt) && !nummern[aufgabeNr(p)]) { liste.push({ zeit: p.gemergt, p: p }); }
    });
    liste.sort(function (a, b) { return String(b.zeit || "").localeCompare(String(a.zeit || "")); });
    liste.slice(0, s.zeigen).forEach(function (e) {
      var a = e.a, p = e.p;
      if (a) {
        fokusKarte(sp, "#" + a.nummer + " " + a.titel, "geschlossen " + datum(a.zeit), "", function () {
          return { titel: "Issue #" + a.nummer + " · " + a.titel, thema: projekt, gelandet: true, url: a.url, zeilen: ["Geschlossen: " + datum(a.zeit)],
                   beschreibung: { art: "issue", nummer: a.nummer } };
        });
        return;
      }
      fokusKarte(sp, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""), "gemergt " + datum(p.gemergt), "", function () {
        return { titel: aufgabeNr(p) + " " + p.titel, url: p.url, zeilen: ["Gemergt: " + datum(p.gemergt), "Branch: " + (p.branch || "–")],
                 beschreibung: { art: "pr", nummer: p.nummer } };
      });
    });
    if (s.laedt) { knoten("div", "Geschlossene Aufgaben werden geladen …", sp, "fokus-leer"); }
    else if (s.fehler) {
      knoten("div", s.fehler, sp, "fokus-leer");
      steuerKnopf(sp, "Noch einmal versuchen", function () { s.zeit = 0; fokusBauen(projekt); }).classList.add("fokus-mehr");
    } else if (!liste.length && !s.grund) { knoten("div", "Zu diesem Projekt gibt es noch keine geschlossene Aufgabe.", sp, "fokus-leer"); }
    if (liste.length > s.zeigen || (s.mehr && !s.laedt)) {
      steuerKnopf(sp, "Ältere Aufgaben zeigen", function () {
        s.zeigen += FERTIG_SEITE;
        if (s.zeigen > liste.length && s.mehr) { fertigLaden(projekt, s.anzahl + 100); }
        fokusBauen(projekt);
      }).classList.add("fokus-mehr");
    } else if (s.grund) { knoten("div", s.grund, sp, "fokus-leer"); }
    if (s.gesperrt) { knoten("div", (s.gesperrt === 1 ? "Eine Aufgabe ist gesperrt, weil sie ein sensibles Thema nennt." : s.gesperrt + " Aufgaben sind gesperrt, weil sie ein sensibles Thema nennen."), sp, "fokus-leer"); }
  }
  function fokusBauen(projekt) {
    if (!board || !projekt || ziehen) { return; }      // nicht unter der Maus neu zeichnen
    var thema = themaZu(projekt) || {};
    el("fokus-name").textContent = projekt;
    var wt = (board.worktrees || []).filter(function (w) { return w.projekt === projekt && inArbeit(w); });
    var begonnen = begonneneIssues(board);
    var prs = (board.prs || []).filter(function (p) {
      return projektKey(p.projekt) === projektKey(projekt) || wt.some(function (w) { return w.branch === p.branch; });
    });
    var unter = [];
    if (thema.master) { unter.push("Harness: " + (NAME[harnessSchluessel(thema.master)] || thema.master)); }
    unter.push(wt.length + " in Arbeit", prs.length + " Pull Request(s)");
    var offen = (board.issues || []).filter(function (is) {
      return issueProjekt(is) === projektKey(projekt) && !begonnen[is.nummer];
    }).map(function (is) { return { i: is, p: projektKey(projekt) }; }).sort(function (a, b) { return position(a) - position(b); });
    unter.push(offen.length + " kommen noch");
    if (cfAlle.some(function (f) { return !f.klein; })) { unter.push("✕ führt zurück zu deinen Chatfenstern"); }      // #848
    fokusPfeile();
    el("fokus-unter").textContent = unter.join(" · ");
    var kern = el("fokus-inhalt"); leeren(kern);
    var raster = knoten("div", undefined, kern, "fokus-raster");
    var sp1 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "Was noch kommt", sp1);
    var vorgemerkt = (board.folgestarts || {})[projektKey(projekt)], fest = vorgemerkt && vorgemerkt.ziel && !(vorgemerkt.auto && vorgemerkt.phase === "offen");
    offen.forEach(function (e) {      // #438: dieselbe Reihenfolge wie in der Warteschlange und bei Orbi
      var k = fokusKarte(sp1, "#" + e.i.nummer + " " + e.i.titel, "", "", function () {
        return { titel: "Issue #" + e.i.nummer + " · " + e.i.titel, issue: e.i, thema: projekt, url: e.i.url, zeilen: issueZeitVoll(e.i),
                 beschreibung: { art: "issue", nummer: e.i.nummer }, jetzt: "Kommt noch" };
      });
      issueZeitZeigen(k, e.i);
      if (fest) { return; }
      sortierKnopf(k, e.p, e.i.nummer);
      if (wartend(e.p).indexOf(e.i.nummer) >= 0 && wartend(e.p).length > 1) { ziehbar(k, "aufgabe", e.i.nummer, e.p); }
    });
    var sp2 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "In Arbeit", sp2);
    wt.filter(function (w) { return !prVon(w); }).forEach(function (w) {      // mit Pull Request steht es rechts daneben
      fokusKarte(sp2, arbeitName(w), arbeitsLage(w).text + " · " + wasFehlt(w), farbe(harnessVon(projekt)), function () { return arbeitDetail(w); });
    });
    var sp3 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "Pull Requests · CI", sp3);
    PR_STUFEN.forEach(function (st) {
      var teil = prs.filter(function (p) { return prStufe(p) === st[0]; });
      if (!teil.length) { return; }
      knoten("div", st[1] + " · " + teil.length, sp3, "fokus-stufe " + st[0]);
      teil.forEach(function (p) {
        var w = wt.filter(function (x) { return x.branch === p.branch; })[0];
        fokusKarte(sp3, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""),
          [w ? arbeitsLage(w).text : "", CI_TEXT[p.ci] || "ohne Prüfung", mergePhase(p)].filter(Boolean).join(" · "), "",
          function () { return arbeitDetail(w || { name: "pr-" + p.nummer, branch: p.branch, projekt: p.projekt }); });
      });
    });
    var sp4 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "Abgeschlossen", sp4);
    fertigZeigen(sp4, projekt);
    if (!kern.querySelector(".fokus-karte") && !fertigLaden(projekt).laedt) { knoten("div", "Für dieses Projekt liegt gerade nichts vor.", kern, "fokus-leer"); }
  }
  function fokusZeigen(projekt, harness) {
    if (!projekt) { return; }
    entwurfMerken();
    fokusProjekt = projekt;
    fokusBauen(projekt);
    el("fokus").classList.remove("hidden");
    document.body.classList.add("fokus");
    // #360: den laufenden Chat mitlesen. Eine zweite Sitzung oeffnet nur „Chat fortsetzen (Terminal)“.
    mitlesenStart(projekt, harness);
    entwurfHolen(projekt);
    fokusWer(projekt);
  }
  // #853: Blättern durch die laufenden Projekte, in der Reihenfolge der Shuttles im Hangar.
  function fokusReihe() {
    var da = {};
    return shuttles.filter(function (sh) {
      var k = projektKey(sh.projekt);
      if (!k || da[k] || sh.zustand === "gelandet") { return false; }
      return (da[k] = true);
    }).map(function (sh) { return sh.projekt; });
  }
  function fokusNachbar(schritt) {
    var liste = fokusReihe(), hier = projektKey(fokusProjekt), i = liste.map(projektKey).indexOf(hier);
    var ziel = i < 0 ? liste[schritt > 0 ? 0 : liste.length - 1] : liste[(i + schritt + liste.length) % liste.length];
    return ziel && projektKey(ziel) !== hier ? ziel : "";
  }
  function fokusPfeile() {
    [["fokus-vor", -1, "Voriges"], ["fokus-weiter", 1, "Nächstes"]].forEach(function (p) {
      var ziel = fokusNachbar(p[1]), b = el(p[0]);
      b.disabled = !ziel;
      b.title = ziel ? p[2] + " laufendes Projekt: " + ziel : "Gerade läuft kein weiteres Projekt";
    });
  }
  function fokusBlaettern(schritt) {
    var ziel = fokusNachbar(schritt);
    if (!ziel) { return; }
    if (diktatAn(DIKTAT_CHAT)) { chatStatus("Die Aufnahme läuft noch. Beende sie, dann kannst du blättern.", true); return; }
    if (terminalId) { terminalZeigen(true); terminalStatus("Das Terminal läuft noch. Beende es mit Stop, dann kannst du blättern."); return; }
    fokusSchliessen();
    fokusZeigen(ziel, harnessVon(ziel));
  }
  el("fokus-vor").addEventListener("click", function () { fokusBlaettern(-1); });
  el("fokus-weiter").addEventListener("click", function () { fokusBlaettern(1); });
  window.addEventListener("keydown", function (e) {
    var schritt = { ArrowLeft: -1, ArrowRight: 1 }[e.key], karte = el("detailkarte").classList, ort = e.target;
    if (!schritt || !fokusProjekt || e.defaultPrevented || e.repeat || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) { return; }
    if (document.querySelector("dialog[open]") || karte.contains("oben") && !karte.contains("hidden")) { return; }
    if (ort.closest && ort.closest("input, textarea, select, [contenteditable]")) { return; }      // hier wird getippt
    if (ort.closest && ort.closest("#fokus-inhalt") && el("fokus-inhalt").scrollWidth > el("fokus-inhalt").clientWidth) { return; }      // hier rollt das Kanban
    e.preventDefault(); fokusBlaettern(schritt);
  });
