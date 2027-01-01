  // --- #200: Projekte und Aufgaben ziehen, Projekte einklappen ------------------------------------
  var ziehen = null;           // { art: "projekt" | "aufgabe", wert, projekt }; solange zeichnet die Liste nicht neu
  function projektfolge() { return (board && board.projektfolge) || { folge: [], zu: [], grenze: 3, arbeiten: 0 }; }
  function projektRang(p) { var i = projektfolge().folge.indexOf(p); return i < 0 ? 1000000 : i; }
  // #528: Der letzte Klick gilt, bis der Server ihn bestätigt hat. Ein Board, das vor oder während der Änderung abgerufen wurde
  // oder dem die Einstellung fehlt, lässt die Liste stehen, statt alles auf- oder zuzuklappen.
  var folgeLauf = { projektfolge: 0, reihenfolge: 0 }, folgeOffen = { projektfolge: 0, reihenfolge: 0 };
  function folgeBeginn(feld) { folgeOffen[feld] += 1; folgeLauf[feld] += 1; return folgeLauf[feld]; }
  function folgeEnde(feld, nr, wert) {
    folgeOffen[feld] -= 1;
    if (nr === folgeLauf[feld] && wert) { board[feld] = wert; }      // eine überholte Antwort ändert nichts mehr
  }
  function folgeBewahren(neu, alt, seit) {
    Object.keys(folgeLauf).forEach(function (feld) {
      if (alt && alt[feld] && (!neu[feld] || folgeOffen[feld] || folgeLauf[feld] !== seit[feld])) { neu[feld] = alt[feld]; }
    });
    return neu;
  }
  function folgeSenden(pfad, daten, feld, vorher) {
    var nr = folgeBeginn(feld);
    return fetch(pfad, { method: "POST", body: JSON.stringify(daten),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (x) {
        if (!r.ok || !x[feld]) { throw new Error(x.fehler || "Nicht gespeichert"); }
        folgeEnde(feld, nr, x[feld]); dockZeigen();
      }); })
      .catch(function (err) { folgeEnde(feld, nr, vorher); fehlerZeigen(err.message); dockZeigen(); });
  }
  function anStelle(liste, wert, ziel, danach) {     // neue Reihenfolge, wenn wert vor oder hinter ziel landet
    var rest = liste.filter(function (x) { return x !== wert; }), i = rest.indexOf(ziel);
    if (i < 0) { return liste; }
    rest.splice(danach ? i + 1 : i, 0, wert);
    return rest;
  }
  function sichtbareProjekte() {
    return Array.prototype.map.call(el("sp-auftraege").querySelectorAll(".gruppe.projekt"), function (g) { return g.dataset.projekt; });
  }
  // #438: Früher zählte nur die untere Hälfte einer Projektüberschrift. Über den Aufgaben eines Projekts sprang das gezogene
  // Projekt zurück. Jetzt nimmt das ganze Projekt an, und die Richtung entscheidet: nach unten dahinter, nach oben davor.
  function ziehbar(k, art, wert, projekt) {
    k.draggable = true;
    nimmtAn(k, art, wert, projekt);
    k.addEventListener("dragstart", function (ev) {
      ziehen = { art: art, wert: wert, projekt: projekt };
      ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", String(wert));
      k.classList.add("gezogen"); ev.stopPropagation();
    });
    k.addEventListener("dragend", function () { ziehen = null; dockZeigen(); });
  }
  function nimmtAn(k, art, wert, projekt) {
    function passtZiel() { return ziehen && ziehen.art === art && ziehen.wert !== wert && (art === "projekt" || ziehen.projekt === projekt); }
    function unten() {
      var liste = art === "projekt" ? sichtbareProjekte() : wartend(projekt);
      return liste.indexOf(ziehen.wert) < liste.indexOf(wert);
    }
    function saubern() { k.classList.remove("ziel-davor", "ziel-danach"); }
    k.addEventListener("dragleave", saubern);
    k.addEventListener("dragover", function (ev) {
      if (!passtZiel()) { return; }
      ev.preventDefault(); saubern(); k.classList.add(unten() ? "ziel-danach" : "ziel-davor");
    });
    k.addEventListener("drop", function (ev) {
      if (!passtZiel()) { return; }
      ev.preventDefault();
      var quelle = ziehen.wert, danach = unten(); ziehen = null;
      if (art === "projekt") { projekteOrdnen(anStelle(sichtbareProjekte(), quelle, wert, danach)); return; }
      var neu = anStelle(wartend(projekt), quelle, wert, danach), nach = neu[neu.indexOf(quelle) + 1];
      folgeSenden("/api/issue/folge", { nummer: quelle, vor: nach === undefined ? null : nach }, "reihenfolge");
    });
  }
  function projekteOrdnen(liste) {
    var vorher = projektfolge();
    board.projektfolge = Object.assign({}, vorher, { folge: liste });    // sofort zeigen, Server bestätigt
    dockZeigen();
    return folgeSenden("/api/projekt/folge", { folge: liste }, "projektfolge", vorher);
  }
  function geparktListe() {
    var alle = (board && board.geparkt) || {};
    return Object.keys(alle).map(function (nr) { return alle[nr]; }).filter(function (z) { return z.phase !== "gebeten"; }).sort(      // #694: gebeten ist noch nicht geparkt
      function (x, y) { return x.zeit - y.zeit; });
  }
  // #940: Der normale Entwurf bleibt von einer gezielten Antwort getrennt.
  var parkZiel = null;
  function parkPasst(f) {
    var treffer = ((board && board.fragen) || []).filter(function (x) {
      if (f.art === "geparkt") { return x.issue === f.issue; }
      return (f.art === "chat" || f.art === "offen") && x.art === f.art && x.projekt === f.projekt &&
        x.issue === f.issue && x.zeit === f.zeit && x.frage === f.frage;
    });
    var z = treffer[0];
    return treffer.length === 1 && z.art === f.art && z.projekt === f.projekt &&
      z.zeit === f.zeit && z.frage === f.frage;
  }
  function frageText(platz, text) {
    // Nur Fettdruck auszeichnen. Auch in einer Chatfrage ist HTML immer Text.
    String(text).split(/\*\*([^*\n]+)\*\*/g).forEach(function (teil, i) {
      if (teil) { knoten(i % 2 ? "strong" : "span", teil, platz); }
    });
  }
  function frageBinaer(text) {
    var s = text.replace(/\*\*/g, "").trim();
    return /^(ist|sind|hat|haben|kann|können|darf|dürfen|soll|sollen|möchtest|willst)\s[^?!.\n]+\?$/i.test(s) &&
      !/\b(und|oder|welche|welcher|wie|was|warum)\b/i.test(s);
  }
  function frageZeit(zeit) {
    if (!Number.isFinite(zeit)) { return ""; }
    var t = new Date(zeit * 1000);
    if (isNaN(t)) { return ""; }
    var optionen = { hour: "2-digit", minute: "2-digit" };
    if (t.toDateString() === new Date().toDateString()) { return t.toLocaleTimeString("de-DE", optionen); }
    return t.toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });
  }
  function parkZielZeigen() {
    var z = parkZiel, k = el("antwort-ziel");
    leeren(k); k.classList.toggle("hidden", !z);
    if (!z) { return; }
    var f = z.frage;
    var name = parkPasst(f) ? "Antwort an " : "Nicht mehr aktuell · ";
    var beschriftung = knoten("span", name + f.projekt + (f.issue ? " · #" + f.issue : "") + " · ", k);
    frageText(beschriftung, f.frage);
    var ab = knoten("button", "Abbrechen", k);
    ab.type = "button"; ab.disabled = z.sendet;
    ab.addEventListener("click", parkAbbrechen);
  }
  function parkWaehlen(f, entwurf) {
    if (parkZiel || !parkPasst(f) || BILD_ORBI.daten) {
      blase("Bitte die Auswahl, die offene Frage oder den Bildanhang prüfen.", "orbi hinweis"); return;
    }
    var feld = el("orbi-text");
    parkZiel = { frage: f, entwurf: feld.value, sendet: false };
    el("fragen").open = false;
    feld.value = entwurf || ""; parkZielZeigen(); feld.focus();
  }
  function parkAbbrechen() {
    if (!parkZiel || parkZiel.sendet) { return; }
    var feld = el("orbi-text");
    feld.value = parkZiel.entwurf;
    parkZiel = null; parkZielZeigen(); feld.focus();
  }
  function parkSenden(text, bild) {
    var z = parkZiel, f = z.frage, feld = el("orbi-text");
    if (z.sendet || !text) { return; }
    if (!parkPasst(f)) { parkZielZeigen(); blase("Frage nicht mehr offen oder nicht eindeutig. Nichts gesendet.", "orbi hinweis"); return; }
    if (bild || text.length > 1000) { blase("Bitte nur Text mit höchstens 1000 Zeichen senden.", "orbi hinweis"); return; }
    z.sendet = true; feld.readOnly = true; parkZielZeigen();
    var geparkt = f.art === "geparkt", ziel = { projekt: f.projekt, zeit: f.zeit };
    if (!geparkt) { ziel.art = f.art; }
    issueAktion(f.issue || 0, geparkt ? "parkantwort" : "chatantwort", text, function (ok) {
      if (parkZiel !== z) { return; }
      z.sendet = false; feld.readOnly = false;
      if (ok) { parkAbbrechen(); } else { parkZielZeigen(); }
    }, f.frage, ziel);
  }
  // #971: Eine einklappbare Leseliste bei Orbi. Nur das vorhandene Chatfeld nimmt Antworten an.
  function chatFragenZeigen() {
    var feld = el("fragen"), liste = (board && board.fragen) || [];
    if (!feld) { return; }
    var stand = JSON.stringify(liste.map(function (f) { return [f.projekt, f.issue, f.frage, f.art, f.zeit]; }));
    if (feld.dataset.stand === stand) { return; }
    feld.dataset.stand = stand;
    if (parkZiel) { parkZielZeigen(); }
    feld.open = false;
    feld.classList.toggle("hidden", !liste.length);
    var inhalt = feld.querySelector("div");
    leeren(inhalt);
    feld.querySelector("summary").textContent = "Rückfragen · " + liste.length;
    liste.forEach(function (f) {
      var z = knoten("div", undefined, inhalt, "frage");
      var kopf = knoten("div", undefined, z, "frage-kopf");
      knoten("b", f.projekt + (f.issue ? " · #" + f.issue : ""), kopf);
      knoten("small", frageZeit(f.zeit), kopf);
      frageText(knoten("div", undefined, z), f.frage);
      var aktionen = knoten("div", undefined, z, "frage-aktionen");
      function auswahl(name, vorschlag) {
        var b = knoten("button", name, aktionen);
        b.type = "button"; b.disabled = !parkPasst(f);
        if (vorschlag) { b.title = "Ins Chatfeld übernehmen. Erst Senden schickt die Antwort ab."; }
        b.addEventListener("click", function () { parkWaehlen(f, vorschlag); });
      }
      auswahl("Im Chat antworten", "");
      if (frageBinaer(f.frage)) { auswahl("Ja", "Ja"); auswahl("Nein", "Nein"); }
      var chat = knoten("button", "Projektchat öffnen", aktionen);
      chat.type = "button";
      chat.addEventListener("click", function () { feld.open = false; fokusZeigen(f.projekt); });
    });
  }
  // #616: Was nach der laufenden Aufgabe kommt, als ein Satz am Kopf des Projekts. Der Grund steht nur da, wenn es klemmt.
  function folgeSatz(f, laeuft, reihe) {
    if (!f) { return ""; }
    if (laeuft && laeuft !== f.issue) {      // die nächste Aufgabe läuft längst, der alte Auftrag sagt nichts mehr
      var danach = reihe.filter(function (n) { return n !== laeuft; })[0];
      return f.auto && danach ? "Geht nach der laufenden Aufgabe mit #" + danach + " weiter." : "";
    }
    if (f.phase === "offen") { return "Nächste Aufgabe" + (reihe[0] ? " #" + reihe[0] : "") + ": " + (f.satz || f.text); }
    return "Auftrag für #" + f.ziel + ": " + (f.satz || f.text);
  }
  var hinweisOffen = {};      // bleibt beim Auffrischen aufgeklappt
  // #714: Alle Hinweise eines Projekts, der wichtigste zuerst. `dringend` braucht den Nutzer oder erklärt einen Stillstand.
  function projektHinweise(p, grund) {
    var b = board || {}, a = belegung(p), aus = [];
    function von(feld) { return (b[feld] || {})[p]; }
    var liegt = von("auftrag_liegt"), anstoss = von("anstoesse"), wartet = von("chat_wartet"), ziel = von("codexziele");
    var haengt = p === "orbitdesk" && b.eigener_stand;
    if (haengt) {      // #471: neue Version kommt nicht in Betrieb
      aus.push({ text: haengt.text, dringend: true, knopf: haengt.sperre && ["Sperre lösen …", function () { steuerAktion("git_sperre", null, null); }] });
    }
    if (liegt) { aus.push({ text: liegt.text, dringend: true, knopf: ["Mit anderem Programm starten", function () { auftragStarten(liegt.nummer, "auto"); }] }); }      // #694
    // Nutzerfragen stehen bei Orbi. Den bisherigen Fortsetzen-Knopf für konkrete Issues behalten.
    if (anstoss && (anstoss.phase !== "nutzer" || anstoss.issue)) {
      var rueckfrage = anstoss.phase === "nutzer";
      aus.push({ text: rueckfrage ? "Rückfrage bei Orbi · #" + anstoss.issue : anstoss.text + " " + datum(new Date(anstoss.zeit * 1000).toISOString()),
        dringend: !rueckfrage && anstoss.phase !== "uebergeben",
        knopf: anstoss.phase === "nutzer" && anstoss.issue && ["Fortsetzen …", function () { fragen("Projekt " + p + " fortsetzen"); }],      // #717: erst die Vorschau
        mehr: !rueckfrage && anstoss.antwort ? ["Orbi: " + anstoss.antwort] : [] });
    }
    if (wartet) { aus.push({ text: wartet.satz || wartet.text, dringend: true }); }      // #597
    if (ziel) {      // #593
      aus.push({ text: ziel.text, dringend: !!ziel.knopf, knopf: ziel.knopf && ["Ziel fortsetzen", function () { steuerAktion("zielstart", ziel.thema, true); }] });
    }
    var folgt = folgeSatz(von("folgestarts"), a && a.issue, wartend(p));
    if (folgt) { aus.push({ text: folgt }); }
    if (grund) { aus.push({ text: grund }); }
    return aus;
  }
  function hinweiseZeigen(g, p, liste) {
    if (!liste.length) { return; }
    var kasten = knoten("details", undefined, g, "hinweise" + (liste[0].dringend ? " dringend" : ""));
    kasten.open = !!hinweisOffen[p];
    kasten.addEventListener("toggle", function () { hinweisOffen[p] = kasten.open; });
    var kopf = knoten("summary", undefined, kasten);
    knoten("span", liste[0].text, kopf, "erster"); kopf.title = liste[0].text;
    if (liste.length > 1) { knoten("span", "+" + (liste.length - 1), kopf, "mehr"); }
    liste.forEach(function (h, i) {
      if (i) { knoten("div", h.text, kasten); }
      (h.mehr || []).forEach(function (z) { knoten("div", z, kasten); });
      if (h.knopf) {
        var k = knoten("button", h.knopf[0], kasten); k.type = "button";
        k.addEventListener("click", h.knopf[1]);
      }
    });
    ["click", "keydown"].forEach(function (art) { kasten.addEventListener(art, function (ev) { ev.stopPropagation(); }); });
  }
  function projektKopf(l, p, anzahl, grund) {
    var zu = projektfolge().zu.indexOf(p) >= 0, a = belegung(p), g = knoten("div", undefined, l, "gruppe projekt");
    g.dataset.projekt = p; g.tabIndex = 0; g.setAttribute("role", "button"); g.setAttribute("aria-expanded", String(!zu));
    g.title = "Klick klappt ein oder auf. Ziehen oder Alt + Pfeiltaste ändert die Reihenfolge.";
    knoten("span", "⠿", g, "griff"); knoten("span", (zu ? "▸ " : "▾ ") + p + " · " + anzahl, g, "name");
    if (a && a.status === "aktiv" && a.harness) {
      var wer = knoten("span", NAME[a.harness] || a.harness, g, "arbeitet"); wer.title = (NAME[a.harness] || a.harness) + " arbeitet";
      wer.style.setProperty("--ton", farbe(a.harness));
    }
    hinweiseZeigen(g, p, projektHinweise(p, grund));
    function klappen() {
      var stand = projektfolge(), rest = stand.zu.filter(function (x) { return x !== p; });
      board.projektfolge = Object.assign({}, stand, { zu: zu ? rest : rest.concat(p) });
      dockZeigen();
      folgeSenden("/api/projekt/folge", { projekt: p, zu: !zu }, "projektfolge", stand);
    }
    g.addEventListener("click", klappen);
    g.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); klappen(); return; }
      if (!ev.altKey || (ev.key !== "ArrowUp" && ev.key !== "ArrowDown")) { return; }
      ev.preventDefault();
      var liste = sichtbareProjekte(), ziel = liste[liste.indexOf(p) + (ev.key === "ArrowUp" ? -1 : 1)];
      if (!ziel) { return; }
      projekteOrdnen(anStelle(liste, p, ziel, ev.key === "ArrowDown"));
      var neu = el("sp-auftraege").querySelector('[data-projekt="' + p + '"]'); if (neu) { neu.focus(); }
    });
    ziehbar(g, "projekt", p, p);
    return zu;
  }
  function issueWartetSetzen(projekt, nummer, art) {      // #926
    fetch("/api/issue/wartet", { method: "POST", body: JSON.stringify({ projekt: projekt, nummer: nummer, art: art }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (!x.ok || !x.d || !x.d.ok) { blase("Fehler: " + ((x.d && x.d.fehler) || "Nicht gespeichert"), "orbi"); return; }
        if (board && x.d.wartende_issues) { board.wartende_issues = x.d.wartende_issues; }
        blase("✓ " + x.d.text, "orbi");
        laden();
      })
      .catch(function (err) { blase("Fehler: " + err.message, "orbi"); });
  }
  function issueAktion(nummer, aktion, wert, danach, frage, ziel) {
    var warte = blase("…", "orbi");
    fetch("/api/issue/aktion", { method: "POST", body: JSON.stringify({ nummer: nummer, aktion: aktion, wert: wert || "", frage: frage || "", ziel: ziel }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (warte && warte.parentNode) { warte.parentNode.removeChild(warte); }
        if (danach) { danach(!!(d && d.ok)); }
        blase(d && d.ok ? ("✓ " + d.text) : ("Fehler: " + ((d && d.fehler) || "unbekannt")), "orbi");
        laden();
      })
      .catch(function (err) {
        if (warte && warte.parentNode) { warte.parentNode.removeChild(warte); }
        if (danach) { danach(false); }
        blase("Fehler: " + err.message, "orbi");
      });
  }
  function auftragStarten(nummer, harness) {
    reiter(false);
    blase("🚀 Starte Issue #" + nummer + " · " + (harness === "auto" ? "automatisch" : NAME[harness]), "ich");
    var warte = blase("…", "orbi");
    fetch("/api/orbi/starten", { method: "POST", body: JSON.stringify({ issue: nummer, harness: harness }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        el("orbi-liste").removeChild(warte);
        if (!x.ok) { blase("Start: " + (x.d.fehler || "nicht möglich"), "orbi hinweis"); return; }
        var b = blase(x.d.antwort || "(keine Antwort)", "orbi", "Issue · " + (x.d.thema || ""));
        if (x.d.wartet) { gezeigterVorschlag = x.d.vorschlag || ""; bestaetigen(b, "", x.d.vorschlag); }
      })
      .catch(function (err) { warte.lastChild.textContent = "Fehler: " + err.message; });
  }
  // #808: Was wartet, was ist erledigt? Ein Plan sieht nie aus, als wäre er schon gelaufen.
  var PLAN_FRIST = 300000, PLAN_ZEICHEN = { wartet: "⏳", erledigt: "✅", gescheitert: "❌", offen: "⏸", laeuft: "🛠" };
  function planKopf(schritte) {
    function zahl(s) { return schritte.filter(function (x) { return x.stand === s; }).length; }
    var n = schritte.length, wort = n === 1 ? "Ein Schritt" : n + " Schritte";
    if (zahl("wartet")) { return "Noch nichts ausgeführt. " + wort + (n === 1 ? " wartet" : " warten") + " auf dein Ja."; }
    if (zahl("laeuft")) { return "Bestätigt. Ich lege es gerade an."; }      // #857
    if (zahl("erledigt") === n) { return n === 1 ? "Erledigt." : "Alle " + n + " Schritte sind erledigt."; }
    return zahl("erledigt") + " von " + n + " erledigt" + (zahl("gescheitert") ? ", " + zahl("gescheitert") + " gescheitert" : "") + (zahl("offen") ? ", " + zahl("offen") + " nicht ausgeführt" : "") + ".";
  }
  function planZeigen(b, d) {
    var s = d.plan;
    if (!s || !s.length) { return; }
    var wartet = s.some(function (x) { return x.stand === "wartet"; }), gut = s.every(function (x) { return x.stand === "erledigt"; });
    var k = knoten("div", undefined, b, "plan-stand " + (wartet ? "wartet" : s.some(function (x) { return x.stand === "laeuft"; }) ? "laeuft" : gut ? "fertig" : "fehler"));
    knoten("b", planKopf(s), k);
    var einzeln = wartet && s.length > 1 && (d.schritte || []).length === s.length && d.schritte.every(function (x) { return x.werkzeug === "aufgabe_anlegen"; });      // #857
    s.forEach(function (x, i) {
      var zeile = knoten("div", (PLAN_ZEICHEN[x.stand] || "·") + " " + x.text, k);
      if (!einzeln) { return; }
      var ohne = knoten("button", "Weglassen", zeile, "orbi-lieber orbi-ohne"); ohne.type = "button";
      ohne.addEventListener("click", function () { ohne.disabled = true; fragen("Ohne Nummer " + (i + 1), d.vorschlag); });      // gilt nur dem Vorschlag dieser Karte
    });
    if (wartet) {
      k.dataset.vorschlag = d.vorschlag || ""; k.dataset.loeschen = d.loeschen ? "1" : "";
      setTimeout(function () { planEnde(k, "Abgelaufen. Von hier aus wurde nichts ausgeführt."); }, PLAN_FRIST);
    }
  }
  // #857: Was Orbi nebenher tut (ähnliche Issues suchen, anlegen), wird nachgereicht. Klappt das Abholen nicht, bringt es die Chronik.
  function nebenherHolen(id, b, seit) {
    seit = seit || Date.now();
    fetch("/api/orbi/nebenher?id=" + encodeURIComponent(id), { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .catch(function () { return {}; })
      .then(function (d) {
        if (d.fertig) { nebenherZeigen(b, d); }
        else if (Date.now() - seit < 180000) { setTimeout(function () { nebenherHolen(id, b, seit); }, 1000); }
      });
  }
  function nebenherZeigen(b, d) {
    var karte = b.querySelector(".plan-stand");
    if (d.unbekannt || !d.text) { return; }
    if (d.art === "suche") {
      if (!karte || !karte.classList.contains("wartet")) { return; }      // schon beantwortet
      knoten("div", "🔎 " + d.text, karte);
      if (d.nummer) {      // #857
        var lieber = knoten("button", "Bei " + d.nummer + " ergänzen", karte, "orbi-lieber"); lieber.type = "button";
        lieber.addEventListener("click", function () { lieber.disabled = true; fragen("Ergänz es bei Aufgabe " + d.nummer, b.dataset.vorschlag); });      // gilt nur dem Vorschlag dieser Karte
      }
      nachsagen(d.text, "", function () { return karte.classList.contains("wartet"); });
      return;
    }
    if (karte) {
      karte.classList.remove("laeuft"); karte.classList.add(d.ok ? "fertig" : "fehler");
      karte.firstChild.textContent = d.ok ? "Erledigt." : "Das hat nicht geklappt, der Grund steht darunter.";
    }
    if (!(d.ereignisse || []).length) { blase(d.text, "orbi hinweis"); nachsagen(d.text, ""); }
    ereignisseZeigen(d.ereignisse);
    (d.ereignisse || []).forEach(function (e) {
      if (gesagtNr[e.nr]) { return; }
      gesagtNr[e.nr] = true; nachsagen(e.text, e.projekt);
    });
    laden();
  }
  function nachsagen(text, projekt, gilt) {      // im Anruf erst, wenn niemand redet
    var lauf = ruf, bis = Date.now() + 60000;
    if (!lauf) { if (vorlesenAn || ansageDarf(projekt)) { sprechen(text, 600); } return; }
    (function warten() {
      if (ruf !== lauf || Date.now() > bis || (gilt && !gilt())) { return; }
      if (lauf.zustand === "hoeren" && !(lauf.ohr && lauf.ohr.spricht)) { rufAntwort(lauf, text, false, 600); return; }
      setTimeout(warten, 500);
    })();
  }
  function planEnde(k, text) {
    if (!k.classList.contains("wartet")) { return; }
    k.classList.remove("wartet"); k.firstChild.textContent = text;
    var ja = k.parentNode && k.parentNode.querySelector(".orbi-ja");
    if (ja) { ja.remove(); }
  }
  function planAlt(d) {      // was wirklich noch wartet, sagt der PC mit `plan_offen`
    if (typeof d.plan_offen !== "string") { return; }
    Array.prototype.forEach.call(document.querySelectorAll("#orbi-liste .plan-stand.wartet"), function (k) {
      if (k.dataset.vorschlag !== d.plan_offen) {
        planEnde(k, d.wartet ? "Gilt nicht mehr, der neue Vorschlag steht darunter." : d.weg === "bestaetigung" && d.plan ? "Beantwortet, das Ergebnis steht darunter." :
          d.weg === "bestaetigung" ? "Verworfen. Von hier aus wurde nichts ausgeführt." : "Gilt nicht mehr. Von hier aus wurde nichts ausgeführt.");
      } else if (k.parentNode && !k.parentNode.querySelector(".orbi-ja")) {      // etwa „ja“ bei einem Löschplan: er wartet weiter
        gezeigterVorschlag = d.plan_offen;
        bestaetigen(k.parentNode, k.dataset.loeschen ? "löschen" : "ausführen", d.plan_offen, !!k.dataset.loeschen);
      }
    });
  }
  function bestaetigen(b, wort, vorschlag, loeschen) {
    Array.prototype.forEach.call(document.querySelectorAll("#orbi-liste .orbi-ja"), function (alt) { alt.remove(); });   // nur die letzte Frage gilt
    var zeile = knoten("div", undefined, b, "start orbi-ja");
    var ja = knoten("button", "✅ Ja, " + (wort || "starten"), zeile), nein = knoten("button", "✖ Nein", zeile);
    ja.type = nein.type = "button";
    function weg(text) { b.removeChild(zeile); fragen(text, vorschlag); }
    ja.addEventListener("click", function () { weg(loeschen ? "ja, löschen" : "ja"); });
    nein.addEventListener("click", function () { weg("nein"); });
    el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
  }
  function spalte(id, eintraege, bauen, leerText) {
    var l = el(id), stelle = l.scrollTop, innen = {};      // #746: auch jedes aufgeklappte Projekt behält seine Stelle
    Array.prototype.forEach.call(l.querySelectorAll(".aufgaben"), function (a) { innen[a.dataset.aufgaben] = a.scrollTop; });
    leeren(l);
    if (!eintraege.length) { knoten("div", leerText, l, "leer"); return; }
    eintraege.forEach(function (e) { bauen(l, e); });
    Array.prototype.forEach.call(l.querySelectorAll(".aufgaben"), function (a) { a.scrollTop = innen[a.dataset.aufgaben] || 0; });
    if (l.scrollTop !== stelle) { l.scrollTop = stelle; }      // #616: Auffrischen springt nicht nach oben
  }
  function sichtbar(projekt) { return !filter || passt(filter, projekt); }
  // #369: Eine Aufgabe steht genau einmal da. Angefangenes fliegt und steht unter „In Arbeit“, links nur, was noch kommt.
  function angefangen(w) {
    if (!w.branch || w.branch === "main" || w.branch === "detached") { return false; }
    return !!(prVon(w) || issueVon(w) || w.ungesichert > 0 || w.eigene > 0);
  }
  function inArbeit(w) { return angefangen(w) && (zustandVon(w) !== "gelandet" || w.ungesichert > 0); }
  function begonneneIssues(b) {
    var nummern = {};
    (b.worktrees || []).filter(angefangen).concat(b.prs || []).forEach(function (e) {
      var m = /-(\d+)$/.exec(String(e.branch || ""));
      if (m) { nummern[m[1]] = true; }
    });
    return nummern;
  }
  function arbeitName(w) {
    var is = issueVon(w), pr = prVon(w), projekt = w.projekt || "";
    var zweig = String(w.branch || "").replace(/^[^/]*\//, "").replace(/-\d+$/, "");
    if (projekt && zweig.toLowerCase().indexOf(projekt.toLowerCase() + "-") === 0) { zweig = zweig.slice(projekt.length + 1); }
    return (projekt ? projekt + " · " : "") + (is ? "#" + is.nummer + " " + kurzTitel(is.titel) :
      pr ? aufgabeNr(pr) + " " + kurzTitel(pr.titel) : zweig.replace(/-/g, " "));
  }
  function kurzTitel(titel) { return String(titel || "").replace(/^[\w-]+ v\d[\d.]*:\s*/i, ""); }
  function wasFehlt(w) {
    var pr = prVon(w), git = gitStand(w);
    return [git, pr ? "Pull Request · " + (CI_TEXT[pr.ci] || "ohne Prüfung") + " · " + mergePhase(pr, taetigkeitVon(w.projekt, w.name, w.branch)) :
      w.eigene === 0 && w.ungesichert === 0 ? "noch nichts geändert" : ""].filter(Boolean).join(" · ");
  }
  var CI_TEXT = { gruen: "CI grün", rot: "CI rot · Nacharbeit nötig", laeuft: "CI läuft" };
  // #438: Dieselbe Stufe für Shuttle und Projektansicht. „Bereit“ heißt: Prüfung bestanden, und zwar gegen das heutige main (#466).
  var PR_STUFEN = [["loesen", "Etwas zu lösen"], ["laeuft", "Prüfung läuft"], ["bereit", "Bereit zum Merge"]];
  function prStufe(pr) {
    if (pr.ci === "rot" || pr.entwurf || pr.freigabe_fehlt || pr.merge === "konflikt" || pr.merge === "entwurf") { return "loesen"; }
    if (pr.ci !== "gruen") { return "laeuft"; }
    if (pr.merge === "blockiert" || pr.merge === "nachziehen") { return "loesen"; }
    return pr.merge === "bereit" ? "bereit" : "laeuft";
  }
  // #343: GitHub-Phase getrennt von CI und Chat. Nur ein belegter Zustand bekommt einen Namen, sonst „offen“.
  // Gelandet wird erst nach nachgewiesenem Merge (board.gelandet), nie wegen grüner CI.
  function mergePhase(pr, taetig) {
    if (!pr) { return ""; }
    if (taetig && taetig.art === "wartet") { return "Eingabe nötig"; }
    if (pr.entwurf || pr.merge === "entwurf") { return "Entwurf"; }
    if (pr.merge === "gelandet") { return "Schon in main"; }
    return { konflikt: "Konflikt lösen", nachziehen: "Branch aktualisieren" }[pr.merge] ||
      (pr.freigabe_fehlt ? "Freigabe fehlt" : pr.merge === "bereit" && pr.ci === "gruen" ? "Wartet auf Merge" : "Merge-Status offen");
  }
  // Landewarteschlange (#121): nur einer landet zugleich, weil main strikt geschützt ist
  var MERGE_TEXT = { bereit: "mergebar", nachziehen: "main fehlt (nachziehen)", blockiert: "Pflicht-Checks fehlen",
                     konflikt: "Konflikt", entwurf: "Entwurf", gelandet: "schon in main", unbekannt: "wird geprüft" };
  function landePlatz(nummer) {
    var r = (board && board.landereihe) || [];
    for (var i = 0; i < r.length; i++) { if (r[i].nummer === nummer) { return r[i]; } }
    return null;
  }

  // #357: Eine Zahl nur nennen, wenn sie bekannt ist. Ein alter Stand trägt seine Uhrzeit, sonst steht der Grund da.
  function issueKopf(stand, anzahl, jetzt) {
    if (!stand.verfuegbar && !anzahl) {
      return { gesamt: "Stand unbekannt", ohne: "", leer: stand.hinweis || "Issue-Liste wird geladen" };
    }
    var text = String(stand.gesamt), zeit = stand.stand_zeit ? new Date(stand.stand_zeit) : null;
    if (!stand.verfuegbar) {
      text += zeit && !isNaN(zeit) ? " · Stand von " +
        (zeit.toDateString() === jetzt.toDateString() ? "" : zeit.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" }) + " ") +
        zeit.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : " · älterer Stand";
    }
    return { gesamt: text, ohne: (stand.ohne || 0) + " ohne Projekt", leer: "Nichts in der Warteschlange" };
  }

  // #444: Eine Aufgabe, eine Nummer. Gezeigt wird die Aufgabe am Ende des Branchnamens; ohne sie bleibt der Pull Request.
  function aufgabeNr(p) {
    var m = /-(\d+)$/.exec((p && p.branch) || "");
    return m ? "#" + m[1] : "Pull Request " + (p ? p.nummer : "");
  }
  function reiheNr(r) {
    return aufgabeNr(((board && board.prs) || []).filter(function (p) { return p.nummer === r.nummer; })[0] || r);
  }
  function prKennung(p) {        // dieselbe Kennung wie das Shuttle, damit beide zusammen aufleuchten
    var w = ((board && board.worktrees) || []).filter(function (e) { return e.branch === p.branch; })[0];
    return (w ? "w" + w.name : "lpr-" + p.nummer + "-" + p.branch).replace(/"/g, "");
  }
  // Eine Auskunft für Karte und Shuttle: nur Zeilen, die etwas sagen.
  function arbeitDetail(w) {
    var ta = taetigkeitVon(w.projekt, w.name, w.branch), h = ta ? harnessSchluessel(ta.harness) : "", pr = prVon(w), z = zustandVon(w);
    var issue = issueVon(w), lage = arbeitsLage(w).text, fehlt = wasFehlt(w);
    return {
      titel: arbeitName(w), issue: issue, pr: pr, jetzt: lage + " · " + fehlt,
      beschreibung: issue ? { art: "issue", nummer: issue.nummer } : pr ? { art: "pr", nummer: pr.nummer } : null,
      zeilen: [lageSatz(w)].concat(issue ? [] : ["Lage: " + lage, "Stand: " + fehlt]).concat(pr && pr.belege || [], pr ? "Prüfspur: " + (pr.spur || "nicht angegeben") : [], "Branch: " + (w.branch || "–"))
        .concat(/^(pr|landung)-\d+$/.test(w.name) ? [] : ["Arbeitsordner: " + w.name], issue ? issueZeitVoll(issue) : []),
      harness: h, thema: w.projekt, worktree: w.name, arbeitszweig: w.branch, imLimit: ohneTreibstoff(h),
      commitsVon: /^(pr|landung)-\d+$/.test(w.name) ? "" : w.name,
      gelandet: z === "gelandet", url: pr ? pr.url : ""
    };
  }

  function dockZeigen() {
    chatFragenZeigen(); if (board && board.bericht) { ansagen(board.bericht); } ablaufAnsagen(board && board.ereignisse); ereignisseZeigen(board && board.ereignisse);
    if (ziehen) { return; }      // #200: nicht unter der Maus neu zeichnen
    if (fokusProjekt) { fokusBauen(fokusProjekt); }
    var b = board || {};
    var stand = b.issue_stand || {}, zahlen = stand.projekte || {};
    var ohne = el("issue-ohne");
    if (!stand.ohne) { nurUngeklaert = false; }
    var begonnen = begonneneIssues(b), wartet = (b.issues || []).filter(function (i) { return !begonnen[i.nummer]; });
    var laufend = (b.issues || []).length - wartet.length;
    var kopf = issueKopf(Object.assign({}, stand, { gesamt: stand.gesamt - laufend }), (b.issues || []).length, new Date());
    el("issue-gesamt").textContent = kopf.gesamt;
    el("issue-gesamt").title = stand.hinweis || "So viele Aufgaben kommen noch";
    ohne.hidden = !kopf.ohne || !stand.ohne;      // „0 ohne Projekt“ sagt nichts
    ohne.textContent = nurUngeklaert ? "Alle anzeigen" : kopf.ohne;
    ohne.title = "Fehlende oder widersprüchliche Projektzuordnungen";
    ohne.disabled = !stand.ohne;
    ohne.setAttribute("aria-pressed", String(nurUngeklaert));
    lastZeigen(b.auslastung);
    var laufende = nurAktive && !nurUngeklaert ? aktiveProjekte(b) : null;
    el("issue-aktive").setAttribute("aria-pressed", String(!!laufende));
    var issues = wartet.filter(function (i) {
      if (laufende && !laufende[issueProjekt(i)]) { return false; }
      return nurUngeklaert ? !issueProjekt(i) : !filter || issueProjekt(i) === projektKey(filter);
    });
    var flug = (b.worktrees || []).filter(function (w) { return inArbeit(w) && !prVon(w) && sichtbar(w.projekt); })
      .sort(function (x, y) { return Number(!taetigkeitVon(x.projekt, x.name)) - Number(!taetigkeitVon(y.projekt, y.name)); });
    var schild = (b.prs || []).filter(function (p) { return sichtbar(p.projekt); });
    var gelandet = (b.gelandet || []).filter(function (p) { return sichtbar(p.projekt); });
    issues = issues.map(function (i) { return { i: i, p: issueProjekt(i) }; })
      .sort(function (a, b) { return Number(!a.p) - Number(!b.p) || projektRang(a.p) - projektRang(b.p) || a.p.localeCompare(b.p) || position(a) - position(b); });
    var fliegt = fliegendeBranches();      // #424: Was nicht fliegt, wartet gebündelt darunter
    var startend = schild.filter(function (p) { return fliegt[p.branch]; }), wartendePrs = schild.filter(function (p) { return !fliegt[p.branch]; });
    var gruppe = null, zugeklappt = false, raum = null, pf = projektfolge();
    var fliegen = flug.filter(function (w) { return fliegt[w.branch]; }).length + startend.length;
    var projekte = Object.keys(issues.reduce(function (m, e) { if (e.p) { m[e.p] = 1; } return m; }, {})).length;
    if (laufende) { el("issue-gesamt").textContent = issues.length + " von " + kopf.gesamt; }
    el("issue-ueberblick").textContent = "in " + projekte + (projekte === 1 ? " Projekt" : " Projekten");
    el("issue-ueberblick").title = fliegen +
      (fliegen === 1 ? " Shuttle fliegt" : " Shuttles fliegen") + " · " + pf.arbeiten + " von höchstens " + pf.grenze + " arbeiten";
    spalte("sp-auftraege", issues, function (l, e) {
      if (e.p !== gruppe) {
        gruppe = e.p;
        zugeklappt = false; raum = l;
        if (e.p) {
          var staende = issues.filter(function (x) { return x.p === e.p; }).map(function (x) { return kartenStatus(x.i, b); });
          var startbar = staende.filter(function (s) { return s.startklar; })[0];
          zugeklappt = projektKopf(l, e.p, zahlen[e.p] - (b.issues || []).filter(function (i) {
            return begonnen[i.nummer] && issueProjekt(i) === e.p; }).length, startbar ? startbar.hinweis : staende[0].grund);
          projektStart(l, e.p, issues.filter(function (x) { return x.p === e.p; }), b, l.lastChild);
          if (!zugeklappt) {      // #746: Die Aufgaben scrollen für sich, am Projektkopf scrollen die Projekte
            raum = knoten("div", undefined, l, "aufgaben"); raum.dataset.aufgaben = e.p;
            raum.setAttribute("role", "group"); raum.setAttribute("aria-label", "Aufgaben von " + e.p);
          }
        } else { knoten("div", "Ohne Projekt · " + stand.ohne, l, "gruppe"); }
      }
      if (zugeklappt) { return; }
      var status = kartenStatus(e.i, b), thema = status.thema;
      var vorgemerkt = (b.folgestarts || {})[projektKey(thema || e.p)];
      if (vorgemerkt && (vorgemerkt.ueberholt || vorgemerkt.auto && vorgemerkt.phase === "offen")) { vorgemerkt = null; }     // wartet nur oder ist überholt (#594): Start von Hand bleibt möglich
      var platz = belegung(thema || e.p);
      var wartetInfo = (b.wartende_issues || {})[e.i.nummer];      // #926
      var badge = (b.geparkt || {})[e.i.nummer] ? "GEPARKT" :
        wartetInfo ? (wartetInfo.art === "messung" ? "WARTET · MESSUNG" : "WARTET · ANTWORT") :
        vorgemerkt && vorgemerkt.ziel === e.i.nummer ? "RESERVIERT" :
        !e.p ? "ZUORDNEN" : status.startklar && !issues.some(function (x) {      // #594: genau die, die der Projektkopf startet
          return x.p === e.p && position(x) < position(e) && kartenStatus(x.i, b).startklar; }) ? "ALS NÄCHSTES" : "WARTESCHLANGE";
      var warteliste = wartend(e.p), rang = warteliste.indexOf(e.i.nummer);
      var vorgaenger = rang > 0 ? warteliste[rang - 1] : platz && platz.issue;
      var info = platz ? (vorgaenger ? "Nach #" + vorgaenger : "Nach der laufenden Arbeit") : (e.i.labels || []).join(", ");
      var k = karte(raum, "#" + e.i.nummer + " " + e.i.titel, info, e.i.url,
        "", "i" + e.i.nummer, badge, status.startklar ? "blau" : "warn", {
          titel: "Issue #" + e.i.nummer + " · " + e.i.titel,
          zeilen: ["Projekt: " + (e.p || "nicht zugeordnet"), "Labels: " + ((e.i.labels || []).join(", ") || "keine")]
            .concat(issueZeitVoll(e.i), thema && taetigkeitVon(thema) ? ["Tätigkeit im Thema: " + taetigText(taetigkeitVon(thema))] : []),
          thema: thema || "", url: e.i.url, nummer: e.i.nummer, issue: e.i, beschreibung: { art: "issue", nummer: e.i.nummer }, wartet: e.p, jetzt: function () {
            var liste = wartend(e.p), stelle = liste.indexOf(e.i.nummer), davor = stelle > 0 ? liste[stelle - 1] : platz && platz.issue;
            return "Wartet" + (stelle >= 0 ? " auf Platz " + (stelle + 1) + " von " + liste.length : "") + (davor ? ", nach #" + davor : "");
          }
        });
      worumZeigen(k, e.i);
      issueZeitZeigen(k, e.i);
      if (e.p) { nimmtAn(k, "projekt", e.p, e.p); }
      if (!(vorgemerkt && vorgemerkt.ziel)) {
        sortierKnopf(k, e.p, e.i.nummer);
        if (e.p && rang >= 0 && warteliste.length > 1) { ziehbar(k, "aufgabe", e.i.nummer, e.p); }
      }
      // #594: Gestartet wird am Projektkopf. An der Aufgabe steht nur ein Grund, den der Kopf nicht schon nennt.
      var kopfGrund = e.p ? kartenStatus(issues.filter(function (x) { return x.p === e.p; })[0].i, b).grund : "Ohne Projekt";
      if (!status.startklar && status.grund !== kopfGrund) { knoten("div", status.grund, k, "sperrgrund"); }
      if (e.p && !(b.geparkt || {})[e.i.nummer]) {      // #926: Wartestatus direkt umschalten
        var wl = knoten("div", undefined, k, "wartet-leiste");
        if (wartetInfo) {
          var freiK = knoten("button", "▶ Einreihen", wl, "wartet-knopf aktiv");
          freiK.type = "button"; freiK.title = "Wartemarkierung aufheben, sodass Folgeaufträge dieses Issue wieder aufnehmen";
          freiK.addEventListener("click", function (ev) { ev.stopPropagation(); issueWartetSetzen(e.p, e.i.nummer, ""); });
        } else {
          [["antwort", "⏳ Antwort"], ["messung", "⏳ Messung"]].forEach(function (paar) {
            var wk = knoten("button", paar[1], wl, "wartet-knopf");
            wk.type = "button"; wk.title = "Als „Wartet auf " + (paar[0] === "messung" ? "Messung" : "Antwort") + "“ markieren (Folgeaufträge überspringen dieses Issue)";
            wk.addEventListener("click", function (ev) { ev.stopPropagation(); issueWartetSetzen(e.p, e.i.nummer, paar[0]); });
          });
        }
      }
      if (!e.p) {
        var zu = knoten("button", "Projekt zuordnen", k);
        zu.type = "button";
        zu.addEventListener("click", function () { projektDialog(e.i.nummer, ""); });
      }
    }, laufende ? "Für die laufenden Projekte steht nichts mehr an." : kopf.leer);
    spalte("sp-flug", flug, function (l, w) {
      var k = karte(l, arbeitName(w), " ", "", "", "w" + w.name, "…", "", arbeitDetail(w));
      k.signalZeigen = function () {
        var lage = arbeitsLage(w), a = belegung(w.projekt), daten = arbeitDetail(w);
        k.style.borderLeftColor = farbe(daten.harness);
        Object.keys(daten).forEach(function (f) { k.detailDaten[f] = daten[f]; });
        var pill = k.querySelector(".pill");
        pill.textContent = lage.wort; pill.className = "pill " + lage.art;
        k.querySelector(".unter").textContent = lage.text + " · " + wasFehlt(w);
        k.querySelectorAll(".helfer").forEach(function (zeile) { zeile.remove(); });
        ((a && a.branch === w.branch && a.worker) || []).forEach(function (h, n) {
          knoten("div", "↳ Helfer " + (n + 1) + " · " + taetigText(h), k, "unter helfer");
        });
      };
      k.signalZeigen();
      worumZeigen(k, issueVon(w));
      var folge = wartend(w.projekt);
      if (folge.length) { knoten("div", "Als Nächstes · #" + folge[0], k, "unter"); }
      if (!fliegt[w.branch]) { knoten("div", "Fliegt nicht mit: Im Projekt läuft schon etwas anderes", k, "unter"); }
    }, "gerade nichts angefangen");
    if (el("laufend-toggle")) {
      el("laufend-toggle").textContent = "In Arbeit (" + (flug.length + startend.length) + ")" + (liegend(wartendePrs) ? " · " + liegend(wartendePrs) + " liegen" : "");
    }
    if (el("sf-stand")) {
      el("sf-stand").textContent = gelandet.length + " gemergt";
    }
    function prKarte(l, p) {
      var lp = landePlatz(p.nummer);
      var ciArt = lp && lp.platz === 1 && !lp.alt ? "blau" : p.merge === "konflikt" ? "rot" : p.ci === "gruen" && !p.entwurf ? "" : p.ci === "rot" ? "rot" : "warn";
      var ciPill = p.merge === "gelandet" ? "GELANDET" : lp && lp.alt ? "STAND ALT" : lp ? "LANDEN " + lp.platz :
        p.merge === "konflikt" ? "KONFLIKT" : p.entwurf ? "ENTWURF" : p.landung && p.landung.stand.indexOf("Pflichtprüfung fehlt") >= 0 ? "PRÜFUNG FEHLT" : p.ci === "gruen" ? "CI GRÜN" : p.ci === "rot" ? "CI ROT" : "CI LÄUFT";
      var arbeit = ((b.worktrees || []).filter(function (w) { return w.branch === p.branch; })[0]) ||
        { name: "pr-" + p.nummer, branch: p.branch, projekt: p.projekt }, zuIssue = issueVon(arbeit);
      var kp = karte(l, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""), (p.entwurf ? "Draft · " : "") + p.branch +
        (CI_TEXT[p.ci] ? " · " + CI_TEXT[p.ci] : "") + (lp ? " · " + lp.hinweis : ""), p.url, harnessVon(p.projekt),
        prKennung(p), ciPill, ciArt, {
          titel: "PR #" + p.nummer + " · " + p.titel,
          zeilen: [lageSatz(arbeit), "Branch: " + p.branch, "Projekt: " + (p.projekt || "–"), "CI-Stand: " + (CI_TEXT[p.ci] || "keine Prüfung"), "Prüfspur: " + (p.spur || "nicht angegeben"),
                   "Merge-Zustand: " + (MERGE_TEXT[p.merge] || "wird geprüft"),
                   lp ? "Landereihe: Platz " + lp.platz + " · " + lp.hinweis : p.merge === "gelandet" ? "Landereihe: schon in main" : "Landereihe: noch nicht"]
            .concat(p.landung ? ["Stand: " + p.landung.stand.join(", "), "Nächster Schritt: " + p.landung.schritt] : [], p.belege || []),
          thema: p.projekt, url: p.url, issue: zuIssue, pr: p, beschreibung: { art: "pr", nummer: p.nummer },
          jetzt: function () { return arbeitsLage(arbeit).text + " · " + wasFehlt(arbeit); }
        });
      worumZeigen(kp, zuIssue);
      var wache = (b.landungen || {})[p.nummer];      // #432: was OrbitDesk dafür getan hat
      if (wache) { knoten("div", wache.satz || wache.text, kp, "unter"); }
      if (!fliegt[p.branch]) { knoten("div", "Wartet · " + parkGrund(p), kp, "unter"); }
    }
    var warOffen = !!el("sp-schild").querySelector("details.wartende-prs[open]");
    spalte("sp-schild", startend, prKarte, "gerade nichts vor der Landung");
    if (wartendePrs.length) {
      var ablage = knoten("details", undefined, el("sp-schild"), "wartende-prs");
      ablage.open = warOffen || !!liegend(wartendePrs);
      knoten("summary", "Wartende Pull Requests (" + wartendePrs.length + ") · fliegen nicht", ablage);
      [["Eigene Arbeit", function (p) { return !/^dependabot\//.test(p.branch || "") && !p.entwurf; }], ["Automatische Updates von GitHub", function (p) { return /^dependabot\//.test(p.branch || ""); }],
       ["Entwürfe", function (p) { return p.entwurf && !/^dependabot\//.test(p.branch || ""); }]].forEach(function (g) {
        var teil = wartendePrs.filter(g[1]).sort(function (x, y) { return liegtTage(y) - liegtTage(x); });
        if (teil.length) { knoten("div", g[0] + " (" + teil.length + ")", ablage, "gruppe-titel"); teil.forEach(function (p) { prKarte(ablage, p); }); }
      });
    }
    var reihe = ((b.landereihe) || []).filter(function (r) { return sichtbar(r.projekt); });
    var gesperrt = schild.filter(function (p) { return p.landung && !p.landung.frei && p.merge !== "gelandet"; });
    if (reihe.length || gesperrt.length) {
      var lr = el("sp-schild"), streifen = knoten("div", undefined, null, "landereihe");
      knoten("b", "🛬 Landereihe ", streifen);
      knoten("span", reihe.length ? reihe.map(function (r) { return r.platz + ". " + reiheNr(r) + " " + r.hinweis; }).join(" → ") +
        " · nacheinander, weil main strikt geschützt ist" : "niemand ist landebereit", streifen);
      if (gesperrt.length) {
        knoten("b", "Noch nicht landebereit", knoten("div", undefined, streifen));
        gesperrt.forEach(function (p) {
          knoten("div", aufgabeNr(p) + " " + p.landung.stand.join(", ") + " → " + p.landung.schritt, streifen);
        });
      }
      knoten("div", "OrbitDesk führt nicht selbst zusammen. Das macht der Chat des Projekts, auch bei grüner Prüfung. Ist „Pull Requests zu Ende bringen“ an, weckt OrbitDesk ihn dafür.", streifen, "unter");
      lr.insertBefore(streifen, lr.firstChild);
    }
    // #426: „Noch aufzuräumen“ heißt, Arbeitsordner oder Branch liegen noch auf diesem PC (`aufzuraeumen` vom Server).
    var geOffen = gelandet.filter(function (p) { return p.aufzuraeumen; }), geFertig = gelandet.filter(function (p) { return !p.aufzuraeumen; });
    if (gelandetReiter === "fertig") { erledigtLaden(); }
    [["ge-offen", "Branch übrig", geOffen, "offen"], ["ge-fertig", "Erledigt", geFertig, "fertig"]].forEach(function (r) {
      var an = gelandetReiter === r[3], knopf = el(r[0]);
      knopf.textContent = r[1] + " (" + r[2].length + ")";
      knopf.classList.toggle("an", an); knopf.setAttribute("aria-selected", String(an));
    });
    el("ge-offen").classList.toggle("faellig", geOffen.length > 0);
    projektWahlZeigen(geOffen);
    if (gelandetReiter === "offen" && erledigtProjekt) { geOffen = geOffen.filter(function (p) { return p.projekt === erledigtProjekt; }); }
    var projekte = gelandetReiter === "fertig" && erledigtDaten && erledigtDaten.projekte;
    if (projekte) { erledigtZeigen(projekte, geOffen); return; }
    if (gelandetReiter === "fertig") {
      spalte("sp-gelandet", [], gelandetKarte, erledigtFehler ? "Verlauf nicht erreichbar. Erneuter Abruf in einer Minute." : "Projekte werden geladen …");
      return;
    }
    spalte("sp-gelandet", gelandetReiter === "offen" ? geOffen : geFertig, gelandetKarte, gelandetReiter === "offen" ? "Alles aufgeräumt." : "noch keine gemergten PRs");
  }
  function gelandetKarte(l, p) {
      var grund = p.aufzuraeumen && p.liegt_grund ? "Bleibt liegen: " + p.liegt_grund : "";      // #861
      karte(l, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""), "gemergt " + datum(p.gemergt) + (grund ? ". " + grund : ""), p.url, harnessVon(p.projekt),
        "g" + p.nummer, "MERGED", "", {
          titel: "Gemergt: PR #" + p.nummer + " · " + p.titel,
          zeilen: ["Branch: " + p.branch, "Gemergt am: " + datum(p.gemergt),
                   p.aufzuraeumen ? "Übrig ist noch der Branch auf diesem PC. Der Arbeitsordner bleibt für die nächste Aufgabe stehen." : p.aufzuraeumen === false ? "Arbeitsordner und Branch sind aufgeräumt." : "In main übernommen."].concat(grund || []),
          thema: p.projekt, worktree: p.aufzuraeumen ? p.branch : "", gelandet: true, url: p.url, landung: p.nummer,
          beschreibung: { art: "pr", nummer: p.nummer }
        });
  }
  // #756: „Erledigt“ nach Projekten. Die lange Liste kommt erst, wenn der Reiter offen ist, und höchstens jede Minute neu.
  var erledigtDaten = null, erledigtZeit = 0, erledigtLaeuft = false, erledigtFehler = false, erledigtProjekt = "",
      erledigtAuf = Object.create(null), erledigtAlle = Object.create(null), neuAuf = Object.create(null), ERLEDIGT_KURZ = 5;
  function erledigtLaden() {
    if (erledigtLaeuft || Date.now() - erledigtZeit < 60000) { return; }
    erledigtLaeuft = true;
    fetch("/api/erledigt", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        erledigtFehler = !d || !Array.isArray(d.projekte);
        if (!erledigtFehler) { erledigtDaten = d; }
      })
      .catch(function () { erledigtFehler = true; })
      .then(function () { erledigtLaeuft = false; erledigtZeit = Date.now(); if (gelandetReiter === "fertig") { listenAuffrischen(); } });
  }
  function aufgabeTitel(p) { return aufgabeNr(p) + " " + kurzTitel(p.titel.replace(/\s*\(#\d+\)$/, "")); }
  function neuSeitZeigen(l, g) {
    if (!g.schaufenster) {
      knoten("div", erledigtDaten.schaufenster_lesbar ? "Schaufenster: keine Übernahme gefunden, Stand unbekannt" : "Schaufenster: gerade nicht lesbar", l, "neu-seit");
      return;
    }
    if (!g.neu) { knoten("div", "Schaufenster ist auf dem Stand vom " + datum(g.schaufenster), l, "neu-seit"); return; }
    var kasten = knoten("details", undefined, l, "neu-seit");
    kasten.open = !!neuAuf[g.projekt];
    kasten.addEventListener("toggle", function () { neuAuf[g.projekt] = kasten.open; });
    knoten("summary", "Neu seit dem Schaufenster: " + (g.mindestens ? "mindestens " : "") + g.neu, kasten);
    knoten("div", "Letzte Übernahme " + datum(g.schaufenster), kasten);
    g.alle.slice(0, g.neu).forEach(function (p) { knoten("div", aufgabeTitel(p), kasten); });
  }
  // #877: Die Projektauswahl steht fest über der Liste und gilt für beide Reiter. Offen aufgeklappt wird sie nie umgebaut.
  function projektWahlZeigen(geOffen) {
    var wahl = el("ge-projekt"), zahl = Object.create(null);
    ((erledigtDaten && erledigtDaten.projekte) || []).forEach(function (g) { if (g.projekt && sichtbar(g.projekt)) { zahl[g.projekt] = g.aufgaben.length; } });
    geOffen.forEach(function (p) { if (p.projekt && !(p.projekt in zahl)) { zahl[p.projekt] = 0; } });
    if (erledigtProjekt && !(erledigtProjekt in zahl)) { if (!erledigtDaten) { return; } erledigtProjekt = ""; }
    var namen = Object.keys(zahl).sort(), marke = JSON.stringify([namen, erledigtProjekt]);
    if (wahl.dataset.marke === marke || document.activeElement === wahl && wahl.value === erledigtProjekt) { return; }
    wahl.dataset.marke = marke; leeren(wahl);
    [""].concat(namen).forEach(function (n) { knoten("option", n || "Alle Projekte", wahl).value = n; });
    wahl.value = erledigtProjekt;
  }
  el("ge-projekt").addEventListener("change", function () {
    erledigtProjekt = this.value; if (erledigtProjekt) { erledigtAuf[erledigtProjekt] = true; }
    this.blur(); el("sp-gelandet").scrollTop = 0; dockZeigen();
  });
  function erledigtZeigen(projekte, nochAufzuraeumen) {
    var offen = new Set(nochAufzuraeumen.map(function (p) { return p.nummer; }));
    projekte = projekte.filter(function (g) { return sichtbar(g.projekt); }).map(function (g) {
      var fertig = g.aufgaben.filter(function (p) { return !offen.has(p.nummer); });
      return Object.assign({}, g, { aufgaben: fertig, alle: g.aufgaben });      // „Neu“ zählt auch, was noch aufzuräumen ist
    }).filter(function (g) { return g.aufgaben.length || g.neu; });
    el("ge-fertig").textContent = "Erledigt (" + projekte.reduce(function (n, g) { return n + g.aufgaben.length; }, 0) + ")";
    var gezeigt = projekte.filter(function (g) { return !erledigtProjekt || g.projekt === erledigtProjekt; });
    spalte("sp-gelandet", [null].concat(gezeigt), function (l, g) {
      if (!g) {
        if (erledigtFehler) { knoten("div", "Aktualisierung fehlgeschlagen · letzter bekannter Stand", l, "neu-seit"); }
        if (!gezeigt.length) { knoten("div", "Keine erledigten Aufgaben für diese Auswahl.", l, "leer"); }
        return;
      }
      var auf = !!erledigtAuf[g.projekt], reihe = knoten("div", undefined, l, "erledigt-reihe"), kopf = knoten("button", undefined, reihe, "erledigt-kopf");
      kopf.type = "button"; kopf.setAttribute("aria-expanded", String(auf));
      knoten("span", auf ? "▾" : "▸", kopf); knoten("b", g.projekt || "Ohne Projekt", kopf); knoten("span", String(g.aufgaben.length), kopf, "pill");
      kopf.addEventListener("click", function () { erledigtAuf[g.projekt] = !auf; dockZeigen(); });
      if (g.projekt) {      // #853
        var hin = (((board && board.themen) || []).filter(function (t) { return projektKey(t.thema) === projektKey(g.projekt); })[0] || {}).thema || g.projekt;
        steuerKnopf(reihe, "Ansehen", function () { fokusZeigen(hin, harnessVon(hin)); }).setAttribute("aria-label", "Projektansicht von " + g.projekt + " öffnen");
        neuSeitZeigen(l, g);
      }
      if (!auf) { return; }
      var alle = erledigtAlle[g.projekt];
      (alle ? g.aufgaben : g.aufgaben.slice(0, ERLEDIGT_KURZ)).forEach(function (p) { gelandetKarte(l, p); });
      if (!alle && g.aufgaben.length > ERLEDIGT_KURZ) {
        steuerKnopf(l, (g.aufgaben.length - ERLEDIGT_KURZ) + " weitere zeigen", function () { erledigtAlle[g.projekt] = true; dockZeigen(); });
      }
    }, "");
    if (erledigtDaten.ab) { knoten("div", "Gemergt seit " + datum(erledigtDaten.ab) + ". Älteres steht auf GitHub.", el("sp-gelandet"), "neu-seit"); }
  }
  [["ge-offen", "offen"], ["ge-fertig", "fertig"]].forEach(function (r) {
    el(r[0]).addEventListener("click", function () { gelandetReiter = r[1]; dockZeigen(); });
  });

  // #616: Solange der Nutzer in den Listen scrollt oder den Finger darauf hat, zeichnet das Auffrischen sie nicht neu.
  var listenBewegt = 0, listenWarten = null;
  ["scroll", "wheel", "touchstart", "touchmove"].forEach(function (art) {
    document.addEventListener(art, function (ev) {
      if (ev.target.closest && ev.target.closest("#sp-auftraege, #sp-flug, #sp-schild, #sp-gelandet")) { listenBewegt = Date.now(); }
    }, { capture: true, passive: true });
  });
  function listenAuffrischen() {
    var rest = 1200 - (Date.now() - listenBewegt);
    clearTimeout(listenWarten);
    if (rest > 0) { listenWarten = setTimeout(listenAuffrischen, rest); } else { dockZeigen(); }
  }
  function zeigen() {
    if (!board) { return; }
    baumZeigen(); listenAuffrischen(); shuttlesBauen();
  }
  function signalZeitZeigen(b) {
    var chats = el("chatstand");
    if (chats) {
      leeren(chats);
      var listen = (b.chatstand || []).filter(function (a) {
        return !a.ruht || (Date.now() - Date.parse(a.zeit) < 3600000);
      });
      listen.forEach(function (a) {
        knoten("div", a.thema + " · " + a.harness + " · " + (a.ruht ? "Lauf beendet" : a.text)
          + " · " + signalZeit(a), chats, a.ruht ? "" : "aktiv");
      });
      chats.classList.toggle("hidden", !listen.length);
    }
    var feld = el("signal-abruf");
    if (!feld) return;
    var alt = b.stand_alter_s > 300;
    feld.textContent = b.signal_fehler ? "Abruf unvollständig" :
      b.signal_wechsel ? "Projektwechsel · Stand folgt" :
      alt ? "Projektstand veraltet" : b.signal_abruf ? "Abruf " + signalZeit({zeit:b.signal_abruf}) : "";
    feld.classList.toggle("warn", !!b.signal_fehler || alt);
    feld.title = "Lokale Aktivität · " + (b.signal_abruf ? signalZeit({zeit:b.signal_abruf}) : "unbekannt") +
      " · Projektstand vor " + Math.round(b.stand_alter_s || 0) + " s" +
      "\nAbstände: Tätigkeit jede Sekunde, Chat-Erkennung alle 10 s, Dateien und Commits etwa alle 20 s, GitHub jede Minute";
  }

  function signaleAnzeigen(d) {
    if (d.technik && d.belegungen) { d.belegungen = Object.assign({}, d.belegungen, d.technik.belegungen); }
    var alt = board.belegungen || {}, neu = {};
    var wechsel = Object.keys(d.belegungen || {}).some(function (name) { return !alt[name]; });
    Object.keys(alt).forEach(function (name) {
      var a = alt[name], b = (d.belegungen || {})[name];
      if (!b || b.branch !== a.branch || b.worktree !== a.worktree || b.issue !== a.issue) {
        // Nur das vollständige Board enthält die neuen Karten und deren Startberechtigungen.
        wechsel = !!d.belegungen || wechsel;
        b = Object.assign({}, a, {status:wechsel ? "wechsel" : "unbekannt", harness:"", art:"",
          text:"", zeit:"", wartet_seit:"", worker:[]});
      }
      neu[name] = b;
    });
    board.stand_alter_s = Math.max(board.stand_alter_s || 0, d.stand_alter_s || 0);
    board.chatstand = d.chatstand || [];
    board.signal_abruf = d.signal_abruf;
    board.signal_fehler = !!d.signal_fehler;
    board.signal_wechsel = wechsel;
    signalZeitZeigen(board);
    if (JSON.stringify(alt) === JSON.stringify(neu) && !anzeigeAlt()) return;
    board.belegungen = neu;
    board.aktivitaet = [];  // keine Ersatzzuordnung aus dem älteren Board
    shuttles.forEach(function (sh) {
      if (!sh.worktreeVorhanden) return;
      sh.taetig = taetigkeitVon(sh.projekt, sh.name, sh.branch);
      sh.harness = sh.taetig ? harnessSchluessel(sh.taetig.harness) : letzterHarness(sh);
    });
    document.querySelectorAll(".karte[data-kennung]").forEach(function (k) {
      if (k.signalZeigen) k.signalZeigen();
    });
    if (fokusProjekt) fokusBauen(fokusProjekt);
  }

  var boardLaedt = false;
  async function signaleLaden() {
    var basis = board;
    if (!basis || !basis.signal_abruf || boardLaedt || !token()) return;
    var controller = new AbortController(), frist = setTimeout(function () { controller.abort(); }, 6000);
    try {
      var r = await fetch("/api/aktivitaet", {headers:{Authorization:"Bearer " + token()},
        cache:"no-store", signal:controller.signal});
      if (!r.ok) throw Error("Keine Aktivität");
      var d = await r.json();
      if (board === basis && !boardLaedt) signaleAnzeigen(d);
    } catch (e) {
      if (board === basis && !boardLaedt) signaleAnzeigen({signal_fehler:true, signal_abruf:basis.signal_abruf});
    } finally { clearTimeout(frist); }
  }

  function aktivTakt(abruf, ms) {
    var timer, aktiv = false, nachholen = false;
    async function pruefen() {
      clearTimeout(timer);
      if (document.hidden) return;
      if (aktiv) { nachholen = true; return; }
      aktiv = true;
      try { await abruf(); }
      finally {
        aktiv = false;
        if (!document.hidden) timer = setTimeout(pruefen, nachholen ? 0 : ms);
        nachholen = false;
      }
    }
    document.addEventListener("visibilitychange", function () {
      clearTimeout(timer);
      if (!document.hidden) pruefen();
    });
    pruefen();
  }

  // #434: Der Knopf zeigt die Uhrzeit des Stands und liest auf Klick alles neu. Er ändert nichts.
  var standNeuLaeuft = false;
  function githubFehlt(b) { return (b.fehler || []).some(function (f) { return /^(issues|prs|gelandet):/.test(f); }); }
  function standKnopfZeigen() {
    var k = el("stand-neu"), zeit = board ? uhrzeit(new Date(Date.now() - (board.stand_alter_s || 0) * 1000).toISOString()) : "";
    var fehlt = !!board && githubFehlt(board);
    k.disabled = standNeuLaeuft;
    k.textContent = standNeuLaeuft ? "↻ liest neu …" : zeit ? "↻ Stand " + zeit + (fehlt ? " · ohne GitHub" : "") : "↻ Aktualisieren";
    k.classList.toggle("warn", fehlt && !standNeuLaeuft);
  }
  function standNeu() {
    if (standNeuLaeuft) { return; }
    standNeuLaeuft = true; standKnopfZeigen();
    var seit = Object.assign({}, folgeLauf);
    fetch("/api/board/neu", { method: "POST", headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" }, body: "{}" })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) { throw new Error(d.fehler || "HTTP " + r.status); } return d; }); })
      .then(function (d) {
        standNeuLaeuft = false; boardUebernehmen(folgeBewahren(d, board, seit));
        if (!d.neu_gelesen) { fehlerZeigen("Neu lesen ist gescheitert, angezeigt wird der letzte Stand."); }
        else if (githubFehlt(d)) { fehlerZeigen("GitHub antwortet nicht. Arbeitsordner, Branches und Chats sind neu gelesen, Issues und Pull Requests zeigen den letzten Stand."); }
      })
      .catch(function (err) { standNeuLaeuft = false; standKnopfZeigen(); fehlerZeigen("Neu lesen ist gescheitert (" + err.message + ")."); });
  }
  el("stand-neu").addEventListener("click", standNeu);

  // #529: Von sonst gesperrten Projekten kommt nur ein technischer Auszug, getrennt unter `technik`. Erst hier wird er sichtbar.
  function technikEinfuegen(b) {
    var t = b.technik;
    if (!t) { return b; }
    ["worktrees", "prs", "gelandet"].forEach(function (feld) {
      var dazu = (t[feld] || []).map(function (e) { return Object.assign({}, e, { technik: true }); });
      b[feld] = (b[feld] || []).concat(dazu);
      b.sensibel_anzahl = Math.max(0, (b.sensibel_anzahl || 0) - dazu.length);
    });
    b.gelandet.sort(function (x, y) { return String(y.gemergt || "").localeCompare(String(x.gemergt || "")); });
    b.belegungen = Object.assign({}, b.belegungen, t.belegungen);
    delete b.technik;
    return b;
  }
  function boardUebernehmen(b) {
    technikEinfuegen(b);
    board = b;
    signalZeitZeigen(b); standKnopfZeigen(); ladenPlanen(b.stand_alter_s || 0);
    // #235: bekannte Projekte fuer die Zuordnung im Detail
    themenListe = (b.themen || []).map(function (t) { return t.thema || t.name || String(t); }).filter(Boolean);
    energieZeigen(b.kontingente || [], b.abos || [], b.kosten || {});
    var alter = typeof b.stand_alter_s === "number" ? " · Stand vor " + Math.round(b.stand_alter_s) + " s" : "";
    var ghAbruf = b.github_abruf ? " · GitHub " + datum(b.github_abruf) : "";
    el("stand").firstChild.textContent = (b.worktrees || []).length + " Worktrees · " + (b.prs || []).length +
      " PRs · " + (b.issues || []).length + " Issues" + (b.sensibel_anzahl ? " · " + b.sensibel_anzahl +
      " sensibel ausgeblendet" : "") + alter + ghAbruf + " ";
    var hinweis = (b.issue_stand || {}).hinweis || "";
    var quellen = (b.fehler || []).filter(function (f) { return !hinweis || !/^(issues|prs):/.test(f); });
    fehlerZeigen([hinweis, quellen.length ? "Quelle fehlt: " + quellen.join(", ") : ""].filter(Boolean).join(" · "), true);
    wechselMelden(b.wechsel || []);
    uebergabenErkennen(b, performance.now());
    zeigen();
    steuerAbrufen();
  }

  // #372: Der Titel verrät dem Starter, ob dieses Fenster angemeldet ist. Nur dann holt er es nach vorn.
  var titelAngemeldet = document.title;
  function anmeldungZeigen(noetig) {
    if (noetig) { el("anmelden").classList.remove("hidden"); document.title = "OrbitDesk – Anmeldung nötig"; }
    else { el("anmelden").classList.add("hidden"); document.title = titelAngemeldet; }
  }
  // #434: Ein Abruf bekam immer den Stand des vorigen, denn der Server erneuert erst danach im Hintergrund. So wurde der Stand
  // regelmäßig über 60 s alt. Jetzt fragt die Seite, sobald er 30 s alt ist, und holt das Ergebnis kurz darauf ab.
  var ladenUhr = null, ladenKurz = 0;
  function ladenPlanen(alter) {
    clearTimeout(ladenUhr);
    ladenKurz = alter > 20 ? ladenKurz + 1 : 0;
    ladenUhr = setTimeout(laden, alter > 20 && ladenKurz <= 6 ? 5000 : Math.max(5, 30 - (alter > 20 ? 0 : alter)) * 1000);
  }
  document.addEventListener("visibilitychange", function () { if (!document.hidden && board) { laden(); } });
  function laden() {
    if (!token()) { anmeldungZeigen(true); return; }
    if (boardLaedt) return;
    boardLaedt = true;
    var seit = Object.assign({}, folgeLauf);
    fetch("/api/board", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) {
        if (r.status === 401) { anmeldungZeigen(true); throw new Error("401"); }
        return r.json();
      })
      .then(function (b) { boardUebernehmen(folgeBewahren(b, board, seit)); })
      .catch(function (err) { ladenPlanen(0); fehlerZeigen("Laden fehlgeschlagen (" + err.message + ")", true); })
      .finally(function () { boardLaedt = false; });
  }

