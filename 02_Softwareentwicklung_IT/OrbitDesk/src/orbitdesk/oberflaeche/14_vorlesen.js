  // --- Vorlesen (#525): mit der Stimme des Geräts, ohne Internet und ohne Kosten ---------------------
  var vorlesenAn = false;
  try { vorlesenAn = localStorage.getItem("orbitdesk-vorlesen") === "1"; } catch (e) {}
  function sprechbar(text) {
    return String(text || "").replace(/```[\s\S]*?(```|$)/g, " Code ausgelassen. ").replace(/^\s*\|.*$/gm, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/https?:\/\/\S+/g, "").replace(/#(\d+)/g, "Nummer $1")
      .replace(/[*_`>|]|[\u2190-\u2BFF\uFE0F]|[\uD83C-\uD83E][\uDC00-\uDFFF]/g, " ").replace(/\s*\n+\s*/g, ". ").replace(/([.!?:])\s*\./g, "$1").replace(/\s+/g, " ").trim();
  }
  function vorlesen(text, nurKlaus) {      // Orbis Antwort, wenn „Antworten vorlesen“ an ist
    if (!vorlesenAn) { return; }
    stille();
    sprechen(text, 900, undefined, nurKlaus);
  }
  // #772: Stimmen. Klaus, Sadaltager und Erinome erzeugt der PC, gespielt wird auf diesem Gerät. „geraet“ spricht der Browser selbst.
  var PC_STIMMEN = { klaus: "Klaus", sadaltager: "Sadaltager", erinome: "Erinome" }, stimmeWahl = "klaus";
  try { stimmeWahl = localStorage.getItem("orbitdesk-stimme") || "klaus"; } catch (e) {}
  var ruf = null, tonOffen = 0, tonRaum = null, tonLauf = 0, tonQuelle = null, tonKette = Promise.resolve(), stillSeit = 0, geraetGehoert = false, sprachMeldung = "";
  function sprachMelden(text) {      // dieselbe Störung nur einmal zeigen, bis es wieder klappt
    if (sprachMeldung === text) { return; }
    sprachMeldung = text; blase("🔈 " + text, "hinweis");
  }
  function tonWecken() {      // Browser geben Ton erst nach einem Tipp frei
    var Raum = window.AudioContext || window.webkitAudioContext;
    if (!tonRaum && Raum) { try { tonRaum = new Raum(); tonRaum.onstatechange = tonSperreZeigen; } catch (e) { return; } }
    if (tonRaum && tonRaum.state !== "running") { tonRaum.resume().catch(function () {}); }
  }
  function tonSperreZeigen() {      // #873: nach dem Neuladen bleibt der Ton bis zum ersten Tipp gesperrt
    el("ton-sperre").classList.toggle("hidden", !(ansagenAn || vorlesenAn || ablaufAn) || !tonRaum || tonRaum.state === "running");
  }
  function stille() {
    tonLauf++;
    if (tonQuelle) { try { tonQuelle.stop(); } catch (e) {} tonQuelle = null; }
    if (window.speechSynthesis) { if (speechSynthesis.speaking || speechSynthesis.pending) { stillSeit = Date.now(); } speechSynthesis.cancel(); }
    if (ruf && ruf.zustand === "sprechen") { rufHoeren(ruf); }      // unterbrochen: Orbi hört wieder zu
  }
  async function tonHolen(text, stimme) {
    var r = await fetch("/api/orbi/stimme", { method: "POST", body: JSON.stringify({ text: text, stimme: stimme }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } });
    if (!r.ok) { throw new Error(((await r.json().catch(function () { return {}; })).fehler) || "Der Sprachdienst antwortet gerade nicht."); }
    return r.arrayBuffer();
  }
  async function tonSpielen(roh, lauf, bis) {
    tonWecken();
    for (var i = 0; i < 20 && tonRaum && tonRaum.state !== "running"; i++) { await new Promise(function (r) { setTimeout(r, 100); }); }
    if (tonRaum && tonRaum.state !== "running" && !ruf) { tonSperreZeigen(); }
    while (tonRaum && tonRaum.state !== "running" && !ruf && lauf === tonLauf && Date.now() < bis) { await new Promise(function (r) { setTimeout(r, 200); }); }
    if (lauf !== tonLauf) { return; }
    if (!tonRaum || tonRaum.state !== "running") { throw new Error("Der Browser gibt den Ton noch nicht frei. Tippe einmal auf die Seite."); }
    var werte = new Int16Array(roh, 0, roh.byteLength >> 1), puffer = tonRaum.createBuffer(1, Math.max(1, werte.length), 24000), ziel = puffer.getChannelData(0);
    for (var k = 0; k < werte.length; k++) { ziel[k] = werte[k] / 32768; }
    await new Promise(function (r) {
      var q = tonQuelle = tonRaum.createBufferSource();
      q.buffer = puffer; q.connect(tonRaum.destination); q.onended = r; q.start();
    });
  }
  function abschnitte(saetze) {      // der erste Satz allein, damit es schnell losgeht
    var teile = [];
    saetze.forEach(function (s, i) {
      s = s.trim();
      if (i > 1 && teile[teile.length - 1].length + s.length < 400) { teile[teile.length - 1] += " " + s; } else { teile.push(s); }
    });
    return teile;
  }
  function pcSprechen(saetze, fertig, stimme, nurKlaus) {
    var lauf = tonLauf, teile = abschnitte(saetze), stelle = 0, vorher = tonKette, bis = Date.now() + 300000;
    function holen(i) { if (i >= teile.length) { return null; } var p = tonHolen(teile[i], stimme); p.catch(function () {}); return p; }
    var naechster = holen(0);
    tonOffen++;
    tonKette = (async function () {
      await vorher;
      for (var n = 0; n < (ruf ? 10 : 200) && lauf === tonLauf && window.speechSynthesis && (speechSynthesis.speaking || speechSynthesis.pending); n++) {      // #834: nicht ewig, die Meldung kann hängen
        await new Promise(function (r) { setTimeout(r, 150); }); }
      for (; stelle < teile.length; stelle++) {
        if (lauf !== tonLauf) { return; }
        var roh = await naechster;
        naechster = holen(stelle + 1);
        await tonSpielen(roh, lauf, bis);
        sprachMeldung = "";
      }
      if (lauf === tonLauf && fertig) { fertig(); }
    })().catch(function (e) {
      if (lauf !== tonLauf) { return; }
      sprachMelden(PC_STIMMEN[stimme] + " ist gerade nicht zu hören: " + (e instanceof TypeError ? "OrbitDesk ist nicht erreichbar." : e.message));
      if (!geraetSprechen(teile.slice(stelle), fertig, nurKlaus) && fertig) { fertig(); }
    }).then(function () { tonOffen--; });
  }
  function geraetStimmen() { return window.speechSynthesis ? speechSynthesis.getVoices().filter(function (v) { return /^de/i.test(v.lang); }) : []; }
  function geraetSprechen(saetze, fertig, nurLokal) {      // nurLokal: Text für Klaus geht nie an eine Browserstimme aus dem Netz
    if (!window.speechSynthesis) { return false; }
    var alle = geraetStimmen().filter(function (v) { return !nurLokal || v.localService; });
    if (nurLokal && !alle.length) { return false; }
    var name = stimmeWahl.replace(/^geraet:?/, "");
    var stimme = alle.filter(function (v) { return v.voiceURI === name; })[0] || alle.sort(function (a, b) { return b.localService - a.localService; })[0];
    var lauf = tonLauf, gestartet = false;
    function los() {
      if (lauf !== tonLauf) { return; }
      saetze.forEach(function (satz, i) {
        var s = new SpeechSynthesisUtterance(satz.trim());
        s.lang = "de-DE";
        if (stimme) { s.voice = stimme; }
        s.onstart = function () { gestartet = geraetGehoert = true; };
        if (fertig) { s.onerror = fertig; if (i === saetze.length - 1) { s.onend = fertig; } }
        speechSynthesis.speak(s);
      });
      setTimeout(function () {
        if (!gestartet && !geraetGehoert && lauf === tonLauf) { sprachMelden("Dieses Gerät hat keine nutzbare eigene Stimme. Wähle in den Einstellungen unter „Vorlesen“ Klaus, Sadaltager oder Erinome."); if (fertig) { fertig(); } }
      }, 5000);
    }
    var warten = 150 - (Date.now() - stillSeit);      // direkt nach dem Abbrechen verschluckt Android den nächsten Satz
    if (warten > 0) { setTimeout(los, warten); } else { los(); }
    return true;
  }
  function sprechen(text, grenze, fertig, nurKlaus) {      // in kurzen Stücken, sonst brechen manche Browser lange Texte ab
    if (anrufAktiv || diktat || (ruf && !ruf.darf)) { return false; }      // im Anruf spricht nur die Antwort
    var rein = sprechbar(text), saetze = rein.slice(0, grenze).match(/[^.!?]+[.!?]*/g) || [];
    if (rein.length > grenze) { if (saetze.length > 1) { saetze.pop(); } saetze.push("Den Rest liest du auf dem Bildschirm."); }
    saetze = saetze.reduce(function (alle, s) { return alle.concat(s.match(/.{1,220}(?:\s|$)|.{1,220}/g) || []); }, []).filter(function (s) { return s.trim(); });
    if (!saetze.length) { return false; }
    if (!PC_STIMMEN[stimmeWahl] && !(nurKlaus && !geraetStimmen().some(function (v) { return v.localService; }))) {
      if (!tonOffen) { return geraetSprechen(saetze, fertig, nurKlaus); }
      var lauf = tonLauf;      // erst ausreden lassen, was der PC gerade spricht
      tonKette = tonKette.then(function () { if (lauf === tonLauf) { geraetSprechen(saetze, fertig, nurKlaus); } });
      return !!window.speechSynthesis;
    }
    pcSprechen(saetze, fertig, nurKlaus ? "klaus" : stimmeWahl, nurKlaus);      // #865: Text von Hermes bekommen die beiden Google-Stimmen nie
    return true;
  }
  // #691: Jeder Beitrag lässt sich einzeln vorlesen, ein zweiter Tipp stoppt. Gemerkt wird der Text, weil die Liste neu gezeichnet wird.
  var liest = null;
  function lautZeichen(k, an) {      // die beiden Symbole liegen fertig in der Seite, nie als Text im Skript
    k.replaceChildren(el(an ? "laut-stopp" : "laut-bild").content.cloneNode(true)); k.classList.toggle("an", an);
    k.setAttribute("aria-label", an ? "Vorlesen stoppen" : "Diesen Text vorlesen");
  }
  function lautMalen() {
    Array.prototype.forEach.call(document.querySelectorAll(".laut"), function (k) {
      var an = !!liest && k.lautText === liest.text;
      if (k.classList.contains("an") !== an) { lautZeichen(k, an); }
    });
  }
  function lautKnopf(ziel, text, nurKlaus) {
    var k = knoten("button", "", ziel, "laut");
    k.type = "button"; k.lautText = text; k.title = "Vorlesen, noch ein Tipp stoppt";
    lautZeichen(k, !!liest && liest.text === text);
    k.addEventListener("click", function (ev) {
      ev.stopPropagation();
      var stopp = !!liest && liest.text === text, lauf = { text: text };
      liest = null; stille();
      if (!stopp) {
        liest = lauf;
        if (!sprechen(text, 20000, function () { if (liest === lauf) { liest = null; lautMalen(); } }, nurKlaus)) { liest = null; if (!anrufAktiv && !ruf && !diktat) { k.title = "Hier gibt es keinen Text zum Vorlesen, nur einen Verweis"; tickerZeigen(k.title); } }
      }
      lautMalen();
    });
  }
  // #691: Neues aus dem Kurzbericht ansagen. Der Stand läuft immer mit, damit beim Einschalten nichts Altes nachkommt.
  var ansagenAn = false, ansageStand = null;
  try { ansagenAn = localStorage.getItem("orbitdesk-ansagen") === "1"; } catch (e) {}
  // #866: Im geöffneten Projekt erzählt „Ablauf vorlesen“ nur dessen Weg, sonst gilt „Neues ansagen“ für alle.
  var ablaufAn = false, ablaufNr = null, gesagtNr = {};      // #857: gesagtNr hat `nebenherZeigen` schon vorgelesen
  try { ablaufAn = localStorage.getItem("orbitdesk-ablauf") === "1"; } catch (e) {}
  function ansageDarf(projekt) {
    function kern(t) { return String(t || "").toLowerCase().replace(/[^a-z0-9]/g, ""); }
    return ablaufAn && fokusProjekt ? kern(projekt) === kern(fokusProjekt) : ansagenAn;
  }
  // #873: Nach einem Update lädt die Seite neu. Der Stand der letzten zehn Minuten bleibt, damit nichts dazwischen verloren geht.
  function ansageMerken() {
    try { localStorage.setItem("orbitdesk-ansagestand", JSON.stringify({ zeit: Date.now(), stand: ansageStand, nr: ablaufNr, starts: startAnsagen })); } catch (e) {}
  }
  function ansageHolen() {
    try {
      var g = JSON.parse(localStorage.getItem("orbitdesk-ansagestand") || "null");
      if (!g || !(Date.now() - g.zeit < 600000)) { return; }
      if (g.stand && g.stand.zeilen && g.stand.da && g.stand.gesagt) { ansageStand = g.stand; }
      if (Number.isInteger(g.nr)) { ablaufNr = g.nr; }
      if (Array.isArray(g.starts)) { startAnsagen = g.starts; if (startAnsagen.length) { startTakt = setInterval(startAnsagenPruefen, 1000); } }
    } catch (e) {}
  }
  function ablaufAnsagen(liste) {      // Pull Request, Prüfung, Landeerlaubnis, Aufräumen. Altes kommt beim Laden nicht nach
    if (!liste) { return; }
    var bis = liste.reduce(function (m, e) { return Math.max(m, e.nr); }, ablaufNr || 0);
    var neu = ablaufNr === null ? [] : liste.filter(function (e) { return e.nr > ablaufNr && !gesagtNr[e.nr] && /^ablauf/.test(e.art) && ansageDarf(e.projekt); });
    ablaufNr = bis; ansageMerken();
    neu.slice(-4).forEach(function (e) { gesagtNr[e.nr] = true; sprechen(e.text, 300); });
  }
  function ansagenNeu(alt, b, jetzt) {
    var stand = { zeilen: Object.assign({}, alt && alt.zeilen), da: Object.assign({}, alt && alt.da), gesagt: Object.assign({}, alt && alt.gesagt) }, saetze = [], nurKlaus = {}, starts = {}, projekte = {}, projekt = "";
    function sagen(k, satz) {      // dieselbe Meldung höchstens alle zehn Minuten
      if (!alt || (stand.gesagt[k] && jetzt - stand.gesagt[k] < 600000)) { return; }
      stand.gesagt[k] = jetzt; saetze.push(satz); projekte[satz] = projekt;
    }
    b.zeilen.forEach(function (z) {
      var k = z.projekt + "#" + z.nummer, vorher = stand.zeilen[k], wer = z.projekt + (z.nummer ? ", Nummer " + z.nummer : "");
      projekt = z.projekt;
      stand.zeilen[k] = z.lage;
      if (vorher === z.lage) { return; }
      if (z.lage === "wartet") { nurKlaus[z.satz] = true; sagen(k + "wartet", wer + " wartet auf dich."); sagen(k + "frage", z.satz); }      // die Frage stammt aus dem Chat
      else if (z.lage === "hakt") { sagen(k + "hakt", wer + " hakt. " + z.satz); }
      else if (!vorher && z.nummer) { var start = wer + " ist gestartet: " + z.thema + "."; starts[start] = z.nummer; sagen(k + "start", start); }
    });
    b.gelandet.forEach(function (p) {
      var k = p.zeit + p.titel;
      if (stand.da[k]) { return; }
      stand.da[k] = true; projekt = p.projekt;
      sagen(k, "Gelandet, " + p.projekt + ": " + p.titel.replace(/^\w+(\([^)]*\))?!?:\s*/, "").replace(/\s*\(#\d+\)/g, "") + ". Der Merge ist durch.");
    });
    return { stand: stand, saetze: saetze, nurKlaus: nurKlaus, starts: starts, projekte: projekte };
  }
  // #801: „ist gestartet“ kommt erst, wenn das Shuttle im Orbit ist. Fliegt fünf Minuten lang nichts, entfällt der Satz.
  var startAnsagen = [], startTakt = null;
  function startAnsagenPruefen() {
    startAnsagen = startAnsagen.filter(function (a) {
      if (!ansageDarf(a.projekt) || Date.now() > a.bis) { return false; }
      var sh = shuttles.filter(function (s) { return new RegExp("-" + a.nummer + "$").test(s.branch || ""); })[0];
      if (!sh || sh.startZeit != null) { return true; }
      sprechen(a.satz, 300); return false;
    });
    if (!startAnsagen.length && startTakt) { clearInterval(startTakt); startTakt = null; }
  }
  function ansagen(b) {
    var neu = ansagenNeu(ansageStand, b, Date.now());
    ansageStand = neu.stand;
    neu.saetze = neu.saetze.filter(function (t) {
      if (!ansageDarf(neu.projekte[t])) { return false; }
      if (!neu.starts[t]) { return true; }
      startAnsagen.push({ satz: t, nummer: neu.starts[t], projekt: neu.projekte[t], bis: Date.now() + 300000 }); return false;
    });
    if (startAnsagen.length && !startTakt) { startTakt = setInterval(startAnsagenPruefen, 1000); }
    neu.saetze.slice(0, 4).forEach(function (t) { sprechen(t, 300, undefined, neu.nurKlaus[t]); });
    if (neu.saetze.length > 4) { sprechen("Dazu " + (neu.saetze.length - 4) + " weitere Meldungen.", 300); }
  }
  ansageHolen();
  function ansagenZeigen() {
    var k = el("ansagen");
    k.classList.toggle("an", ansagenAn); k.setAttribute("aria-pressed", String(ansagenAn));
    k.textContent = ansagenAn ? "🔔 Neues ansagen: an" : "🔔 Neues ansagen";
  }
  el("ansagen").addEventListener("click", function () {
    ansagenAn = !ansagenAn;
    try { localStorage.setItem("orbitdesk-ansagen", ansagenAn ? "1" : "0"); } catch (e) {}
    ansagenZeigen(); liest = null; stille(); lautMalen();
    if (ansagenAn) { sprechen("Ich sage dir jetzt, wenn etwas passiert. " + (board && board.bericht ? board.bericht.kopf.replace(/ · /g, ", ") + "." : ""), 300); }
  });
  ansagenZeigen();
  function ablaufZeigen() {
    var k = el("ablauf-vorlesen");
    k.classList.toggle("an", ablaufAn); k.setAttribute("aria-pressed", String(ablaufAn));
    k.textContent = ablaufAn ? "🔔 Ablauf vorlesen: an" : "🔔 Ablauf vorlesen";
  }
  el("ablauf-vorlesen").addEventListener("click", function () {
    ablaufAn = !ablaufAn;
    try { localStorage.setItem("orbitdesk-ablauf", ablaufAn ? "1" : "0"); } catch (e) {}
    ablaufZeigen(); liest = null; stille(); lautMalen();
    if (ablaufAn) { sprechen("Ich erzähle dir, wie es mit " + fokusProjekt + " weitergeht.", 300); }
  });
  ablaufZeigen();
  function vorlesenZeigen() {
    var k = el("vorlesen");
    k.classList.toggle("an", vorlesenAn);
    k.setAttribute("aria-pressed", String(vorlesenAn));
    k.textContent = vorlesenAn ? "🔊 Antworten vorlesen: an" : "🔈 Antworten vorlesen";
  }
  el("vorlesen").addEventListener("click", function () {
    vorlesenAn = !vorlesenAn;
    try { localStorage.setItem("orbitdesk-vorlesen", vorlesenAn ? "1" : "0"); } catch (e) {}
    vorlesenZeigen();
    stille();
    if (vorlesenAn) { sprechen("Ich lese dir jetzt meine Antworten vor.", 100); }
  });
  vorlesenZeigen();
  function stimmenListe() {
    var liste = Object.keys(PC_STIMMEN).map(function (k) { return { wert: k, text: PC_STIMMEN[k] }; });
    if (window.speechSynthesis) {
      liste.push({ wert: "geraet", text: "Gerät" });
      geraetStimmen().forEach(function (v) { liste.push({ wert: "geraet:" + v.voiceURI, text: "Gerät: " + v.name }); });
    }
    // Eine gewählte Gerätestimme, die der Browser noch nicht gemeldet hat, bleibt sichtbar statt still zu wechseln.
    if (/^geraet:/.test(stimmeWahl) && !liste.some(function (o) { return o.wert === stimmeWahl; })) { liste.push({ wert: stimmeWahl, text: "Gerät: gerade nicht verfügbar" }); }
    return liste;
  }
  function stimmeProbe() { liest = null; stille(); lautMalen(); sprachMeldung = ""; sprechen("Hallo, so klinge ich beim Vorlesen.", 100); }
  function stimmeSetzen(wert) {
    stimmeWahl = wert;
    try { localStorage.setItem("orbitdesk-stimme", stimmeWahl); } catch (e) {}
    stimmeProbe();
  }
  if (!PC_STIMMEN[stimmeWahl] && !(window.speechSynthesis && /^geraet(:|$)/.test(stimmeWahl))) { stimmeWahl = "klaus"; }
  if (window.speechSynthesis && speechSynthesis.addEventListener) {
    speechSynthesis.addEventListener("voiceschanged", function () {      // manche Browser liefern sie später
      var wahl = el("stimme"); if (!wahl) { return; }
      leeren(wahl); stimmenListe().forEach(function (o) { knoten("option", o.text, wahl).value = o.wert; }); wahl.value = stimmeWahl;
    });
  }
  document.addEventListener("click", tonWecken, true);
  if (ansagenAn || vorlesenAn || ablaufAn) { tonWecken(); setTimeout(tonSperreZeigen, 1500); }
  if (!AM_PC) { el("anruf").title = "Freihändig mit Orbi sprechen, über Mikrofon und Lautsprecher dieses Geräts"; }

  // --- Sprechen statt tippen (#525): aufnehmen, in Text umwandeln, prüfen. Gesendet wird nur von Hand. ---
  var diktat = null, DIKTAT_S = 60;
  function diktatKnopf(text, an, wandelt) {      // „“ heißt bereit; während der Aufnahme steht die Zeit im Knopf
    var k = el(diktatOrt.knopf);
    k.querySelector("span").textContent = text; k.classList.toggle("an", !!an); k.classList.toggle("wandelt", !!wandelt);
    k.setAttribute("aria-label", an ? "Aufnahme beenden, der Text kommt ins Feld" : wandelt ? "Aufnahme wird zu Text" : diktatOrt.name);
    diktatOrt.danach();
  }
  // Ein Klick auf „Senden“ während der Aufnahme beendet sie und schickt den erkannten Text gleich ab. Der Aufnahmeknopf füllt nur das Feld.
  function diktatAn(ort) { return !!diktat && diktat.ort === ort; }
  function diktatSenden(ort) {
    if (!diktatAn(ort)) { return false; }
    if (diktat.geraet) { diktat.senden = true; diktatStoppen(); }
    return true;
  }
  function diktatMelden(text) { diktatOrt.melden(text); }
  // #780: dieselbe Aufnahme für Orbi und für den geöffneten Projektchat. „weg“ heißt: Das Feld gehört nicht mehr zu dem, was gesprochen wurde.
  var DIKTAT_ORBI = { knopf: "diktat", name: "Nachricht sprechen", feld: "orbi-text", melden: function (t) { blase("🎙 " + t, "orbi hinweis"); }, danach: function () {}, weg: function () { return false; },
    senden: function () { el("orbi-form").requestSubmit(); } };
  var DIKTAT_CHAT = { knopf: "chat-diktat", name: "Nachricht an diesen Chat sprechen", feld: "chat-text", melden: function (t) { chatStatus("🎙 " + t, true); }, danach: chatKnopf, senden: chatSenden,
    weg: function (lauf) { return verlauf.projekt !== lauf.projekt || !el("mitlesen-kopf").offsetParent; } };
  var diktatOrt = DIKTAT_ORBI;
  async function diktatStarten(ort) {
    diktatOrt = ort;
    if (ruf) { diktatMelden("Im Anruf hört Orbi schon zu."); return; }
    if (!navigator.mediaDevices || !window.MediaRecorder) { diktatMelden("Das Mikrofon gibt der Browser nur über die gesicherte Adresse frei."); return; }
    var lauf = diktat = { teile: [], abbruch: false, ort: ort, projekt: verlauf.projekt };
    stille();
    diktatKnopf("…");
    try { lauf.strom = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }); }
    catch (e) {
      diktat = null; diktatKnopf("");
      diktatMelden(e.name === "NotAllowedError" ? "Das Mikrofon ist gesperrt. Erlaube es neben der Adresse im Browser." : "Kein Mikrofon gefunden.");
      return;
    }
    if (ort.weg(lauf)) { lauf.strom.getTracks().forEach(function (t) { t.stop(); }); diktat = null; diktatKnopf(""); return; }
    lauf.geraet = new MediaRecorder(lauf.strom);
    lauf.geraet.ondataavailable = function (e) { if (e.data.size) { lauf.teile.push(e.data); } };
    lauf.geraet.onstop = function () { diktatFertig(lauf); };
    lauf.start = Date.now();
    lauf.geraet.start();
    diktatKnopf("0:00", true);
    lauf.takt = setInterval(function () {
      var s = Math.floor((Date.now() - lauf.start) / 1000);
      if (s !== lauf.s) { lauf.s = s; diktatKnopf(Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"), true); }
      if (ort.weg(lauf)) { lauf.abbruch = true; }      // Fenster zu oder anderes Projekt: Mikrofon aus, nichts umwandeln
      if (s >= DIKTAT_S || lauf.abbruch) { diktatStoppen(); }
    }, 250);
  }
  function diktatStoppen() {
    if (!diktat || !diktat.geraet || diktat.geraet.state === "inactive") { return; }
    var strom = diktat.strom;
    clearInterval(diktat.takt);
    diktat.geraet.stop();
    strom.getTracks().forEach(function (t) { t.stop(); });
  }
  async function alsWav(blob) {      // 16 kHz, ein Kanal, 16 Bit: klein genug und überall lesbar
    var raum = new (window.AudioContext || window.webkitAudioContext)(), ton;
    try { ton = await raum.decodeAudioData(await blob.arrayBuffer()); } finally { raum.close(); }
    return wavAus(ton);
  }
  async function wavAus(ton) {
    var um = new OfflineAudioContext(1, Math.max(1, Math.ceil(Math.min(ton.duration, DIKTAT_S) * 16000)), 16000), q = um.createBufferSource();
    q.buffer = ton; q.connect(um.destination); q.start();
    var werte = (await um.startRendering()).getChannelData(0), d = new DataView(new ArrayBuffer(44 + werte.length * 2));
    function wort(ort, t) { for (var i = 0; i < t.length; i++) { d.setUint8(ort + i, t.charCodeAt(i)); } }
    wort(0, "RIFF"); d.setUint32(4, 36 + werte.length * 2, true); wort(8, "WAVEfmt "); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true);
    d.setUint32(24, 16000, true); d.setUint32(28, 32000, true); d.setUint16(32, 2, true); d.setUint16(34, 16, true); wort(36, "data"); d.setUint32(40, werte.length * 2, true);
    for (var i = 0; i < werte.length; i++) { d.setInt16(44 + i * 2, Math.max(-1, Math.min(1, werte[i])) * 32767, true); }
    return d.buffer;
  }
  async function diktatFertig(lauf) {
    var fertig = false;
    if (lauf.abbruch || lauf.ort.weg(lauf)) { lauf.teile = []; diktat = null; diktatKnopf(""); return; }
    diktatKnopf("…", false, true);
    try {
      var wav = await alsWav(new Blob(lauf.teile, { type: lauf.geraet.mimeType }));
      lauf.teile = [];
      var r = await fetch("/api/orbi/diktat", { method: "POST", body: wav, headers: { Authorization: "Bearer " + token(), "Content-Type": "audio/wav" } });
      var d = await r.json(), feld = el(lauf.ort.feld);
      while (feld.readOnly) { await new Promise(function (f) { setTimeout(f, 200); }); }      // die vorige Nachricht geht gerade erst hinaus
      if (lauf.ort.weg(lauf)) { d = null; }      // nie in das Feld eines anderen Chats
      else if (!r.ok) { diktatMelden(d.fehler || "Die Umwandlung hat nicht geklappt."); }
      else { feld.value = (feld.value.trim() + " " + d.text).trim().slice(0, 2000); fertig = true; schnellZeigen(false); if (!lauf.senden) { feld.focus(); } }
    } catch (e) { diktatMelden("Die Aufnahme ließ sich nicht umwandeln."); }
    diktat = null; diktatKnopf("");
    if (fertig && lauf.senden) { lauf.ort.senden(); }
  }
  el("diktat").addEventListener("click", function () { if (!diktat) { diktatStarten(DIKTAT_ORBI); } else { diktatStoppen(); } });
  el("chat-diktat").addEventListener("click", function () { if (!diktat) { diktatStarten(DIKTAT_CHAT); } else { diktatStoppen(); } });

