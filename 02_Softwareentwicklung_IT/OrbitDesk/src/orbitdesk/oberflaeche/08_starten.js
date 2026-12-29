  // --- Karten & Spalten in GitHub-Sprache --------------------------------------------------------
  function karte(liste, titel, unter, url, harness, kennung, pillText, pillArt, detailDaten) {
    var k = knoten("div", undefined, liste, "karte");
    if (harness !== undefined) { k.style.borderLeftColor = farbe(harness); }
    var kopf = knoten("div", undefined, k, "karte-kopf");
    knoten("div", titel, kopf, "titel");
    if (pillText) { knoten("span", pillText, kopf, "pill" + (pillArt ? " " + pillArt : "")); }
    if (unter) { knoten("div", unter, k, "unter"); }
    if (url) {
      var a = knoten("a", "auf GitHub öffnen ↗", k);
      a.href = url; a.target = "_blank"; a.rel = "noopener";
      a.addEventListener("click", function (ev) { ev.stopPropagation(); });
    }
    if (kennung) { k.dataset.kennung = kennung; if (hervor === kennung) { k.classList.add("leuchtet"); } }
    if (detailDaten) {
      k.detailDaten = detailDaten;
      k.addEventListener("click", function (ev) {
        if (ev.target && ev.target.closest && ev.target.closest(".start, a, button, select")) { return; }
        hervor = kennung || null;
        detailZeigen(detailDaten);
      });
    }
    return k;
  }

  // --- #103 / #107: Issue starten – Harness wählen, Orbi bereitet vor, „ja“ schickt ab -----------
  var startWahl = {};
  function treibstoffText(h) {
    var k = ((board && board.kontingente) || []).filter(function (x) { return x.harness === h; })[0];
    if (!k) { return NAME[h]; }
    if (k.zustand === "LIMIT") { return NAME[h] + " · Limit"; }
    return NAME[h] + (k.prozent !== null && k.prozent !== undefined ? " · " + Math.round(k.prozent) + " %" : "");
  }
  function kartenStatus(issue, daten) {
    var stand = (daten || {}).issue_stand;
    return (stand && stand.karten && stand.karten[issue.nummer]) ||
      { projekt: "", thema: "", grund: "Projektstatus fehlt", startklar: false };
  }
  function projektDialog(nummer, thema) {
    var issue = (board.issues || []).find(function(i) { return i.nummer === nummer; });
    if (!issue) { return; }
    var dlg = el("zuordnen-dialog"), wahl = el("zuordnen-wahl"), speichern = el("zuordnen-ok");
    var labels = (issue.labels || []).filter(function(l) { return /^projekt:/i.test(l); });
    el("zuordnen-titel").textContent = "#" + nummer + " · Projekt zuordnen";
    el("zuordnen-hinweis").textContent = labels.length > 1 ?
      "Mehrere Projekt-Labels auf GitHub. Bitte dort klären." : labels.length ?
      "GitHub legt das Projekt fest. Die lokale Auswahl kann zurückgesetzt werden." :
      "Nur in OrbitDesk speichern. Der Auftrag startet erst nach deiner Bestätigung.";
    leeren(wahl);
    knoten("option", "Projekt wählen …", wahl).value = "";
    var namen = new Set(themenListe.map(projektKey));
    (board.worktrees || []).forEach(function(w) {
      if (/^wt-[a-z0-9][a-z0-9_-]*$/i.test(w.name) && !w.branch) { namen.add(projektKey(w.name.slice(3))); }
    });
    if (!labels.length) {
      Array.from(namen).sort().forEach(function(name) { knoten("option", name, wahl).value = name; });
    }
    knoten("option", "Lokale Zuordnung entfernen", wahl).value = "-";
    wahl.value = !labels.length && thema ? projektKey(thema) : "";
    speichern.disabled = !wahl.value;
    wahl.onchange = function() { speichern.disabled = !wahl.value; };
    speichern.onclick = function() {
      if (!wahl.value) { return; }
      dlg.close(); detailZeigen(null);
      if (wahl.value === "-") { issueAktion(nummer, "thema_weg"); }
      else { issueAktion(nummer, "thema", wahl.value); }
    };
    dlg.showModal();
  }
  // #586: nur Projekte, in denen gerade gearbeitet wird oder etwas angefangen ist
  var nurAktive = false;
  try { nurAktive = localStorage.getItem("orbitdesk-nur-aktive") === "1"; } catch (e) {}
  function aktiveProjekte(b) {
    var da = {};
    Object.keys(b.belegungen || {}).forEach(function (p) { if ((b.belegungen[p] || {}).status === "aktiv") { da[projektKey(p)] = true; } });
    (b.worktrees || []).forEach(function (w) { if (w.projekt && inArbeit(w)) { da[projektKey(w.projekt)] = true; } });
    return da;
  }
  el("issue-aktive").addEventListener("click", function () {
    nurAktive = !nurAktive; nurUngeklaert = false;
    try { localStorage.setItem("orbitdesk-nur-aktive", nurAktive ? "1" : "0"); } catch (e) {}
    zeigen();
  });
  var nurUngeklaert = false;
  el("issue-ohne").addEventListener("click", function () {
    nurUngeklaert = !nurUngeklaert;
    filter = ""; zeigen();
  });
  // #594: Ein Start je Projekt, nicht an jeder Aufgabe. Es startet die oberste startbare; Ziehen oder die Pfeile ändern die Reihenfolge.
  function projektStart(l, p, eigene, daten, kopf) {
    var pf = projektfolge(), k = null;
    var stand = eigene.map(function (e) { return { i: e.i, s: kartenStatus(e.i, daten) }; });
    var frei = stand.filter(function (x) { return x.s.startklar; })[0];
    if (frei) {      // #714: eine Zeile; den Grund, warum nichts startet, nennt der Kopf
      k = knoten("div", undefined, l, "projektstart");
      knoten("div", "Als Nächstes: #" + frei.i.nummer + " " + kurzTitel(frei.i.titel), k, "starthinweis").title = frei.i.titel;
      startLeiste(k, frei.i.nummer, p);
    }
    var leiste = knoten("span", undefined, kopf || l, "kopf-knoepfe");
    ["click", "keydown"].forEach(function (art) { leiste.addEventListener(art, function (ev) { ev.stopPropagation(); }); });
    var kanban = knoten("button", "Kanban", leiste, "folgeauto"); kanban.type = "button";
    kanban.title = "Kanban und Chat dieses Projekts öffnen";
    kanban.addEventListener("click", function () { fokusZeigen((stand[0] && stand[0].s.thema) || p); });
    if (!Array.isArray(pf.weiter)) { return; }      // Stand nicht lesbar: kein Schalter, statt etwas Falsches zu zeigen
    var an = pf.weiter.indexOf(p) >= 0, knopf = knoten("button", "↻ Auto " + (an ? "an" : "aus"), leiste, "folgeauto" + (an ? " an" : ""));
    knopf.type = "button"; knopf.setAttribute("aria-pressed", String(an));
    knopf.setAttribute("aria-label", "Automatik: Warteschlange von " + p + " von allein abarbeiten");
    knopf.title = "An: Nach jedem Merge startet die oberste Aufgabe von allein. Das verbraucht Kontingent. Die erste startest du selbst.";
    knopf.addEventListener("click", function () {
      var vorher = projektfolge(), rest = (vorher.weiter || []).filter(function (x) { return x !== p; });
      board.projektfolge = Object.assign({}, vorher, { weiter: an ? rest : rest.concat(p) });
      dockZeigen();
      folgeSenden("/api/projekt/folge", { projekt: p, weiter: !an }, "projektfolge", vorher);
    });
  }
  function startLeiste(k, nummer, p) {
    var zeile = knoten("div", undefined, k, "start");
    var wahl = knoten("select", undefined, zeile);
    wahl.setAttribute("aria-label", "Harness für #" + nummer);
    var auto = knoten("option", "⚡ Automatisch (Kapazität)", wahl); auto.value = "auto";
    REIHE.forEach(function (h) { var o = knoten("option", treibstoffText(h), wahl); o.value = h; });
    wahl.value = startWahl[p] || "auto";
    wahl.addEventListener("change", function () { startWahl[p] = wahl.value; });
    var los = knoten("button", "🚀 Starten", zeile); los.type = "button";
    los.addEventListener("click", function () { auftragStarten(nummer, wahl.value); });
  }
  function wartend(projekt) {
    var liste = (board.reihenfolge || {})[projektKey(projekt)];
    return Array.isArray(liste) ? liste : [];
  }
  function position(e) {
    var aktiv = belegung(e.p);
    if (aktiv && aktiv.issue === e.i.nummer) { return -1; }
    var rang = wartend(e.p).indexOf(e.i.nummer);
    return rang < 0 ? 1000000 + e.i.nummer : rang;
  }
  function sortierKnopf(k, projekt, nr, fertig) {
    var liste = wartend(projekt), index = liste.indexOf(nr);
    if (index < 0 || liste.length < 2) { return; }
    var zeile = knoten("div", undefined, k, "folge");
    knoten("span", (index + 1) + " / " + liste.length, zeile);
    var ganz = knoten("button", fertig ? "⤒ Ganz nach oben" : "⤒", zeile);      // #836: ein Klick statt vieler
    ganz.type = "button"; ganz.disabled = index === 0;
    ganz.title = "#" + nr + " ganz nach oben"; ganz.setAttribute("aria-label", ganz.title);
    ganz.addEventListener("click", function () {
      ganz.disabled = true;
      folgeSenden("/api/issue/folge", { nummer: nr, vor: liste[0] }, "reihenfolge", board.reihenfolge).then(function () { if (fertig) { fertig(); } });
    });
    [-1, 1].forEach(function(d) {
      var btn = knoten("button", d < 0 ? "↑" : "↓", zeile);
      btn.type = "button";
      btn.title = "#" + nr + (d < 0 ? " nach oben" : " nach unten");
      btn.setAttribute("aria-label", btn.title);
      btn.dataset.folge = nr + (d < 0 ? "hoch" : "runter");
      btn.disabled = index + d < 0 || index + d >= liste.length;
      btn.addEventListener("click", function() {
        var i = Math.min(index, index + d), raum = k.closest && k.closest("#fokus-inhalt, #sp-auftraege");
        btn.disabled = true;
        var lauf = folgeBeginn("reihenfolge");
        fetch("/api/issue/folge", {method:"POST", headers:{Authorization:"Bearer " + token(),
          "Content-Type":"application/json"}, body:JSON.stringify({vorher:liste[i], nachher:liste[i+1]})})
          .then(function(r) { return r.json().then(function(x) {
            if (!r.ok || !x.reihenfolge) { throw new Error(x.fehler || "Sortierung nicht gespeichert"); }
            folgeEnde("reihenfolge", lauf, x.reihenfolge); lauf = 0;
            dockZeigen();
            if (fertig) { fertig(); }
            if (raum) {      // mit der Tastatur mehrmals hintereinander verschieben
              var wieder = raum.querySelector('[data-folge="' + btn.dataset.folge + '"]');
              if (wieder && wieder.disabled) { wieder = raum.querySelector('[data-folge="' + nr + (d < 0 ? "runter" : "hoch") + '"]'); }
              if (wieder) { wieder.focus(); }
            }
          }); })
          .catch(function(err) { if (lauf) { folgeEnde("reihenfolge", lauf); } btn.disabled = false; fehlerZeigen(err.message); });
      });
    });
  }
