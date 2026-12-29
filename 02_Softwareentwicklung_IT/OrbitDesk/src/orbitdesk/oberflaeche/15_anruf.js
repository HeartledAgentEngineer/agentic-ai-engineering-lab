  // --- Anruf auf diesem Gerät (#769): zuhören, Satzende erkennen, fragen, antworten, wieder zuhören. Dieselben Wege wie 🎙 und Senden. ---
  var RUF_PAUSE_MS = 900, RUF_HOECHSTENS_MS = 50000, RUF_STILL_MS = 120000;
  var RUF_MOMENT_MS = 1000, RUF_MOMENT = ["Okay, einen Moment.", "Moment, ich schaue nach."];
  function rufOhr() { return { grund: 0.004, laut: 0, leise: 0, dauer: 0, still: 0, spricht: false, echo: 0, eigen: 0, summe: 0, zahl: 0, rest: 0, hoechst: 0, beginne: 0, saetze: 0 }; }
  // Ein Stück Ton auswerten. „ende“ heißt: Satz fertig, „nichts“: nur ein Geräusch, „stille“: lange hat niemand gesprochen.
  // `eigen`: Aus dem Lautsprecher kommt gerade Orbis Stimme. Dann zählt nur, was deutlich lauter ist als ihr Rest im Mikrofon.
  function rufHorchen(o, pegel, ms, eigen) {
    // #834: Ruhe ist, was in den Pausen übrig bleibt. Leiser wird sofort übernommen, lauter nur langsam. So zählt auch leise Sprache,
    // und sie wird nicht selbst als Rauschen gelernt. Vorher galt fest 0,012, leise Mikrofone kamen nie darüber.
    if (!eigen) { o.grund += (pegel - o.grund) * Math.min(1, ms / (pegel < o.grund ? 200 : 4500)); o.hoechst = Math.max(o.hoechst, pegel); }
    var da = pegel > Math.max(0.0025, o.grund * 2.5);
    if (eigen && !o.spricht) {
      o.eigen += ms;
      if (o.eigen < 600 || pegel < Math.max(0.02, o.echo * 2)) { o.echo = o.echo ? o.echo + (pegel - o.echo) * 0.15 : pegel; }
      da = o.eigen >= 600 && pegel > Math.max(0.03, o.echo * 3);
      o.laut = da ? o.laut + ms : 0; o.still = 0;
      if (o.laut < 300) { return ""; }
      o.spricht = true; o.leise = o.summe = o.zahl = o.rest = 0; o.dauer = o.laut; o.beginne += 1;
      return "beginn";
    }
    if (!eigen) { o.eigen = 0; }
    if (!o.spricht) {
      o.laut = da ? o.laut + ms : 0; o.still += ms;
      if (o.laut >= 120) { o.spricht = true; o.leise = o.summe = o.zahl = o.rest = 0; o.dauer = o.laut; o.beginne += 1; return "beginn"; }
      return o.still >= RUF_STILL_MS ? "stille" : "";
    }
    o.dauer += ms;
    if (da) { o.laut += ms; o.leise = o.rest = 0; o.summe += pegel; o.zahl += 1; } else { o.leise += ms; o.rest += pegel * ms; }
    if (o.leise < RUF_PAUSE_MS && o.dauer < RUF_HOECHSTENS_MS) { return ""; }
    // Nach einem Satz wird es deutlich leiser. Bleibt es gleich laut, war es ein Lüfter und geht nicht an die Umwandlung.
    var genug = o.laut >= 300 && (!o.leise || o.rest / o.leise < 0.6 * o.summe / Math.max(1, o.zahl));
    if (genug) { o.saetze += 1; }
    o.spricht = false; o.laut = o.leise = o.dauer = 0;
    return genug ? "ende" : "nichts";
  }
  function rufZeigen(lauf, zustand, text) {
    lauf.zustand = zustand; anrufSpricht = zustand === "sprechen";
    if (lauf.strom) { lauf.strom.getAudioTracks().forEach(function (t) { t.enabled = zustand === "hoeren" || !lauf.nurTippen; }); }      // #796: hört auch beim Denken und Sprechen zu
    var an = ruf === lauf, st = el("anruf-stand");
    el("anruf").classList.toggle("an", an); el("anruf").textContent = an ? "🔴 Auflegen" : "📞 Anruf";
    st.classList.remove("hidden"); st.classList.toggle("spricht", anrufSpricht);
    standZeigen(an && zustand === "denken" ? "denkt" : an && zustand === "verstehen" ? "versteht" : "",
      text || (anrufSpricht ? "🔊 Orbi spricht · " + (lauf.nurTippen ? "hier antippen unterbricht" : "sprich einfach dazwischen oder tippe hier") : ANRUF_TEXT[zustand]));
  }
  function rufHoeren(lauf, nichtsGehoert) {
    if (ruf !== lauf) { return; }
    if (tonOffen && lauf.zustand !== "sprechen") { stille(); }      // ein kurzer Zwischensatz läuft noch: erst verstummen, dann zuhören
    lauf.stuecke = []; lauf.ohr = lauf.ohr || rufOhr(); lauf.taubBis = Date.now() + 350;      // Nachhall abwarten
    lauf.offen = lauf.nach = null; lauf.dazwischen = false;
    if (!nichtsGehoert) { lauf.ohr.still = 0; }      // bloße Geräusche halten den Anruf nicht offen
    rufZeigen(lauf, "hoeren");
  }
  function rufTon(lauf, werte, rate) {
    var hoert = lauf.zustand === "hoeren", redet = lauf.zustand === "sprechen";
    lauf.kommtTon = true;
    if (ruf !== lauf || !lauf.ohr || (hoert ? Date.now() < lauf.taubBis : lauf.nurTippen)) { return; }
    // #834: Beim Zuhören spricht Orbi nicht. Hängt die Meldung „es spricht gerade etwas“, wie bei manchen Browsern, wäre der Anruf sonst taub.
    var summe = 0, ms = werte.length / rate * 1000, eigen = redet || (!hoert && (tonOffen > 0 || !!(window.speechSynthesis && speechSynthesis.speaking)));
    for (var i = 0; i < werte.length; i++) { summe += werte[i] * werte[i]; }
    if (hoert && !lauf.tonDa) {      // #834: ein stummes Mikrofon sagen, statt still zu warten
      if (summe / werte.length > 1e-9) { lauf.tonDa = true; if (lauf.stumm >= 4000) { standZeigen("", ANRUF_TEXT.hoeren); } }
      else { var vorher = lauf.stumm || 0; lauf.stumm = vorher + ms; if (vorher < 4000 && lauf.stumm >= 4000) { standZeigen("", "⚠ Das Mikrofon liefert keinen Ton. Nutzt es gerade eine andere App?"); } }
    }
    lauf.pegel = Math.max(Math.sqrt(summe / werte.length), (lauf.pegel || 0) * 0.7); lauf.gehoertMs = (lauf.gehoertMs || 0) + ms; lauf.rate = rate;
    var was = rufHorchen(lauf.ohr, Math.sqrt(summe / werte.length), ms, eigen);
    if (was === "beginn") {
      if (hoert) { lauf.gilt = gezeigterVorschlag; }      // „ja“ gilt dem Vorschlag, der beim Losreden dastand
      else if (redet) {      // dazwischengeredet: Orbi verstummt, der Anfang des Satzes bleibt erhalten
        var anfang = lauf.stuecke; stille();
        if (lauf.zustand !== "hoeren") { rufHoeren(lauf); }
        lauf.stuecke = anfang; lauf.taubBis = 0; lauf.dazwischen = true; hoert = true;
      }
      if (hoert) { standZeigen("", "🎙 Orbi hört dich gerade"); }
    }
    if (was === "nichts" && hoert) { standZeigen("", ANRUF_TEXT.hoeren); }
    lauf.stuecke.push(new Float32Array(werte));
    if (was === "nichts" || (!lauf.ohr.spricht && was !== "ende")) { while (lauf.stuecke.length * ms > 600) { lauf.stuecke.shift(); } }      // nur ein kurzer Vorlauf bleibt
    if (was === "stille") { if (hoert) { rufEnde("Anruf beendet, weil es lange still war"); } else { lauf.ohr.still = 0; } }
    if (was === "ende") {
      var stuecke = lauf.stuecke; lauf.stuecke = [];
      if (hoert) { rufSatz(lauf, stuecke, rate, lauf.dazwischen); return; }
      lauf.nach = { stuecke: (lauf.nach ? lauf.nach.stuecke : []).concat(stuecke), rate: rate };      // kommt gleich nach der laufenden Frage dran
    }
    if (!hoert && (was === "ende" || was === "nichts")) { rufWeiter(lauf); }
  }
  // #796: Erst das Nachgeschobene, dann die Antwort. Wer noch redet, wird nicht übertönt.
  function rufWeiter(lauf) {
    if (ruf !== lauf || lauf.arbeitet || lauf.ohr.spricht) { return; }
    var n = lauf.nach;
    lauf.nach = null;
    if (n) { rufSatz(lauf, n.stuecke, n.rate, true); } else if (lauf.offen) { var o = lauf.offen; lauf.offen = null; rufAntwort(lauf, o.text, o.nurKlaus, o.grenze); }
  }
  function rufEcho(gehoert, gesagt) {      // hat das Mikrofon nur Orbi selbst aufgenommen?
    function worte(t) { return String(t || "").toLowerCase().match(/[a-z0-9äöüß]+/g) || []; }
    var da = worte(gesagt), w = worte(gehoert);
    return w.length > 1 && w.filter(function (x) { return da.indexOf(x) >= 0; }).length >= w.length * 0.8;
  }
  function rufFalsch(lauf) {      // zweimal grundlos unterbrochen: für diesen Anruf gilt wieder nur Antippen
    lauf.falsch = (lauf.falsch || 0) + 1;
    if (lauf.falsch >= 2) { lauf.nurTippen = true; }
  }
  async function rufSatz(lauf, stuecke, rate, dazwischen) {
    var moment = null, vorher = null;      // vorher: fertige Antwort, die wegen des Nachgeschobenen noch niemand gehört hat
    lauf.arbeitet = true;
    rufZeigen(lauf, "verstehen");
    try {
      var menge = stuecke.reduce(function (n, s) { return n + s.length; }, 0), ton = tonRaum.createBuffer(1, menge, rate), ort = 0;
      stuecke.forEach(function (s) { ton.getChannelData(0).set(s, ort); ort += s.length; });
      var wav = await wavAus(ton);
      if (ruf !== lauf) { return; }
      var r = await fetch("/api/orbi/diktat", { method: "POST", body: wav, headers: { Authorization: "Bearer " + token(), "Content-Type": "audio/wav" } });
      var d = await r.json();
      if (ruf !== lauf) { return; }      // aufgelegt: nichts mehr an Orbi geben
      if (r.status === 422) {      // nichts verstanden
        lauf.arbeitet = false;
        if (lauf.dazwischen) { rufFalsch(lauf); }
        if (lauf.offen || lauf.nach || lauf.ohr.spricht) { rufWeiter(lauf); } else { rufHoeren(lauf, true); }
        return;
      }
      if (r.status === 401 || r.status === 403) { diktatMelden(d.fehler || "Nicht erlaubt."); rufEnde("Anruf beendet"); return; }
      if (!r.ok) { throw new Error(d.fehler || "Die Umwandlung hat nicht geklappt."); }
      if (/^\s*(auflegen|leg (bitte )?auf|anruf beenden|tschüss|tschüß)[\s.!]*$/i.test(d.text)) { rufEnde("Anruf beendet"); return; }
      if (dazwischen && rufEcho(d.text, lauf.sagt)) {
        lauf.arbeitet = false;
        if (lauf.dazwischen) { rufFalsch(lauf); }
        if (lauf.offen || lauf.nach || lauf.ohr.spricht) { rufWeiter(lauf); } else { rufHoeren(lauf); }
        return;
      }
      vorher = lauf.offen; lauf.offen = null;
      if (dazwischen && /^\s*(stopp?|halt|warte( mal)?|abbrechen|schon gut|egal|vergiss (es|das))[\s.!]*$/i.test(d.text)) { lauf.arbeitet = false; rufHoeren(lauf); return; }
      if (dazwischen && /^\s*(ja|jep|jawohl|okay|ok|genau|passt|einverstanden|leg los|dann|mach(e)?( das| es)?|deleg[a-z]+|führ(e)? das aus|bestätigt?)\b/i.test(d.text) && gezeigterVorschlag && d.text.trim().split(/\s+/).length < 5) {
        lauf.arbeitet = false;      // „ja“ zählt erst, wenn der Vorschlag zu Ende vorgelesen ist
        rufAntwort(lauf, "Ich war noch nicht fertig. " + (vorher ? vorher.text + " " : "") + "Wenn ich das so machen soll, sag bitte noch einmal ja.", vorher && vorher.nurKlaus, 1800); return;
      }
      if (/^\s*(nein|falsch|quatsch|sondern|ich mein(e|te))\b/i.test(d.text)) { vorher = null; }      // verbessert: die alte Antwort passt nicht mehr
      rufZeigen(lauf, "denken");
      if (!/^\s*(ja|nein)\b/i.test(d.text)) {
        moment = setTimeout(function () {      // dauert es länger, meldet sich Orbi sofort
          if (ruf !== lauf || !lauf.arbeitet || lauf.ohr.spricht) { return; }
          lauf.sagt = RUF_MOMENT[lauf.momentNr = ((lauf.momentNr || 0) + 1) % RUF_MOMENT.length];
          lauf.darf = true; sprechen(lauf.sagt, 100); lauf.darf = false;
        }, RUF_MOMENT_MS);
      }
      var x = await fragen(d.text, dazwischen ? (/^\s*nein\b/i.test(d.text) ? gezeigterVorschlag : "") || "keiner" : lauf.gilt || "keiner");
      clearTimeout(moment);
      lauf.fehler = 0; lauf.arbeitet = false;
      if (ruf !== lauf) { return; }
      lauf.offen = x && x.ok ? { text: x.d.antwort, nurKlaus: x.d.nur_klaus, vorschlag: x.d.wartet ? x.d.vorschlag : "" } : { text: "Das hat gerade nicht geklappt. Den Grund siehst du im Chat." };
      if (vorher && vorher.vorschlag && x && x.ok && x.d.plan_offen !== vorher.vorschlag) { vorher = null; }      // dieser Vorschlag gilt nicht mehr
      if (vorher) { lauf.offen = { text: vorher.text + "\n" + lauf.offen.text, nurKlaus: vorher.nurKlaus || lauf.offen.nurKlaus, vorschlag: lauf.offen.vorschlag || vorher.vorschlag, grenze: 1800 }; }
      rufWeiter(lauf);
    } catch (e) {
      clearTimeout(moment); lauf.arbeitet = false;
      if (ruf !== lauf) { return; }
      diktatMelden(e instanceof TypeError ? "OrbitDesk ist gerade nicht erreichbar." : e.message);
      lauf.fehler = (lauf.fehler || 0) + 1;
      if (lauf.fehler > 2) { rufEnde("Anruf beendet, die Verbindung klappt gerade nicht"); return; }
      if (vorher || lauf.offen) { lauf.offen = vorher || lauf.offen; rufWeiter(lauf); } else { rufHoeren(lauf); }      // die fertige Antwort geht nicht verloren
    }
  }
  function rufAntwort(lauf, text, nurKlaus, grenze) {
    var runde = lauf.runde = (lauf.runde || 0) + 1, wache = null;
    function weiter() { clearTimeout(wache); if (ruf === lauf && lauf.runde === runde && lauf.zustand === "sprechen") { rufHoeren(lauf); } }
    rufZeigen(lauf, "sprechen");
    lauf.sagt = text; lauf.dazwischen = false; lauf.stuecke = []; lauf.ohr.laut = lauf.ohr.eigen = 0;
    lauf.darf = true;
    var geht = sprechen(text, grenze || 900, weiter, nurKlaus);
    lauf.darf = false;
    if (!geht) { weiter(); return; }
    wache = setTimeout(function () { if (ruf === lauf && lauf.runde === runde) { stille(); } }, 20000 + Math.min(grenze || 1000, String(text || "").length) * 120);      // meldet die Stimme ihr Ende nie, geht es trotzdem weiter
  }
  function rufVorrat() {      // die kurzen Sätze liegen danach fertig am PC
    if (PC_STIMMEN[stimmeWahl]) { RUF_MOMENT.forEach(function (t) { tonHolen(t, stimmeWahl).catch(function () {}); }); }
  }
  async function rufStarten() {
    if (anrufAktiv) { blase("Am PC läuft gerade ein Anruf.", "orbi hinweis"); return; }
    if (diktat) { diktatMelden("Beende erst die Aufnahme."); return; }
    tonWecken();
    if (!navigator.mediaDevices || !tonRaum) { diktatMelden("Das Mikrofon gibt der Browser nur über die gesicherte Adresse frei."); return; }
    liest = null; stille(); lautMalen();
    var lauf = ruf = {}, strom;
    rufZeigen(lauf, "verbinden");
    try { strom = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); }
    catch (e) {
      diktatMelden(e.name === "NotAllowedError" ? "Das Mikrofon ist gesperrt. Erlaube es neben der Adresse im Browser." : "Kein Mikrofon gefunden.");
      if (ruf === lauf) { rufEnde("Anruf beendet"); }
      return;
    }
    if (ruf !== lauf) { strom.getTracks().forEach(function (t) { t.stop(); }); return; }
    lauf.strom = strom;
    strom.getAudioTracks().forEach(function (t) { t.onended = function () { if (ruf === lauf) { rufEnde("Anruf beendet, das Mikrofon ist weg"); } }; });
    lauf.quelle = tonRaum.createMediaStreamSource(strom);
    lauf.knoten = tonRaum.createScriptProcessor(4096, 1, 1);
    lauf.knoten.onaudioprocess = function (e) { rufTon(lauf, e.inputBuffer.getChannelData(0), e.inputBuffer.sampleRate); };
    lauf.quelle.connect(lauf.knoten); lauf.knoten.connect(tonRaum.destination);
    if (navigator.wakeLock) { navigator.wakeLock.request("screen").then(function (w) { if (ruf === lauf) { lauf.wach = w; } else { w.release(); } }).catch(function () {}); }
    rufHoeren(lauf); rufVorrat();
    setTimeout(function () { if (ruf === lauf && lauf.ohr && !lauf.ohr.saetze) { rufMessen(lauf); } }, 15000);
    setTimeout(function () {      // #834: der Browser reicht gar nichts weiter
      if (ruf !== lauf || lauf.kommtTon) { return; }
      tonWecken(); standZeigen("", "⚠ Der Browser hält das Mikrofon an. Lege auf und rufe noch einmal an.");
    }, 5000);
  }
  // #834: Nur Zahlen, damit sich ein tauber Anruf später erklären lässt: Pegel, Sätze, Dauer. Nie Ton oder Text.
  function rufMessen(lauf) {
    var o = lauf.ohr || rufOhr();
    fetch("/api/orbi/mikro", { method: "POST", keepalive: true, headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
      body: JSON.stringify({ hoechst: Math.round(o.hoechst * 1e5), grund: Math.round(o.grund * 1e5), beginne: o.beginne, saetze: o.saetze, dauer_ms: Math.round(lauf.gehoertMs || 0),
        rate: Math.round(lauf.rate || 0), laeuft: tonRaum && tonRaum.state === "running" ? 1 : 0, nur_tippen: lauf.nurTippen ? 1 : 0 }) }).catch(function () {});
  }
  function rufEnde(text) {
    var lauf = ruf;
    if (!lauf) { return; }
    rufMessen(lauf);
    ruf = null;
    if (lauf.strom) { lauf.strom.getTracks().forEach(function (t) { t.onended = null; t.stop(); }); }
    if (lauf.knoten) { lauf.knoten.onaudioprocess = null; lauf.knoten.disconnect(); lauf.quelle.disconnect(); }
    if (lauf.wach) { lauf.wach.release().catch(function () {}); }
    lauf.stuecke = [];
    stille();
    rufZeigen(lauf, "aufgelegt", text); standAus();
  }
  el("anruf-stand").addEventListener("click", function () { if (ruf && ruf.zustand === "sprechen") { stille(); } });
  document.addEventListener("visibilitychange", function () { if (document.hidden) { rufEnde("Anruf beendet, weil die Seite verlassen wurde"); } });
  window.addEventListener("pagehide", function () { rufEnde("Anruf beendet"); });

