  // --- Projekte-Filterleiste ---------------------------------------------------------------------
  function projekte() {
    var p = Object.create(null), liste = [];
    function dazu(name, art) {
      if (!name) { return; }
      if (!p[name]) { p[name] = { name: name, wt: 0, pr: 0 }; liste.push(p[name]); }
      if (art) { p[name][art] += 1; }
    }
    ((board && board.themen) || []).forEach(function (t) { dazu(projektKey(t.thema)); });
    Object.keys((board && board.issue_stand && board.issue_stand.projekte) || {}).forEach(function (p) { dazu(p); });
    ((board && board.worktrees) || []).forEach(function (w) { if (w.branch && w.branch !== "main" && w.branch !== "detached") { dazu(projektKey(w.projekt), "wt"); } });
    ((board && board.prs) || []).forEach(function (pr) { dazu(projektKey(pr.projekt), "pr"); });
    return liste;
  }
  function baumZeigen() {
    var wahl = el("projekt-wahl");
    if (wahl) {
      leeren(wahl);
      var liste = projekte();
      var optAlle = knoten("option", "Alle Projekte (" + liste.length + ")", wahl);
      optAlle.value = "";
      liste.forEach(function (p) {
        var h = harnessVon(p.name);
        var txt = p.name + " · " + (((board.issue_stand || {}).projekte || {})[p.name] || 0) + " Issues · " + p.wt + " WT · " + p.pr + " PR" + (h ? " · " + NAME[h] : "");
        var opt = knoten("option", txt, wahl);
        opt.value = p.name;
      });
      wahl.value = filter || "";
    }
    var a = el("aeste");
    if (a) { leeren(a); }
  }
  if (el("projekt-wahl")) {
    el("projekt-wahl").addEventListener("change", function (ev) {
      nurUngeklaert = false;
      filter = ev.target.value || "";
      zeigen();
    });
  }
  // --- #344: Orbit-Listen als großes Fenster (Worktrees | Pull Requests) ----------------------------
  var listenAusloeser = null;
  function listenOffen() { return !el("orbitlisten").classList.contains("hidden"); }
  function listenSchmal() {
    var ol = el("orbitlisten");
    if (ol && listenOffen()) { ol.classList.toggle("schmal", ol.clientWidth < 720); }
  }
  function listenReiter(welcher) {
    el("orbitlisten").setAttribute("data-reiter", welcher);
    el("ol-reiter-flug").setAttribute("aria-selected", String(welcher === "flug"));
    el("ol-reiter-schild").setAttribute("aria-selected", String(welcher === "schild"));
  }
  function listenBreite(prozent) {
    var p = Math.max(20, Math.min(80, Math.round(prozent)));
    el("dock-laufend").style.setProperty("--ol-links", p + "%");
    el("ol-trenner").setAttribute("aria-valuenow", String(p));
    try { localStorage.setItem("orbitdesk_ol_links", String(p)); } catch (_) {}
  }
  function listenOeffnen() {
    listenAusloeser = document.activeElement;
    el("orbitlisten").classList.remove("hidden");
    el("laufend-toggle").setAttribute("aria-expanded", "true");
    listenSchmal();
    el("ol-zu").focus();
  }
  function listenSchliessen() {
    el("orbitlisten").classList.add("hidden");
    el("laufend-toggle").setAttribute("aria-expanded", "false");
    var zurueck = listenAusloeser && document.contains(listenAusloeser) ? listenAusloeser : el("laufend-toggle");
    listenAusloeser = null;
    if (zurueck && zurueck.focus) { zurueck.focus(); }
  }
  if (el("orbitlisten")) {
    el("laufend-toggle").addEventListener("click", function () {
      if (listenOffen()) { listenSchliessen(); } else { listenOeffnen(); }
    });
    el("ol-zu").addEventListener("click", listenSchliessen);
    el("ol-max").addEventListener("click", function () {
      var gross = el("orbitlisten").classList.toggle("max");
      el("ol-max").setAttribute("aria-pressed", String(gross));
      el("ol-max").textContent = gross ? "Verkleinern" : "Maximieren";
      listenSchmal();
    });
    el("ol-reiter-flug").addEventListener("click", function () { listenReiter("flug"); });
    el("ol-reiter-schild").addEventListener("click", function () { listenReiter("schild"); });
    try {
      var gemerkt = parseFloat(localStorage.getItem("orbitdesk_ol_links"));
      if (gemerkt) { listenBreite(gemerkt); }
    } catch (_) {}
    var trenner = el("ol-trenner");
    trenner.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      trenner.setPointerCapture(e.pointerId);
      function ziehen(ev) {
        var r = el("dock-laufend").getBoundingClientRect();
        if (r.width > 0) { listenBreite((ev.clientX - r.left) / r.width * 100); }
      }
      function los() {
        trenner.removeEventListener("pointermove", ziehen);
        trenner.removeEventListener("pointerup", los);
        trenner.removeEventListener("pointercancel", los);
      }
      trenner.addEventListener("pointermove", ziehen);
      trenner.addEventListener("pointerup", los);
      trenner.addEventListener("pointercancel", los);
    });
    trenner.addEventListener("keydown", function (e) {
      var jetzt = parseFloat(trenner.getAttribute("aria-valuenow")) || 50;
      if (e.key === "ArrowLeft") { e.preventDefault(); listenBreite(jetzt - 5); }
      if (e.key === "ArrowRight") { e.preventDefault(); listenBreite(jetzt + 5); }
    });
    trenner.addEventListener("dblclick", function () { listenBreite(50); });
    if (typeof ResizeObserver !== "undefined") { new ResizeObserver(listenSchmal).observe(el("orbitlisten")); }
    window.addEventListener("resize", listenSchmal);
  }
  if (el("sf-update")) {
    el("sf-update").addEventListener("click", function () {
      var ziel = filter ? " für das Projekt " + filter : "";
      fragen("Bitte prüfe, welche gemergten Lab-Änderungen" + ziel + " bereit für das Schaufensterrepo (agentic-ai-software-engineering) sind, und erstelle einen kurzen Plan vor der Übernahme.");
    });
  }

  // --- Schließbare Detailkarte im Pult (Abschnitt 5 / Schritt 2) ---------------------------------
  var nachtragLauf = 0;
  function nachtragSchluessel(z) {
    return "orbi.beleg." + JSON.stringify([z.thema,z.issue,z.branch,z.worktree,z.harness]);
  }
  function belegJetzt(z) {
    // Erst beim Klick lesen: Die Detailkarte kann vor dem letzten Versand gezeichnet worden sein (#341).
    try { return sessionStorage.getItem(nachtragSchluessel(z)); } catch (_) { return null; }
  }
  function nachtragOeffnen(ziel, beleg) {
    var dlg = el("nachtrag"), text = el("nachtrag-text"), status = el("nachtrag-status");
    var weiter = el("nachtrag-ok"), zurueck = el("nachtrag-zurueck"), ende = el("nachtrag-ende");
    var freigabe = "", fertig = false, wartet = false;
    function anzeigen(z) {
      el("nachtrag-ziel").textContent = z.thema + " · #" + z.issue + " · " + NAME[z.harness] + " · Hauptchat";
      el("nachtrag-branch").textContent = z.branch + " · " + z.worktree;
    }
    function eingabe() {
      freigabe = ""; text.readOnly = false; zurueck.hidden = true;
      weiter.textContent = "Ziel prüfen"; weiter.disabled = !text.value.trim();
      status.textContent = "Nur technische Ergänzungen. Bitte keine privaten Daten eingeben.";
    }
    var lauf = ++nachtragLauf;
    async function verfolgen(id) {
      if (!dlg.open || lauf !== nachtragLauf) return;
      var erneut = true;
      try {
        var r = await fetch("/api/orbi/nachtrag/status", {
          method:"POST", headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify({beleg:id})
        });
        var d = await r.json();
        if (!dlg.open || lauf !== nachtragLauf) return;
        if (r.status === 409) {
          status.textContent = d.fehler || "Nachweis nicht verfügbar."; return;
        }
        if (!r.ok || !d.zeit || !d.meldung) throw Error();
        var uhr = new Date(d.zeit).toLocaleTimeString("de-DE");
        var zeile = uhr + " · " + d.meldung;
        if (status.textContent !== zeile) status.textContent = zeile;
        erneut = d.status !== "umgesetzt";
      } catch (_) {
        if (lauf === nachtragLauf) status.textContent = "Status nicht erreichbar. Kein erneuter Versand.";
      }
      if (erneut && dlg.open && lauf === nachtragLauf) setTimeout(function () { verfolgen(id); }, 4000);
    }
    function ergebnis(meldung, id) {
      fertig = true;
      status.textContent = meldung + " Ob der Chat sie gelesen und umgesetzt hat, steht gleich hier.";
      if (id) {
        try { sessionStorage.setItem(nachtragSchluessel(ziel), id); } catch (_) {}
        verfolgen(id);
      }
      ende.textContent = "Schließen"; weiter.hidden = true; zurueck.hidden = true;
    }
    anzeigen(ziel);
    text.value = ""; weiter.hidden = false; ende.textContent = "Abbrechen";
    text.hidden = !!beleg;
    dlg.querySelector("label").hidden = !!beleg;
    el("nachtrag-titel").textContent = beleg ? "Letzter Nachtrag" : "Nachtrag über Orbi";
    eingabe();
    text.oninput = function () { if (!text.readOnly) weiter.disabled = !text.value.trim(); };
    zurueck.onclick = function () { eingabe(); text.focus(); };
    ende.onclick = function () { if (!wartet) dlg.close(); };
    dlg.oncancel = function (e) { if (wartet) e.preventDefault(); };
    dlg.onclose = function () {
      // Ein verzögertes close darf einen inzwischen neu geöffneten Entwurf nicht leeren.
      if (!dlg.open) { freigabe = ""; text.value = ""; }
    };
    weiter.onclick = async function () {
      if (wartet || fertig || !text.value.trim()) return;
      var senden = !!freigabe;
      wartet = true; text.readOnly = true; weiter.disabled = ende.disabled = zurueck.disabled = true;
      status.textContent = senden ? "Ziel erneut prüfen und senden …" : "Aktiven Hauptchat prüfen …";
      var body = senden ? {freigabe:freigabe, text:text.value} : {ziel:ziel, text:text.value};
      try {
        var r = await fetch("/api/orbi/nachtrag/" + (senden ? "freigeben" : "vorschau"), {
          method:"POST", headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify(body)
        });
        var d = await r.json();
        if (!r.ok) {
          if (senden && r.status !== 409) throw Error();
          eingabe(); status.textContent = d.fehler || "Ziel nicht prüfbar.";
        } else if (senden) {
          ergebnis(d.meldung || "Ob die Nachricht ankam, ist unklar. Sieh bitte erst im Chat nach, bevor du sie noch einmal schickst.", d.beleg);
        } else {
          if (!d.freigabe || !d.ziel) throw Error();
          anzeigen(d.ziel); freigabe = d.freigabe;
          status.textContent = "Ziel geprüft. Freigabe gilt 90 Sekunden für diesen Text.";
          weiter.textContent = "Einmal senden"; zurueck.hidden = false;
        }
      } catch (_) {
        if (senden) ergebnis("Ob die Nachricht ankam, ist unklar. Sieh bitte erst im Chat nach, bevor du sie noch einmal schickst.");
        else { eingabe(); status.textContent = "Zielprüfung nicht erreichbar."; }
      } finally {
        wartet = false; ende.disabled = zurueck.disabled = false;
        weiter.disabled = fertig || !text.value.trim();
      }
    };
    dlg.showModal();
    if (beleg) { ergebnis("Nachweis wird geprüft.", beleg); ende.focus(); }
    else text.focus();
  }
  function auftragChatWahl(inh, akt, flug) {
    if (!flug || !flug.issue || !flug.worktree || !flug.branch || board.stand_alter_s > 60 || board.signal_fehler ||
        !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname)) return;
    var ziel = {thema:flug.thema, issue:flug.issue, branch:flug.branch, worktree:flug.worktree};
    var zugeordnet = flug.zugeordnet;
    var kandidaten = (flug.chat_kandidaten || []);
    if (!zugeordnet && !kandidaten.length) return;
    var box = knoten("div", undefined, inh, "chatwahl");
    if (zugeordnet) {
      var lage = zugeordnet.aktiv ? (zugeordnet.text || "aktiv") : ("ruht" + (zugeordnet.zeit ? " · " + signalZeit(zugeordnet) : ""));
      knoten("span", "Zugeordneter Chat · " + (NAME[harnessSchluessel(zugeordnet.harness)] || zugeordnet.harness) +
        " · " + lage + (zugeordnet.abweichend ? " · abweichender Startordner" : ""), box);
      if (zugeordnet.oeffnen) {
        var oeffnen = knoten("button", "Originalchat öffnen", akt);
        oeffnen.type = "button";
        oeffnen.onclick = async function () {
          oeffnen.disabled = true;
          try {
            var r = await fetch("/api/auftrag/chat/oeffnen", {method:"POST",
              headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
              body:JSON.stringify({ziel:ziel})});
            var d = await r.json();
            if (!r.ok || !d.id) throw Error(d.fehler || "Originalchat nicht geöffnet.");
            detailZeigen(null);
            fokusZeigen(flug.thema, d.programm);
            terminalVerbinden(d.id, d.programm);
          } catch (e) {
            oeffnen.disabled = false;
            meldung.textContent = e.message || "Originalchat nicht geöffnet.";
          }
        };
      }
      var loesenBtn = knoten("button", "Zuordnung lösen", box);
      loesenBtn.type = "button";
      var meldung = knoten("span", "Widerrufbar · Aktivität nur aus belegter Messung", box);
      loesenBtn.onclick = async function () {
        loesenBtn.disabled = true;
        try {
          var r = await fetch("/api/auftrag/chat", {method:"POST",
            headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
            body:JSON.stringify({ziel:ziel, loesen:true})});
          if (!r.ok) throw Error();
          if (box.isConnected) detailZeigen(null);
          await signaleLaden();
        } catch (e) { loesenBtn.disabled = false; meldung.textContent = "Zuordnung nicht gelöst. Bitte Karte neu öffnen."; }
      };
      return;
    }
    knoten("span", "Aktiven Chat diesem Arbeitsauftrag (#" + flug.issue + ") zuordnen", box);
    var wahl = knoten("select", undefined, box);
    wahl.setAttribute("aria-label", "Chat für Arbeitsauftrag auswählen");
    knoten("option", "Chat auswählen …", wahl).value = "";
    kandidaten.forEach(function (k) {
      var zeitText = k.zeit ? signalZeit(k) : "ohne Zeit";
      var text = (NAME[harnessSchluessel(k.harness)] || k.harness) + " · " + (k.aktiv ? (k.text || "aktiv") : "ruht") +
        " · " + zeitText + (k.abweichend ? " · abweichender Startordner" : "");
      knoten("option", text, wahl).value = k.id;
    });
    var bindenBtn = knoten("button", "Chat zuordnen", box);
    bindenBtn.type = "button"; bindenBtn.disabled = true;
    wahl.onchange = function () { bindenBtn.disabled = !wahl.value; };
    var hinweis = knoten("span", "Explizit & widerrufbar · keine automatische Bindung bei Mehrdeutigkeit", box);
    bindenBtn.onclick = async function () {
      if (!wahl.value) return;
      bindenBtn.disabled = true;
      try {
        var r = await fetch("/api/auftrag/chat", {method:"POST",
          headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify({ziel:ziel, chat_id:wahl.value})});
        var d = await r.json();
        if (!r.ok) throw Error(d.fehler || "Zuordnung nicht gespeichert.");
        if (box.isConnected) detailZeigen(null);
        await signaleLaden();
      } catch (e) { bindenBtn.disabled = false; hinweis.textContent = e.message || "Zuordnung nicht gespeichert."; }
    };
  }
  function chatWahl(inh, flug) {
    if (!flug.issue || board.stand_alter_s > 60 || board.signal_fehler ||
        !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname)) return;
    var frei = (board.chatstand || []).filter(function (a) { return a.waehlbar; });
    if (!flug.quelle && (!frei.length || flug.status !== "unbekannt")) return;
    var box = knoten("div", undefined, inh, "chatwahl");
    var ziel = {thema:flug.thema, branch:flug.branch, worktree:flug.worktree, issue:flug.issue};
    knoten("span", flug.quelle ? "Angezeigt · " + flug.quelle + " · " + flug.harness :
      "Laufenden Chat bei #" + flug.issue + " anzeigen · keine Steuerrechte", box);
    var wahl, knopf;
    if (!flug.quelle) {
      wahl = knoten("select", undefined, box);
      wahl.setAttribute("aria-label", "Aktiven Chat auswählen");
      knoten("option", "Chat auswählen …", wahl).value = "";
      frei.forEach(function (a, i) {
        knoten("option", a.thema + " · " + a.harness + " · " + signalZeit(a), wahl).value = String(i);
      });
      wahl.onchange = function () { knopf.disabled = wahl.value === ""; };
    }
    knopf = knoten("button", flug.quelle ? "Zuordnung lösen" : "Chat anzeigen", box);
    knopf.type = "button"; knopf.disabled = !flug.quelle;
    var meldung = knoten("span", "Bis zum Laufende, Wechsel oder Neustart · höchstens 1 Stunde", box);
    knopf.onclick = async function () {
      var daten = {ziel:ziel};
      if (flug.quelle) daten.loesen = true;
      else {
        var a = frei[wahl.value];
        if (!a) return;
        Object.assign(daten, {quelle:a.thema, harness:a.harness, zeit:a.angebot_seit});
      }
      knopf.disabled = true;
      try {
        var r = await fetch("/api/anzeige/chat", {method:"POST",
          headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify(daten)});
        if (!r.ok) throw Error();
        if (box.isConnected) detailZeigen(null);
        await signaleLaden();
      } catch (e) { meldung.textContent = "Zuordnung nicht bestätigt. Bitte Karte neu öffnen."; }
    };
  }
  function issueNr(nr) {
    return ((board && board.issues) || []).filter(function (i) { return i.nummer === nr; })[0] || null;
  }
  // #395: Überblick statt Überschrift. Ziel und Plan stehen in der GitHub-Aufgabe, der Stand kommt aus Git und Chat.
  function danach(projekt, nr) {
    var liste = wartend(projekt), begonnen = begonneneIssues(board || {});
    liste = liste.filter(function (n) { return n === nr || !begonnen[n]; });
    var folge = issueNr(liste[liste.indexOf(nr) + 1]);
    return folge ? "#" + folge.nummer + " " + kurzTitel(folge.titel) : "";
  }
  // #792: Was der Knopf an einer Karte vorliest. Bewusst nur Titel und Texte von GitHub, nie eine Frage aus einem Chat.
  function kartenText(daten) {
    var k = (daten.issue || {}).kurz, z = [daten.titel];
    function punkte(wort, liste) {
      if (!liste || !liste.length) { return; }
      z.push(wort + ": " + liste.filter(function (s) { return s.fertig; }).length + " von " + liste.length + " erledigt.");
      liste.forEach(function (s) { z.push((s.fertig ? "Erledigt: " : "Offen: ") + s.text); });
    }
    if (k) { z.push(k.worum, k.davon, k.wie); punkte("Plan", k.plan); punkte("Testkriterien", k.test); }
    else if (daten.issue) { z.push("Für diese Aufgabe gibt es noch keine Kurzfassung."); }
    else { z = z.concat((daten.zeilen || []).filter(function (t) { return t && !/^(Branch|Arbeitsordner|Labels): |Antworte bitte im Chat/.test(t); })); }
    return z.filter(Boolean).map(function (t) { return /[.!?:]$/.test(String(t).trim()) ? t : t + "."; }).join("\n");
  }
  function kurzZeigen(eltern, issue, projekt, jetzt) {
    var box = knoten("div", undefined, eltern, "kurz"), k = issue.kurz || {};
    function zeile(frage, text) { if (text) { knoten("b", frage, box); knoten("div", text, box); } }
    if (!issue.kurz) { knoten("div", "Für diese Aufgabe gibt es noch keine Kurzfassung.", box); }
    zeile("Worum geht es?", k.worum);
    zeile("Was hast du davon?", k.davon);
    zeile("Wie funktioniert es?", k.wie);
    function haken(frage, punkte, wort) {
      if (!punkte || !punkte.length) { return; }
      knoten("b", frage + " · " + punkte.filter(function (s) { return s.fertig; }).length + " von " + punkte.length + " " + wort, box);
      var liste = knoten("ul", undefined, box);
      punkte.forEach(function (s) { knoten("li", (s.fertig ? "✓ " : "○ ") + s.text, liste, s.fertig ? "fertig" : ""); });
    }
    haken("Plan", k.plan, "erledigt");
    haken("Testkriterien", k.test, "belegt");
    zeile("Jetzt gerade", jetzt);
    zeile("Danach", danach(projekt, issue.nummer));
  }
  // #532: Wann ein Issue angelegt und zuletzt bearbeitet wurde. Fehlt eine Zeit, steht nichts da.
  function tagKurz(iso, jetzt) {
    var d = new Date(iso), heute = jetzt || new Date();
    if (!iso || isNaN(d)) { return ""; }
    var gestern = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate() - 1);
    var uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    if (d.toDateString() === heute.toDateString()) { return "heute " + uhr; }
    if (d.toDateString() === gestern.toDateString()) { return "gestern " + uhr; }
    return d.toLocaleDateString("de-DE", d.getFullYear() === heute.getFullYear() ? { day: "2-digit", month: "2-digit" } :
      { day: "2-digit", month: "2-digit", year: "numeric" });
  }
  function issueZeiten(issue, jetzt) {
    var an = tagKurz(issue.erstellt, jetzt), neu = tagKurz(issue.aktualisiert, jetzt);
    var gleich = Math.abs(Date.parse(issue.aktualisiert) - Date.parse(issue.erstellt)) < 60000;     // nur angelegt, nie angefasst
    return [an ? "angelegt " + an : "", neu && !(an && gleich) ? "bearbeitet " + neu : ""].filter(Boolean).join(" · ");
  }
  function issueZeitVoll(issue) {
    function voll(iso) { return new Date(iso).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" }); }
    return [["Angelegt: ", issue.erstellt], ["Zuletzt bearbeitet: ", issue.aktualisiert]].filter(function (z) { return z[1] && !isNaN(Date.parse(z[1])); })
      .map(function (z) { return z[0] + voll(z[1]); });
  }
  function issueZeitZeigen(k, issue) {
    var text = issueZeiten(issue);
    if (text) { knoten("div", text, k, "issue-zeit").title = issueZeitVoll(issue).join("\n"); }
  }
  function worumZeigen(k, issue) {
    if (issue && issue.kurz && issue.kurz.worum) {
      k.insertBefore(knoten("div", issue.kurz.worum, null, "worum"), k.children[1] || null);
    }
  }
  // #451: das laufende Protokoll der Aufgabe, lokal gelesen
  async function commitsZeigen(eltern, ordner) {
    var box = knoten("div", undefined, eltern, "commits");
    knoten("b", "Commits", box);
    var hinweis = knoten("div", "werden gelesen …", box, "detail-zeile"), d;
    try {
      var r = await fetch("/api/commits?ordner=" + encodeURIComponent(ordner), { headers: { Authorization: "Bearer " + token() } });
      d = await r.json();
      if (!r.ok) { d = { commits: [], grund: d.fehler }; }
    } catch (e) { d = { commits: [], grund: "Die Commits ließen sich gerade nicht lesen." }; }
    if (!box.isConnected) { return; }
    hinweis.textContent = d.grund || (d.ordner ? "Dateien unter " + d.ordner : "");
    d.commits.forEach(function (c) {
      var z = knoten("details", undefined, box);
      knoten("summary", zeitKurz(c.zeit) + " · " + commitText(c.betreff) + " (" + c.dateien_anzahl + (c.dateien_anzahl === 1 ? " Datei)" : " Dateien)"), z);
      c.dateien.forEach(function (name) { knoten("div", name, z, "datei"); });
      if (c.dateien_anzahl > c.dateien.length) { knoten("div", "und " + (c.dateien_anzahl - c.dateien.length) + " weitere", z, "datei"); }
    });
    if (d.mehr) { knoten("div", "Ältere Commits stehen auf GitHub.", box, "detail-zeile"); }
  }
  // #437: Text von GitHub als Seite. Es entstehen nur feste Bausteine mit reinem Text, nie HTML aus dem Text.
  function textTeile(eltern, text) {
    var muster = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https:\/\/[^\s)]+)\)|(https:\/\/[^\s<>)]+)/g, ab = 0, m;
    while ((m = muster.exec(text))) {
      if (m.index > ab) { knoten("span", text.slice(ab, m.index), eltern); }
      if (m[1]) { knoten("code", m[1], eltern); }
      else if (m[2]) { knoten("strong", m[2], eltern); }
      else {
        var a = knoten("a", m[3] || m[5], eltern);
        a.href = m[4] || m[5]; a.target = "_blank"; a.rel = "noopener noreferrer"; a.title = a.href;
      }
      ab = muster.lastIndex;
    }
    if (ab < text.length) { knoten("span", text.slice(ab), eltern); }
  }
  // #842: Eine Tabelle beginnt mit Kopfzeile und Strichzeile gleicher Breite. Alles andere bleibt Text.
  function tabellenZellen(z) {
    return z.trim().replace(/^\|/, "").replace(/([^\\]|^)\|$/, "$1").split(/(?<!\\)\|/).map(function (t) { return t.trim().replace(/\\\|/g, "|"); });
  }
  function tabelleLesen(zeilen, ab) {
    if (zeilen[ab].indexOf("|") < 0 || !/^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(zeilen[ab + 1] || "") || zeilen[ab + 1].indexOf("|") < 0) { return null; }
    var kopf = tabellenZellen(zeilen[ab]), striche = tabellenZellen(zeilen[ab + 1]), reihen = [], i = ab + 2;
    if (kopf.length !== striche.length) { return null; }
    for (; i < zeilen.length && zeilen[i].trim() && zeilen[i].indexOf("|") >= 0; i++) { reihen.push(tabellenZellen(zeilen[i])); }
    return { kopf: kopf, reihen: reihen, ende: i, rechts: striche.map(function (s) { return /^-+:$/.test(s); }) };
  }
  function tabelleBauen(eltern, t) {
    var tab = knoten("table", undefined, knoten("div", undefined, eltern, "tabelle"));
    function reihe(teil, tag, zellen) {
      var tr = knoten("tr", undefined, teil);
      t.kopf.forEach(function (_, n) { textTeile(knoten(tag, undefined, tr, t.rechts[n] ? "rechts" : ""), zellen[n] || ""); });
    }
    reihe(knoten("thead", undefined, tab), "th", t.kopf);
    var rumpf = knoten("tbody", undefined, tab);
    t.reihen.forEach(function (r) { reihe(rumpf, "td", r); });
  }
  function textMitTabellen(eltern, text) {      // Orbis Blasen: Text bleibt, wie er ist, nur Tabellen werden gebaut
    var zeilen = String(text).split("\n"), offen = [], i = 0, t;
    function weg() { if (offen.join("").trim()) { eltern.appendChild(document.createTextNode(offen.join("\n"))); } offen = []; }
    while (i < zeilen.length) {
      if ((t = tabelleLesen(zeilen, i))) { weg(); tabelleBauen(eltern, t); i = t.ende; } else { offen.push(zeilen[i++]); }
    }
    weg();
  }
  function textBauen(eltern, text) {
    var liste = null, art = "", absatz = [], code = null, bis = 0, tab;
    function absatzZu() { if (absatz.length) { textTeile(knoten("p", undefined, eltern), absatz.join("\n")); absatz = []; } }
    function zu() { absatzZu(); liste = null; art = ""; }
    String(text || "").replace(/<!--[\s\S]*?-->/g, "").split("\n").forEach(function (z, i, alle) {
      var m;
      if (i < bis) { return; }      // gehört schon zur Tabelle
      if (/^\s*```/.test(z)) {
        if (code) { knoten("pre", code.join("\n"), eltern); code = null; } else { zu(); code = []; }
      } else if (code) { code.push(z); }
      else if (!z.trim()) { zu(); }
      else if ((tab = tabelleLesen(alle, i))) { zu(); tabelleBauen(eltern, tab); bis = tab.ende; }
      else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(z)) { zu(); knoten("hr", undefined, eltern); }
      else if ((m = /^#{1,6}\s+(.*)$/.exec(z))) { zu(); textTeile(knoten("h4", undefined, eltern), m[1]); }
      else if ((m = /^>\s?(.*)$/.exec(z))) { zu(); textTeile(knoten("blockquote", undefined, eltern), m[1]); }
      else if ((m = /^\s*(?:([-*+])|\d+[.)])\s+(.*)$/.exec(z))) {
        absatzZu();
        if (!liste || art !== (m[1] ? "ul" : "ol")) { art = m[1] ? "ul" : "ol"; liste = knoten(art, undefined, eltern); }
        var haken = /^\[([ xX])\]\s+(.*)$/.exec(m[2]), fertig = haken && haken[1] !== " ";
        var li = knoten("li", undefined, liste, haken ? "haken" + (fertig ? " fertig" : "") : "");
        textTeile(li, haken ? (fertig ? "☑ " : "☐ ") + haken[2] : m[2]);
      } else if (liste && /^\s+/.test(z)) { textTeile(liste.lastChild, " " + z.trim()); }      // Fortsetzung eines Punkts
      else { liste = null; absatz.push(z.trim()); }
    });
    if (code) { knoten("pre", code.join("\n"), eltern); }
    zu();
  }
  var beschrEntwurf = {};      // Angefangenes übersteht das Schließen der Karte, gespeichert wird nur auf Klick
  async function beschreibungZeigen(eltern, ziel) {
    var box = knoten("div", undefined, eltern, "beschr"), schluessel = ziel.art + "-" + ziel.nummer, d;
    var name = (ziel.art === "pr" ? "Pull Request #" : "Issue #") + ziel.nummer;
    knoten("b", "Beschreibung · " + name, box);
    var hinweis = knoten("div", "wird von GitHub gelesen …", box, "detail-zeile");
    function kopfzeilen() { return { Authorization: "Bearer " + token(), "Content-Type": "application/json" }; }
    try {
      var r = await fetch("/api/beschreibung?art=" + ziel.art + "&nummer=" + ziel.nummer, { headers: kopfzeilen() });
      d = await r.json();
      if (!r.ok) { throw new Error(d.fehler); }
    } catch (e) { if (box.isConnected) { hinweis.textContent = e.message || "Die Beschreibung ließ sich gerade nicht lesen."; } return; }
    if (!box.isConnected) { return; }
    function lesen(meldung) {
      leeren(box); knoten("b", "Beschreibung · " + name, box);
      if (meldung) { knoten("div", meldung, box, "detail-zeile"); }
      knoten("p", undefined, box).appendChild(knoten("strong", d.titel));
      if (d.text.trim()) { textBauen(box, d.text); } else { knoten("div", "Noch keine Beschreibung.", box, "detail-zeile"); }
      var leiste = knoten("div", undefined, box, "detail-aktionen");
      steuerKnopf(leiste, beschrEntwurf[schluessel] ? "Entwurf weiterschreiben" : "Bearbeiten", function () { bearbeiten(null); });
      if (d.url) { var a = knoten("a", "Auf GitHub öffnen ↗", leiste); a.href = d.url; a.target = "_blank"; a.rel = "noopener"; }
      if (d.text.trim()) { lautKnopf(leiste, d.titel + ".\n" + d.text); }
    }
    function bearbeiten(fremd) {
      var e = beschrEntwurf[schluessel] || (beschrEntwurf[schluessel] = { titel: d.titel, text: d.text, fassung: d.fassung });
      leeren(box); knoten("b", "Beschreibung ändern · " + name, box);
      if (fremd) {
        var f = knoten("div", undefined, box, "fremd");
        knoten("strong", "Auf GitHub steht inzwischen ein anderer Text. Es wurde nichts überschrieben.", f);
        knoten("p", undefined, f).appendChild(knoten("strong", fremd.titel));
        textBauen(f, fremd.text);
        var wahl = knoten("div", undefined, f, "detail-aktionen");
        steuerKnopf(wahl, "Text von GitHub nehmen", function () { delete beschrEntwurf[schluessel]; d = fremd; lesen("Dein Entwurf ist verworfen."); });
        steuerKnopf(wahl, "Meinen Text behalten und darüber speichern", function () { e.fassung = fremd.fassung; senden(); });
        knoten("b", "Dein Text", box);
      }
      var tl = knoten("label", "Titel", box), ti = knoten("input", undefined, tl), xl = knoten("label", "Beschreibung", box), tx = knoten("textarea", undefined, xl);
      ti.maxLength = 200; ti.value = e.titel; tx.value = e.text;
      ti.addEventListener("input", function () { e.titel = ti.value; });
      tx.addEventListener("input", function () { e.text = tx.value; });
      var stand = knoten("div", "Das Repo ist öffentlich: Gespeichertes kann jeder lesen.", box, "detail-zeile"); stand.setAttribute("role", "status");
      var leiste = knoten("div", undefined, box, "detail-aktionen"), ok = steuerKnopf(leiste, "Auf GitHub speichern", senden);
      steuerKnopf(leiste, "Abbrechen", function () { delete beschrEntwurf[schluessel]; lesen(""); });
      tx.focus();
      async function senden() {
        ok.disabled = true; stand.textContent = "Wird gespeichert …";
        try {
          var r = await fetch("/api/beschreibung", { method: "POST", headers: kopfzeilen(),
            body: JSON.stringify({ art: ziel.art, nummer: ziel.nummer, titel: e.titel, text: e.text, fassung: e.fassung }) });
          var x = await r.json();
          if (r.status === 409 && x.stand) { if (box.isConnected) { bearbeiten(x.stand); } return; }
          if (!r.ok) { throw new Error(x.fehler || "Nicht gespeichert."); }
          delete beschrEntwurf[schluessel]; d = x;
          if (box.isConnected) { lesen("Auf GitHub gespeichert."); }
          laden();
        } catch (err) { ok.disabled = false; stand.textContent = err.message || "Nicht gespeichert."; stand.classList.add("einst-warnung"); }
      }
    }
    lesen("");
  }
  function detailZeigen(daten) {
    el("detailkarte").classList.remove("steuerung", "neben");
    el("detailkarte").classList.toggle("breit", !!(daten && daten.beschreibung));
    if (!daten) { el("detailkarte").classList.add("hidden"); return; }
    el("detail-titel").textContent = daten.titel || "";
    var inh = el("detail-inhalt"), akt = el("detail-aktionen");
    leeren(inh); leeren(akt);
    if (daten.issue) {
      kurzZeigen(inh, daten.issue, daten.wartet || daten.thema, typeof daten.jetzt === "function" ? daten.jetzt() : daten.jetzt);
      if (daten.wartet) { sortierKnopf(inh, daten.wartet, daten.issue.nummer, function () { detailZeigen(daten); }); }
    }
    (daten.zeilen || []).forEach(function (z) { if (z) { knoten("div", z, inh, "detail-zeile"); } });
    if (daten.entwurf) {      // #439: diktiert, aber noch nicht bestätigt
      var vor = knoten("div", undefined, inh, "beschr"), rahmen = knoten("div", undefined, vor, "fremd");
      knoten("strong", "Vorschlag, noch nicht gespeichert. Sag „ja“ oder „nein“.", rahmen);
      knoten("p", undefined, rahmen).appendChild(knoten("strong", daten.entwurf.titel));
      textBauen(rahmen, daten.entwurf.text);
    }
    if (daten.titel && !daten.entwurf) { lautKnopf(inh, kartenText(daten)); }
    if (daten.pr) { pruefDetail(inh, daten.pr); rotDetail(inh, daten.pr); }
    if (daten.beschreibung) { beschreibungZeigen(inh, daten.beschreibung); }
    if (daten.commitsVon && !daten.gelandet) { commitsZeigen(inh, daten.commitsVon); }
    if (daten.imLimit) {
      var warn = knoten("div", "⚠ Harness im Limit – das Shuttle treibt farblos im Orbit. Du kannst sofort ein anderes Harness übernehmen lassen oder die Automatik aktivieren.", inh, "detail-zeile");
      warn.style.color = "var(--warn)";
      warn.style.fontWeight = "600";
      var ueBtn = knoten("button", "⇄ Manuell übergeben", akt);
      ueBtn.type = "button";
      ueBtn.addEventListener("click", function () { steuerAktion("uebergabe", null, null); });
      if (daten.thema) {      // #279: auf das eigene Programm warten
        var wartetSchon = ((board.weiterfrei || {})[daten.thema] || {}).phase === "offen";
        steuerKnopf(akt, wartetSchon ? "Nicht mehr warten" : "Weiter, sobald frei …", function () { steuerAktion("weiter_frei", daten.thema, !wartetSchon); });
      }
      var autoBtn = knoten("button", "⚙ Automatik bei Limit einstellen", akt);
      autoBtn.type = "button";
      autoBtn.addEventListener("click", function () { steuerungOeffnen(); });
    }
    if (daten.landung) {
      var ansehen = knoten("button", "▶ Landung ansehen", akt);
      ansehen.type = "button";
      ansehen.addEventListener("click", function () {
        detailZeigen(null);
        if (startRuhe()) { tickerZeigen("Die Bewegung der Shuttles ist ausgeschaltet"); return; }
        landungZeigen(daten.landung);
      });
    }
    if (daten.runde) {
      var runde = knoten("button", "↻ Runde drehen", akt);
      runde.type = "button";
      runde.addEventListener("click", function () {
        detailZeigen(null);
        var sh = shuttles.filter(function (s) { return s.kennung === daten.runde; })[0];
        if (!orbitRunde(sh)) { tickerZeigen(bewegungRuhig() ? "Die Bewegung der Shuttles ist ausgeschaltet" : "Das Shuttle fliegt gerade schon"); }
      });
    }
    if (daten.gelandet && daten.worktree) {
      var aufBtn = knoten("button", "🧹 Worktree aufräumen & nächste Runde", akt);
      aufBtn.type = "button";
      aufBtn.addEventListener("click", function () {
        detailZeigen(null);
        fragen("Bitte prüfe und räume den gemergten Worktree " + daten.worktree + " auf und zeige das nächste offene Issue für " + (daten.thema || "das Projekt") + ".");
      });
    }
    if (daten.nummer) {
      var statusBtn = knoten("button", "Orbi nach Status fragen", akt);
      statusBtn.type = "button";
      statusBtn.addEventListener("click", function () {
        detailZeigen(null);
        fragen("Status #" + daten.nummer);
      });
      var schliessen = knoten("button", "Issue schließen", akt);
      schliessen.type = "button";
      schliessen.addEventListener("click", function () {
        if (window.confirm("Issue #" + daten.nummer + " wirklich schließen?")) {
          detailZeigen(null); issueAktion(daten.nummer, "schliessen");
        }
      });
      var umbenennen = knoten("button", "Umbenennen", akt);
      umbenennen.type = "button";
      umbenennen.addEventListener("click", function () {
        var neu = window.prompt("Neuer Titel für #" + daten.nummer, daten.titel || "");
        if (neu && neu.trim().length >= 3) { detailZeigen(null); issueAktion(daten.nummer, "titel", neu.trim()); }
      });
      // Nur ohne eindeutiges Projekt: Ein GitHub-Etikett legt es fest, da gäbe es nichts zu wählen (#594).
      if (!(daten.issue && issueProjekt(daten.issue))) {
        var zuordnen = knoten("button", "Projekt zuordnen", akt);
        zuordnen.type = "button";
        zuordnen.addEventListener("click", function () { projektDialog(daten.nummer, daten.thema); });
      }
    }
    var flug = daten.thema && belegung(daten.thema);
    if (flug && !daten.gelandet && (daten.nummer ? daten.nummer === flug.issue : daten.worktree === flug.worktree)) {
      auftragChatWahl(inh, akt, flug);
      chatWahl(inh, flug);
      if (flug.erkannt) {      // #444: im Arbeitsordner erkannt, aber noch nicht verbunden
        var fremd = flug.erkannt.quelle;
        knoten("div", "Ein Chat in " + (NAME[harnessSchluessel(flug.erkannt.harness)] || flug.erkannt.harness) + " schreibt in diesem Arbeitsordner" +
          (fremd ? ". Er gehört zum Projekt " + fremd + "." : ", ist aber nicht mit dem Projekt verbunden."), inh, "unter");
        if (!fremd) { steuerKnopf(akt, "Diesen Chat verbinden …", function () { steuerAktion("chat_verbinden", daten.thema, flug.erkannt.id); }); }
      }
      if (flug.status !== "aktiv") {      // #428: Orbi zeigt erst eine Vorschau, ungesicherte Dateien bleiben unberührt
        ["claude", "codex", "agy"].forEach(function (h) {
          steuerKnopf(akt, "In " + (h === "claude" ? "Claude" : NAME[h]) + " fortführen …", function () {
            detailZeigen(null); pultKleinSetzen(false); fragen(daten.thema + " in " + (h === "claude" ? "Claude" : NAME[h]) + " fortführen");
          });
        });
      }
      ["codex", "claude", "agy"].forEach(function (h) {
        var z = {thema:flug.thema, issue:flug.issue, branch:flug.branch, worktree:flug.worktree, harness:h};
        var id = belegJetzt(z);
        if (!id) return;
        var ansehen = knoten("button", "Letzter Nachtrag · " + NAME[h], akt);
        ansehen.type = "button";
        ansehen.onclick = function () { nachtragOeffnen(z, belegJetzt(z) || id); };
      });
    }
    if (flug && !flug.nur_anzeige && flug.status === "aktiv" && flug.issue && board.stand_alter_s <= 60 &&
        !daten.gelandet && !daten.imLimit &&
        (daten.nummer ? daten.nummer === flug.issue : daten.worktree === flug.worktree) &&
        ["codex", "claude", "agy"].includes(harnessSchluessel(flug.harness))) {
      var ziel = {thema:flug.thema, issue:flug.issue, branch:flug.branch,
                  worktree:flug.worktree, harness:harnessSchluessel(flug.harness)};
      var nachtrag = knoten("button", "Nachtrag an Hauptchat", akt);
      nachtrag.type = "button";
      nachtrag.addEventListener("click", function () { nachtragOeffnen(ziel); });
    }
    if (daten.sessionId && daten.harness) {
      var chatRun = knoten("button", "Chat fortsetzen (Terminal)", akt);
      chatRun.type = "button";
      chatRun.addEventListener("click", function () {
        detailZeigen(null);
        fokusZeigen(daten.thema);
        terminalMitResume(daten.harness, daten.sessionId);
      });
    }
    if (daten.thema) {
      var fokusBtn = knoten("button", "Kanban + Chat öffnen", akt);
      fokusBtn.type = "button";
      fokusBtn.addEventListener("click", function () { detailZeigen(null); fokusZeigen(daten.thema, daten.harness); });
      var chatBtn = knoten("button", "Chat / Status zu " + daten.thema + " abfragen", akt);
      chatBtn.type = "button";
      chatBtn.addEventListener("click", function () {
        detailZeigen(null);
        fragen("Wie ist der Stand bei " + daten.thema + "?");
      });
    }
    if (daten.url && !daten.beschreibung) {      // sonst steht der Link unter der Beschreibung
      var a = knoten("a", "Auf GitHub öffnen ↗", akt);
      a.href = daten.url; a.target = "_blank"; a.rel = "noopener";
      a.style.color = "#9fd2ff"; a.style.fontSize = ".74rem"; a.style.alignSelf = "center";
    }
    el("detailkarte").classList.remove("hidden");
  }
  el("detail-zu").addEventListener("click", function () { detailZeigen(null); });
  window.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || el("nachtrag").open || el("kosten-fenster").open) { return; }
    if (fokusProjekt && el("detailkarte").classList.contains("oben") && !el("detailkarte").classList.contains("hidden")) {
      el("detail-zu").click(); return;      // #590: zuerst die Auskunft über dem Kanban
    }
    if (fokusProjekt) { fokusSchliessen(); return; }
    // #344: nur die oberste Ebene – erst die Detailkarte (z 6), dann die Orbit-Listen (z 5)
    if (!el("detailkarte").classList.contains("hidden")) { detailZeigen(null); return; }
    if (listenOffen()) { listenSchliessen(); }
  });

