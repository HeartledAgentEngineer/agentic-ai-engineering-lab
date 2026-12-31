  // --- Kontingente (5h / Woche / API-Kosten): 1:1 aus der alten App (Abschnitt 7) ----------------
  // #373: Alter der Messung und Knopf in einem - an jeder Karte, gemessen werden immer alle Abos.
  var messLaeuft = false;
  function messAlterText(stand) {
    var s = Math.max(0, (Date.now() - Date.parse(stand)) / 1000);
    if (!stand || isNaN(s)) { return "ohne Zeit"; }
    return s < 60 ? "gerade eben" : s < 3600 ? "vor " + Math.floor(s / 60) + " min" : "vor " + Math.floor(s / 3600) + " h";
  }
  function messKnopfZeigen(k) {
    var stand = k.dataset.stand, alt = !!stand && Date.now() - Date.parse(stand) > 5 * 60000;
    k.textContent = messLaeuft ? "misst …" : messAlterText(stand) + " · ↻ Aktualisieren";
    k.disabled = messLaeuft;
    k.classList.toggle("alt", alt && !messLaeuft);
  }
  function messKnoepfe() { document.querySelectorAll(".kont-neu").forEach(messKnopfZeigen); }
  function messKnopf(kopf, abo) {
    var k = knoten("button", undefined, kopf, "kont-neu");
    k.type = "button";
    k.dataset.stand = abo.stand || "";
    k.title = (abo.gemessen ? abo.gemessen + " · " : "") + "Klick misst alle Kontingente jetzt";
    k.setAttribute("aria-label", "Kontingente jetzt aktualisieren");
    k.addEventListener("click", kontingenteMessen);
    messKnopfZeigen(k);
  }
  function kontingenteMessen() {
    if (messLaeuft) { return; }
    messLaeuft = true; messKnoepfe();
    fetch("/api/kontingente/messen", { method: "POST", headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" }, body: "{}" })
      .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); })
      .then(function (d) {
        messLaeuft = false;
        if (board) {
          board.abos = d.abos; board.kontingente = d.kontingente;
          energieZeigen(board.kontingente, board.abos, board.kosten);
        }
      })
      .catch(function () {
        messLaeuft = false; messKnoepfe();
        tickerZeigen("Messung gerade nicht möglich, die Karten zeigen den letzten Stand.");
      });
  }
  if (typeof document !== "undefined") { setInterval(messKnoepfe, 15000); }
  var karteOffen = {};
  function aboKarteZeichnen(eltern, abo) {
    var box = knoten("div", undefined, eltern, "kont");
    box.style.borderLeft = "3px solid " + farbe(abo.harness);
    var kopf = knoten("div", undefined, box, "kont-titel");
    knoten("span", abo.name || NAME[abo.harness] || abo.harness, kopf);
    messKnopf(kopf, abo);
    // #481: Im flachen Streifen zeigt ein Tippen Reset und Hinweise; die Karten entstehen bei jedem Abruf neu.
    box.classList.toggle("offen", !!karteOffen[abo.harness]);
    box.addEventListener("click", function (ev) {
      if (ev.target.closest("button")) { return; }
      karteOffen[abo.harness] = !karteOffen[abo.harness]; box.classList.toggle("offen", karteOffen[abo.harness]);
    });
    if (abo.fehler) {
      knoten("div", abo.fehler, box, "fenster-reset");
      return;
    }
    function balkenZeile(ziel, b) {
      var z = knoten("div", undefined, ziel, "fenster-zeile");
      var fk = knoten("div", undefined, z, "fenster-kopf");
      knoten("span", b.fenster, fk, "fenster-name");
      var wert = b.text || (b.bekannt ? b.prozent + " %" : "unbekannt"), lang = / verbraucht$/.test(wert);
      var wf = knoten("span", lang ? wert.slice(0, -11) : wert, fk, "fenster-wert");
      if (lang) { knoten("span", " verbraucht", wf, "wert-lang"); }
      var bar = knoten("div", undefined, z, "balken");
      var fill = knoten("div", undefined, bar, "fuellung");
      var pct = typeof b.prozent === "number" ? Math.max(0, Math.min(100, b.prozent)) : 0;
      fill.style.width = (b.bekannt ? Math.max(pct, 2) : 0) + "%";
      fill.style.background = b.farbe || farbe(abo.harness);
      if (b.reset) {      // #658: im flachen Streifen nur die Dauer, sonst der ganze Satz
        var teile = /^Reset in (.+?)( \([^)]*\))$/.exec(b.reset), rz = knoten("div", teile ? undefined : b.reset, z, "fenster-reset");
        rz.title = b.reset;
        if (teile) { knoten("span", "Reset in ", rz, "wert-lang"); knoten("span", "↻ ", rz, "wert-kurz"); knoten("span", teile[1], rz); knoten("span", teile[2], rz, "wert-lang"); }
      }
    }
    var alleBalken = (abo.balken || []).filter(function (b) { return b.bekannt !== false; });   // #373: ohne Wert kein Balken
    if (!alleBalken.length) { knoten("div", "Noch keine Messung", box, "fenster-reset"); }
    // #194: Ist das Wochenlimit voll, sind die 5h-Balken sinnlos - ausblenden. Warum, sagt der volle Wochenbalken mit seinem Reset (#658).
    // #595: Antigravity zählt Gemini und GPT/Claude getrennt, also gilt das je Gruppe.
    function gruppe(b) { return abo.harness !== "agy" ? "" : /gpt|claude/i.test(String(b.fenster || "")) ? "GPT/Claude" : "Gemini"; }
    var wocheVoll = alleBalken.filter(function (b) {
      return /woche/i.test(String(b.fenster || "")) && typeof b.prozent === "number" && b.prozent >= 100;
    });
    wocheVoll.forEach(function (v) {
      alleBalken = alleBalken.filter(function (b) { return gruppe(b) !== gruppe(v) || !/5\s*h/i.test(String(b.fenster || "")); });
    });
    if (abo.harness === "agy" || alleBalken.length > 2) {
      // Antigravity doppelt breit: links Gemini 5h & Woche (2 Balken), rechts GPT/Claude 5h & Woche (2 Balken)
      var grid = knoten("div", undefined, box, "kont-balken-grid");
      var links = knoten("div", undefined, grid, "kont-spalte");
      var rechts = knoten("div", undefined, grid, "kont-spalte");
      alleBalken.forEach(function (b, idx) {
        var istRechts = abo.harness === "agy" ? gruppe(b) !== "Gemini" : idx >= Math.ceil(alleBalken.length / 2);
        balkenZeile(istRechts ? rechts : links, b);
      });
    } else {
      alleBalken.forEach(function (b) { balkenZeile(box, b); });
    }
    if (abo.messfehler) {
      var mf = knoten("div", abo.messfehler, box, "fenster-reset");
      mf.style.color = "var(--warn)";
    }
  }

  function menge(tokens) {
    return tokens >= 1e6 ? (tokens / 1e6).toFixed(1).replace(".", ",") + " Mio. Tok" : Math.round(tokens / 1000) + "k Tok";
  }
  var kostenStand = null, kostenLauf = 0;
  // #493: Karte und Liste zeigen denselben Zeitraum, die Wahl bleibt gespeichert. Namen und Reihenfolge stehen an den Knöpfen.
  var kostenOffen = {}, kostenZeitraum = "woche", kostenKurs = null, kostenSeite = 100, kostenZeilen = 100;
  function kostenKnoepfe() { return Array.prototype.slice.call(el("kosten-zeitraum").querySelectorAll("button[data-zeitraum]")); }
  function kostenZeitraumSetzen(name) {
    kostenZeitraum = name;
    try { localStorage.setItem("orbitdesk_kostenzeitraum", name); } catch (e) {}
    kostenKnoepfe().forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.zeitraum === name)); });
  }
  function kostenZeitZeigen(fokus) {      // #524: eine Auswahl statt neunzehn Knöpfen
    var platz = el("kosten-zeitwahl"); leeren(platz);
    zeitSchalter(platz, kostenZeitraum, kostenStufen(), "alle Hermes-Chats", function (name, wo) {
      kostenZeitraumSetzen(name); kostenZeitZeigen(wo);
      kostenLaden(); energieZeigen(board && board.kontingente, board && board.abos, board && board.kosten);
    }, true);
    var ziel = fokus && platz.querySelector(fokus); if (ziel) { ziel.focus({ preventScroll: true }); }
  }
  (function () {
    var wahl = null;
    try { wahl = localStorage.getItem("orbitdesk_kostenzeitraum"); } catch (e) {}
    if (kostenKnoepfe().some(function (b) { return b.dataset.zeitraum === wahl; })) { kostenZeitraumSetzen(wahl); }
  })();
  // #524: Euro ist, was wirklich bezahlt wird: Guthaben = Nutzung / 0,945, dazu 5,5 % Gebühr, darauf 19 % Umsatzsteuer. Dollar ist die reine Nutzung.
  var KOSTEN_AUFSCHLAG = 1.055 * 1.19 / 0.945;
  function euro(wert) {      // ohne Kurs bleibt es bei Dollar
    if (!kostenKurs || !(kostenKurs.wert > 0)) { return wert > 0 && wert < 0.01 ? "< $0.01" : usd(wert); }
    var e = wert * KOSTEN_AUFSCHLAG / kostenKurs.wert;
    return e > 0 && e < 0.01 ? "< 0,01 €" : e.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";
  }
  function euroUndDollar(wert) { return euro(wert) + (kostenKurs ? " (" + usd(wert) + ")" : ""); }
  function kostenBetrag(wert) { return wert === null || wert === undefined ? "unbekannt" : euro(wert); }
  function kostenModelle(eltern, c, anteil) {
    knoten("div", anteil, eltern, "kont-zeit");
    if (!c.je_modell) {       // älterer Webserver ohne Aufschlüsselung (#429)
      knoten("div", "Modelle: " + ((c.modelle || []).join(", ") || "unbekannt"), eltern, "kont-zeit"); return;
    }
    var tab = knoten("table", undefined, eltern), kopf = knoten("tr", undefined, knoten("thead", undefined, tab)), rumpf = knoten("tbody", undefined, tab);
    ["Modell", "Eingabe neu", "Zwischenspeicher", "Ausgabe", "Aufrufe", "Summe"].forEach(function (t, i) { knoten("th", t, kopf, i ? "zahl" : ""); });
    (c.je_modell || []).forEach(function (m) {
      var z = knoten("tr", undefined, rumpf);
      knoten("td", m.modell || "unbekannt", z);
      var neu = typeof m.eingabe === "number" && typeof m.zwischenspeicher === "number" ? m.eingabe - m.zwischenspeicher : m.eingabe;
      [[neu, m.usd_eingabe], [m.zwischenspeicher, m.usd_zwischenspeicher], [m.ausgabe, m.usd_ausgabe]].forEach(function (w) {
        var feld = knoten("td", w[0] === null || w[0] === undefined ? "unbekannt" : (m.lueckenhaft ? "mind. " : "") + menge(w[0]), z, "zahl");
        if (typeof w[1] === "number") { knoten("div", euro(w[1]), feld, "kont-zeit"); }
      });
      knoten("td", String(m.aufrufe), z, "zahl"); knoten("td", kostenBetrag(m.usd), z, "zahl");
    });
  }
  // #507: Ein Klick schaltet zur nächsten Zeitspanne. Mit wahl steht daneben ▾ mit allen Zeitspannen.
  function zeitSchalter(eltern, jetzt, auswahl, fuer, setzen, wahl) {
    var teil = knoten("span", undefined, eltern, "kosten-schalter"), stelle = Math.max(0, auswahl.findIndex(function (z) { return z.id === jetzt; }));
    var naechster = auswahl[(stelle + 1) % auswahl.length], weiter = knoten("button", auswahl[stelle].name, teil, "kosten-weiter");
    weiter.type = "button"; weiter.title = "Klick: " + naechster.name;
    weiter.setAttribute("aria-label", "Zeitspanne für " + fuer + ": " + auswahl[stelle].name + ". Klick zeigt " + naechster.name + ".");
    weiter.addEventListener("click", function (ev) { ev.stopPropagation(); setzen(naechster.id, ".kosten-weiter"); });
    if (wahl) {
      var liste = knoten("select", undefined, teil, "kosten-wahl");
      liste.title = "Alle Zeitspannen"; liste.setAttribute("aria-label", "Alle Zeitspannen für " + fuer);
      auswahl.forEach(function (z) { knoten("option", z.name, liste).value = z.id; });
      liste.value = auswahl[stelle].id;
      liste.addEventListener("click", function (ev) { ev.stopPropagation(); });
      liste.addEventListener("focus", function () { kostenWahlSeit = Date.now(); });
      liste.addEventListener("change", function () { kostenWahlSeit = 0; setzen(liste.value, ".kosten-wahl"); });
    }
    return teil;
  }
  var kostenWahlSeit = 0, kostenEinzeln = {}, kostenJeChat = {};
  // Eine offene Auswahl darf das nächste Neuzeichnen der Karten nicht zuklappen, höchstens 20 Sekunden lang.
  function kostenWahlOffen() {
    var a = document.activeElement;
    return !!(a && a.classList && a.classList.contains("kosten-wahl") && a.closest(".kont") && Date.now() - kostenWahlSeit < 20000);
  }
  function kostenStufen() { return kostenKnoepfe().map(function (b) { return { id: b.dataset.zeitraum, name: b.textContent }; }); }
  function kostenEinzelnLaden(kennung) {      // alle Zeitspannen eines Chats auf einmal, danach dreht der Knopf ohne Warten
    if (!kostenEinzeln[kennung]) {
      kostenEinzeln[kennung] = fetch("/api/hermes/kosten?chat=" + kennung, { headers: { Authorization: "Bearer " + token() } })
        .then(function (r) { if (!r.ok) { throw new Error(String(r.status)); } return r.json(); }).then(function (d) { return d.zeitraeume; });
      kostenEinzeln[kennung].catch(function () { delete kostenEinzeln[kennung]; });
    }
    return kostenEinzeln[kennung];
  }
  // #561: Schlüssel → Projekte → Chats. Zusammengezählt wird nur, was aus dem Aufrufprotokoll stammt.
  function kostenGruppen(d) {
    var je = Object.create(null);
    d.chats.forEach(function (c) {
      var n = c.projekt || "", g = je[n] = je[n] || { name: n, chats: [], usd: 0, tokens: 0, aufrufe: 0, ohne_preis: 0, zuletzt: c.zuletzt };
      g.chats.push(c); g.usd += c.usd; g.tokens += c.tokens; g.aufrufe += c.aufrufe; g.ohne_preis += c.ohne_preis;
      if (new Date(c.zuletzt) > new Date(g.zuletzt)) { g.zuletzt = c.zuletzt; }
    });
    return Object.keys(je).map(function (n) { return je[n]; });
  }
  function kostenOrdnen(liste, nach) {
    return liste.slice().sort(function (a, b) {
      return nach === "zuletzt" ? new Date(b.zuletzt) - new Date(a.zuletzt) : b.usd - a.usd || new Date(b.zuletzt) - new Date(a.zuletzt);
    });
  }
  function kostenRest(rumpf, name, erklaerung, w) {      // Beträge, die zu keinem einzelnen Chat gehören
    var z = knoten("tr", undefined, rumpf, "kosten-vorher"), was = knoten("td", name, z);
    knoten("div", erklaerung, was, "kont-zeit");
    knoten("td", "–", z);
    knoten("td", w.aufrufe ? String(w.aufrufe) : "–", z, "zahl"); knoten("td", w.tokens ? menge(w.tokens) : "–", z, "zahl");
    knoten("td", euro(w.usd), z, "zahl").title = usd(w.usd);
  }
  // #841: Stand direkt von OpenRouter, alle Schlüssel mit Budget. Ein Tipp auf den Schlüssel von Hermes führt zu dessen Chats darunter.
  var kostenDirektAuf = false;
  function kostenDirektZeigen(s, box, inhalt) {
    function summe(feld) { return s.liste.reduce(function (a, e) { return a + (e[feld] || 0); }, 0); }
    var wann = new Date(s.zeit).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    box.querySelector("summary").textContent = "OpenRouter · heute " + kostenBetrag(summe("tag")) + " · Woche " + kostenBetrag(summe("woche")) + " · Monat " + kostenBetrag(summe("monat")) +
      (s.guthaben === null ? "" : " · Guthaben " + kostenBetrag(s.guthaben)) + " · Stand " + wann + (s.veraltet ? " (veraltet)" : "");
    if (s.fehler) { knoten("div", s.fehler + " Gezeigt wird der letzte Stand.", inhalt, "kont-zeit"); }
    var takt = { tag: " am Tag", woche: " je Woche", monat: " im Monat" };
    s.liste.forEach(function (e) {
      var z = knoten("div", undefined, inhalt, "konto-schluessel" + (e.aus ? " aus" : ""));
      var name = knoten(e.hermes ? "button" : "span", e.name + (e.aus ? " (abgeschaltet)" : ""), z, "konto-name");
      if (e.hermes) {
        name.type = "button"; name.title = "Chats von Hermes zeigen";
        name.addEventListener("click", function () { box.open = false; var l = el("kosten-liste"); l.scrollIntoView({ block: "nearest" }); l.focus(); });
      }
      knoten("span", "heute " + kostenBetrag(e.tag) + " · Woche " + kostenBetrag(e.woche) + " · Monat " + kostenBetrag(e.monat) + " · gesamt " + kostenBetrag(e.usd), z);
      if (e.budget === null) { knoten("span", "ohne Budget", z, "kont-zeit"); return; }
      var voll = e.budget > 0 && e.rest !== null ? Math.min(100, Math.max(0, Math.round(100 * (1 - e.rest / e.budget)))) : e.budget > 0 ? 0 : 100;
      var m = knoten("span", undefined, z, "konto-balken" + (voll >= 90 ? " voll" : voll >= 75 ? " knapp" : ""));
      m.setAttribute("role", "meter"); m.setAttribute("aria-valuemin", "0"); m.setAttribute("aria-valuemax", "100"); m.setAttribute("aria-valuenow", String(voll));
      m.setAttribute("aria-label", "Budget von " + e.name + " verbraucht");
      knoten("i", undefined, m).style.width = voll + "%";
      knoten("span", (e.rest === null ? "Rest unbekannt von " : kostenBetrag(e.rest) + " von ") + kostenBetrag(e.budget) + (e.rest === null ? "" : " übrig") + (takt[e.je] || ""), z, "kont-zeit");
    });
    knoten("div", "OpenRouter rechnet Tag, Woche und Monat nach Weltzeit. Die Chats unten sind nur der Anteil von Hermes, bitte nicht addieren.", inhalt, "kont-zeit");
  }
  function kostenSchluesselZeigen(s, d) {
    var box = el("kosten-schluessel"), inhalt = box.querySelector("div"); leeren(inhalt);
    var auf = d && d.schluessel_aufrufe;
    var hatAuf = !!(auf && ((auf.liste && auf.liste.length) || (auf.unbekannt && auf.unbekannt.aufrufe > 0)));
    box.hidden = !s && !hatAuf;
    if (!s && !hatAuf) { return; }
    if (s && s.direkt) {
      if (!kostenDirektAuf) { kostenDirektAuf = box.open = true; }      // einmal aufgeklappt, danach gilt seine Wahl
      kostenDirektZeigen(s, box, inhalt);
    } else if (s) {
      var tag = new Date(s.zeit).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
      box.querySelector("summary").textContent = (s.quelle || "Schlüssel bei OpenRouter") + " · " + s.liste.length + " · Stand " + tag + (s.veraltet ? " (veraltet)" : "");
      s.liste.forEach(function (e) {
        var z = knoten("div", undefined, inhalt, "kosten-zeile"); knoten("span", e.name, z); knoten("span", kostenBetrag(e.usd), z);
      });
      knoten("div", (s.zeitraum || ("Gesamtverbrauch je Schlüssel bis " + tag)) + " · Quelle: " + (s.quelle || "OpenRouter-Schlüsselstand") +
        (s.veraltet ? " · Stand älter als 7 Tage." : ".") + " Die Projekte unten zeigen dieselben Kosten aus anderer Sicht, bitte nicht addieren.", inhalt, "kont-zeit");
    } else {
      box.querySelector("summary").textContent = "Schlüssel im Aufrufprotokoll · " + (auf.zeitraum || "");
    }
    if (hatAuf) {
      knoten("div", "Nachgewiesen im Aufrufprotokoll (" + (auf.zeitraum || "") + "):", inhalt, "kont-zeit");
      (auf.liste || []).forEach(function (e) {
        var z = knoten("div", undefined, inhalt, "kosten-zeile");
        knoten("span", e.name + " (" + e.aufrufe + " Aufrufe)", z);
        knoten("span", kostenBetrag(e.usd), z);
      });
      if (auf.unbekannt && auf.unbekannt.aufrufe > 0) {
        var u = knoten("div", undefined, inhalt, "kosten-zeile");
        knoten("span", "Unbekannter Schlüssel (" + auf.unbekannt.aufrufe + " Aufrufe ohne Schlüsselfeld)", u);
        knoten("span", kostenBetrag(auf.unbekannt.usd), u);
      }
    }
  }
  async function kostenZuordnen(c, projekt, melden) {
    try {
      var r = await fetch("/api/hermes/kosten/projekt", { method: "POST", headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
        body: JSON.stringify({ chat: c.kennung, projekt: projekt }) });
      if (!r.ok) { melden(((await r.json().catch(function () { return {}; })).fehler) || "Nicht gespeichert."); return; }
      kostenLaden(true);      // Unterchats können mitwandern
    } catch (e) { melden("OrbitDesk ist gerade nicht erreichbar."); }
  }
  function kostenProjektZeile(eltern, c, d) {
    if (c.projekt === undefined) { return; }      // älterer Webserver
    var z = knoten("div", undefined, eltern, "kosten-projekt");
    if (c.beleg === "ordner" || c.beleg === "bestaetigt") {
      knoten("span", "Projekt " + c.projekt + (c.beleg === "ordner" ? ", erkannt am Arbeitsordner" : ", im Chatfenster bestätigt"), z); return;
    }
    if (c.beleg === "geloescht") { knoten("span", "Gelöscht, deshalb keinem Projekt zuzuordnen", z); return; }
    knoten("span", c.beleg === "hand" ? "Von Hand zugeordnet:" : c.beleg === "eltern" ? "Vom Elternchat übernommen:" : "Keinem Projekt zugeordnet:", z);
    var wahl = knoten("select", undefined, z), meldung = knoten("span", "", z); meldung.setAttribute("role", "status");
    wahl.setAttribute("aria-label", "Projekt für " + c.titel);
    if (c.beleg !== "eltern") { knoten("option", c.beleg === "hand" ? "Zuordnung zurücknehmen" : "Projekt wählen …", wahl).value = ""; }
    (d.projekte || []).forEach(function (p) { knoten("option", p, wahl).value = p; });
    wahl.value = c.projekt;
    wahl.addEventListener("click", function (ev) { ev.stopPropagation(); });
    wahl.addEventListener("change", function () {
      wahl.disabled = true; meldung.textContent = "Wird gespeichert …";
      kostenZuordnen(c, wahl.value, function (text) { wahl.disabled = false; wahl.value = c.projekt; meldung.textContent = text; });
    });
  }
  function kostenListeZeichnen() {
    var d = kostenStand, liste = el("kosten-liste");
    leeren(liste);
    kostenSchluesselZeigen(d && d.schluessel, d);
    if (!d || !d.chats.length) { return; }
    var gruppiert = el("kosten-ansicht").value === "projekte" && d.chats[0].projekt !== undefined;
    var tab = knoten("table", undefined, liste), zeile = knoten("tr", undefined, knoten("thead", undefined, tab));
    [gruppiert ? "Projekt" : "Chat", "Zuletzt", "Aufrufe", "Verbrauch", "Kosten"].forEach(function (t, i) { knoten("th", t, zeile, i > 1 ? "zahl" : ""); });
    var rumpf = knoten("tbody", undefined, tab), nach = el("kosten-ordnung").value;
    function reste() {
      if (d.vorher > 0) {      // #524: Lücke zwischen den bekannten Chats und dem Stand des Schlüssels
        kostenRest(rumpf, "Vor der Messung", "Bei OpenRouter abgerechnet, keinem Chat mehr zuzuordnen", { usd: d.vorher });
      }
      if (!gruppiert) { return; }
      if (d.abgleich && d.abgleich.offen >= 0.005) { kostenRest(rumpf, "Ohne Chat", "Abgerechnet, aber von Hermes nicht protokolliert", { usd: d.abgleich.offen }); }
      if (d.weitere) { kostenRest(rumpf, "Weitere Chats", d.weitere + " Chats, in keinem Projekt mitgezählt", d.weitere_summe); }
      if (d.sensibel && d.sensibel.anzahl) { kostenRest(rumpf, "Geschützte Chats", d.sensibel.anzahl + " Chats, nur als Summe", d.sensibel); }
    }
    if (gruppiert) {
      var gruppen = kostenGruppen(d);
      kostenOrdnen(gruppen.filter(function (g) { return g.name; }), nach).concat(gruppen.filter(function (g) { return !g.name; })).forEach(function (g) {
        var z = knoten("tr", undefined, rumpf, "kosten-gruppe"), erste = knoten("td", undefined, z), offen = !!kostenOffen["p|" + g.name];
        var auf = knoten("button", g.name || "Ohne Projekt", erste, "kosten-auf"); auf.type = "button"; auf.dataset.gruppe = g.name; auf.setAttribute("aria-expanded", String(offen));
        knoten("div", g.chats.length + (g.chats.length === 1 ? " Chat" : " Chats") + (g.name ? "" : ", keinem Projekt zugeordnet. Im Chat kannst du eins wählen.") +
          (g.ohne_preis ? " · " + g.ohne_preis + " Aufrufe ohne Preis" : ""), erste, "kont-zeit");
        knoten("td", datum(g.zuletzt), z); knoten("td", g.aufrufe ? String(g.aufrufe) : "–", z, "zahl"); knoten("td", g.aufrufe ? menge(g.tokens) : "–", z, "zahl");
        knoten("td", !g.aufrufe ? "nicht erfasst" : g.ohne_preis === g.aufrufe ? "kein Preis" : euro(g.usd), z, "zahl").title = usd(g.usd);
        z.addEventListener("click", function () {
          var hoch = liste.scrollTop; kostenOffen["p|" + g.name] = !offen; kostenListeZeichnen();
          Array.prototype.forEach.call(liste.querySelectorAll(".kosten-gruppe .kosten-auf"), function (b) { if (b.dataset.gruppe === g.name) { b.focus({ preventScroll: true }); } });
          liste.scrollTop = hoch;
        });
        if (!offen) { return; }
        kostenOrdnen(g.chats, nach).slice(0, kostenZeilen).forEach(chatZeile);
        if (g.chats.length > kostenZeilen) { mehrKnopf(knoten("td", undefined, knoten("tr", undefined, rumpf)), g.chats.length); }
      });
      reste(); return;
    }
    reste();
    kostenOrdnen(d.chats, nach).slice(0, kostenZeilen).forEach(chatZeile);
    if (d.chats.length > kostenZeilen) { mehrKnopf(liste, d.chats.length); }
    function mehrKnopf(eltern, anzahl) {
      if (eltern.tagName === "TD") { eltern.colSpan = 5; }
      var weiter = knoten("button", "Weitere zeigen (" + kostenZeilen + " von " + anzahl + ")", eltern, "kosten-mehr-zeigen");
      weiter.type = "button";
      weiter.addEventListener("click", function () {
        var hoch = liste.scrollTop;
        kostenZeilen += kostenSeite; kostenListeZeichnen(); liste.scrollTop = hoch;
      });
    }
    function chatZeile(c) {
      var z = knoten("tr", undefined, rumpf, "kosten-chat" + (gruppiert ? " unter" : "")), schluessel = c.titel + "|" + c.zuletzt;
      // #429: Klick auf die Zeile oder den Knopf klappt die Aufschlüsselung je Modell auf
      var erste = knoten("td", undefined, z), auf = knoten("button", c.titel, erste, "kosten-auf");
      auf.type = "button";
      var teil = d.summe.tokens > 0 ? Math.min(1, c.tokens / d.summe.tokens) : 0;
      var balken = knoten("div", undefined, erste, "balken"), voll = knoten("div", undefined, balken, "fuellung");
      voll.style.width = (teil * 100).toFixed(1) + "%"; voll.style.background = farbe("hermes");
      balken.title = (teil < 0.01 && teil > 0 ? "unter 1" : Math.round(teil * 100)) + " % des Verbrauchs in diesem Zeitraum";
      var zeitPlatz = knoten("div", undefined, erste, "kosten-zeit"), felder = [];
      var mehr = knoten("tr", undefined, rumpf, "kosten-mehr");
      var platz = knoten("td", undefined, mehr); platz.colSpan = 5;
      var werte = c, lauf = 0;
      function werteZeigen() {
        felder[0].textContent = werte.aufrufe ? String(werte.aufrufe) : "–"; felder[1].textContent = werte.aufrufe ? menge(werte.tokens) : "–";
        felder[2].textContent = !werte.aufrufe ? (werte === c ? "nicht erfasst" : "nichts verbraucht") : werte.ohne_preis === werte.aufrufe ? "kein Preis" : euro(werte.usd);
        felder[2].title = werte.aufrufe ? usd(werte.usd) : "";
      }
      function zeitZeigen(fokus) {
        if (!c.kennung) { return; }      // älterer Webserver ohne Einzelabfrage
        leeren(zeitPlatz); zeitPlatz.classList.toggle("eigen", !!kostenJeChat[c.kennung]);
        zeitSchalter(zeitPlatz, kostenJeChat[c.kennung] || d.zeitraum, kostenStufen(), c.titel, zeitStellen, !mehr.hidden);
        var ziel = fokus && zeitPlatz.querySelector(fokus); if (ziel) { ziel.focus({ preventScroll: true }); }
      }
      function zeitStellen(zeitraum, fokus) {
        var dieser = ++lauf;
        if (zeitraum === d.zeitraum) { delete kostenJeChat[c.kennung]; } else { kostenJeChat[c.kennung] = zeitraum; }
        zeitZeigen(fokus);
        if (zeitraum === d.zeitraum) { werte = c; fertig(); return; }
        felder[2].textContent = "…";
        kostenEinzelnLaden(c.kennung).then(function (alle) { if (dieser === lauf) { werte = alle[zeitraum]; fertig(); } })
          .catch(function () { if (dieser === lauf) { felder.forEach(function (f) { f.textContent = "–"; }); felder[2].textContent = "nicht erreichbar"; } });
      }
      function fertig() {
        werteZeigen(); balken.hidden = werte !== c; leeren(platz); if (!mehr.hidden) { stellen(true); }
      }
      function stellen(offen) {
        if (offen && !platz.firstChild) {      // erst beim Aufklappen, sonst wird die lange Liste am Tablet träge
          kostenProjektZeile(platz, c, d);
          if (werte.aufrufe) { kostenModelle(platz, werte, werte === c ? balken.title : ""); }
          else { knoten("div", werte === c ? "Hermes hat für diesen Chat keinen Modellaufruf protokolliert." : "In dieser Zeitspanne kein Modellaufruf.", platz, "kont-zeit"); }
        }
        kostenOffen[schluessel] = offen; mehr.hidden = !offen; auf.setAttribute("aria-expanded", String(offen)); }
      z.addEventListener("click", function () { stellen(mehr.hidden); zeitZeigen(); });
      stellen(!!kostenOffen[schluessel]);
      knoten("td", datum(c.zuletzt), z);
      for (var i = 0; i < 3; i++) { felder.push(knoten("td", "", z, "zahl")); }
      werteZeigen();
      if (c.kennung && kostenJeChat[c.kennung]) { zeitStellen(kostenJeChat[c.kennung]); } else { zeitZeigen(); }
    }
  }
  async function kostenLaden(bleiben) {
    var lauf = ++kostenLauf, kopf = el("kosten-summe"), hoch = bleiben === true ? el("kosten-liste").scrollTop : 0;
    kostenStand = null; kostenEinzeln = {};
    if (bleiben !== true) { kostenJeChat = {}; kostenZeilen = kostenSeite; }
    leeren(el("kosten-liste")); kopf.textContent = "Wird gelesen …";
    try {
      var r = await fetch("/api/hermes/kosten?zeitraum=" + kostenZeitraum, { headers: { Authorization: "Bearer " + token() } });
      var d = await r.json();
      if (lauf !== kostenLauf) { return; }
      if ("kurs" in d) { kostenKurs = d.kurs; }
      if (!r.ok || !d.summe) { kostenSchluesselZeigen(d.schluessel, d); kopf.textContent = d.fehler || d.grund || "Kosten nicht lesbar."; return; }
      var teile = [(d.schluessel && d.schluessel.direkt ? "Davon Hermes nach Chats: " : "Summe ") + euroUndDollar(d.summe.usd), menge(d.summe.tokens), d.summe.aufrufe + " Aufrufe", d.chats.length + " Chats"];
      if (d.sensibel && d.sensibel.anzahl) { teile.push("davon sensibel " + euro(d.sensibel.usd) + " in " + d.sensibel.anzahl + " Chats"); }
      if (d.summe.ohne_preis) { teile.push(d.summe.ohne_preis + " Aufrufe ohne bekannten Preis"); }
      if (d.weitere) { teile.push(d.weitere + " weitere Chats nicht gezeigt"); }
      if (d.hinweis) { teile.push(d.hinweis); }
      if (d.vorher > 0) { teile.push("davon vor der Messung " + euro(d.vorher)); }
      if (d.abgleich) {      // #533
        var ab = d.abgleich, wann = new Date(ab.zeit).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
        teile.push("OpenRouter hat bis " + wann + " " + euro(ab.usd) + " abgerechnet");
        if (ab.offen >= 0.005) { teile.push("davon noch keinem Chat zugeordnet " + euro(ab.offen)); }
        else if (ab.offen <= -0.005) { teile.push("die Schätzung liegt " + euro(-ab.offen) + " darüber"); }
      }
      if (d.seit) { teile.push("Aufrufe einzeln erfasst seit " + d.seit.split("-").reverse().join(".")); }
      teile.push(kostenKurs ? "Kurs vom " + kostenKurs.datum.split("-").reverse().join(".") + ": 1 € = " + usd(kostenKurs.wert).replace(/\d+\.\d+/, kostenKurs.wert.toFixed(4)) : "kein aktueller Eurokurs, deshalb Dollar");
      kopf.textContent = teile.join(" · ");
      kostenStand = d; kostenListeZeichnen(); el("kosten-liste").scrollTop = hoch;
    } catch (e) { if (lauf === kostenLauf) { kopf.textContent = "Kosten gerade nicht erreichbar."; } }
  }
  function kostenOeffnen() { if (!el("kosten-fenster").open) { el("kosten-fenster").showModal(); } kostenZeitZeigen(); kostenLaden(); }
  el("kosten-zu").addEventListener("click", function () { el("kosten-fenster").close(); });
  el("kosten-ordnung").addEventListener("change", kostenListeZeichnen);
  try { if (localStorage.getItem("orbitdesk_kostenansicht") === "chats") { el("kosten-ansicht").value = "chats"; } } catch (e) {}
  el("kosten-ansicht").addEventListener("change", function () {
    try { localStorage.setItem("orbitdesk_kostenansicht", el("kosten-ansicht").value); } catch (e) {}
    kostenListeZeichnen();
  });

  // #969: Nur die gefilterte Chatliste verwenden, nie das monatliche Projektbudget.
  var kostenKurz = null;
  async function kostenKurzliste(box, zeitraum) {
    var jetzt = Date.now(), zugang = token();
    if (!kostenKurz || kostenKurz.zeit !== zeitraum || kostenKurz.zugang !== zugang ||
        jetzt >= kostenKurz.bis) {
      var neu = { zeit: zeitraum, zugang: zugang, bis: jetzt + 30000 };
      kostenKurz = neu;
      neu.liste = fetch("/api/hermes/kosten?zeitraum=" + encodeURIComponent(zeitraum),
        { headers: { Authorization: "Bearer " + zugang }, cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || d.zeitraum !== zeitraum || !d.summe || !Array.isArray(d.chats)) { return null; }
          return d.chats.filter(function (c) { return c.aufrufe > 0; }).map(function (c) {
            var preis = c.ohne_preis === c.aufrufe || !Number.isFinite(c.usd) ? "kein Preis" : usd(c.usd);
            return [c.titel, preis];
          });
        }).catch(function () { return null; });
    }
    var stand = kostenKurz;
    stand.box = box;
    leeren(box);
    var liste = await stand.liste;
    if (stand !== kostenKurz || stand.box !== box || zugang !== token()) { return; }
    stand.box = null;
    if (!liste) { knoten("div", "Chatkosten nicht verfügbar", box); return; }
    liste.forEach(function (eintrag) {
      var z = knoten("div", undefined, box, "kosten-zeile");
      knoten("span", eintrag[0], z).title = eintrag[0];
      knoten("span", eintrag[1], z);
    });
  }

  function kostenKarteZeichnen(eltern, kosten) {
    var box = knoten("div", undefined, eltern, "kont");
    box.style.borderLeft = "3px solid " + farbe("hermes");
    var kopf = knoten("div", undefined, box, "kont-titel");
    knoten("span", "Hermes · API-Kosten", kopf);
    var h = kosten && kosten.hermes;   // #375: vollständig aus dem Hermes-Protokoll
    if (h) {
      if (kosten.kurs !== undefined) { kostenKurs = kosten.kurs; }
      var knoepfe = kostenKnoepfe().filter(function (b) { return h[b.dataset.zeitraum]; });
      var stelle = Math.max(0, knoepfe.findIndex(function (b) { return b.dataset.zeitraum === kostenZeitraum; }));
      var gewaehlt = knoepfe[stelle], s = h[gewaehlt.dataset.zeitraum];
      zeitSchalter(kopf, gewaehlt.dataset.zeitraum, knoepfe.map(function (b) { return { id: b.dataset.zeitraum, name: b.textContent }; }), "alle Hermes-Chats", function (zeitraum, fokus) {
        kostenZeitraumSetzen(zeitraum);
        energieZeigen(board.kontingente, board.abos, board.kosten);
        var neu = document.querySelector(".kont " + fokus); if (neu) { neu.focus({ preventScroll: true }); }
        kostenWahlSeit = 0;
      }, true);
      var reihe = knoten("div", undefined, box, "kosten-reihe");
      knoten("div", euroUndDollar(s.usd) + " · " + menge(s.tokens) + " · " + s.aufrufe + " Aufrufe", reihe, "kont-zeit");
      var auf = knoten("button", "Alle Chats ›", reihe, "kont-knopf");
      auf.type = "button"; box.classList.add("klickbar"); box.title = "Klick zeigt alle Chats mit Modell, Verbrauch und Kosten";
      box.addEventListener("click", kostenOeffnen);      // die ganze Karte, der Knopf ist der Weg für die Tastatur
      kostenKurzliste(knoten("div", undefined, box, "kosten-projekte"), gewaehlt.dataset.zeitraum);
    } else {
      knoten("div", "Kostenprotokoll von Hermes nicht gefunden", box, "kont-zeit");
    }
  }

  function energieZeigen(kontingente, abos, kosten) {
    // #186: Kontingente stehen in den oberen Ecken - links Claude/Codex, rechts Antigravity/Hermes.
    if (kostenWahlOffen()) { return; }
    var links = el("leiste-links"), rechts = el("leiste-rechts");
    if (links) { leeren(links); }
    if (rechts) { leeren(rechts); }
    function zielFuer(name) {
      var s = String(name || "").toLowerCase();
      // #194: rechts oben Antigravity, darunter Hermes (Kosten).
      return (s.indexOf("hermes") >= 0 || s.indexOf("agy") >= 0 || s.indexOf("antigravity") >= 0) ? rechts : links;
    }
    var nach = {}; (kontingente || []).forEach(function (k) { nach[k.harness] = k; });
    if (abos && abos.length) {
      // #194: Die Abo-Karten tragen je nach Quelle `master` oder `harness`/`name` - sonst landeten
      // alle drei links und Antigravity stand weiter in der linken Ecke.
      abos.forEach(function (abo) {
        var ziel = zielFuer(abo.master || abo.harness || abo.name);
        if (ziel) { aboKarteZeichnen(ziel, abo); }
      });
      if (rechts) { kostenKarteZeichnen(rechts, kosten || {}); }
      return;
    }
    REIHE.forEach(function (h) {
      var l = zielFuer(h); if (!l) { return; }
      var k = nach[h] || { zustand: "UNBEKANNT" }, box = knoten("div", undefined, l, "kont");
      box.style.borderLeft = "3px solid " + farbe(h);
      var kopf = knoten("div", undefined, box, "kont-titel");
      knoten("b", NAME[h], kopf);
      var prozent = typeof k.prozent === "number" ? Math.round(k.prozent) : null;
      knoten("span", prozent === null ? "?" : prozent + " %", kopf, "kont-zeit");
      var balken = knoten("div", undefined, box, "balken"), f = knoten("div", undefined, balken, "fuellung");
      f.style.width = (prozent === null ? 100 : Math.max(3, Math.min(100, prozent))) + "%";
      f.style.background = k.zustand === "LIMIT" ? "var(--rot)" : prozent === null ? "rgba(255,255,255,.18)" :
        prozent >= 80 ? "var(--warn)" : farbe(h);
      var unter = k.zustand === "LIMIT" ? "Limit" : k.zustand === "FREI" ? "frei" : "Messung fehlt";
      if (k.reset) { unter += " · Reset " + datum(k.reset); }
      knoten("div", unter, box, "fenster-reset").title = k.grund || "";
    });
  }

