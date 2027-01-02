  // --- Laufenden Chat mitlesen (#360): nur Lesen, nur solange die Detailansicht offen ist ---------
  var mitlesenLauf = 0, mitlesenMarke = "", mitlesenZiel = null, chatSendet = false;
  var MITLESEN_STATUS = { rechnet: "arbeitet", bereit: "wartet auf Eingabe", inaktiv: "ruht" };
  function chatZeit(wert) {
    var d = new Date(wert);
    return !wert || isNaN(d) ? "" : d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  }
  // #600: ein Verlauf über alle Programme. `alt` sind nachgeladene ältere Stücke, `neu` reicht vom ersten Abruf bis jetzt.
  var verlauf = { alt: [], neu: [], seit: "", ab: "", aelter: false, laedt: false, filter: "", projekt: "", harness: "" };
  var MITLESEN_VOR = { nutzer: "Du an ", werkzeug: "Werkzeuge · " };
  function verlaufWahl() { try { return localStorage.getItem("orbitdesk_verlauf") || ""; } catch (e) { return ""; } }
  function verlaufFilter(programme) {
    var platz = el("mitlesen-filter"), marke = programme.join() + "|" + verlauf.filter;
    if (platz.dataset.marke === marke) { return; }      // nicht unter dem Finger neu bauen
    platz.dataset.marke = marke; leeren(platz);
    if (programme.length < 2) { return; }
    [""].concat(programme).forEach(function (h) {
      var b = knoten("button", h ? NAME[h] || h : "Alle", platz); b.type = "button";
      b.setAttribute("aria-pressed", String(h === verlauf.filter));
      b.addEventListener("click", function () {
        if (chatSendet) { return; }      // sonst bliebe der gerade gesendete Text als Entwurf für ein anderes Programm stehen
        try { localStorage.setItem("orbitdesk_verlauf", h); } catch (e) {}
        verlauf.wahl = h;
        mitlesenStart(verlauf.projekt, verlauf.harness, true);
      });
    });
  }
  function mitlesenZeigen(d) {
    var kopf = el("mitlesen-kopf"), liste = el("mitlesen-liste"), feld = el("chat-text");
    leeren(kopf);
    var gewechselt = mitlesenZiel && mitlesenZiel.sitzung !== d.sitzung;
    if (gewechselt) {
      chatStatus("");
      chatQuittung = null;
    }
    mitlesenZiel = d.sitzung ? { thema: d.thema, harness: d.harness, sitzung: d.sitzung, projekt: verlauf.projekt } : null;
    el("chat-senden").classList.toggle("hidden", !mitlesenZiel);
    verlauf.filter = d.filter || "";
    verlaufFilter(d.programme || []);
    if (!d.sitzung) {
      kopf.textContent = d.grund || d.fehler || "Kein Chat gefunden."; verlaufLuecken(kopf, d.fehlend);
      if (d.marke) { mitlesenUebernehmen(d, liste); }      // #854: frühere Chats sind ohne Empfänger lesbar
      else { verlauf.alt = []; verlauf.neu = []; verlauf.seit = verlauf.ab = ""; verlauf.aelter = false; mitlesenMarke = ""; leeren(liste); sprungZeigen(); }
      return;
    }
    var name = NAME[d.harness] || d.harness;
    if (zielZuletzt && zielZuletzt !== d.sitzung && (feld.value.trim() || BILD_CHAT.daten || diktatAn(DIKTAT_CHAT))) {      // mitten im Schreiben oder Sprechen: nie still an ein anderes Programm
      zielNeu = name;
      chatStatus("Der Empfänger hat gewechselt. Deine Nachricht ginge jetzt an " + name + ".", true);
    }
    zielZuletzt = d.sitzung;      // überdauert einen Filterwechsel, dort ist mitlesenZiel kurz leer
    feld.placeholder = "Nachricht an " + name + " …"; feld.setAttribute("aria-label", "Nachricht an " + name);
    knoten("b", "Du schreibst an " + name + " · " + (MITLESEN_STATUS[d.status] || "Zustand unbekannt"), kopf);
    kopf.appendChild(document.createTextNode(" · Sitzung " + d.sitzung + " · zuletzt " + (chatZeit(d.zeit) || "unbekannt")));
    if (chatQuittung && (chatQuittung.sid !== d.sitzung ||
        (d.auftrag && Date.parse(d.auftrag.zeit) >= Date.parse(chatQuittung.zeit)))) {
      chatQuittung = null;
      if (!chatSendet) chatStatus("");
    }
    var a = d.auftrag;      // #425: eingereiht, abgeholt und begonnen sind drei verschiedene Dinge
    if (a && a.meldung) {
      var zeile = knoten("div", "Letzte Nachricht" + (chatZeit(a.zeit) ? " · " + chatZeit(a.zeit) : "") + ": " + a.meldung, kopf, "ml-auftrag " + a.status);
      if (a.status === "danach" && a.id) {
        var vor = knoten("button", "Doch sofort", zeile), vorZiel = mitlesenZiel; vor.type = "button";
        vor.addEventListener("click", function () { chatVorziehen(vorZiel, a.id, vor); });
        var zur = knoten("button", "Zurückziehen", zeile); zur.type = "button";
        zur.addEventListener("click", function () { chatZurueckziehen(vorZiel, a.id, zur); });
      }
    }
    wannZeigen(d.harness);
    verlaufLuecken(kopf, d.fehlend);
    mitlesenUebernehmen(d, liste);
  }
  function verlaufLuecken(platz, fehlend) {      // #854: Warum steht ein Chat nicht im Verlauf?
    (fehlend || []).forEach(function (f) {
      knoten("div", (f.harness ? (f.zahl === 1 ? "Ein Chat" : f.zahl + " Chats") + " aus " + (NAME[f.harness] || f.harness) + (f.zahl === 1 ? " fehlt" : " fehlen") + " hier. " : "") + f.grund, platz);
    });
  }
  // #854: Was der Server nicht mehr nennt, etwa ein gerade gesperrter Chat, verschwindet sofort, auch beim Lesen weiter oben.
  function verlaufBereinigen(v, marke) {
    var da = {}, vorher = v.alt.length + v.neu.length;
    marke.split("|")[0].split(",").forEach(function (t) { da[t.split(":")[0]] = true; });
    function bleibt(b) { return da[b.chat]; }
    v.erlaubt = bleibt;      // gilt auch für ältere Beiträge, die gerade noch unterwegs sind
    v.alt = v.alt.filter(bleibt); v.neu = v.neu.filter(bleibt);
    return v.alt.length + v.neu.length !== vorher;
  }
  function verlaufErlaubt(v, beitraege) { return (beitraege || []).filter(v.erlaubt || function () { return true; }); }
  function mitlesenUebernehmen(d, liste) {
    if (d.unveraendert) { return; }
    if (verlaufBereinigen(verlauf, d.marke) && mitlesenMarke) { verlaufZeichnen(); }
    // Beginnt der Verlauf neu, während jemand weiter oben liest, wartet das, bis er wieder unten ist.
    if (!d.fort && mitlesenMarke && liste.scrollHeight - liste.scrollTop - liste.clientHeight >= 40) { return; }
    verlauf.neu = d.beitraege;
    if (!d.fort) { verlauf.alt = []; verlauf.seit = verlauf.ab = d.ab; verlauf.aelter = d.aelter; }
    var erstes = !mitlesenMarke;
    mitlesenMarke = d.marke;
    verlaufZeichnen(erstes);
  }
  function verlaufKnoten(b, alt) {
    var id = b.id, wer = (NAME[b.harness] || b.harness) + (chatZeit(b.zeit) ? " · " + chatZeit(b.zeit) : ""), z;
    if (b.rolle === "gedanke") {
      z = knoten("details", undefined, null, "ml gedanke");
      z.open = !!(alt && alt.open);
      knoten("summary", "Gedanken · " + wer, z);
      z.appendChild(document.createTextNode(b.text));
    } else {
      z = knoten("div", undefined, null, "ml " + b.rolle);
      if (b.rolle === "agent" && b.text) { lautKnopf(z, b.text, b.harness === "hermes"); }      // #865: Hermes-Texte liest nur Klaus
      knoten("b", (MITLESEN_VOR[b.rolle] || "") + wer, z);
      if (b.rolle === "werkzeug") { z.appendChild(document.createTextNode(b.text)); }
      else { textBauen(knoten("div", undefined, z, "beschr ml-text"), b.text); }      // #587: baut nur Knoten, führt nie HTML aus
    }
    z.dataset.id = id; z.mlText = b.text;
    if (b.rolle === "agent") { z.style.borderLeftColor = farbe(b.harness); }
    return z;
  }
  function verlaufZeichnen(erstes) { verlaufMalen(el("mitlesen-liste"), verlauf, verlaufAelter, erstes); sprungZeigen(); }
  function verlaufMalen(liste, verlauf, aelter, erstes) {      // #852: auch für die Chatfenster
    var unten = erstes || liste.scrollHeight - liste.scrollTop - liste.clientHeight < 40;
    // #436: Aufgeklapptes und die gelesene Stelle überstehen das Nachladen. Der erste sichtbare Beitrag ist der Anker.
    var da = {}, anker = null, versatz = 0;
    Array.prototype.forEach.call(liste.children, function (z) {
      if (!z.dataset.id) { return; }
      da[z.dataset.id] = z;
      if (!anker && z.offsetTop + z.offsetHeight > liste.scrollTop) { anker = z.dataset.id; versatz = z.offsetTop - liste.scrollTop; }
    });
    var soll = [], vorher = null;
    if (verlauf.aelter) {
      var mehr = liste.querySelector(".ml-aelter");
      if (!mehr) { mehr = knoten("button", "Ältere laden", null, "ml-aelter"); mehr.type = "button"; mehr.addEventListener("click", aelter); }
      mehr.disabled = verlauf.laedt; mehr.textContent = verlauf.laedt ? "Wird geladen …" : "Ältere laden";
      soll.push(mehr);
    }
    verlauf.alt.concat(verlauf.neu).forEach(function (b) {
      if (vorher && (b.harness !== vorher.harness || b.chat !== vorher.chat)) {      // anderes Programm oder anderer Chat (#854)
        var w = da["w|" + b.id];
        if (!w) { w = knoten("div", (b.harness !== vorher.harness ? "Weiter mit " : "Weiter in einem anderen Chat mit ") + (NAME[b.harness] || b.harness), null, "ml-wechsel" + (b.harness !== vorher.harness ? " programm" : "")); w.dataset.id = "w|" + b.id; w.style.color = farbe(b.harness); }
        soll.push(w);
      }
      vorher = b;
      var z = da[b.id];
      soll.push(z && z.mlText === b.text ? z : verlaufKnoten(b, z));      // Unverändertes bleibt stehen, sonst ruckelt das Tablet
    });
    if (!soll.length) { soll.push(knoten("div", "Noch kein lesbarer Beitrag.", null, "ml-leer")); }
    soll.forEach(function (z, i) { if (liste.childNodes[i] !== z) { liste.insertBefore(z, liste.childNodes[i] || null); } });
    while (liste.childNodes.length > soll.length) { liste.removeChild(liste.lastChild); }
    if (unten) { liste.scrollTop = liste.scrollHeight; }
    else {
      Array.prototype.some.call(liste.children, function (z) {
        if (z.dataset.id !== anker) { return false; }
        liste.scrollTop = z.offsetTop - versatz;
        return true;
      });
    }
  }
  async function verlaufAelter() {
    if (verlauf.laedt || !verlauf.aelter) { return; }
    var lauf = mitlesenLauf, ab = verlauf.ab;
    verlauf.laedt = true; verlaufZeichnen();
    try {
      var r = await fetch(verlaufWeg() + "&vor=" + encodeURIComponent(ab), { headers: { Authorization: "Bearer " + token() } });
      var d = await r.json();
      if (lauf === mitlesenLauf && ab === verlauf.ab && r.ok) {
        verlauf.alt = verlaufErlaubt(verlauf, d.beitraege).concat(verlauf.alt); verlauf.ab = d.ab; verlauf.aelter = !!d.aelter;
      }
    } catch (e) { /* der Knopf bleibt stehen */ }
    if (lauf === mitlesenLauf) { verlauf.laedt = false; verlaufZeichnen(); }
  }
  function verlaufWeg() {
    return "/api/chat/mitlesen?verlauf=1&thema=" + encodeURIComponent(verlauf.projekt) + "&harness=" + encodeURIComponent(verlauf.harness) +
      "&filter=" + encodeURIComponent(verlauf.wahl);
  }
  el("mitlesen-liste").addEventListener("scroll", function () { if (this.scrollTop < 80 && mitlesenMarke) { verlaufAelter(); } });
  // #848: zur letzten Nachricht und von Übergabe zu Übergabe springen
  var sprungOrt = 0, sprungMeldung = "", sprungBis = 0;
  function amEnde(liste) { return liste.scrollHeight - liste.scrollTop - liste.clientHeight < 40; }
  function sprungZeigen() {
    var liste = el("mitlesen-liste"), marken = Array.from(liste.querySelectorAll(".ml-wechsel.programm")), n = marken.length;
    var i = marken.findIndex(function (z) { return z.classList.contains("ziel"); });
    el("chat-ende").classList.toggle("hidden", amEnde(liste));
    el("uebergabe-sprung").classList.toggle("hidden", !n && (!verlauf.aelter || !!verlauf.filter));
    el("uebergabe-stand").textContent = Date.now() < sprungBis ? sprungMeldung : i >= 0 ? "Übergabe " + (i + 1) + " von " + n : n + (n === 1 ? " Übergabe" : " Übergaben");
  }
  // lagen: Abstand jeder Trennzeile zum oberen Rand der Liste. jetzt: zuletzt angesprungene, falls seither nicht gescrollt wurde.
  function uebergabeZiel(lagen, jetzt, schritt, hoehe, ende) {
    if (jetzt >= 0) { return lagen[jetzt + schritt] === undefined ? -1 : jetzt + schritt; }
    if (schritt > 0) { return ende ? -1 : lagen.findIndex(function (y) { return y > 12; }); }
    var grenze = ende ? hoehe : 4;      // ganz unten zählt auch, was gerade zu sehen ist
    return lagen.filter(function (y) { return y < grenze; }).length - 1;
  }
  async function uebergabeSpringen(schritt, nochmal) {
    var liste = el("mitlesen-liste"), marken = Array.from(liste.querySelectorAll(".ml-wechsel.programm")), oben = liste.getBoundingClientRect().top, lauf = mitlesenLauf;
    var lagen = marken.map(function (z) { return z.getBoundingClientRect().top - oben; });
    var jetzt = Math.abs(liste.scrollTop - sprungOrt) < 2 ? marken.findIndex(function (z) { return z.classList.contains("ziel"); }) : -1;
    var i = uebergabeZiel(lagen, jetzt, schritt, liste.clientHeight, amEnde(liste));
    if (i < 0) {
      if (schritt < 0 && verlauf.aelter && !nochmal) {      // die vorige Übergabe kann im noch nicht geladenen Teil liegen
        await verlaufAelter();
        if (lauf === mitlesenLauf) { uebergabeSpringen(schritt, true); }
        return;
      }
      sprungMeldung = schritt > 0 ? "Danach kommt keine." : verlauf.aelter ? "Noch keine gefunden, ↑ sucht weiter." : "Davor gibt es keine.";
      sprungBis = Date.now() + 4000; sprungZeigen();
      return;
    }
    marken.forEach(function (z, n) { z.classList.toggle("ziel", n === i); });
    liste.scrollTop += lagen[i] - 8;
    sprungOrt = liste.scrollTop; sprungBis = 0;
    sprungZeigen();
  }
  el("mitlesen-liste").addEventListener("scroll", sprungZeigen);
  el("uebergabe-vor").addEventListener("click", function () { uebergabeSpringen(-1); });
  el("uebergabe-nach").addEventListener("click", function () { uebergabeSpringen(1); });
  el("chat-ende").addEventListener("click", function () {
    var liste = el("mitlesen-liste"); liste.scrollTop = liste.scrollHeight; liste.focus({ preventScroll: true });
  });
  // #853: Begonnene Texte je Projekt, nur im Speicher dieser Seite. Der gemerkte Empfänger hält die Rückfrage beim Wechsel am Leben.
  var entwuerfe = Object.create(null);
  function entwurfMerken() {
    if (!fokusProjekt) { return false; }
    var feld = el("chat-text"), k = projektKey(fokusProjekt), da = !!(feld.value.trim() || BILD_CHAT.daten) && chatSendet !== mitlesenLauf;      // was gerade hinausgeht, ist kein Entwurf
    if (da) { entwuerfe[k] = { text: feld.value, neu: zielNeu, zuletzt: zielZuletzt, bild: bildVon(BILD_CHAT) }; } else { delete entwuerfe[k]; }
    feld.value = ""; bildWeg(BILD_CHAT);
    return da;
  }
  function entwurfHolen(projekt) {
    var k = projektKey(projekt), e = entwuerfe[k];
    if (!e) { return; }
    delete entwuerfe[k];
    el("chat-text").value = e.text; zielNeu = e.neu; zielZuletzt = e.zuletzt;
    if (e.bild) { bildSetzen(BILD_CHAT, e.bild); }
    chatKnopf();
  }
  function entwurfZurueck(ziel, text, meldung, bild) {      // Senden misslang, als das Projekt schon verlassen war
    var k = projektKey(ziel.projekt), offen = !!fokusProjekt && projektKey(fokusProjekt) === k, feld = el("chat-text");
    var rest = offen ? feld.value : (entwuerfe[k] || { text: "" }).text, ganz = text + (rest.trim() ? "\n" + rest : "");
    if (offen) { feld.value = ganz; zielZuletzt = ziel.sitzung; if (bild && !BILD_CHAT.daten) { bildSetzen(BILD_CHAT, bild); } chatStatus(meldung, true); return; }
    entwuerfe[k] = { text: ganz, neu: "", zuletzt: ziel.sitzung, bild: entwuerfe[k] && entwuerfe[k].bild || bild };
    tickerZeigen(ziel.projekt + ": " + meldung);
  }
  function entwurfOffen() { return Object.keys(entwuerfe).length > 0; }
  // #371: Enter sendet an die gezeigte Sitzung; der Server prüft sie erneut. Kein automatischer zweiter Versuch.
  var chatQuittung = null, zielNeu = "", zielZuletzt = "";
  function chatStatus(text, warn) {
    el("chat-status").textContent = text;
    el("chat-status").classList.toggle("warn", !!warn);
  }
  function chatKnopf() { el("chat-los").disabled = chatSendet || !(el("chat-text").value.trim() || BILD_CHAT.daten || diktatAn(DIKTAT_CHAT)); }
  async function chatSenden() {
    if (diktatSenden(DIKTAT_CHAT)) { return; }
    var feld = el("chat-text"), text = feld.value, ziel = mitlesenZiel, lauf = mitlesenLauf;
    var anhang = bildVon(BILD_CHAT), bild = anhang && anhang.daten;
    if (chatSendet || !ziel || !(text.trim() || bild)) { return; }
    if (zielNeu) {
      chatStatus("Empfänger ist jetzt " + zielNeu + ". Passt das, sende noch einmal.", true);
      zielNeu = ""; return;
    }
    chatQuittung = null;
    chatSendet = lauf; feld.readOnly = true; chatKnopf();      // die Nummer sagt, aus welchem Chat gesendet wird
    chatStatus("Wird gesendet …");
    var antwort = await chatPost(ziel, text, { wann: el("chat-wann-wahl").value, bild: bild }), d = antwort.daten, gut = antwort.gut, meldung = antwort.meldung;
    chatSendet = false; feld.readOnly = false;
    if (lauf === mitlesenLauf) {      // auch wenn der Empfänger inzwischen wechselte: Dieser Text ist weg
      if (gut) { feld.value = zielNeu = ""; bildWeg(BILD_CHAT); }
      chatQuittung = d && d.zeit ? { sid: ziel.sitzung, zeit: d.zeit } : null;
      chatStatus(meldung, !gut || (d && d.status === "wartet_auf_weckung"));
    } else if (!gut) { entwurfZurueck(ziel, text, meldung, anhang); }
    chatKnopf();
  }
  // #839: Bild anhängen. Der Browser verkleinert es und macht ein PNG daraus, dabei fallen Aufnahmeort und andere Zusatzdaten weg.
  var BILD_CHAT = { knopf: "chat-anhang", platz: "chat-bild", feld: "chat-text", daten: "", nr: 0, melden: function (t) { chatStatus(t, true); }, danach: function () { chatKnopf(); } };
  var BILD_ORBI = { knopf: "orbi-anhang", platz: "orbi-bild", feld: "orbi-text", daten: "", nr: 0, melden: function (t) { blase(t, "orbi hinweis"); }, danach: function () {} };
  function bildWeg(ort) { ++ort.nr; ort.daten = ""; leeren(el(ort.platz)); el(ort.platz).classList.add("hidden"); ort.danach(); }
  function bildVon(ort) { return ort.daten ? { daten: ort.daten, flaeche: ort.flaeche } : null; }
  function bildSetzen(ort, bild) {
    bildWeg(ort);
    var platz = el(ort.platz); ort.daten = bild.daten; ort.flaeche = bild.flaeche;
    platz.appendChild(bild.flaeche);
    knoten("span", "Geht mit der nächsten Nachricht mit.", platz);
    bildZu(ort, platz); platz.classList.remove("hidden"); ort.danach();
  }
  function bildZu(ort, platz) {
    var zu = knoten("button", "✕", platz); zu.type = "button"; zu.title = "Bild entfernen"; zu.setAttribute("aria-label", "Bild entfernen");
    zu.addEventListener("click", function () { bildWeg(ort); });
  }
  // Das Bild verlässt den PC Richtung Programm. Das bestätigt der Nutzer je Gerät einmal selbst.
  function bildErlaubt() { try { return localStorage.getItem("orbitdesk_bild_ok") === "1"; } catch (e) { return false; } }
  function bildFragen(ort, datei) {
    bildWeg(ort);
    var platz = el(ort.platz);
    knoten("span", "Bilder gehen an das Programm, das antwortet: Claude (Anthropic) oder Codex (OpenAI). Nur technische Bilder, keine privaten Fotos oder Nachrichten.", platz);
    var ok = knoten("button", "Verstanden, anhängen", platz); ok.type = "button";
    ok.addEventListener("click", function () { try { localStorage.setItem("orbitdesk_bild_ok", "1"); } catch (e) {} bildNehmen(ort, datei, true); });
    bildZu(ort, platz); platz.classList.remove("hidden");
  }
  async function bildNehmen(ort, datei, bestaetigt) {
    if (el(ort.knopf).disabled) { ort.melden(el(ort.knopf).title + "."); return; }
    if (!bestaetigt && !bildErlaubt()) { bildFragen(ort, datei); return; }
    bildWeg(ort);
    var nr = ort.nr, bild;
    if (!/^image\//.test(datei.type)) { ort.melden("Nur Bilder lassen sich anhängen."); return; }
    if (datei.size > 40000000) { ort.melden("Das Bild ist zu groß."); return; }
    try { bild = await createImageBitmap(datei); } catch (e) { ort.melden("Dieses Bild lässt sich hier nicht öffnen. PNG und JPG gehen."); return; }
    if (nr !== ort.nr) { return; }
    var mass = Math.min(1, 1600 / Math.max(bild.width, bild.height)), flaeche = document.createElement("canvas"), daten = "";
    for (var versuch = 0; versuch < 3; versuch++, mass *= .7) {      // ein Foto wird als PNG groß, dann kleiner
      flaeche.width = Math.max(1, Math.round(bild.width * mass)); flaeche.height = Math.max(1, Math.round(bild.height * mass));
      flaeche.getContext("2d").drawImage(bild, 0, 0, flaeche.width, flaeche.height);
      daten = flaeche.toDataURL("image/png").split(",")[1] || "";
      if (daten.length < 7500000) { break; }
    }
    bild.close();
    if (!daten || daten.length >= 7500000) { ort.melden("Das Bild ist zu groß."); return; }
    flaeche.setAttribute("role", "img"); flaeche.setAttribute("aria-label", "Vorschau des Bildes");
    bildSetzen(ort, { daten: daten, flaeche: flaeche });
  }
  [BILD_CHAT, BILD_ORBI].forEach(function (ort) {
    el(ort.knopf).addEventListener("click", function () {
      var wahl = document.createElement("input"); wahl.type = "file"; wahl.accept = "image/*";
      wahl.addEventListener("change", function () { if (wahl.files[0]) { bildNehmen(ort, wahl.files[0]); } });
      wahl.click();
    });
    el(ort.feld).addEventListener("paste", function (e) {
      var datei = Array.prototype.find.call(e.clipboardData && e.clipboardData.files || [], function (f) { return /^image\//.test(f.type); });
      if (datei) { e.preventDefault(); bildNehmen(ort, datei); }
    });
  });
  function wannZeigen(harness) {      // #843: Antigravity und Hermes nehmen die Wahl nicht an
    var geht = harness === "claude" || harness === "codex", fest = el("chat-wann-fest");
    el("chat-anhang").disabled = !geht;
    el("chat-anhang").title = geht ? "Bild anhängen. Einfügen mit Strg+V geht auch" : (NAME[harness] || harness) + " kann hier noch keine Bilder ansehen";
    el("chat-wann").classList.toggle("hidden", !geht);
    fest.classList.toggle("hidden", geht);
    fest.textContent = geht ? "" : "Bei " + (NAME[harness] || harness) + " lässt sich nicht wählen, wann der Chat sie liest.";
  }
  async function chatVorziehen(ziel, id, knopf) {
    knopf.disabled = true;
    var antwort = await chatPost(ziel, "", { vorziehen: id });
    if (mitlesenZiel && mitlesenZiel.sitzung === ziel.sitzung) { chatStatus(antwort.meldung, !antwort.gut); }
  }
  async function chatZurueckziehen(ziel, id, knopf) {
    knopf.disabled = true;
    var antwort = await chatPost(ziel, "", { zurueckziehen: id });
    if (mitlesenZiel && mitlesenZiel.sitzung === ziel.sitzung) { chatStatus(antwort.meldung, !antwort.gut); }
  }
  async function chatPost(ziel, text, mehr) {      // #852: der eine Sendeweg für Projektchat und Fenster
    try {
      var r = await fetch("/api/chat/senden", { method: "POST",
        headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
        body: JSON.stringify({ thema: ziel.thema, harness: ziel.harness, sitzung: ziel.sitzung, text: text,
          wann: mehr && mehr.wann || undefined, vorziehen: mehr && mehr.vorziehen,
          zurueckziehen: mehr && mehr.zurueckziehen, bild: mehr && mehr.bild || undefined }) });
      var d = await r.json();
      return { gut: !!(r.ok && d.ok), meldung: d.meldung || d.fehler || "Nicht gesendet.", daten: d };
    } catch (e) {
      return { gut: false, meldung: "Verbindung unterbrochen. Bitte im Chat nachsehen, bevor du erneut sendest.", daten: null };
    }
  }
  el("chat-senden").addEventListener("submit", function (e) { e.preventDefault(); chatSenden(); });
  el("chat-text").addEventListener("input", chatKnopf);
  el("chat-text").addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!e.repeat) { chatSenden(); } }
  });
  function terminalZeigen(auf) {
    el("terminal-bereich").classList.toggle("auf", auf);
    el("terminal-auf").setAttribute("aria-expanded", String(auf));
  }
  el("terminal-auf").addEventListener("click", function () { terminalZeigen(!el("terminal-bereich").classList.contains("auf")); });
  async function mitlesenStart(projekt, harness, entwurfBehalten) {
    var lauf = ++mitlesenLauf, takt = 4000;
    verlauf = { alt: [], neu: [], seit: "", ab: "", aelter: false, laedt: false, filter: "", projekt: projekt, harness: harness || "",
      wahl: entwurfBehalten ? verlauf.wahl : verlaufWahl() };
    mitlesenZiel = null; if (!entwurfBehalten) { el("chat-text").value = zielNeu = zielZuletzt = ""; bildWeg(BILD_CHAT); } el("chat-senden").classList.add("hidden");
    chatQuittung = null; chatStatus(""); chatKnopf();
    mitlesenMarke = "";
    el("mitlesen-kopf").textContent = "Chat wird geladen …";
    leeren(el("mitlesen-liste")); sprungZeigen();
    while (lauf === mitlesenLauf) {
      if (!document.hidden) {
        try {
          var r = await fetch(verlaufWeg() + "&marke=" + encodeURIComponent(mitlesenMarke) + "&seit=" + encodeURIComponent(verlauf.seit),
            { headers: { Authorization: "Bearer " + token() } });
          var d = await r.json();
          if (lauf !== mitlesenLauf) { return; }
          takt = d.status === "rechnet" ? 1500 : 4000;     // #436: arbeitet der Chat, zügig nachladen
          if (r.ok) { mitlesenZeigen(d); } else { el("mitlesen-kopf").textContent = d.fehler || "Chat nicht lesbar."; }
        } catch (e) {
          if (lauf === mitlesenLauf) { el("mitlesen-kopf").textContent = "Verbindung unterbrochen – neuer Versuch …"; }
        }
      }
      await new Promise(function (weiter) { setTimeout(weiter, takt); });
    }
  }
  function mitlesenStop() { ++mitlesenLauf; }
  function fokusSchliessen() {
    terminalStoppen();
    if (entwurfMerken()) { tickerZeigen("Dein Text für " + fokusProjekt + " ist noch nicht gesendet. Er wartet in der Projektansicht."); }
    mitlesenStop();
    el("terminal-bereich").classList.remove("offen");
    terminalZeigen(false);
    fokusProjekt = "";
    if (el("detailkarte").classList.contains("oben")) { detailZeigen(null); detailOrt(false); }
    el("fokus").classList.add("hidden");
    document.body.classList.remove("fokus");
  }
  el("fokus-zu").addEventListener("click", function () { fokusSchliessen(); });
  /*__FENSTER_JS__*/

