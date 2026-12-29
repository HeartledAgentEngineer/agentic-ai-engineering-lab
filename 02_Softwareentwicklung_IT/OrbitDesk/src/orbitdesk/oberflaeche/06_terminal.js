  // --- Terminal im Projekt-Fokus (#162): echte CLI im Pult, nur auf Klick -------------------------
  var terminalId = "", terminalSeit = 0, terminalTakt = null, terminalGeneration = 0, terminalLiest = false;
  function terminalZiel(ta) {
    if (!ta || ta.nur_anzeige) return "";
    if (harnessSchluessel(ta.harness) !== "codex") return ta.session_id || "";
    if (ta.status !== "aktiv" || !ta.thema || !ta.worktree || !ta.branch) return "";
    return { thema: ta.thema, worktree: ta.worktree, branch: ta.branch };
  }
  function terminalStatus(text) { el("terminal-status").textContent = text || ""; }
  function terminalMeldung(programm, daten) {
    if (daten.fehler) return `${programm}: Fehler – ${daten.fehler}`;
    if (daten.laeuft) {
      return `${programm}: ${daten.ausgabe ? "läuft" : "startet"}`;
    }
    return `${programm}: beendet${daten.exitcode != null ? ` (Exitcode ${daten.exitcode})` : ""}`;
  }
  function terminalPost(url, daten) {
    return fetch(url, {
      method: "POST",
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
      body: JSON.stringify(daten)
    }).then(function (r) { return r.json(); });
  }
  async function terminalHolen() {
    if (!terminalId || terminalLiest) return;
    var id = terminalId;
    terminalLiest = true;
    try {
      var r = await fetch("/api/terminal/" + terminalId + "?seit=" + terminalSeit,
        { headers: { Authorization: "Bearer " + token() } });
      var d = await r.json();
      if (terminalId !== id) return;
      if (d.fehler && !d.id) { terminalBeenden(d.fehler); return; }
      var aus = el("terminal-ausgabe");
      if (typeof d.bild === "string" || (d.zeilen && d.zeilen.length)) {
        if (typeof d.bild === "string") aus.textContent = d.bild;
        else aus.textContent = (aus.textContent + d.zeilen.map(function (z) { return z.text + "\n"; }).join("")).slice(-200000);
        aus.scrollTop = aus.scrollHeight;
        terminalSeit = Math.max(0, d.naechste - 1);
      }
      var meldung = terminalMeldung(d.programm, d);
      if (d.laeuft === false && d.fertig !== false) terminalBeenden(meldung);
      else terminalStatus(meldung);
    } catch (e) {
      if (terminalId === id) terminalStatus("Verbindung unterbrochen – neuer Versuch …");
    } finally { terminalLiest = false; }
  }
  function terminalBeenden(grund) {
    if (terminalTakt) { clearInterval(terminalTakt); terminalTakt = null; }
    terminalId = ""; terminalSeit = 0;
    el("terminal-stop").disabled = true;
    el("terminal-wahl").disabled = el("terminal-start").disabled = false;
    terminalStatus(grund || "");
  }
  function terminalVerbinden(id, programm) {
    if (!id) return;
    if (terminalTakt) { clearInterval(terminalTakt); terminalTakt = null; }
    var wahl = el("terminal-wahl");
    if (programm) wahl.value = programm;
    terminalZeigen(true);
    el("terminal-bereich").classList.add("offen");
    el("terminal-wahl").disabled = el("terminal-start").disabled = true;
    el("terminal-ausgabe").textContent = "";
    el("terminal-eingabe").value = "";
    terminalId = id; terminalSeit = 0;
    el("terminal-stop").disabled = false;
    terminalStatus((programm || wahl.value) + ": Originalchat verbunden …");
    terminalTakt = setInterval(terminalHolen, 700);
    terminalHolen();
  }
  function terminalMitResume(harness, id) {
    if (!id || el("terminal-start").disabled) return;
    var wahl = el("terminal-wahl");
    wahl.value = harness;
    var bereich = el("terminal-bereich");
    if (bereich && bereich.scrollIntoView) bereich.scrollIntoView({ block: "nearest", behavior: "smooth" });
    terminalStarten(id);
  }
  async function terminalStarten(resumeId) {
    if (el("terminal-start").disabled) return;
    var programm = el("terminal-wahl").value, generation = ++terminalGeneration;
    terminalZeigen(true);
    el("terminal-bereich").classList.add("offen");
    el("terminal-wahl").disabled = el("terminal-start").disabled = true;
    el("terminal-ausgabe").textContent = "";
    el("terminal-eingabe").value = "";
    terminalStatus(programm + ": startet …");
    var ziel = typeof resumeId === "object" ? { programm: programm, arbeit: resumeId } :
      resumeId ? { programm: programm, resume: resumeId } : { programm: programm };
    try {
      var d = await terminalPost("/api/terminal/start", ziel);
      if (generation !== terminalGeneration) {
        if (d.id) await terminalPost("/api/terminal/" + d.id + "/stop", {});
        return;
      }
      if (!d.id) { terminalBeenden(d.fehler || "Start fehlgeschlagen"); return; }
      terminalId = d.id; terminalSeit = 0;
      el("terminal-stop").disabled = false;
      terminalTakt = setInterval(terminalHolen, 700);
      terminalHolen();
    } catch (e) {
      if (generation === terminalGeneration) terminalBeenden("Start fehlgeschlagen");
    }
  }
  async function terminalSenden(taste) {
    var feld = el("terminal-eingabe"), text = taste ? "" : feld.value, id = terminalId;
    if (!id || (!text && !taste)) return;
    try {
      var d = await terminalPost("/api/terminal/" + id + "/input", {text: text, taste: taste || ""});
      if (id !== terminalId) return;
      if (!d.ok) { terminalStatus(d.fehler || "Eingabe nicht gesendet"); return; }
      if (!taste && feld.value === text) feld.value = "";
      terminalHolen();
    } catch (e) { if (id === terminalId) terminalStatus("Eingabe nicht gesendet"); }
  }
  async function terminalStoppen() {
    var id = terminalId;
    ++terminalGeneration;
    if (!id) { terminalBeenden(""); return; }
    try {
      var d = await terminalPost("/api/terminal/" + id + "/stop", {});
      if (id !== terminalId) return;
      if (d.ok) terminalBeenden("beendet");
      else terminalStatus(d.fehler || "Stop nicht bestätigt");
    } catch (e) { if (id === terminalId) terminalStatus("Stop nicht bestätigt"); }
  }
  el("terminal-start").addEventListener("click", function () { terminalStarten(); });
  el("terminal-stop").addEventListener("click", function () { terminalStoppen(); });
  el("terminal-eingabe").addEventListener("keydown", function (e) {
    if (!terminalId || e.isComposing) return;
    var codex = el("terminal-wahl").value === "codex", taste = "";
    if (e.key === "Enter") {
      if (e.repeat) return;
      if (!this.value && codex) taste = "Enter";
    } else if (codex && !this.value && ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Escape"].includes(e.key)) {
      taste = e.key;
    } else if (codex && e.ctrlKey && e.key === "c" && !this.value && !window.getSelection().toString()) {
      taste = "Ctrl+C";
    } else return;
    e.preventDefault(); e.stopPropagation(); terminalSenden(taste);
  });

