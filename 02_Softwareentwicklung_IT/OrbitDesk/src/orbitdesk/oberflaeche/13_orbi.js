  // --- Orbi (Superagent) -------------------------------------------------------------------------
  var WEG_TEXT = { lokal: "lokal gelesen", planer: "Planer", bestaetigung: "Bestätigung", sperre: "Datenschutz-Sperre",
                   llm: "Sprachmodell" };
  function blase(text, wer, info, zeitIso, pcStimme) {      // #865: nur was ausdrücklich frei ist, lesen alle Stimmen, sonst Klaus
    var liste = el("orbi-liste"), unten = liste.scrollHeight - liste.scrollTop - liste.clientHeight < 60 || wer === "ich";
    var b = knoten("div", undefined, liste, "blase " + wer), wann = Date.parse(zeitIso) || Date.now(), vor = b.previousSibling;
    b.dataset.zeit = wann;      // #715: ein Log nach Uhrzeit, Nachgetragenes rutscht an seine Stelle
    while (vor && Number(vor.dataset.zeit) > wann) { vor = vor.previousSibling; }
    if (vor !== b.previousSibling) { liste.insertBefore(b, vor ? vor.nextSibling : liste.firstChild); }
    knoten("span", logZeit(zeitIso), b, "zeit");
    if (wer.split(" ")[0] === "orbi") { lautKnopf(b, text, !pcStimme); }
    if (wer.split(" ")[0] === "orbi") { textMitTabellen(b, text); } else { b.appendChild(document.createTextNode(text)); }
    if (info) { knoten("div", info, b, "weg"); }
    if (unten) { liste.scrollTop = liste.scrollHeight; }      // wer weiter oben liest, bleibt dort
    return b;
  }
  function logZeit(iso) {      // Älteres als heute mit Datum
    return iso && new Date(iso).toDateString() !== new Date().toDateString() ? datum(iso) : uhrzeit(iso);
  }
  function wegInfo(d) {
    if (d.weg === "lokal" && ["orbitstatus", "ueberblick", "fortsetzen", "durchgang", "bedienen"].indexOf(d.intent) >= 0) return "Direkt aus der Leitwarte";
    var teile = [d.antwortgeber, d.ersatz, "Weg: " + (WEG_TEXT[d.weg] || d.weg || "?") + (d.intent && d.intent !== "-" ? " (" + d.intent + ")" : "")];
    (d.plan ? [] : d.schritte || []).forEach(function (s) { teile.push("Werkzeug " + s.werkzeug + (s.ergebnis ? ": " + s.ergebnis : "")); });
    return teile.filter(Boolean).join(" · ");
  }
  // #430: worauf sich die Antwort stützt. Der Chatbeitrag kommt erst auf Klick, über denselben Weg wie das Mitlesen.
  function quellenZeigen(b, quellen) {
    if (!quellen || !quellen.length) { return; }
    var auf = knoten("details", undefined, b, "quellen");
    knoten("summary", "Quellen (" + quellen.length + ")", auf);
    quellen.forEach(function (q) {
      knoten("b", q.titel, auf);
      (q.zeilen || []).forEach(function (z) { knoten("div", z, auf); });
      if (q.url) { var a = knoten("a", "auf GitHub öffnen", auf); a.href = q.url; a.target = "_blank"; a.rel = "noopener"; }
      if (!q.chat) { return; }
      var platz = knoten("div", undefined, auf), k = knoten("button", "Letzten Beitrag zeigen", platz);
      k.type = "button";
      k.addEventListener("click", async function () {
        k.disabled = true;
        try {
          var r = await fetch("/api/chat/mitlesen?thema=" + encodeURIComponent(q.chat), { headers: { Authorization: "Bearer " + token() } });
          var d = await r.json(), letzter = (d.beitraege || []).filter(function (x) { return x.rolle === "agent"; }).pop();
          leeren(platz);
          platz.textContent = letzter ? letzter.text.slice(0, 600) + (letzter.text.length > 600 ? " …" : "") : d.grund || d.fehler || "Kein Beitrag lesbar.";
        } catch (e) { k.disabled = false; k.textContent = "Nicht erreichbar, noch einmal"; }
      });
    });
  }
  // #715: Was passiert ist, als Zeile im Chat, jedes Ereignis genau einmal.
  var ereignisDa = {};
  function ereignisseZeigen(liste) {
    (liste || []).forEach(function (e) {
      if (ereignisDa[e.nr]) { return; }
      ereignisDa[e.nr] = true;
      blase(e.text, "orbi ereignis " + e.art, "", e.zeit, true);
    });
  }
  // #430: Das Gespräch bleibt nach dem Neuladen der Seite stehen, seit #715 auch nach einem Neustart von OrbitDesk.
  var verlaufGeladen = false, verlaufTexte = {};
  async function verlaufLaden() {
    if (!token() || verlaufGeladen) { return; }
    verlaufGeladen = true;
    try {
      var r = await fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } });
      if (!r.ok) { verlaufGeladen = false; return; }
      var d = await r.json();
      ereignisseZeigen(d.ereignisse);
      (d.verlauf || []).forEach(function (e) {
        verlaufTexte[e.aeusserung] = verlaufTexte[e.antwort] = true;
        blase(e.aeusserung, "ich", "", e.zeit);
        if (e.antwort) { blase(e.antwort, "orbi", "", e.zeit, !e.nur_klaus); }
      });
      el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
    } catch (e) { verlaufGeladen = false; }
  }
  var wechselGesehen = {}, ersterWechsel = true;
  function wechselMelden(liste) {
    var neu = liste.filter(function (w) {
      var k = w.zeit + "|" + w.thema + "|" + w.entscheidung + "|" + w.vorgang;
      if (wechselGesehen[k]) { return false; }
      wechselGesehen[k] = true; return true;
    });
    if (ersterWechsel) { neu = neu.slice(-5); ersterWechsel = false; }
    neu.forEach(function (w) {
      blase("⇄ " + w.thema + " · " + w.entscheidung + (w.grund ? " · " + w.grund : ""), "orbi wechsel", "", w.zeit);
    });
  }
  function logLaden() {
    fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var log = el("orbi-log"); leeren(log);
        (d.traces || []).slice().reverse().forEach(function (t) {
          var z = knoten("div", undefined, log, "trace");
          knoten("b", datum(t.zeit) + " ", z);
          z.appendChild(document.createTextNode([t.quelle, (t.brain_provider || "-") + "/" + (t.brain_modell || "-"),
            "Ergebnis " + (t.ergebnis || "-"), t.erkanntes_werkzeug ? "Werkzeug " + t.erkanntes_werkzeug : "",
            t.brain_ms != null ? "Denken " + t.brain_ms + " ms" : "", "Zeichen " + (t.zeichen_eingabe || 0) + "→" +
            (t.zeichen_ausgabe || 0)].filter(Boolean).join(" · ")));
        });
        if (!(d.traces || []).length) { knoten("div", "Noch keine Einträge.", log); }
      })
      .catch(function () {});
  }
  function reiter(log) {
    el("orbi-liste").classList.toggle("hidden", log); el("orbi-log").classList.toggle("hidden", !log);
    el("reiter-chat").classList.toggle("an", !log); el("reiter-log").classList.toggle("an", log);
    if (log) { logLaden(); }
  }
  var gesehen = {};
  var hinweiseLaeuft = false, hinweiseBekannt = false;
  function hinweiseLaden() {
    if (!token() || hinweiseLaeuft) { return; }   // #357: gestapelte Abfragen hielten Orbis Fragen auf
    hinweiseLaeuft = true;
    fetch("/api/orbi/hinweise", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : { hinweise: [] }; })
      .then(function (d) {
        var neue = [];
        (d.hinweise || []).slice().reverse().forEach(function (h) {
          if (gesehen[h.kennung]) { return; }
          gesehen[h.kennung] = true;
          if (!ansagenAn || (h.art !== "chat" && h.art !== "pr")) { neue.push(h); }      // #691: diese beiden sagt schon der Kurzbericht an
          var b = blase(h.text, "orbi hinweis", "Hinweis · " + h.art, h.zeit, h.art !== "chat");
          if (h.link) {
            var a = knoten("a", "auf GitHub öffnen", b); a.href = h.link; a.target = "_blank"; a.rel = "noopener";
          }
        });
        if (hinweiseBekannt && ansagenAn) {      // beim Laden der Seite Altes nicht ansagen; Meldungen gehören zu „Neues ansagen“ (#792)
          neue.slice(-3).forEach(function (h) { sprechen(h.text, 900, undefined, h.art === "chat"); });
          if (neue.length > 3) { sprechen("Dazu " + (neue.length - 3) + " weitere Meldungen.", 900); }
        }
        hinweiseBekannt = true;
      })
      .catch(function () {})
      .then(function () { hinweiseLaeuft = false; });
  }
  el("reiter-chat").addEventListener("click", function () { reiter(false); });
  el("reiter-log").addEventListener("click", function () { reiter(true); });
  Array.prototype.forEach.call(document.querySelectorAll("#schnell button"), function (k) {
    k.addEventListener("click", function () { schnellZeigen(false); fragen(k.dataset.frage); });
    k.addEventListener("pointerdown", function (ev) { ev.preventDefault(); });      // das Feld behält den Cursor, sonst wären die Fragen vor dem Klick weg
  });
  // #835: Die fertigen Fragen erscheinen erst, wenn das leere Feld angetippt wird. Sonst gehört der Platz dem Gespräch.
  function schnellZeigen(an) { el("schnell").classList.toggle("hidden", !an); }
  function schnellPruefen() { schnellZeigen(!el("orbi-text").value.trim()); }
  ["focus", "click", "input"].forEach(function (art) { el("orbi-text").addEventListener(art, schnellPruefen); });
  ["orbi-text", "schnell"].forEach(function (n) {
    el(n).addEventListener("focusout", function (ev) { if (!ev.relatedTarget || !ev.relatedTarget.closest("#schnell, #orbi-text")) { schnellZeigen(false); } });
    el(n).addEventListener("keydown", function (ev) { if (ev.key === "Escape" && !el("schnell").classList.contains("hidden")) { ev.stopPropagation(); schnellZeigen(false); } });
  });
  el("orbi-form").addEventListener("submit", function (e) {
    e.preventDefault();
    if (diktatSenden(DIKTAT_ORBI)) { return; }
    var text = el("orbi-text").value.trim(), bild = BILD_ORBI.daten;
    if (!text && !bild) { return; }
    el("orbi-text").value = ""; schnellZeigen(false);
    if (bild) {
      var anhang = bildVon(BILD_ORBI); bildWeg(BILD_ORBI);
      frageSenden(text || "Was ist auf dem Bild zu sehen?", "", bild).then(function (x) {
        if (x && x.ok) { return; }
        var feld = el("orbi-text"); feld.value = text + (text && feld.value.trim() ? "\n" : "") + feld.value;
        if (!BILD_ORBI.daten) { bildSetzen(BILD_ORBI, anhang); } else { blase("Das vorige Bild ging nicht hinaus. Häng es bitte noch einmal an.", "orbi hinweis"); }
      });
      return;
    }
    fragen(text);
  });
  // #475: „ja“ gilt nur dem Vorschlag, den dieses Gerät zuletzt gezeigt hat, nicht einem neueren vom anderen Gerät.
  var gezeigterVorschlag = "";
  var fragtGerade = null;      // #794: dieselbe Frage noch einmal, während Orbi daran arbeitet, startet keinen zweiten Lauf
  function gleicheFrage(a, b) { function kern(t) { return String(t).toLowerCase().replace(/[^a-z0-9äöüß]+/g, " ").trim(); } return kern(a) !== "" && kern(a) === kern(b); }
  function fragen(text, vorschlag) {
    if (fragtGerade && !/^(ja|nein)\b/i.test(text) && gleicheFrage(fragtGerade.text, text)) {
      reiter(false); blase("Deine Frage ist schon angekommen, Orbi arbeitet daran.", "orbi hinweis");
      return fragtGerade.antwort;
    }
    var meine = { text: text };
    meine.antwort = frageSenden(text, vorschlag).finally(function () { if (fragtGerade === meine) { fragtGerade = null; } });
    fragtGerade = meine;
    return meine.antwort;
  }
  function frageSenden(text, vorschlag, bild) {
    reiter(false);
    vorschlag = vorschlag || gezeigterVorschlag;
    var ausAnruf = !!ruf;      // die Antwort spricht der Anruf selbst, nach dem Auflegen niemand mehr (#769)
    if (/^(ja|nein)\b/i.test(text)) {
      gezeigterVorschlag = ""; document.querySelectorAll("#orbi-liste .orbi-ja").forEach(function (alt) { alt.remove(); }); }      // auch getippt beantwortet
    blase((bild ? "🖼 " : "") + text, "ich");
    var warte = blase("💭 Orbi denkt nach", "orbi"), seit = Date.now(), satz = warte.lastChild;
    warte.classList.add("denkt-noch");
    var geduld = setInterval(function () { satz.textContent = denkText(seit); }, 1000);
    return fetch("/api/orbi/frage", { method: "POST", body: JSON.stringify({ text: text, vorschlag: vorschlag || "keiner", bild: bild || undefined }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        clearInterval(geduld);
        if (x.ok && x.d.vorschlag) { gezeigterVorschlag = x.d.vorschlag; }
        el("orbi-liste").removeChild(warte);
        if (!x.ok) { blase("Fehler: " + (x.d.fehler || "unbekannt"), "orbi"); return x; }
        var antwort = blase(x.d.antwort || "(keine Antwort)", "orbi", wegInfo(x.d), undefined, !x.d.nur_klaus);
        if (!ausAnruf) { vorlesen(x.d.antwort, x.d.nur_klaus); }
        planAlt(x.d); planZeigen(antwort, x.d);
        quellenZeigen(antwort, x.d.quellen);
        if (x.d.nebenher) { antwort.dataset.vorschlag = x.d.vorschlag || ""; nebenherHolen(x.d.nebenher, antwort); }      // #857
        orbiZeigen(x.d.zeigen, true);
        if (x.d.wartet) { bestaetigen(antwort, x.d.loeschen ? "löschen" : x.d.intent === "bedienen" ? "machen" : x.d.plan ? "ausführen" : x.d.zeigen && "speichern", x.d.vorschlag, x.d.loeschen); }      // #428: erst die Vorschau, dann ein Klick
        if (!el("orbi-log").classList.contains("hidden")) { logLaden(); }
        // #301: Bei erfolgloser Erneuerung keinen zweiten externen Abruf auslösen.
        if (x.d.board_veraltet) { signaleLaden(); } else { laden(); }
        return x;
      })
      .catch(function (err) { clearInterval(geduld); warte.classList.remove("denkt-noch"); warte.lastChild.textContent = "Fehler: " + err.message; });
  }
  el("token-ok").addEventListener("click", function () {
    tokenMerken(el("token").value.trim());
    anmeldungZeigen(false); laden(); verlaufLaden(); hinweiseLaden();
  });

  // Einmal-Code aus dem Fragment gegen das Token tauschen (#94), Fragment sofort weg
  function anmeldungAusCode(weiter) {
    var m = /[#&]code=([0-9a-f]{32})/.exec(location.hash || "");
    if (!m) { weiter(); return; }
    try { history.replaceState(null, "", location.pathname); } catch (e) {}
    fetch("/api/anmelden", { method: "POST", body: JSON.stringify({ code: m[1] }),
      headers: { "Content-Type": "application/json" } })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (d) {
        if (d.token) { tokenMerken(d.token); }
        weiter();
      })
      .catch(function () { weiter(); });
  }

  // --- Live-Anruf (#101): Mikrofon und Lautsprecher am PC, Telefonmodus im Sprachagenten --------
  // #794: Solange Orbi arbeitet, läuft die Zeit sichtbar mit und der Satz wechselt. Stillstand soll nie wie „nicht gehört“ aussehen.
  function denkText(seit, versteht) {
    var s = Math.max(0, Math.floor((Date.now() - seit) / 1000)), wort = versteht ? "✍ Orbi versteht noch, was du gesagt hast" :
      s < 10 ? "💭 Orbi denkt nach" : s < 30 ? "💭 Orbi ist noch dran, deine Frage ist angekommen" : "💭 Das dauert länger, Orbi arbeitet weiter";
    return wort + (s ? " · " + s + " s" : "");
  }
  var standUhr = null;
  function standZeigen(art, text) {      // „denkt“ und „versteht“ zählen mit, alles andere steht fest da
    var st = el("anruf-stand"), zaehlt = art === "denkt" || art === "versteht";
    if (zaehlt && standUhr && standUhr.art === art) { return; }
    if (standUhr) { clearInterval(standUhr.takt); standUhr = null; }
    st.classList.toggle("denkt", zaehlt); st.classList.toggle("versteht", art === "versteht");
    if (!zaehlt) { if (st.textContent !== text) { st.textContent = text; } return; }
    var seit = Date.now(); st.textContent = denkText(seit, art === "versteht");
    standUhr = { art: art, takt: setInterval(function () { st.textContent = denkText(seit, art === "versteht"); }, 1000) };
  }
  var standWeg = null;
  function standAus() {      // „Anruf beendet“ gibt den Platz nach fünf Sekunden wieder frei
    clearTimeout(standWeg);
    standWeg = setTimeout(function () { if (!anrufAktiv && !ruf) { el("anruf-stand").classList.add("hidden"); } }, 5000);
  }
  var ANRUF_TEXT = { verbinden: "📞 Verbinde …", verbunden: "🟢 Verbunden", hoeren: "🟢 Orbi hört zu",
                     denken: "💭 Orbi denkt nach", sprechen: "🔊 Orbi spricht – hört sich dabei nicht selbst",
                     unterbrochen: "✋ Unterbrochen – Orbi hört zu", aufgelegt: "Anruf beendet", bereit: "" };
  var anrufAb = 0, anrufTakt = null, orbiZeigtNr = 0;
  // #439: Worüber Orbi spricht, steht auf dem Bildschirm. Gleiche Nummer heißt: schon gezeigt.
  function nebenOrbi() {      // Gespräch und „Ja“ bleiben frei: die Karte steht rechts neben Orbi
    var k = el("detailkarte"), eltern = k.offsetParent, orbi = el("orbi-liste").getBoundingClientRect();
    if (!eltern || !orbi.width) { return; }
    var rahmen = eltern.getBoundingClientRect(), links = orbi.right + 14, breite = Math.min(560, window.innerWidth - links - 12);
    if (breite < 260) { return; }
    k.classList.add("neben");
    k.style.setProperty("--neben-links", Math.round(links - rahmen.left - eltern.clientLeft) + "px");
    k.style.setProperty("--neben-breite", Math.round(breite) + "px");
  }
  // #475: Orbi öffnet eine Ansicht auf genau dem Gerät, das gefragt hat. Es sind dieselben Wege wie beim Klick.
  function ansichtZeigen(name, zeitraum) {
    function druecken(id) {
      if (!el(id) || !el(id).offsetParent) { blase("Das geht nur am PC selbst.", "orbi"); return; }
      el(id).click();
    }
    function spalteRechts(auf) { if ((el("gelandet-toggle").getAttribute("aria-expanded") === "true") !== auf) { el("gelandet-toggle").click(); } }
    function pult(klein) { if (el("konsole").classList.contains("klein") !== klein) { el("pult-klein").click(); } }
    function allesZu() {
      if (el("kosten-fenster").open) { el("kosten-fenster").close(); }
      if (listenOffen()) { listenSchliessen(); }
      if (!el("fokus").classList.contains("hidden")) { fokusSchliessen(); }
      detailZeigen(null);
    }
    if (/^(kosten|in_arbeit|landeplatz|einstellungen|fragen|zu)$/.test(name)) { allesZu(); }
    if (name === "kosten") {
      if (zeitraum) { kostenZeitraumSetzen(zeitraum); energieZeigen(board && board.kontingente, board && board.abos, board && board.kosten); }
      kostenOeffnen();
    }
    if (name === "in_arbeit" || name === "landeplatz") { listenOeffnen(); listenReiter(name === "in_arbeit" ? "flug" : "schild"); }
    if (name === "einstellungen") { steuerAbrufen(steuerungOeffnen); }
    if (name === "fragen") { el("fragen-knopf").click(); }
    if (name === "aufraeumen" || name === "erledigt") { pult(false); spalteRechts(true); el(name === "erledigt" ? "ge-fertig" : "ge-offen").click(); }
    if (name === "chats") { allesZu(); cfAktive(); }
    if (name === "protokoll" || name === "gespraech") { pult(false); reiter(name === "protokoll"); }
    if (name === "terminal") { if (el("chat-senden").parentElement.offsetParent) { terminalZeigen(true); } else { blase("Öffne dafür am PC zuerst ein Projekt.", "orbi"); } }
    if (name === "texte_aus" || name === "texte_an") { texteStellen(name === "texte_aus"); kurzinfoAktualisieren(); }
    if (name === "angekommen_aus" || name === "angekommen_an") { spalteRechts(name === "angekommen_an"); }
    if (name === "pult_klein" || name === "pult_gross") { pult(name === "pult_klein"); }
    if (name === "neu_lesen") { standNeu(); }
    if (name === "messen") { kontingenteMessen(); }
  }
  function orbiZeigen(z, antwort) {
    if (!z || (!antwort && z.nr === orbiZeigtNr)) { return; }
    if (!antwort) { orbiZeigtNr = z.nr; }      // die Nummer zählt nur der Anruf
    if (z.art === "zu") { detailZeigen(null); return; }
    if (z.art === "projekt") { fokusZeigen(z.projekt); return; }
    if (z.art === "ansicht") { ansichtZeigen(z.ansicht, z.zeitraum); return; }
    detailZeigen({ titel: (z.art === "pr" ? "Pull Request #" : "Issue #") + z.nummer + (z.projekt ? " · " + z.projekt : ""),
                   entwurf: z.entwurf, beschreibung: z.entwurf ? null : { art: z.art, nummer: z.nummer } });
    nebenOrbi();
  }
  var AM_PC = /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
  function anrufZeigen(d) {
    var an = !!d.aktiv, st = el("anruf-stand"), warAn = anrufAktiv;
    if (an && !anrufAktiv) { stille(); }      // #691: im Anruf spricht nur der Anruf
    anrufAktiv = an;
    anrufSpricht = d.zustand === "sprechen";
    if (AM_PC) { el("anruf").classList.toggle("an", an); el("anruf").textContent = an ? "🔴 Auflegen" : "📞 Anruf"; }
    if (an || warAn) { st.classList.remove("hidden"); if (!an) { standAus(); } }
    st.classList.toggle("spricht", d.zustand === "sprechen");
    var hoert = /Sprache erkannt/.test(d.info || "") && an, versteht = d.zustand === "denken" && /verarbeitet Sprache/.test(d.info || "");
    standZeigen(hoert ? "" : an && d.zustand === "denken" ? versteht ? "versteht" : "denkt" : "",
      hoert ? "🎙 Orbi hört dich gerade" : (ANRUF_TEXT[d.zustand] || d.zustand || "") + (d.info && !ANRUF_TEXT[d.zustand] ? " · " + d.info : ""));
    (d.zeilen || []).forEach(function (z) {
      anrufAb = Math.max(anrufAb, z.nr);
      if (verlaufTexte[z.text]) { delete verlaufTexte[z.text]; return; }      // steht nach dem Neuladen schon im Verlauf
      blase(z.text, z.wer === "du" ? "ich" : "orbi", z.wer === "du" ? "🎙 gesprochen" : "🔊 Anruf", z.zeit);
    });
    if (an) { orbiZeigen(d.zeigen); }
    if (an && !anrufTakt) { anrufTakt = setInterval(anrufAbholen, 1000); }
    if (!an && anrufTakt) { clearInterval(anrufTakt); anrufTakt = null; laden(); }
  }
  function anrufAbholen() {
    fetch("/api/orbi/anruf?ab=" + anrufAb, { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d) { anrufZeigen(d); } })
      .catch(function () {});
  }
  el("anruf").addEventListener("click", function () {
    reiter(false);
    if (!AM_PC) { if (ruf) { rufEnde("Anruf beendet"); } else { rufStarten(); } return; }
    var aktion = el("anruf").classList.contains("an") ? "ende" : "start";
    fetch("/api/orbi/anruf", { method: "POST", body: JSON.stringify({ aktion: aktion }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (!x.ok) { blase("Anruf: " + (x.d.fehler || "nicht möglich"), "orbi hinweis"); return; }
        anrufZeigen(x.d);
      })
      .catch(function (err) { blase("Anruf: " + err.message, "orbi hinweis"); });
  });

