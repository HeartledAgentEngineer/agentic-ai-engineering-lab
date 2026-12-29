  // --- Steuerung (#111): dieselben Aktionen wie Tk-Übersicht/Tray, erst Rückfrage, dann „Ja“ ----------
  var steuer = null, limitAbgelehnt = {};
  var steuerRuheBis = 0;   // #387: nach einer bestätigten Änderung liefert der Server noch kurz den vorgehaltenen alten Stand
  function steuerAbrufen(danach) {
    if (steuer && Date.now() < steuerRuheBis) { if (danach) { danach(); } return; }
    fetch("/api/steuerung", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && !(steuer && Date.now() < steuerRuheBis)) { steuer = d; limitFrage(); }
        if (danach) { danach(); }
      })
      .catch(function () { /* Steuerung bleibt beim letzten Stand */ });
  }
  function steuerFrageFeld() {   // im Projekt-Fokus erscheint die Rückfrage dort, sonst in den Einstellungen
    if (!el("fokus").classList.contains("hidden")) { return el("fokus-frage"); }
    if (!steuerKarteOffen()) { steuerungOeffnen(); }
    return el("steuer-frage");
  }
  function steuerNeuZeigen() {
    if (!el("fokus").classList.contains("hidden")) { fokusWer(fokusProjekt); }
    else if (verwSicht && steuerKarteOffen()) { leeren(el("steuer-frage")); el("steuer-frage").classList.add("hidden"); }   // Eingaben bleiben
    else if (steuerKarteOffen()) { steuerungOeffnen(); }
  }
  function steuerFertig(titel, y, art, thema, wert) {
    var text = y.ok ? y.d.text : (y.d.fehler || "Nicht möglich.");
    if (y.ok && y.d.ok) { verwSicht = ""; }
    if (y.ok && y.d.ok) { steuerRuheBis = Date.now() + 14500; steuerLokal(art, thema, wert); }   // Server erneuert im Hintergrund
    steuerNeuZeigen();
    var f = steuerFrageFeld();     // Das Ergebnis steht dort, wo gerade geklickt wurde, und zusätzlich im Verlauf
    if (f) { leeren(f); f.classList.remove("hidden"); knoten("div", text, f); steuerKnopf(f, "OK", steuerNeuZeigen); }
    blase("⚙ " + titel + (/^(tablet|handy)_schluessel$/.test(art) && y.ok ? ": angelegt." : ": " + text), "orbi hinweis");      // der Schlüssel bleibt aus dem Verlauf
    limitFrage();
    setTimeout(function () { steuerAbrufen(); }, 15000);
    laden();
  }
  function steuerPost(daten) {
    return fetch("/api/steuerung", { method: "POST", body: JSON.stringify(daten),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  function steuerAktion(art, thema, wert) {
    var daten = { art: art, thema: thema, wert: wert };
    steuerPost(daten).then(function (x) {
      if (x.ok && x.d.wartet === false) { steuerFertig(x.d.titel, x, art, thema, wert); return; }
      var f = steuerFrageFeld();
      if (!f) { return; }
      leeren(f); f.classList.remove("hidden");
      f.scrollIntoView({ block: "nearest" });
      if (!x.ok) { knoten("div", x.d.fehler || "Nicht möglich.", f); steuerKnopf(f, "OK", steuerNeuZeigen); return; }
      knoten("div", x.d.frage || "", f);
      steuerKnopf(f, "✅ Ja", function () {
        if (art === "git_sperre") { daten.wert = x.d.beleg; }
        daten.bestaetigt = true;
        steuerPost(daten).then(function (y) { steuerFertig(x.d.titel, y, art, thema, wert); });
      });
      steuerKnopf(f, "✖ Nein", steuerNeuZeigen);
    }).catch(function (err) { blase("Einstellungen: " + err.message, "orbi hinweis"); });
  }
  function steuerLokal(art, thema, wert) {
    // bestätigte Änderung sofort zeigen, bis der vorgehaltene Stand im Hintergrund erneuert ist
    if (!steuer) { return; }
    if (["master", "auto", "alle"].indexOf(art) >= 0) {     // die Auskunft „bei Limit“ stimmt bis zum neuen Stand nicht mehr
      (steuer.themen || []).forEach(function (t) { if (!thema || t.thema === thema) { t.aussicht = null; } });
    }
    if (art === "automatik") { steuer.automatik = wert; }
    else if (art === "rueckweg") { steuer.kaskade_rueckweg = wert; }
    else if (art === "schwelle") { steuer.schwelle = wert; }
    else if (art === "weg") { steuer.automatik_weg = wert; }
    else if (art === "standard_master") { steuer.standard_master = wert; }
    else if (/^(tablet|handy)(_geraet|_schluessel)?$/.test(art)) {
      var teil = art.split("_");
      steuer[teil[0]][teil[1] || "umfang"] = teil[1] === "schluessel" ? true : wert;
    }
    else if (["stimme", "hinweise", "sensibel", "master_folgt"].indexOf(art) >= 0) { if (steuer.orbi) { steuer.orbi[art] = wert; } }
    else if (art === "projekt_loeschen") { steuer.themen = (steuer.themen || []).filter(function (t) { return t.thema !== thema; }); }
    else if (art === "modell") {
      (steuer.themen || []).forEach(function (t) { if (t.thema === thema) { t.modell_wert = wert; } });
    }
    else {
      var feld = { master: "master_wert", ausfuehrer: "worker_wert", pruefer: "pruefer_wert", auto: "paar_aktiv", arbeitsweise: "arbeitsweise",
        weiter: "weiter", programme: "programme" }[art];
      (steuer.themen || []).forEach(function (t) { if (feld && t.thema === thema) { t[feld] = wert; } });
    }
  }
  function steuerKnopf(eltern, text, fn) {
    var b = knoten("button", text, eltern, "mini-knopf"); b.type = "button"; b.style.marginRight = "6px";
    b.addEventListener("click", fn);
    return b;
  }
  function steuerKarteOffen() {
    return el("detailkarte").classList.contains("steuerung") && !el("detailkarte").classList.contains("hidden");
  }
  function auswahl(eltern, optionen, aktuell, fn) {
    var s = knoten("select", undefined, eltern);
    optionen.forEach(function (o) {
      var opt = knoten("option", o.text, s); opt.value = String(o.wert);
      if (String(o.wert) === String(aktuell)) { opt.selected = true; }
    });
    s.addEventListener("change", function () { fn(s.value); });
    return s;
  }
  // #393: Alle Einstellungen in normalen Worten; dieselben Aktionen wie bisher, erst Rückfrage, dann „Ja“.
  function einstAbschnitt(eltern, text) { return knoten("div", text, eltern, "einst-abschnitt"); }
  function einstZeile(eltern, text, hilfe) {
    var z = knoten("div", undefined, eltern, "steuer-zeile"), links = knoten("span", text, z);
    if (hilfe) { knoten("span", hilfe, links, "einst-hilfe"); }
    return z;
  }
  function einstSchalter(eltern, text, hilfe, wert, art) {
    var z = einstZeile(eltern, text, hilfe);
    if (typeof wert !== "boolean") { knoten("span", "gerade nicht lesbar", z); return; }
    auswahl(z, [{ wert: true, text: "an" }, { wert: false, text: "aus" }], wert, function (v) { steuerAktion(art, null, v === "true"); })
      .setAttribute("aria-label", text);
  }
  function einstWahl(liste, automatik) {
    return (liste || []).map(function (o) { return { wert: o.wert, text: o.wert === automatik ? "automatisch" : o.text }; });
  }
  function einstLimitText(t) {
    if (!t.aussicht) { return "bei Limit: nicht prüfbar"; }
    return "bei Limit: " + (t.aussicht.wechselt ? "wechselt zu " + (NAME[t.aussicht.ziel] || t.aussicht.ziel) : "bleibt stehen, " + t.aussicht.grund);
  }
  function programmFolge(eltern, t) {        // #200: Wer springt bei Limit zuerst ein?
    var z = knoten("div", undefined, eltern, "programm-folge"), fehlen = REIHE.filter(function (h) { return t.programme.indexOf(h) < 0; });
    knoten("span", "Bei Limit springt ein, von links nach rechts:", z, "einst-hilfe");
    t.programme.forEach(function (h, i) {
      var b = steuerKnopf(z, (i + 1) + ". " + NAME[h] + (i ? " ◂" : ""), function () {
        var neu = t.programme.slice(); neu.splice(i, 1); neu.splice(i - 1, 0, h);
        steuerAktion("programme", t.thema, neu);
      });
      b.disabled = i === 0; b.title = i ? NAME[h] + " einen Platz nach vorn" : NAME[h] + " steht vorn";
    });
    fehlen.forEach(function (h) {
      steuerKnopf(z, "+ " + NAME[h], function () { steuerAktion("programme", t.thema, t.programme.concat(h)); });
    });
    if (t.master_wert !== "kontingent") { knoten("span", "Gilt nur, wenn „Zuständig“ auf automatisch steht.", z, "einst-hilfe"); }
  }
  function einstFelder(eltern, t) {
    var d = steuer, felder = knoten("div", undefined, eltern, "einst-felder");
    function feld(text, optionen, aktuell, art, um) {
      var l = knoten("label", text, felder);
      auswahl(l, optionen, aktuell, function (v) { steuerAktion(art, t.thema, um ? um(v) : v); });
    }
    if ((d.wechsel_themen || []).indexOf(t.thema) >= 0) { knoten("span", "Eine Übergabe läuft gerade. Danach kannst du wieder ändern.", felder); return; }
    feld("Zuständig", einstWahl(d.wahl.master, "kontingent"), t.master_wert, "master");
    feld("Setzt um", einstWahl(d.wahl.ausfuehrer, "workflow"), t.worker_wert, "ausfuehrer");
    if ((t.modelle || []).length) {
      feld("Modell", t.modelle.map(function (m) { return { wert: m.wert === null ? "" : m.wert, text: m.text }; }),
        t.modell_wert === null ? "" : t.modell_wert, "modell", function (v) { return v === "" ? null : v; });
    }
    feld("Prüft", einstWahl(d.wahl.pruefer, "automatisch"), t.pruefer_wert, "pruefer");
    if (t.arbeitsweise) { feld("Arbeitsweise", d.wahl.arbeitsweise, t.arbeitsweise, "arbeitsweise"); }
    if (typeof t.paar_aktiv === "boolean") {
      feld("Wechselt bei Limit", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.paar_aktiv, "auto", function (v) { return v === "true"; });
    }
    if (typeof t.weiter === "boolean") {      // #200
      feld("Nach einer Aufgabe die nächste starten", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.weiter, "weiter", function (v) { return v === "true"; });
    }
    if (typeof t.anstoss === "boolean") {      // #632
      feld("Orbi antwortet, wenn der Chat stehen bleibt", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.anstoss, "anstoss", function (v) { return v === "true"; });
    }
    var zielHier = Object.values((board && board.codexziele) || {}).filter(function (z) { return z.thema === t.thema && z.knopf; })[0];
    if (zielHier) {      // #593: auch für Projekte ohne wartende Aufgaben
      var zielZeile = knoten("div", zielHier.text + " ", eltern, "detail-zeile");
      steuerKnopf(zielZeile, "Ziel fortsetzen", function () { steuerAktion("zielstart", t.thema, true); });
    }
    if (typeof t.zielweiter === "boolean") {      // #593
      feld("Codex-Ziel nach dem Limit selbst fortsetzen", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.zielweiter, "zielweiter", function (v) { return v === "true"; });
    }
    if (typeof t.zielmit === "boolean") {      // #648
      feld("Am Projektziel arbeiten, bis es erreicht ist", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.zielmit, "zielmit", function (v) { return v === "true"; });
      if (t.zieltext) { knoten("div", t.zieltext, eltern, "einst-hilfe"); }
    }
    if (typeof t.landen === "boolean") {      // #432
      feld("Pull Requests zu Ende bringen", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.landen, "landen", function (v) { return v === "true"; });
    }
    if ((t.programme || []).length) { programmFolge(eltern, t); }
  }
  var fokusEinstAuf = false;
  function fokusWer(projekt) {      // im Projekt-Fokus: wer ist zuständig, und hier umstellen
    var ziel = el("fokus-wer"); leeren(ziel);
    var frage = knoten("div", undefined, ziel); frage.id = "fokus-frage"; frage.classList.add("hidden");
    if (!steuer) { steuerAbrufen(function () { if (steuer && fokusProjekt === projekt) { fokusWer(projekt); } }); return; }
    var name = (themaZu(projekt) || {}).thema || projekt;
    var t = (steuer.themen || []).filter(function (x) { return x.thema === name; })[0];
    if (!t) { return; }
    var kasten = knoten("details", undefined, ziel, "einst-projekt"), kopf = knoten("summary", undefined, kasten);      // #848: zugeklappt eine Zeile
    kasten.open = fokusEinstAuf;
    kasten.addEventListener("toggle", function () { fokusEinstAuf = kasten.open; });
    knoten("b", "Einstellungen", kopf); knoten("span", einstLimitText(t), kopf);
    einstFelder(kasten, t);
  }
  function steuerungOeffnen() {
    if (!steuer) { steuerAbrufen(function () { if (steuer) { steuerungOeffnen(); } }); return; }
    var d = steuer, kartei = el("detailkarte"), inh = el("detail-inhalt"), akt = el("detail-aktionen"), warOffen = steuerKarteOffen();
    var stelle = warOffen ? kartei.scrollTop : 0, offeneProjekte = {};
    Array.prototype.forEach.call(warOffen ? inh.querySelectorAll("details[open]") : [], function (x) { offeneProjekte[x.dataset.thema] = true; });
    verwSicht = "";
    el("detail-titel").textContent = "Einstellungen"; kartei.classList.remove("breit");
    leeren(inh); leeren(akt);
    kartei.classList.add("steuerung");
    var frage = knoten("div", undefined, inh); frage.id = "steuer-frage"; frage.classList.add("hidden");
    if (!d.schreiben) { knoten("div", d.schreib_hinweis || "Nur Anzeige.", inh, "detail-zeile"); }
    (d.warnungen || []).forEach(function (w) { knoten("div", "⚠ " + w, inh, "detail-zeile einst-warnung"); });

    einstAbschnitt(inh, "Wenn ein Abo im Limit ist");
    einstSchalter(inh, "Automatisch wechseln", "OrbitDesk gibt die Arbeit an das nächste freie Programm.", d.automatik, "automatik");
    einstSchalter(inh, "Danach zurückwechseln", "Sobald das frühere Programm wieder frei ist.", d.kaskade_rueckweg, "rueckweg");
    einstSchalter(inh, "Letzte Wünsche aus dem Chat mitgeben", "Bei jeder Übergabe gehen Aufgabe, Plan und Stand mit. Ist das an, auch die letzten drei Wünsche und die letzte Antwort, geprüft auf Persönliches.", d.chat_zusammenhang, "chat_zusammenhang");
    auswahl(einstZeile(inh, "Ein Abo gilt als voll ab"), (d.schwellen || []).map(function (w) { return { wert: w, text: w + " %" }; }), d.schwelle,
      function (v) { steuerAktion("schwelle", null, Number(v)); }).setAttribute("aria-label", "Ein Abo gilt als voll ab");
    if ((d.wege || []).length) {
      auswahl(einstZeile(inh, "Wohin gewechselt wird"), d.wege.map(function (w) {
        return { wert: w.wert, text: w.wert === "alt" ? "direkt an Codex (früherer Weg)" : "zum ersten freien Programm" }; }), d.automatik_weg,
        function (v) { steuerAktion("weg", null, v); }).setAttribute("aria-label", "Wohin gewechselt wird");
    }
    var geprueft = (d.themen || []).filter(function (t) { return t.aussicht; });
    var bereit = geprueft.filter(function (t) { return t.aussicht.wechselt; }).length;
    knoten("div", !geprueft.length ? "Welche Projekte wechseln würden, ist gerade nicht prüfbar." :
      bereit + " von " + geprueft.length + " Projekten " + (d.automatik ? "wechseln" : "könnten wechseln") +
      ". Der Grund steht unten beim Projekt.", inh, "detail-zeile");
    var alle = knoten("span", undefined, einstZeile(inh, "Alle Projekte auf einmal", "Zuständig ist dann immer das erste freie Programm."));
    steuerKnopf(alle, "Automatisch für alle", function () { steuerAktion("alle", null, "kontingent"); });
    steuerKnopf(alle, "Wie vorher", function () { steuerAktion("alle", null, "zurueck"); });
    // #125: Übergabe von Hand und offene Übergaben
    steuerKnopf(einstZeile(inh, "Übergabe von Hand", "Projekt, Ziel und Chats selbst wählen, laufende Übergaben ansehen."), "Öffnen",
      function () { verwOeffnen("uebergabe"); });
    (d.vorgaenge || []).forEach(function (v) {
      steuerKnopf(einstZeile(inh, "Offene Übergabe: " + v.thema, v.phase), "Weiterführen", function () { steuerAktion("fortsetzen", null, v.id); });
    });

    var projekte = einstAbschnitt(inh, "Wer arbeitet woran"); projekte.id = "einst-projekte"; projekte.tabIndex = -1;
    (d.themen || []).forEach(function (t) {
      var p = knoten("details", undefined, inh, "einst-projekt"); p.dataset.thema = t.thema; p.open = !!offeneProjekte[t.thema];
      var kopf = knoten("summary", undefined, p);
      knoten("b", t.thema, kopf);
      knoten("span", (t.master_wert === "kontingent" ? "automatisch" : t.master) + " · " + einstLimitText(t), kopf);
      einstFelder(p, t);
      if (t.aktivitaet) { knoten("span", t.aktivitaet, p, "einst-hilfe"); }
      if (typeof t.weiter === "boolean") { steuerKnopf(p, "Ziel bearbeiten", function () { verwOeffnen("ziel", t.thema); }); }   // nicht bei sensiblen Projekten
      if (typeof t.weiter === "boolean") { steuerKnopf(p, "Projekt löschen", function () { steuerAktion("projekt_loeschen", t.thema, null); }); }
    });
    var gleich = projektfolge();
    auswahl(einstZeile(inh, "Projekte gleichzeitig", "So viele arbeiten höchstens nebeneinander, damit der PC flüssig bleibt."),
      [1, 2, 3, 4, 5].map(function (n) { return { wert: n, text: "höchstens " + n }; }), gleich.grenze,
      function (v) { folgeSenden("/api/projekt/folge", { grenze: Number(v) }, "projektfolge"); }).setAttribute("aria-label", "Projekte gleichzeitig");
    if ((d.standard_wahl || []).length) {
      auswahl(einstZeile(inh, "Standard für alle anderen Projekte"), d.standard_wahl, d.standard_master,
        function (v) { steuerAktion("standard_master", null, v); }).setAttribute("aria-label", "Standard für alle anderen Projekte");
    }
    var neu = knoten("span", undefined, einstZeile(inh, "Neues Projekt"));
    var neuName = knoten("input", undefined, neu); neuName.id = "thema-neu"; neuName.placeholder = "name-mit-bindestrich";
    neuName.maxLength = 80;
    var neuMaster = auswahl(neu, einstWahl(d.wahl.master, "kontingent"), "claude", function () {});
    steuerKnopf(neu, "Anlegen", function () {
      steuerAktion("thema_anlegen", null, { thema: neuName.value.trim(), master: neuMaster.value });
    });
    steuerKnopf(einstZeile(inh, "Projekt aus einem Chat", "Chats finden, die noch zu keinem Projekt gehören."), "Suchen", function () { verwOeffnen("chats"); });

    steuerKnopf(einstZeile(inh, "Verlauf", "Erledigte Aufgaben, Pull Requests, Branches und was wann aufgeräumt wurde."), "Öffnen", function () { verwOeffnen("verlauf"); });

    einstAbschnitt(inh, "Vorlesen und Ansagen auf diesem Gerät");
    var stimmZeile = einstZeile(inh, "Stimme", "Klaus, Sadaltager und Erinome erzeugt der PC, das kostet ein wenig. „Gerät“ ist kostenlos. Texte aus Projektchats liest immer das Gerät."),
      stimmWahl = auswahl(stimmZeile, stimmenListe(), stimmeWahl, stimmeSetzen);
    stimmWahl.id = "stimme"; stimmWahl.setAttribute("aria-label", "Stimme zum Vorlesen");
    steuerKnopf(einstZeile(inh, "Hörprobe"), "🔈 Probe hören", stimmeProbe);

    if (d.orbi) {
      einstAbschnitt(inh, "Orbi");
      auswahl(einstZeile(inh, "Stimme im Anruf am PC"), d.orbi.stimmen, d.orbi.stimme, function (v) { steuerAktion("stimme", null, v); }).setAttribute("aria-label", "Stimme im Anruf am PC");
      auswahl(einstZeile(inh, "Hinweise", "Zum Beispiel, wenn ein Chat fertig ist oder ein Limit naht."), d.orbi.hinweis_wahl, d.orbi.hinweise,
        function (v) { steuerAktion("hinweise", null, v); }).setAttribute("aria-label", "Hinweise");
      einstSchalter(inh, "Nur über Hermes antworten", "Für Gespräche über persönliche Dinge.", d.orbi.sensibel, "sensibel");
      einstSchalter(inh, "Zuständigkeit folgt dem Chat", "Arbeitest du in einem anderen Programm weiter, wird dieses zuständig.", d.orbi.master_folgt, "master_folgt");
      steuerKnopf(einstZeile(inh, "Letzten Wechsel dadurch zurücknehmen"), "Zurücknehmen", function () { steuerAktion("master_folgt_zurueck", null, null); });
    }

    if (d.tablet && /^(127\.0\.0\.1|localhost)$/.test(location.hostname)) {      // #488: schalten kann nur der PC
      ["tablet", "handy"].forEach(function (art) {      // #765: jedes Gerät hat seinen eigenen Zugang
        var s = d[art], wer = art === "tablet" ? "Tablet" : "Handy";
        if (!s) { return; }
        einstAbschnitt(inh, wer);
        auswahl(einstZeile(inh, "Zugang vom " + wer, "Startet mit OrbitDesk. „Aus“ sperrt sofort."), s.wahl, s.umfang,
          function (v) { steuerAktion(art, null, v); }).setAttribute("aria-label", "Zugang vom " + wer);
        var geraet = knoten("span", undefined, einstZeile(inh, "Adresse des " + wer + "s", "Steht in der Tailscale-App auf dem " + wer + ", etwa 100.x.y.z."));
        var geraetFeld = knoten("input", undefined, geraet); geraetFeld.value = s.geraet; geraetFeld.maxLength = 15;
        geraetFeld.setAttribute("aria-label", "Adresse des " + wer + "s");
        steuerKnopf(geraet, "Speichern", function () { steuerAktion(art + "_geraet", null, geraetFeld.value.trim()); });
        steuerKnopf(einstZeile(inh, "Schlüssel", s.schluessel ? "Ist angelegt. Ein neuer macht ihn ungültig." : "Fehlt noch, ohne ihn kommt das " + wer + " nicht hinein."),
          "Neuen anlegen", function () { steuerAktion(art + "_schluessel", null, null); });
      });
    }

    if (d.openrouter && /^(127\.0\.0\.1|localhost)$/.test(location.hostname)) {      // #841: der Schlüssel kommt nur am PC herein
      einstAbschnitt(inh, "OpenRouter");
      var orl = d.openrouter, orz = einstZeile(inh, "Management Key", orl.fehler || (orl.verbunden ? "Verbunden, " + orl.anzahl + " Schlüssel. Er liegt in den Windows-Anmeldeinformationen."
        : "Damit liest OrbitDesk Kosten und Budgets direkt bei OpenRouter. Er bleibt in den Windows-Anmeldeinformationen."));
      var orf = knoten("input", undefined, orz); orf.type = "password"; orf.autocomplete = "off"; orf.maxLength = 220; orf.setAttribute("aria-label", "Management Key von OpenRouter");
      var orSenden = async function (wert) {
        orf.value = ""; var melde = "OrbitDesk ist gerade nicht erreichbar.";
        try {
          var r = await fetch("/api/kosten/openrouter", { method: "POST", headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" }, body: JSON.stringify(wert === null ? { entfernen: true } : { schluessel: wert }) });
          var y = await r.json(); melde = r.ok ? (y.verbunden ? "OpenRouter ist verbunden: " + y.anzahl + " Schlüssel gefunden." : "Der Schlüssel ist entfernt.") : (y.fehler || "Nicht gespeichert.");
          if (r.ok) { d.openrouter = y; }
        } catch (e) {}
        blase("⚙ " + melde, "orbi hinweis"); orz.title = melde; orStatus.textContent = melde;
      };
      steuerKnopf(orz, "Speichern", function () { if (orf.value.trim()) { orSenden(orf.value); } });
      if (orl.verbunden) { steuerKnopf(orz, "Entfernen", function () { orSenden(null); }); }
      var orStatus = knoten("div", "", orz, "kont-zeit"); orStatus.setAttribute("role", "status");
    }

    einstAbschnitt(inh, "Darstellung");
    anzeigeWaehlen(inh);

    einstAbschnitt(inh, "Programme und OrbitDesk");
    steuerKnopf(einstZeile(inh, "Claude", "Nur nötig, wenn die Messung eine Anmeldung verlangt."), "Anmelden", function () { steuerAktion("anmelden", null, null); });
    steuerKnopf(einstZeile(inh, "Modelle der Programme", "Wird auch von selbst abgeglichen."), "Jetzt abgleichen", function () { steuerAktion("modelle", null, null); });
    steuerKnopf(einstZeile(inh, "Hängende Hilfsprozesse", "Reste abgebrochener Nachrichten-Hooks. Beendet wird erst nach deinem Ja."), "Nachsehen",
      function () { steuerAktion("hook_reste", null, null); });
    var haengt = board && board.eigener_stand, version = einstZeile(inh, "Version " + document.title.replace(/^.*?([\d.]+).*$/, "$1"), haengt ? haengt.text : "Hier steht, wenn ein Update hängt.");
    if (haengt && haengt.sperre) { steuerKnopf(version, "Sperre lösen …", function () { steuerAktion("git_sperre", null, null); }); }
    steuerKnopf(einstZeile(inh, "OrbitDesk", "Symbol, Messungen und automatischer Wechsel."), "Beenden", function () { steuerAktion("beenden", null, null); });
    kartei.classList.remove("hidden");
    kartei.scrollTop = stelle;
  }
  // #402: Seiten aus den früheren Fenstern: Übergabe von Hand, Projektziel, neue Chats
  var verwSicht = "";
  function verwOeffnen(teil, thema) {
    var kartei = el("detailkarte"), inh = el("detail-inhalt");
    verwSicht = teil + "|" + (thema || "");
    var meine = verwSicht;
    el("detail-titel").textContent = { uebergabe: "Übergabe von Hand", ziel: "Ziel von " + thema, chats: "Projekt aus einem Chat", verlauf: "Verlauf" }[teil];
    leeren(inh); leeren(el("detail-aktionen"));
    kartei.classList.add("steuerung"); kartei.classList.remove("hidden"); kartei.scrollTop = 0;
    steuerKnopf(inh, "← Einstellungen", steuerungOeffnen);
    var frage = knoten("div", undefined, inh); frage.id = "steuer-frage"; frage.classList.add("hidden");
    var platz = knoten("div", "Wird geladen …", inh, "verw");
    fetch("/api/verwaltung?teil=" + teil + "&thema=" + encodeURIComponent(thema || ""), { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (verwSicht !== meine || !platz.isConnected) { return; }
        leeren(platz);
        if (!x.ok) { platz.textContent = x.d.fehler || "Nicht lesbar."; return; }
        ({ uebergabe: verwUebergabe, ziel: verwZiel, chats: verwChats, verlauf: verwVerlauf })[teil](platz, x.d);
      })
      .catch(function () { if (platz.isConnected) { platz.textContent = "OrbitDesk antwortet nicht. Bitte noch einmal öffnen."; } });
  }
  function verwFeld(eltern, text, tag) { return knoten(tag || "input", undefined, knoten("label", text, eltern)); }
  function verwUebergabe(platz, d) {
    var wahl = { thema: "", ziel: "", von: null, nach: null, art: "frist" };
    var form = knoten("div", undefined, platz, "verw");
    function chatListe(programm, ohne) {
      return [{ wert: "?", text: "bitte wählen" }].concat(d.chats.filter(function (c) { return c.programm === programm; })
        .map(function (c) { return { wert: c.id, text: c.text }; }), [{ wert: "", text: ohne }]);
    }
    function vorschlag(programm) {
      var c = d.chats.filter(function (c) { return c.programm === programm && c.vorschlag === wahl.thema; })[0];
      return c ? c.id : null;
    }
    function bauen() {
      leeren(form);
      var p = d.projekte.filter(function (x) { return x.thema === wahl.thema; })[0];
      auswahl(knoten("label", "Projekt", form), [{ wert: "", text: "bitte wählen" }].concat(d.projekte.map(function (x) { return { wert: x.thema, text: x.thema + " (jetzt " + x.name + ")" }; })),
        wahl.thema, function (v) { wahl.thema = v; wahl.ziel = ""; wahl.von = wahl.nach = null; var q = d.projekte.filter(function (x) { return x.thema === v; })[0]; if (q) { wahl.von = vorschlag(q.von); } bauen(); });
      if (!p) { return; }
      if (!p.von) { knoten("div", "Dieses Projekt lässt sich gerade nicht übergeben: Die Zuständigkeit ist unklar oder wechselt gerade.", form); return; }
      auswahl(knoten("label", "Übergeben an", form), [{ wert: "", text: "bitte wählen" }].concat(d.ziele.filter(function (z) { return z.wert !== p.von; })), wahl.ziel,
        function (v) { wahl.ziel = v; wahl.nach = v ? vorschlag(v) : null; bauen(); });
      if (!wahl.ziel) { return; }
      auswahl(knoten("label", "Bisheriger Chat", form), chatListe(p.von, "ohne alten Chat"), wahl.von === null ? "?" : wahl.von, function (v) { wahl.von = v === "?" ? null : v; });
      auswahl(knoten("label", "Neuer Chat", form), chatListe(wahl.ziel, "ohne neuen Chat, nur die Zuständigkeit wechselt"), wahl.nach === null ? "?" : wahl.nach, function (v) { wahl.nach = v === "?" ? null : v; });
      auswahl(knoten("label", "Wann", form), [{ wert: "frist", text: "gleich, der alte Chat bekommt kurz Zeit" }, { wert: "warten", text: "erst wenn der alte Chat fertig ist" }], wahl.art, function (v) { wahl.art = v; });
      steuerKnopf(knoten("div", undefined, form), "Übergeben …", function () { steuerAktion("uebergeben", wahl.thema, { ziel: wahl.ziel, von: wahl.von, nach: wahl.nach, art: wahl.art }); });
    }
    bauen();
    (d.hinweise || []).forEach(function (h) { knoten("div", h, platz, "einst-hilfe"); });
    einstAbschnitt(platz, "Übergaben");
    if (!d.vorgaenge.length) { knoten("div", "Noch keine.", platz, "einst-hilfe"); }
    d.vorgaenge.forEach(function (v) {
      var k = knoten("div", undefined, platz, "verw-karte");
      knoten("b", v.thema + ": " + v.richtung, k); knoten("div", v.phase + (v.hinweis ? " · " + v.hinweis : ""), k, "einst-hilfe");
      if (v.offen) { steuerKnopf(k, "Weiterführen", function () { steuerAktion("fortsetzen", null, v.id); }); }
      if (v.abbrechbar) { steuerKnopf(k, "Abbrechen", function () { steuerAktion("abbrechen", null, v.id); }); }
      if (v.text) {
        var b = steuerKnopf(k, "Nachricht kopieren", function () {
          navigator.clipboard.writeText(v.text).then(function () { b.textContent = "Kopiert"; }, function () { b.textContent = "Nicht kopiert"; });
        });
      }
    });
  }
  function verwZiel(platz, d) {
    var titel = verwFeld(platz, "Überschrift"), ziel = verwFeld(platz, "Was soll am Ende da sein?", "textarea");
    var abnahme = verwFeld(platz, "Fertig ist es, wenn … (eine Zeile je Punkt)", "textarea");
    var fest = verwFeld(platz, "Entschieden ist … (eine Zeile je Punkt)", "textarea"), schritt = verwFeld(platz, "Nächster Schritt");
    titel.value = d.titel; ziel.value = d.ziel; abnahme.value = d.abnahme.join("\n"); fest.value = d.entscheidungen.join("\n"); schritt.value = d.schritt;
    function zeilen(f) { return f.value.split("\n").map(function (z) { return z.replace(/^\s*[-*]\s+/, "").trim(); }).filter(Boolean); }
    var akt = knoten("div", undefined, platz);
    steuerKnopf(akt, "Speichern …", function () {
      steuerAktion("ziel", d.thema, { titel: titel.value, ziel: ziel.value, abnahme: zeilen(abnahme), entscheidungen: zeilen(fest), schritt: schritt.value, revision: d.revision });
    });
    if (d.revision !== null) { steuerKnopf(akt, "Ziel löschen …", function () { steuerAktion("ziel_loeschen", d.thema, null); }); }
  }
  function verwChats(platz, d) {
    if (!d.chats.length) { platz.textContent = "Alle gefundenen Chats gehören schon zu einem Projekt."; return; }
    d.chats.forEach(function (c) {
      var k = knoten("div", undefined, platz, "verw-karte");
      knoten("b", c.titel, k); knoten("div", c.quelle + " · wird zum Projekt " + c.thema, k, "einst-hilfe");
      steuerKnopf(k, "Übernehmen …", function () { steuerAktion("chat_uebernehmen", null, c.id); });
    });
  }
  // #421: Was erledigt und aufgeräumt ist (früher GitHub-Fenster)
  function verwVerlauf(platz, d) {
    var LUECKE = { aufgaben: "Aufgaben", prs: "Pull Requests", lokal: "Branches auf dem PC", github: "Branches auf GitHub", baeume: "Arbeitsbäume",
      bestand: "Branches", aufgeraeumt: "Aufgeräumtes" };
    if (d.fehler.length) { knoten("div", "Gerade nicht lesbar: " + d.fehler.map(function (f) { return LUECKE[f] || f; }).join(", ") + ".", platz, "einst-warnung"); }
    function liste(titel, eintraege, zeile, offen) {
      var p = knoten("details", undefined, platz, "einst-projekt"), kopf = knoten("summary", undefined, p);
      p.open = !!offen;
      knoten("b", titel, kopf); knoten("span", String(eintraege.length), kopf);
      eintraege.forEach(function (e) {
        var z = zeile(e), r = knoten("div", undefined, p, "verlauf-zeile");
        var t = knoten(e.url ? "a" : "span", z[0], r);
        if (e.url) { t.href = e.url; t.target = "_blank"; t.rel = "noopener"; }
        knoten("span", z[1], r, "einst-hilfe");
      });
    }
    function mit(teile) { return teile.filter(Boolean).join(" · "); }
    liste("Erledigte Aufgaben", d.aufgaben, function (e) { return ["#" + e.nummer + " " + e.titel, mit([e.projekt, datum(e.zeit)])]; }, true);
    liste("Pull Requests", d.prs, function (e) { return ["#" + e.nummer + " " + e.titel, mit([e.gemergt ? "gemergt" : "ohne Merge geschlossen", datum(e.zeit)])]; });
    liste("Branches", d.branches, function (e) { return [e.name, mit([e.pc && "auf dem PC", e.github && "auf GitHub", e.baum && "Arbeitsbaum " + e.baum])]; });
    liste("Aufgeräumt", d.aufgeraeumt, function (e) { return [e.name, mit([e.art, e.branch, "bemerkt " + datum(e.zeit)])]; });
  }
  // #402: Fragen, die ein Agent an dich stellt (früher Reiter „Entscheidungen“)
  var fragenKarten = [];
  function fragenLaden(danach) {
    if (!token()) { return; }
    fetch("/api/entscheidungen", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) { return; }
        fragenKarten = d.karten || [];
        var k = el("fragen-knopf"), n = fragenKarten.length;
        k.textContent = "?" + n; k.title = n === 1 ? "1 Frage an dich" : n + " Fragen an dich"; k.setAttribute("aria-label", k.title); k.classList.toggle("hidden", !n);
        if (typeof danach === "function") { danach(); }
      })
      .catch(function () { /* beim nächsten Takt wieder */ });
  }
  function fragenZeigen(meldung) {
    detailZeigen(null);
    var inh = el("detail-inhalt"), k = fragenKarten[0]; leeren(inh); leeren(el("detail-aktionen"));
    el("detail-titel").textContent = k ? "Frage zu " + k.thema : "Alles beantwortet";
    el("detailkarte").classList.remove("hidden");
    var platz = knoten("div", undefined, inh, "verw");
    if (meldung) { knoten("div", meldung, platz, "verw-karte"); }
    if (!k) { return; }
    [["Was", k.was], ["Warum", k.warum], ["Was bleibt", k.unveraendert], ["Risiko", k.risiko], ["Vorschlag", k.vorschlag]].forEach(function (z) {
      if (z[1]) { var b = knoten("div", undefined, platz); knoten("b", z[0] + ": ", b); knoten("span", z[1], b); }
    });
    if (k.kontext_ref) {
      if (k.kontext_link_sicher) { var a = knoten("a", "Dazu auf GitHub", platz); a.href = k.kontext_ref; a.target = "_blank"; a.rel = "noopener"; }
      else { knoten("span", k.kontext_ref, platz, "einst-hilfe"); }
    }
    var feld = verwFeld(platz, "Anmerkung (nötig bei „Anders“)", "textarea"), akt = knoten("div", undefined, platz);
    function senden(weg, daten) {
      Array.prototype.forEach.call(akt.children, function (b) { b.disabled = true; });
      fetch("/api/entscheidungen/" + encodeURIComponent(k.karte_id) + "/" + weg, { method: "POST", body: JSON.stringify(daten),
        headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
        .then(function (r) { return r.json().then(function (d) { return r.ok ? (weg === "spaeter" ? "Die Frage kommt später wieder." : "Antwort gespeichert.") : d.fehler || "Nicht gespeichert."; }); })
        .catch(function () { return "Nicht gespeichert, OrbitDesk antwortet nicht."; })
        .then(function (text) { fragenLaden(function () { fragenZeigen(text); }); });
    }
    steuerKnopf(akt, "✅ Ja", function () { senden("antworten", { entscheidung: "ja", feedback: feld.value }); });
    steuerKnopf(akt, "✖ Nein", function () { senden("antworten", { entscheidung: "nein", feedback: feld.value }); });
    steuerKnopf(akt, "Anders", function () {
      if (!feld.value.trim()) { feld.focus(); return; }
      senden("antworten", { entscheidung: "anders", feedback: feld.value });
    });
    steuerKnopf(akt, "Später", function () { senden("spaeter", {}); });
  }
  el("fragen-knopf").addEventListener("click", function () { fragenLaden(function () { fragenZeigen(""); }); });
  el("steuerung-knopf").addEventListener("click", function () {
    if (!el("fokus").classList.contains("hidden")) { fokusSchliessen(); }
    if (steuerKarteOffen()) { el("detail-zu").click(); return; }
    steuerAbrufen(steuerungOeffnen);
  });

  // #426, #565: × an Hinweiszeilen. Weggeklickt bleibt ein Hinweis weg, bis bestätigte Entwarnung oder ein neues
  // Limitfenster eintritt; Messlücken (UNBEKANNT / leere Messung / Teilantwort) und reine Uhrzeitänderungen setzen nichts zurück.
  var hinweisZu = {};
  try { hinweisZu = JSON.parse(localStorage.getItem("orbitdesk_hinweis_zu") || "{}") || {}; } catch (e) {}
  function hinweisLage(text) { return String(text).replace(/[0-9]+/g, "0"); }
  function hinweisMerken(art, lage) {
    if (lage) { hinweisZu[art] = lage; } else if (art in hinweisZu) { delete hinweisZu[art]; } else { return; }
    try { localStorage.setItem("orbitdesk_hinweis_zu", JSON.stringify(hinweisZu)); } catch (e) {}
  }
  function limitFenster(reset) {
    var ms = Date.parse(String(reset || ""));
    return isNaN(ms) ? "" : String(Math.round(ms / 900000));   // 15-Min-Raster gegen kleine Uhrzeit-Schwankungen
  }
  function limitGemerkt() {
    var roh = hinweisZu.limit;
    if (!roh) { return null; }
    if (typeof roh === "string") { return { lage: roh, harnesse: [], fenster: {} }; }
    if (typeof roh === "object" && typeof roh.lage === "string") {
      return { lage: roh.lage, harnesse: Array.isArray(roh.harnesse) ? roh.harnesse : [],
               fenster: roh.fenster && typeof roh.fenster === "object" ? roh.fenster : {} };
    }
    return null;
  }
  function limitEntwarnungBestaetigt(kontingente, gemerkt) {
    if (!gemerkt || !gemerkt.harnesse.length || !kontingente.length) { return false; }
    var staende = {};
    kontingente.forEach(function (k) {
      if (k && k.harness) { staende[k.harness] = String(k.zustand || "").toUpperCase(); }
    });
    return gemerkt.harnesse.every(function (h) {
      var z = staende[h];
      return !!z && z !== "LIMIT" && z !== "UNBEKANNT";
    });
  }
  function limitNeuesFenster(limitListe, gemerkt) {
    if (!gemerkt) { return true; }
    return limitListe.some(function (k) {
      var neu = limitFenster(k.reset), alt = gemerkt.fenster[k.harness] || "";
      return !!neu && !!alt && neu !== alt;
    });
  }
  function limitDauerhafteSperre(grundText) {
    return /kein Chat|nicht verbunden|fester Master|fest gewählt|Auto-Freigabe aus|bleibt immer bei Hermes/i.test(String(grundText || ""));
  }
  function limitLageSchluessel(limitListe, wirkung, automatik) {
    var h = limitListe.map(function (k) { return k.harness; }).sort().join(",");
    // #565: Bekannte dauerhafte Sperrgründe gehören in die Projektsteuerung; handlungsrelevante Änderungen bleiben unterscheidbar.
    var relevant = (wirkung.liste || []).map(function (zeile) {
      return limitDauerhafteSperre(zeile) ? zeile.split(":")[0] + ":sperre" : zeile;
    }).sort().join("|");
    return hinweisLage(h + "|" + relevant + "|" + (automatik === true));
  }
  function hinweisKnopf(eltern, fn) {
    var b = knoten("button", "×", eltern, "mini-knopf hinweis-zu");
    b.type = "button"; b.title = "Hinweis schließen"; b.setAttribute("aria-label", "Hinweis schließen");
    b.addEventListener("click", fn);
  }
  // Ohne `lage` ist es die Antwort auf einen Klick, die immer erscheint; mit `lage` ein Hinweis, der sich wiederholt.
  function fehlerZeigen(text, lage) {
    var z = el("fehler");
    if (lage && !text) { hinweisMerken("quelle", ""); }
    leeren(z);
    if (!text || (lage && hinweisZu.quelle === hinweisLage(text))) { return; }
    knoten("span", text, z);
    hinweisKnopf(z, function () { if (lage) { hinweisMerken("quelle", hinweisLage(text)); } leeren(z); });
  }
  // „Selbst wählen“ (#426): Ein offenes Projektfenster lag über den Einstellungen, der Klick schien wirkungslos.
  function selbstWaehlen() {
    if (!el("fokus").classList.contains("hidden")) { fokusSchliessen(); }
    steuerungOeffnen();
    var ziel = el("einst-projekte");
    if (ziel) { ziel.scrollIntoView({ block: "start" }); ziel.focus({ preventScroll: true }); }
  }

  // #387: Was die Automatik bei diesem Limit wirklich bewirkt; Auskunft je Thema kommt vom Server (kaskade.wechsel_aussicht).
  function limitWirkung(automatik, themen, limit) {
    var frage = automatik ? "" : " Automatisch weitermachen?";
    var bekannt = themen.filter(function (t) { return t.aussicht; });
    if (!bekannt.length) { return { text: "Welche Projekte weiterlaufen, ist gerade nicht prüfbar." + frage, liste: [], bleibt: 0, pruefbar: false }; }
    var betroffen = bekannt.filter(function (t) { return limit.indexOf(t.aussicht.von) >= 0; });
    if (!betroffen.length) { return { text: "Kein Projekt ist betroffen." + frage, liste: [], bleibt: 0, pruefbar: true }; }
    function gruppen(liste, schluessel) {      // gleiche Fortsetzung oder gleicher Grund: ein Satz für alle
      var folge = [], nach = {};
      liste.forEach(function (t) {
        var s = schluessel(t);
        if (!nach[s]) { nach[s] = []; folge.push(s); }
        nach[s].push(t.thema);
      });
      return folge.map(function (s) { return { was: s, namen: nach[s] }; });
    }
    function reihe(namen) {
      if (namen.length > 3) { return namen.slice(0, 3).join(", ") + " und " + (namen.length - 3) + " weitere"; }
      return namen.length > 1 ? namen.slice(0, -1).join(", ") + " und " + namen[namen.length - 1] : namen[0];
    }
    function grund(t) { return t.aussicht.grund.replace(/fester Master (.+?)(?= · |$)/, "$1 ist fest gewählt"); }
    var geht = betroffen.filter(function (t) { return t.aussicht.wechselt; });
    var bleibt = betroffen.filter(function (t) { return !t.aussicht.wechselt; });
    var saetze = gruppen(geht, function (t) { return NAME[t.aussicht.ziel] || t.aussicht.ziel; }).map(function (g) {
      return reihe(g.namen) + (automatik ? (g.namen.length > 1 ? " machen" : " macht") : (g.namen.length > 1 ? " könnten" : " könnte")) +
        " mit " + g.was + " weiter" + (automatik ? "." : "machen.");
    }).concat(gruppen(bleibt, grund).map(function (g) {
      return reihe(g.namen) + (g.namen.length > 1 ? " bleiben" : " bleibt") + " stehen: " + g.was + ".";
    }));
    return {
      text: saetze.join(" ") + frage,
      bleibt: bleibt.length,
      pruefbar: true,
      liste: betroffen.map(function (t) {
        return t.thema + ": " + (t.aussicht.wechselt ? "macht mit " + (NAME[t.aussicht.ziel] || t.aussicht.ziel) + " weiter" : "bleibt stehen, " + grund(t));
      })
    };
  }
  function limitFrage() {
    var z = el("limit-frage");
    leeren(z); z.classList.add("hidden"); z.classList.remove("info");
    if (!steuer || !board) { return; }
    var kontingente = board.kontingente || [];
    var limit = kontingente.filter(function (k) { return String(k.zustand || "").toUpperCase() === "LIMIT"; });
    var gemerkt = limitGemerkt();
    if (!limit.length) {
      // #565: Nur bestätigte Entwarnung aller geschlossenen Limit-Harnesses setzt zurück, nie Messlücken/Teilantworten.
      if (limitEntwarnungBestaetigt(kontingente, gemerkt)) { hinweisMerken("limit", ""); }
      return;
    }
    var namen = limit.map(function (k) { return (NAME[k.harness] || k.harness) + (k.reset ? " (frei ab " + uhrzeit(k.reset) + ")" : ""); });
    var wirkung = limitWirkung(steuer.automatik === true, steuer.themen || [], limit.map(function (k) { return k.harness; }));
    var text = namen.join(", ") + (namen.length > 1 ? " sind" : " ist") + " im Limit. " + wirkung.text;
    var harnesse = limit.map(function (k) { return k.harness; }).sort();
    var lage = limitLageSchluessel(limit, wirkung, steuer.automatik === true);
    var neuesFenster = limitNeuesFenster(limit, gemerkt);
    if (gemerkt && !neuesFenster) {
      var alleBekannt = harnesse.every(function (h) { return gemerkt.harnesse.indexOf(h) >= 0; });
      // Bei Teilantwort (Steuerungs-Aussicht kurz leer) oder identischem Sachverhalt/Fenster geschlossen lassen.
      if (gemerkt.lage === lage || (!wirkung.pruefbar && alleBekannt)) { return; }
    }
    function zu() {
      var fenster = {};
      limit.forEach(function (k) { fenster[k.harness] = limitFenster(k.reset); });
      hinweisMerken("limit", { lage: lage, harnesse: harnesse, fenster: fenster });
      limitFrage();
    }
    z.title = wirkung.liste.join("\n");
    if (steuer.automatik === true) {
      if (!wirkung.bleibt) { z.classList.add("info"); }
      z.classList.remove("hidden");
      knoten("span", text, z);
      steuerKnopf(z, "Selbst wählen", selbstWaehlen);
      hinweisKnopf(z, zu);
      return;
    }
    var schluessel = limit.map(function (k) { return k.harness; }).sort().join(",");
    if (limitAbgelehnt[schluessel]) { return; }
    z.classList.remove("hidden");
    knoten("span", text, z);
    steuerKnopf(z, "Ja, Automatik an", function () { steuerAktion("automatik", null, true); });
    steuerKnopf(z, "Nein, selbst wählen", function () { limitAbgelehnt[schluessel] = true; limitFrage(); selbstWaehlen(); });
    hinweisKnopf(z, zu);
  }

