  // --- Hangar- & Orbit-Darstellung im Hintergrund (mit Kondensstreifen & Hover-Kurzinfo) ---------
  var cv = el("orbit"), cx = cv.getContext("2d"), shuttles = [], letztes = 0, start = performance.now();
  var hangarBild = new Image(), hangarFotoBereit = false;
  hangarBild.onload = function () { hangarFotoBereit = hangarBild.naturalWidth > 0; };
  hangarBild.src = "/assets/hangar.jpg";
  var wfCv = el("wellenform"), wfCx = wfCv.getContext("2d");
  var maus = { x: -1, y: -1, cx: 0, cy: 0 }, ersterBau = true;
  function prVon(w) { return ((board && board.prs) || []).filter(function (p) { return p.branch === w.branch; })[0]; }
  function zustandVon(w) {
    var b = board || {};
    if ((b.gelandet || []).some(function (p) { return p.branch === w.branch; })) { return "gelandet"; }
    if (prVon(w)) { return "schild"; }
    return "orbit";
  }
  // --- Zustandsmaschine (#168, Spec Abschnitt 5): deterministisch, nur vorwaerts ------------------
  // #299: Der Arbeitsbaum bleibt, jeder Aufgabenbranch hat einen eigenen Flug.
  function flugKennung(w) {
    return JSON.stringify([w.name, w.branch]);
  }
  var KRAN_MS = 6000, KRAN_DAUER = 2600, kranFertig = {};
  // Der Arbeitsplatz ist nach dem Merge sofort frei, GitHub meldet den Merge aber erst bis zu zwei Minuten später: So lange
  // wartet das Shuttle. Es landet nur, was schon zu sehen war oder was du dir ausdrücklich ansehen willst.
  var WARTE_AUF_MERGE = 180000, landungWunsch = null;
  function landungGezeigt(sh) {
    if (sh.pr && landungWunsch === sh.pr.nummer) { landungWunsch = null; }
  }
  function gewuenschteLandung() {
    return landungWunsch === null ? null : (board.gelandet || []).filter(function (p) { return p.nummer === landungWunsch && sichtbar(p.projekt); })[0] || null;
  }
  function landungZeigen(nummer) {
    landungWunsch = nummer;
    shuttles = shuttles.filter(function (sh) { return !(sh.zustand === "gelandet" && sh.pr); });
    kranFertig = {};
    shuttlesBauen();
  }
  var ZUSTAND_TEXT = { LOADING_LEFT: "Startet · Beladen", IN_ORBIT: "Im Orbit",
                       APPROACH_RIGHT: "Anflug · PR/CI", UNLOADING_RIGHT: "Gelandet · entlaedt",
                       CRANE_EXIT: "Abflug nach hinten rechts" };
  function zustandWeiter(s, jetzt) {
    var vorher = s.state;
    if (s.zustand === "gelandet") {
      if (s.fort < 0.999) { s.state = "APPROACH_RIGHT"; return s.state; }
      if (s.state !== "UNLOADING_RIGHT" && s.state !== "CRANE_EXIT") { s.state = "UNLOADING_RIGHT"; s.stateSeit = jetzt; }
      if (s.state === "UNLOADING_RIGHT" && jetzt - s.stateSeit >= KRAN_MS) { s.state = "CRANE_EXIT"; s.stateSeit = jetzt; }
    } else if (s.pr) {
      if (s.state !== "APPROACH_RIGHT") { s.state = "APPROACH_RIGHT"; s.stateSeit = jetzt; }
    } else if (s.fort < FELD_AUS) {
      if (s.state !== "LOADING_LEFT") { s.state = "LOADING_LEFT"; s.stateSeit = jetzt; }
    } else if (s.state !== "IN_ORBIT") {
      s.state = "IN_ORBIT"; s.stateSeit = jetzt;
    }
    return s.state;
  }
  // #431, #558: Der Pull Request wartet vor dem Schild. Erst frische bestandene Prüfung + Mergefreigabe öffnet es;
  // #603: Wer einmal im Hangar ist, bleibt drin. Fällt die Freigabe dort weg, gleitet es auf einen Warteplatz und die Plakette
  // nennt den Grund. Nur im Anflug kehrt es um. Ein veralteter oder ungelesener Stand ist nie ein Grund umzukehren.
  var IM_HANGAR = 0.98, DRINNEN = 0.96;
  // #435: Rechts landet immer nur eins. Wer am weitesten ist, bleibt dran; weitere gemergte warten vor dem Schild oder schwebend.
  function rampenSchiff(alle) {
    return alle.filter(function (sh) { return sh.zustand === "gelandet" && !kranFertig[flugKennung(sh)]; })
      .sort(function (a, b) { return b.fort - a.fort || (a.pr ? a.pr.nummer : 0) - (b.pr ? b.pr.nummer : 0); })[0] || null;
  }
  function schwebt(sh) { return sh.zustand === "schild" && sh.fort >= FELD_EIN && !sh.rueckkehr; }
  function imHangar(sh) { return schwebt(sh) && sh.fort >= DRINNEN; }      // erst jetzt ist es auch mit gültiger Freigabe drinnen
  function pruefungBestanden(sh) {
    if (!sh || sh.zustand !== "schild" || !sh.pr || prStufe(sh.pr) !== "bereit") { return false; }
    if (sh.pr.landung && sh.pr.landung.frei === false) { return false; }
    if (standVeraltetFuerEinflug(sh)) { return false; }
    if (sh.freigabeCommit && sh.pr.pr_commit !== sh.freigabeCommit) { return false; }
    if (sh.warteAufAbruf && (typeof board === "undefined" || !board || sh.warteAufAbruf === board.github_abruf)) { return false; }
    return true;
  }
  function standVeraltetFuerEinflug(sh) {
    if (sh && sh.veraltet) { return true; }
    if (typeof board !== "undefined" && board) {
      if ((board.stand_alter_s || 0) > 60) { return true; }
      if ("github_abruf" in board) {
        var alter = Date.now() - Date.parse(board.github_abruf);
        if (!Number.isFinite(alter) || alter > 90000 || alter < -5000 || !sh.pr.pr_commit) { return true; }
      }
      if ((board.fehler || []).some(function (f) { return /^prs:/.test(String(f)); })) { return true; }
    }
    return false;
  }
  function freigabeWeg(sh) {      // belegter Grund, nicht bloß fehlende Daten
    if (pruefungBestanden(sh) || !sh.pr || standVeraltetFuerEinflug(sh)) { return false; }
    return !(sh.pr.ci === "gruen" && (!sh.pr.merge || sh.pr.merge === "unbekannt") && !sh.pr.entwurf && !sh.pr.freigabe_fehlt &&
             (!sh.freigabeCommit || sh.pr.pr_commit === sh.freigabeCommit));      // GitHub rechnet nach jedem Merge neu
  }
  function freigabeGrund(sh) {
    if (!sh || !sh.pr) { return "Stand offen"; }
    if (standVeraltetFuerEinflug(sh)) { return "Stand veraltet"; }
    if (sh.freigabeCommit && sh.pr.pr_commit && sh.pr.pr_commit !== sh.freigabeCommit) { return "neuer Commit"; }
    if (sh.ci === "rot" || sh.pr.ci === "rot") { return "Prüfung fehlgeschlagen"; }
    if (sh.pr.merge === "konflikt") { return "Konflikt mit main"; }
    if (sh.pr.merge === "nachziehen") { return "main ist weiter, neue Prüfung nötig"; }
    if (sh.pr.entwurf || sh.pr.merge === "entwurf") { return "Entwurf"; }
    if (sh.pr.freigabe_fehlt) { return "Freigabe fehlt"; }
    if (sh.pr.ci === "laeuft") { return "Prüfung läuft erneut"; }
    if (sh.pr.merge === "blockiert") { return "Pflichtprüfung fehlt"; }
    if (sh.pr.landung && sh.pr.landung.frei === false) { return "Freigabe fehlt"; }
    return "Prüfung läuft erneut";
  }
  // #546: Warteplätze links vom Landeplatz. Dorthin gleitet, wer lange auf den Merge wartet oder im Weg ist, weil ein anderes aufsetzt.
  // `seite` ist die sichtbare Lage: 0 über dem Landeplatz, 1 und 2 auf den Warteplätzen. Nach dem Merge geht es zurück auf 0.
  var WARTET_LANGE = 20000, WARTEPLAETZE = 2;
  function warteplaetze(alle, jetzt) {
    var rampe = rampenSchiff(alle), landet = !!rampe && rampe.fort >= FELD_EIN;
    alle.forEach(function (sh) {
      var o = sh.orbit;
      if (!o) { return; }
      if (!schwebt(sh)) { o.warteplatz = 0; }
      if (!imHangar(sh)) { o.drinSeit = null; } else if (o.drinSeit == null) { o.drinSeit = jetzt; }
      if (schwebt(sh) && !o.warteplatz && (landet || imHangar(sh) && (freigabeWeg(sh) || jetzt - o.drinSeit >= WARTET_LANGE))) {
        for (var n = 1; n <= WARTEPLAETZE && !o.warteplatz; n++) {
          if (!alle.some(function (x) { return x.orbit && x.orbit.warteplatz === n; })) { o.warteplatz = n; }
        }
      }
      var ziel = o.warteplatz || 0, weg = ziel - (o.seite || 0), dt = Math.max(0, Math.min(50, jetzt - (o.seiteZeit || jetzt)));
      o.seiteZeit = jetzt;
      o.seite = startRuhe() || Math.abs(weg) < 0.004 ? ziel : (o.seite || 0) + weg * (1 - Math.exp(-dt / 700));
    });
  }
  // #660: Wer auf Prüfung oder Freigabe wartet, hat die Rechtskurve schon geflogen und steht mit der Nase nach vorn vor dem Tor.
  // Nur Darstellung: `fort` und alle Regeln bleiben, `tor` ist der gezeigte Anteil des Wegs dorthin, `torSeite` der Platz in der Reihe.
  var TOR_T = 0.38, TOR_DAUER = 3200, TOR_PLAETZE = 3;
  function vorDemTor(sh) { return (sh.tor || 0) > 0; }
  function torStrecke(sh) {
    return Math.max((sh.fort - FELD_EIN) / (1 - FELD_EIN), vorDemTor(sh) ? TOR_T * weich(sh.tor) : 0);
  }
  function torWarten(alle, jetzt, dran) {
    if (typeof szene3d === "undefined" || !szene3d) { return; }
    var tor = FELD_EIN + TOR_T * (1 - FELD_EIN), reihe = 0;
    function verlaesst(sh) { return sh.pr && vorDemTor(sh) && (sh === dran || schwebt(sh) || sh.zustand === "gelandet") && sh.fort < tor; }
    if (alle.some(verlaesst)) { reihe = 1; }      // der Nächste rückt erst nach, wenn das Tor frei ist
    alle.filter(function (sh) { return sh.zustand === "schild" && !!sh.pr && sh.startZeit == null && sh !== dran && !schwebt(sh); })
      .sort(function (a, b) { return b.ziel - a.ziel || a.pr.nummer - b.pr.nummer; }).forEach(function (sh) { sh.torPlatz = reihe++; });
    alle.forEach(function (sh) {
      var dt = Math.max(0, Math.min(50, jetzt - (sh.torZeit || jetzt))), o = sh.orbit || {};
      sh.torZeit = jetzt;
      if (sh.fort >= tor || sh.fort <= FELD_AUS || !sh.pr) { sh.tor = 0; sh.torSeite = 0; return; }
      var geht = sh.zustand === "schild" && sh !== dran && !schwebt(sh);
      if (!geht) { sh.torSeite = (sh.torSeite || 0) * Math.exp(-dt / 700); return; }      // fliegt von hier aus ein
      var da = sh.torPlatz < TOR_PLAETZE && sh.startZeit == null && !o.wartePlatz &&
        (sh.rueckkehr || !o.kehre && sh.fort > sh.ziel - 0.002);      // auch wer weiter vorn steht als sein Platz: er fliegt nie zurück
      if (sh.fort > FELD_EIN) { sh.tor = Math.max(sh.tor || 0, torStrecke(sh) / TOR_T); }      // aus dem Einflug zurückgerufen
      if (da && !vorDemTor(sh)) { sh.torSeite = sh.torPlatz; }
      sh.tor = startRuhe() ? (da ? 1 : 0) : Math.max(0, Math.min(1, (sh.tor || 0) + (da ? 1 : -1) * dt / TOR_DAUER));
      var weg = Math.min(sh.torPlatz, TOR_PLAETZE) - (sh.torSeite || 0);
      sh.torSeite = startRuhe() || Math.abs(weg) < 0.004 ? (sh.torSeite || 0) + weg : (sh.torSeite || 0) + weg * (1 - Math.exp(-dt / 700));
    });
  }
  function rampeRegeln(alle, jetzt) {
    // #558: Unmittelbar vor/während Einflug Freigabe gegen aktuellen PR, Commit und Standalter prüfen.
    alle.forEach(function (sh) {
      if (sh.zustand !== "schild" || !sh.pr) { sh.rueckkehr = false; sh.freigabeCommit = ""; sh.warteAufAbruf = ""; return; }
      if (schwebt(sh)) {
        if (sh.pr.pr_commit && sh.freigabeCommit && sh.pr.pr_commit !== sh.freigabeCommit && !standVeraltetFuerEinflug(sh)) {
          sh.warteAufAbruf = typeof board !== "undefined" && board ? board.github_abruf : "";      // die grüne Prüfung gehört noch zum alten Commit
          sh.freigabeCommit = sh.pr.pr_commit; sh.freigabeGrund = "neuer Commit, wird neu geprüft";
        } else if (pruefungBestanden(sh)) {
          sh.freigabeCommit = sh.pr.pr_commit || ""; sh.freigabeGrund = ""; sh.warteAufAbruf = "";
        } else if (freigabeWeg(sh) && !(sh.freigabeGrund && sh.pr.ci !== "rot" && prStufe(sh.pr) !== "loesen")) {
          sh.freigabeGrund = freigabeGrund(sh);
        }
      } else if (sh.freigabeCommit && !sh.rueckkehr && !freigabeWeg(sh)) {
        // Anflug läuft weiter
      } else if ((sh.fort >= FELD_EIN || sh.freigabeCommit) && !pruefungBestanden(sh)) {
        if (!sh.rueckkehr) {
          sh.rueckkehr = true;
          sh.freigabeGrund = freigabeGrund(sh);
          if (sh.freigabeGrund === "neuer Commit" && typeof board !== "undefined" && board) {
            sh.warteAufAbruf = board.github_abruf;
          }
        }
        sh.freigabeCommit = "";
        if (sh.orbit) { sh.orbit.warteplatz = 0; sh.orbit.drinSeit = null; }
      } else if (sh.rueckkehr && sh.fort <= sh.ziel + 0.0005 && sh.fort < FELD_EIN && !(sh.orbit && sh.orbit.kehre)) {
        sh.rueckkehr = false;
        if (!sh.warteAufAbruf) { sh.freigabeGrund = ""; }
      }
    });
    warteplaetze(alle, jetzt);
    var wartend = alle.filter(function (sh) { return schwebt(sh) && sh.orbit && sh.orbit.warteplatz; }).length;
    var belegt = wartend >= WARTEPLAETZE || alle.some(function (sh) { return (schwebt(sh) && !(sh.orbit && sh.orbit.warteplatz)) || (sh.zustand === "gelandet" && sh.pr && !kranFertig[flugKennung(sh)]); });
    var dran = belegt ? null : alle.filter(function (sh) {
      return (pruefungBestanden(sh) || sh.freigabeCommit && !freigabeWeg(sh)) && !schwebt(sh) && !sh.rueckkehr && !(sh.orbit && (sh.orbit.wartePlatz || sh.orbit.kehre));
    }).sort(function (a, b) {
      function platz(sh) { var l = landePlatz(sh.pr.nummer); return l ? l.platz : 999; }
      return platz(a) - platz(b) || a.pr.nummer - b.pr.nummer;
    })[0] || null;
    if (dran) {
      dran.warteAufAbruf = "";
      dran.freigabeCommit = dran.pr.pr_commit || "";
      dran.freigabeGrund = "";
      dran.rueckkehr = false;
    }
    alle.forEach(function (sh) {
      if (sh === dran || schwebt(sh)) { sh.ziel = IM_HANGAR; }
    });
    // Vor dem Schild hat jeder seinen eigenen Platz. Wer zurückgerufen wurde, kehrt ruhig auf seinen Außenplatz zurück.
    alle.filter(function (sh) {
      return sh.zustand === "schild" && !!sh.pr && sh !== dran && !schwebt(sh) && sh.startZeit == null &&
        !(sh.orbit && (sh.orbit.wartePlatz || sh.orbit.kehre));
    }).sort(function (a, b) { return b.fort - a.fort || a.pr.nummer - b.pr.nummer; }).forEach(function (sh, i) {
      sh.ziel = Math.max(0.66, 0.86 - i * 0.04);
      if (sh.tor > 0 && sh.fort < FELD_EIN) { sh.ziel = Math.max(sh.ziel, sh.fort); }      // #709: am Tor wartet es weiter, ohne neue Runde
      if (sh.rueckkehr && sh.fort > sh.ziel + 0.01 && typeof kehreNeu === "function" && !startRuhe() && sh.orbit && !sh.orbit.kehre) {
        kehreNeu(sh.orbit, sh.fort, sh.ziel, 0, false);
      }
    });
    torWarten(alle, jetzt, dran);
    alle.forEach(function (sh) {
      if (sh.state === "CRANE_EXIT" && jetzt - sh.stateSeit >= KRAN_DAUER && !kranFertig[flugKennung(sh)]) {
        kranFertig[flugKennung(sh)] = true;
        landungGezeigt(sh);
      }
    });
  }
  function issueVon(w) {
    // Der Branch endet auf -<Nummer>, das Issue muss offen sein.
    var m = /-(\d+)$/.exec(String(w.branch || ""));
    if (!m) { return null; }
    var nr = parseInt(m[1], 10), liste = (board && board.issues) || [];
    for (var i = 0; i < liste.length; i++) {
      var k = liste[i] || {}, wert = k.nummer !== undefined ? k.nummer : k.number;
      if (parseInt(wert || 0, 10) === nr) { return liste[i]; }
    }
    return null;
  }
  function hangarZeigen() {
    // #194, #369: was arbeitet und was treibt.
    var ziel = el("hangar-zahl");
    if (!ziel) { return; }
    var arbeit = shuttles.filter(function (s) { return s.taetig; }).length;
    if (!shuttles.length) { ziel.textContent = "Hangar · " + leerSatz(board); return; }
    ziel.textContent = "Hangar · " + shuttles.length + " in Arbeit" +
      (shuttles.length > arbeit ? " · davon " + (shuttles.length - arbeit) + " ohne laufenden Chat" : "");
  }
  // #276: Heckansicht. Die Luke zum Laderaum und die Paneele sind nur aus der Nähe sichtbar.
  function heckDetails(cx, nah) {
    cx.save();
    cx.globalAlpha *= Math.max(0, Math.min(1, nah));
    cx.strokeStyle = "#18232c";
    cx.lineWidth = 0.65;
    cx.beginPath();
    cx.roundRect(-16, -10, 32, 20, 2);
    cx.stroke();
    cx.fillStyle = "#34434d";
    cx.fillRect(-14, -7, 9, 8);
    cx.fillStyle = "#111b23";
    for (let i = 0; i < 4; i++) cx.fillRect(-13, -6 + i * 1.8, 7, 0.8);
    cx.fillStyle = "#e9a43b";
    for (let i = 0; i < 7; i++) cx.fillRect(-14 + i * 4, 7, 2.5, 1.5);
    cx.fillStyle = "#c8d6dc";
    cx.font = "bold 4px monospace";
    cx.textAlign = "center";
    cx.textBaseline = "middle";
    cx.fillText("OD-07", 5, -2);
    cx.restore();
  }
  // #443: Das Shuttle leuchtet in der Farbe des Programms, das gerade daran arbeitet. Wartet es, bleibt es dunkel.
  function lichtFarbe(s) {
    return s && s.harness ? farbe(s.harness) || "" : "";      // #654: auch wartend und im Limit; den Zustand nennt die Plakette
  }
  function shuttleModell(THREE, nah) {
    // #443, Form A: +X ist der Bug. Beide Detailstufen teilen dieselben Formen und Düsenachsen.
    const gruppe = new THREE.Group(); let ziel = gruppe; const zeichnen = nah && typeof document !== "undefined" && !!document.createElement;
    const material = (color, metalness, roughness, extra = {}) => new THREE.MeshStandardMaterial({
      color, metalness, roughness, side: THREE.DoubleSide, ...extra
    });
    const lack = material(0xd9dcdb, 0.25, 0.42), gondelLack = material(0xc3cad0, 0.3, 0.42);
    const stahl = material(0x8f9aa6, nah ? 0.85 : 0.35, 0.34), naht = material(0x202a34, 0.45, 0.5), dunkel = material(0x11181f, 0.4, 0.6);
    const glas = material(0x07121e, 0.55, 0.1), rot = material(0xa8262c, 0.16, 0.42);
    const plasma = material(0x10161c, 0.1, 0.5, { emissive: 0x00b8e6, emissiveIntensity: 1, toneMapped: false });
    plasma.name = "Licht";
    function mesh(geo, mat, name, x, y, z) {
      const m = new THREE.Mesh(geo, mat);
      m.name = name || ""; m.position.set(x || 0, y || 0, z || 0);
      ziel.add(m);
      return m;
    }
    const box = (x, y, z, a, b, c, mat) => mesh(new THREE.BoxGeometry(a, b, c), mat, "", x, y, z);
    // Körper aus Stationen [x, Mitte y, halbe Höhe, halbe Breite, Kantigkeit], dazwischen weich und ohne Überschwingen.
    function form(st) {
      function wert(x) {
        let i = 0; while (i < st.length - 2 && x > st[i+1][0]) { i++; }
        const a = st[i], b = st[i+1], u = Math.max(0, Math.min(1, (x - a[0]) / (b[0] - a[0])));
        const davor = st[Math.max(0, i-1)], danach = st[Math.min(st.length-1, i+2)], u2 = u*u, u3 = u2*u, h = b[0] - a[0];
        return [1,2,3,4].map(k => {
          const d = (b[k]-a[k]) / h, grenze = 3 * Math.abs(d);
          let m0 = d, m1 = d;
          if (i) { const e = (a[k]-davor[k]) / (a[0]-davor[0]); m0 = d*e <= 0 ? 0 : (d+e)/2; }
          if (i < st.length-2) { const e = (danach[k]-b[k]) / (danach[0]-b[0]); m1 = d*e <= 0 ? 0 : (d+e)/2; }
          m0 = Math.max(-grenze, Math.min(grenze, m0)); m1 = Math.max(-grenze, Math.min(grenze, m1));
          return (2*u3-3*u2+1)*a[k] + (u3-2*u2+u)*h*m0 + (3*u2-2*u3)*b[k] + (u3-u2)*h*m1;
        });
      }
      function punkt(x, w, ab = 0) {      // w: 0 oben, 0.25 rechts, 0.5 unten
        const [y, hoch, breit, n] = wert(x), s = Math.sin(w*2*Math.PI), c = Math.cos(w*2*Math.PI);
        return [x, y + Math.sign(c)*Math.pow(Math.abs(c), 2/n)*(hoch+ab), Math.sign(s)*Math.pow(Math.abs(s), 2/n)*(breit+ab)];
      }
      function strahl(x, u, ab) {      // Punkt in einer Richtung statt nach Winkel, dadurch auch auf dem Dach gleichmäßig
        const [y, hoch, breit, n] = wert(x), s = Math.sin(u*2*Math.PI), c = Math.cos(u*2*Math.PI), r = Math.pow(Math.pow(Math.abs(s),n)+Math.pow(Math.abs(c),n), -1/n);
        return [x, y + c*r*(hoch+ab), s*r*(breit+ab)];
      }
      // #501: Der Lack folgt der echten Länge um den Rumpf. Nach dem Winkel verteilt, zog er sich auf dem Dach zu Streifen.
      const weg = [0], mitte = (st[0][0] + st[1][0]) / 2;
      for (let i=1; i<=720; i++) { const a = punkt(mitte, (i-1)/720), b = punkt(mitte, i/720); weg.push(weg[i-1] + Math.hypot(b[1]-a[1], b[2]-a[2])); }
      const lauf = w => { const k = Math.max(0, Math.min(720, w*720)), i = Math.min(719, Math.floor(k)); return (weg[i] + (weg[i+1]-weg[i])*(k-i)) / weg[720]; };
      return { von: st[0][0], bis: st[st.length-1][0], punkt, strahl, lauf };
    }
    function geometrie(p, uv, idx) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      g.setIndex(idx); g.computeVertexNormals();
      return g;
    }
    function netz(f, x0, x1, w0, w1, nx, nw, ab, decken) {
      const p = [], uv = [], idx = [];
      for (let i=0; i<=nx; i++) {
        for (let j=0; j<=nw; j++) {
          const x = x0+(x1-x0)*i/nx, w = w0+(w1-w0)*j/nw;
          p.push(...f.punkt(x, w, ab)); uv.push((x-f.von)/(f.bis-f.von), f.lauf(w));
          if (i < nx && j < nw) { const a = i*(nw+1)+j, b = a+nw+1; idx.push(a,b,a+1, b,b+1,a+1); }
        }
      }
      for (const [x, heck] of decken ? [[x0,true],[x1,false]].slice(decken === "bug" ? 1 : 0) : []) {
        const mitte = p.length/3, o = f.punkt(x,0), u = f.punkt(x,0.5);
        p.push(x,(o[1]+u[1])/2,0); uv.push((x-f.von)/(f.bis-f.von),0);
        for (let j=0; j<nw; j++) {
          p.push(...f.punkt(x,j/nw)); uv.push((x-f.von)/(f.bis-f.von),j/nw);
          const a = mitte+1+j, b = mitte+1+(j+1)%nw; heck ? idx.push(mitte,b,a) : idx.push(mitte,a,b);
        }
      }
      return geometrie(p, uv, idx);
    }
    const haut = (f, nx, nw, mat, name, z, decken = true) => mesh(netz(f, f.von, f.bis, 0, 1, nx, nw, 0, decken), mat, name, 0, 0, z);
    const fleck = (f, x0, x1, w0, w1, ab, mat, name, z) => mesh(netz(f, x0, x1, w0, w1, nah ? 20 : 8, nah ? 20 : 6, ab), mat, name, 0, 0, z);
    const ring = (x, y, z, r, d, mat) => mesh(new THREE.TorusGeometry(r, d, nah ? 14 : 6, nah ? 44 : 14).rotateY(Math.PI/2), mat, "", x, y, z);
    const scheibe = (x, y, z, r0, r1, mat, name) => mesh(new THREE.RingGeometry(r0, r1, nah ? 44 : 14).rotateY(-Math.PI/2), mat, name, x, y, z);

    // #492: Unter dem Rumpf liegt ein schmaler Unterboden, an dem die Träger der Gondeln sitzen. #501: Die Gondeln schließen unten mit ihm ab.
    const rumpf = form([[-0.94,0.105,0.225,0.45,7],[-0.80,0.11,0.25,0.485,8],[0.05,0.11,0.25,0.485,8],[0.32,0.085,0.225,0.475,5],
      [0.62,-0.035,0.195,0.43,3.6],[0.82,-0.115,0.135,0.345,3],[0.93,-0.15,0.085,0.245,2.7],[0.985,-0.163,0.045,0.13,2.4],[1,-0.166,0.004,0.012,2.2]]);      // #501: Bug von oben gesehen rund
    const boden = form([[-0.90,-0.20,0.08,0.33,6],[-0.82,-0.21,0.09,0.355,6],[0.45,-0.21,0.09,0.355,6],[0.72,-0.19,0.07,0.32,5],[0.80,-0.18,0.04,0.28,4]]);
    const gondel = form([[-0.98,DUESE_Y,0.100,0.125,3.6],[-0.90,DUESE_Y,0.115,0.145,3.6],[-0.20,DUESE_Y,0.115,0.145,3.6],
      [0.30,DUESE_Y,0.095,0.12,3.2],[0.56,DUESE_Y,0.05,0.065,2.6],[0.64,DUESE_Y,0.01,0.012,2]]);
    haut(rumpf, nah ? 72 : 22, nah ? 96 : 40, lack, "Kabine", 0, nah ? "bug" : true);
    haut(boden, nah ? 30 : 8, nah ? 48 : 20, stahl, "Unterboden");
    // #501: Eine Scheibe aus einem Stück. Zu den Seiten läuft sie nach hinten, so sieht man vom Steuer auch nach rechts und links.
    // #505: u ist die Blickrichtung aus der Rumpfmitte, 0 nach oben, 0.125 zur Dachkante, 0.25 waagerecht zur Seite.
    const kanzel = { von:-0.94, bis:1, lauf:u => u, punkt:(x, u, ab) => rumpf.strahl(x - 0.24*Math.pow(Math.abs(u)/0.2, 2.4), u, ab) };
    const scheibeVorn = (x0, x1, u, ab, mat, name) => mesh(netz(kanzel, x0, x1, -u, u, nah ? 36 : 12, nah ? 96 : 32, ab), mat, name);
    scheibeVorn(0.265, 0.825, 0.207, 0.006, naht, "Dichtung"); scheibeVorn(0.285, 0.805, 0.200, 0.011, glas, "Frontglas");
    for (const s of [-1,1]) {
      const w = a => s > 0 ? a : 1-a, z = s*DUESE_Z;
      fleck(rumpf, -0.36, -0.12, w(0.17), w(0.209), 0.005, glas);
      haut(gondel, nah ? 44 : 14, nah ? 44 : 20, gondelLack, "Gondel", z);
      fleck(gondel, -0.72, 0.18, w(nah ? 0.225 : 0.205), w(nah ? 0.245 : 0.265), 0.004, plasma, "", z);      // #523: im Orbit breiter, sonst geht die Farbe unter
      scheibe(-0.986, DUESE_Y, z, 0, DUESE_R, dunkel, "Duese"); scheibe(-0.992, DUESE_Y, z, DUESE_R*0.1, DUESE_R*0.93, plasma, "Plasmaduese");
      ring(-0.986, DUESE_Y, z, DUESE_R*1.02, DUESE_R*0.13, stahl);
      for (const x of [-0.60, 0.06]) {      // zwei Träger je Gondel, waagerecht aus dem Unterboden
        box(x, -0.205, s*0.44, 0.22, 0.075, 0.24, stahl); box(x, -0.205, s*0.44, 0.26, 0.035, 0.22, naht);
      }
    }
    box(-0.42, 0.372, 0, 0.62, 0.03, 0.52, naht);
    if (!nah) { box(-0.938, 0.08, 0, 0.02, 0.40, 0.63, dunkel); box(-0.944, 0.08, 0, 0.02, 0.37, 0.585, stahl); }
    if (!nah) { buendeln(); return gruppe; }

    // --- Nahansicht -------------------------------------------------------------------------------------------------
    const tuer = material(0xb9c1c8, 0.45, 0.42), warn = material(0xe0a02c, 0.2, 0.5), warm = material(0x20160c, 0.1, 0.6, { emissive: 0xffb35c, emissiveIntensity: 0.55 });
    const signalRot = material(0x3a0808, 0.1, 0.4, { emissive: 0xff2a1c, emissiveIntensity: 1.3 });
    // #523: Positionslichter wie am Flugzeug: links rot, rechts grün. Das Grün geht ins Blaue, damit es niemand für die Farbe von Codex hält.
    function positionslicht(s) {
      const ton = s > 0 ? 0x00ffb0 : 0xff2412, x = 0.05, y = 0.075, z = s*0.485;
      const stelle = (geo, mat, name, ab) => mesh(geo.rotateX(s*Math.PI/2), mat, name, x, y, z + s*ab);
      stelle(new THREE.CylinderGeometry(0.029,0.035,0.012,28), stahl, "Lampenfassung", 0.004);
      stelle(new THREE.CylinderGeometry(0.023,0.023,0.004,28), dunkel, "", 0.011);
      stelle(new THREE.SphereGeometry(0.0095,14,10), new THREE.MeshBasicMaterial({ color:s > 0 ? 0xd8fff0 : 0xffe0d8, toneMapped:false }), "Lampenkern", 0.018);
      stelle(new THREE.SphereGeometry(0.0225,24,12,0,Math.PI*2,0,Math.PI/2), material(ton, 0, 0.08, { emissive: ton, emissiveIntensity: 0.55, transparent: true, opacity: 0.62, depthWrite: false }),
        s > 0 ? "Positionslicht rechts" : "Positionslicht links", 0.012);
      if (zeichnen) { gruppe.add(lichtschein(THREE, ton, 0.17, 0.75, x, y, z + s*0.034)); }
    }
    // Abgerundetes Rechteck in der Heckebene. platte zieht es nach hinten (-X) auf, Löcher sind echte Öffnungen.
    function rechteckForm(f, z, y, b, h, r) {
      const l = b/2, u = h/2;
      f.moveTo(z+r-l,y-u); f.lineTo(z+l-r,y-u); f.quadraticCurveTo(z+l,y-u,z+l,y+r-u); f.lineTo(z+l,y+u-r); f.quadraticCurveTo(z+l,y+u,z+l-r,y+u);
      f.lineTo(z+r-l,y+u); f.quadraticCurveTo(z-l,y+u,z-l,y+u-r); f.lineTo(z-l,y+r-u); f.quadraticCurveTo(z-l,y-u,z+r-l,y-u);
      return f;
    }
    // #501: Eine gerundete Kante fängt das Licht, dadurch wirkt das Teil als Körper.
    function platte(f, x, tiefe, mat, loecher, kante = 0) {
      for (const l of loecher || []) { f.holes.push(rechteckForm(new THREE.Path(), ...l)); }
      return mesh(new THREE.ExtrudeGeometry(f, { depth:tiefe-kante, bevelEnabled:kante > 0, bevelThickness:kante, bevelSize:kante, bevelOffset:-kante,
        bevelSegments:4, curveSegments:8 }).rotateY(-Math.PI/2), mat, "", x, 0, 0);
    }
    // #501: Rückwand und Klappe tragen gemalte Fugen und weiche Schatten. Ein Einheitsmaß entspricht der ganzen Bildkante.
    function bemalen(m, name, hoehe, malen) {
      m.name = name;
      if (!zeichnen) { return; }
      const c = document.createElement("canvas"), x = c.getContext("2d"), p = m.geometry.attributes.position, uv = [];
      c.width = c.height = 1024;
      for (let i=0; i<p.count; i++) { uv.push(p.getZ(i)+0.5, p.getY(i)+hoehe+0.45); }
      m.geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      const g = x.createLinearGradient(0,110,0,620); g.addColorStop(0,"#d5dbe0"); g.addColorStop(0.55,"#bac3cb"); g.addColorStop(1,"#8e99a4");
      x.fillStyle = g; x.fillRect(0,0,1024,1024);
      malen(x, (z, y, b, h) => [(z-b/2+0.5)*1024, (1-(y+h/2+0.45))*1024, b*1024, h*1024]);
      const t = new THREE.CanvasTexture(c); t.anisotropy = 8; if (THREE.SRGBColorSpace) { t.colorSpace = THREE.SRGBColorSpace; }
      m.material = m.material.clone(); m.material.color.set(0xffffff); m.material.map = t;
    }
    function fuge(x, r, rund) {      // dunkle Fuge mit heller Unterkante
      for (const [ton, ab] of [["rgba(255,255,255,.55)",2.5],["rgba(28,40,52,.75)",0]]) { x.strokeStyle = ton; x.lineWidth = 2.5; x.beginPath(); x.roundRect(r[0], r[1]+ab, r[2], r[3], rund); x.stroke(); }
    }
    function schatten(x, r, rund, weite) {
      x.save(); x.shadowColor = "rgba(18,28,38,.75)"; x.shadowBlur = weite; x.shadowOffsetY = weite*0.3; x.fillStyle = "#5c6872"; x.beginPath(); x.roundRect(...r, rund); x.fill(); x.restore();
    }
    const flaeche = (...m) => rechteckForm(new THREE.Shape(), ...m);
    const walze = (x, y, z, r, lang, mat) => mesh(new THREE.CylinderGeometry(r, r, lang, 18), mat, "", x, y, z);
    // #492: Rückwand mit Türöffnung und zwei Schächten für die Leuchten, dahinter ein beleuchteter Laderaum.
    const TUER = [0, 0.0825, 0.60, 0.385, 0.035], SCHACHT = [0.10, 0.068, 0.27, 0.022], wand = material(0xb4bcc2, 0.35, 0.45);
    const innen = material(0x34424f, 0.2, 0.6, { emissive: 0x1c2c3c, emissiveIntensity: 0.5 }), lampe = material(0xffffff, 0, 0.5, { emissive: 0xffdfb0, emissiveIntensity: 1.6 });
    const umriss = new THREE.Shape(Array.from({ length:96 }, (_, i) => { const p = rumpf.punkt(-0.94, i/96); return new THREE.Vector2(p[2], p[1]); }));
    bemalen(platte(umriss, -0.910, 0.035, wand, [TUER, [-0.387, ...SCHACHT], [0.387, ...SCHACHT]], 0.012), "Rueckwand", 0, (x, r) => {
      for (const s of [-1,1]) { fuge(x, r(s*0.387, 0.10, 0.10, 0.315), 14); schatten(x, r(s*0.387, ...SCHACHT.slice(0,3)), 22, 16); fuge(x, r(s*0.17, 0.307, 0.32, 0.022), 5); }
      schatten(x, r(0, 0.0825, 0.645, 0.43), 50, 26);
    });
    platte(flaeche(0, 0.0825, 0.645, 0.43, 0.05), -0.943, 0.014, naht, [TUER], 0.006);      // Türrahmen
    platte(flaeche(0, -0.215, 0.50, 0.10, 0.03), -0.900, 0.010, naht, [], 0.004);      // Lüftung im Unterboden
    for (let i=0; i<4; i++) { box(-0.914, -0.182-i*0.022, 0, 0.012, 0.008, 0.44, stahl); }
    box(-0.66, -0.115, 0, 0.52, 0.012, 0.62, naht); box(-0.66, 0.28, 0, 0.52, 0.012, 0.62, innen); box(-0.40, 0.08, 0, 0.012, 0.40, 0.62, innen);
    // #503: Laderaum als kleines Forschungsschiff. Links Labor, in der Mitte die Krankenstation, rechts Rechnerplatz, davor Kisten wie in der Halle.
    const oliv = material(0x2e3334, 0.45, 0.5), rahmen = material(0xa9c0d4, 0.45, 0.35), lichtWarm = material(0x20140a, 0, 0.5, { emissive: 0xffa84d, emissiveIntensity: 2.4 });
    const lichtKalt = material(0x0a1820, 0, 0.5, { emissive: 0x8fd8ff, emissiveIntensity: 2.4 });
    for (const s of [-1,1]) {      // Lichtleisten oben, Wandrippen, leuchtende Säulen in den hinteren Ecken
      box(-0.66, 0.270, s*0.17, 0.46, 0.008, 0.035, lampe);
      for (const x of [-0.82,-0.68,-0.54]) { box(x, 0.09, s*0.294, 0.03, 0.36, 0.014, rahmen); }
    }
    for (const s of [-1,1]) { box(-0.410, 0.09, s*0.098, 0.012, 0.35, 0.012, rahmen); }      // Holme zwischen den drei Plätzen
    // Bildschirm mit gezeichnetem Inhalt. Ohne Zeichenfläche bleibt eine leuchtende Scheibe.
    function schirm(x, y, z, b, h, malen) {
      box(x+0.007, y, z, 0.010, h+0.014, b+0.014, dunkel);
      const mat = new THREE.MeshBasicMaterial({ color:0x2a6f94, toneMapped:false });
      if (zeichnen) {
        const c = document.createElement("canvas"), k = c.getContext("2d"); c.width = 256; c.height = Math.round(256*h/b);
        k.fillStyle = "#061a28"; k.fillRect(0,0,c.width,c.height); malen(k, c.width, c.height);
        mat.map = new THREE.CanvasTexture(c); mat.color.set(0xffffff); if (THREE.SRGBColorSpace) { mat.map.colorSpace = THREE.SRGBColorSpace; }
      }
      mesh(new THREE.PlaneGeometry(b,h).rotateY(-Math.PI/2), mat, "Anzeige", x, y, z);
    }
    function kurve(k, b, h, ton, hoehe, takt) {
      k.strokeStyle = ton; k.lineWidth = 7; k.beginPath();
      for (let i=0; i<=40; i++) { k.lineTo(b*(0.08+0.84*i/40), h*hoehe - h*0.17*Math.sin(i*takt)*Math.cos(i*0.21)); }
      k.stroke();
    }
    // #508: Krankenstation in der Mitte: Liege aus einem Guss auf schmalem Sockel, Scannerring unter der Decke, breite Wandanzeige mit Körperscan.
    const schale = material(0xcfd8de, 0.25, 0.3), polster = material(0x0d1219, 0, 0.9), dunkelglas = material(0x05090e, 0.2, 0.12), wandDunkel = material(0x141b24, 0.1, 0.8);
    const glimm = f => new THREE.MeshBasicMaterial({ color:f, toneMapped:false }), eis = glimm(0x4fc3ff), bernstein = glimm(0xff9a3c);
    box(-0.412, 0.085, 0, 0.012, 0.380, 0.184, wandDunkel);
    function laengs(punkte, breite, mat, fase, z) {      // Seitenriss in x/y, quer über die Breite gezogen
      const form = new THREE.Shape(); form.moveTo(...punkte[0]); form.splineThru(punkte.slice(1).map(p => new THREE.Vector2(...p))); form.closePath();
      return mesh(new THREE.ExtrudeGeometry(form, { depth:breite-2*fase, bevelEnabled:true, bevelThickness:fase, bevelSize:fase, bevelSegments:2, curveSegments:5 }).translate(0,0,(z || 0)-breite/2+fase), mat);
    }
    // #511: verstellbare Liege. Jeder Teil hängt an seinem Gelenk, liegeStellen dreht sie von flach nach aufgerichtet.
    function gelenkteil(name, eltern, x, y, bauen) {
      const g = new THREE.Group(), davor = ziel; g.name = name; g.position.set(x, y, 0); eltern.add(g); ziel = g; bauen(g); buendeln(); ziel = davor; return g;
    }
    const graphit = material(0x1b232d, 0.55, 0.28), schein = new THREE.MeshBasicMaterial({ color:0x4fc3ff, transparent:true, opacity:0.13, side:THREE.DoubleSide, depthWrite:false, toneMapped:false });
    // Teil der Liege: dünne helle Schale, dunkles Polster fast bündig, Lichtlinie an beiden Kanten, leuchtende Fuge zum nächsten Teil.
    function segment(x0, x1, breite, kontur) {
      const v = Math.sign(x1-x0), l = Math.abs(x1-x0), an = punkte => (v > 0 ? punkte : punkte.slice()).map(([u,y]) => [x0+v*u*l, y]);
      laengs(an([[0.03,-0.004],[0.05,-0.012],[0.5,-0.016],[0.94,-0.011],[0.98,-0.004]]), breite, schale, 0.003);
      laengs(an([[0.03,-0.004],...kontur,[0.97,-0.004]]), breite-0.022, polster, 0.002);
      for (const s of [-1,1]) {
        laengs(an([[0.06,-0.005],[0.20,0.008],[0.80,0.008],[0.94,-0.005]]), 0.009, graphit, 0.002, s*(breite/2-0.0045));      // hochgezogene Flanke
        box(x0+v*l*0.5, 0.0118, s*(breite/2-0.0045), l*0.62, 0.0018, 0.0030, eis);
      }
      box(x0, -0.007, 0, 0.004, 0.006, breite-0.020, eis);
    }
    const teller = (r, h, x, y, mat) => walze(x, y, 0, r, h, mat);
    teller(0.060, 0.008, -0.552, -0.101, graphit); teller(0.050, 0.003, -0.552, -0.0955, eis); teller(0.046, 0.006, -0.552, -0.092, graphit); teller(0.019, 0.040, -0.552, -0.074, graphit);
    gelenkteil("Liege", gruppe, -0.526, -0.030, liege => {
      teller(0.013, 0.046, -0.026, -0.036, stahl); teller(0.021, 0.004, -0.026, -0.026, eis); teller(0.028, 0.008, -0.026, -0.020, graphit);      // Hubsäule
      segment(-0.004, -0.064, 0.132, [[0.12,0.004],[0.5,0.000],[0.88,0.004]]);
      for (const s of [-1,1]) {      // schwebende Bedienflächen aus Glas statt Armlehnen
        const glasflaeche = laengs([[-0.072,0.026],[-0.060,0.031],[-0.020,0.030],[0.004,0.034],[0.006,0.030],[-0.020,0.026]], 0.022, dunkelglas, 0.0015, s*0.080); glasflaeche.name = "Bedienflaeche";
        laengs([[-0.034,-0.010],[-0.040,0.008],[-0.030,0.028],[-0.022,0.028],[-0.028,0.008],[-0.018,-0.010]], 0.005, graphit, 0.001, s*0.0725);
        [eis, bernstein, eis, eis].forEach((mat, i) => box(-0.058+i*0.013, 0.0338, s*0.080, 0.009, 0.0012, i%2 ? 0.008 : 0.014, mat));
        box(-0.0755, 0.0285, s*0.080, 0.0015, 0.0025, 0.018, s > 0 ? bernstein : eis);
      }
      box(-0.030, -0.020, 0, 0.014, 0.006, 0.196, graphit);
      for (const s of [-1,1]) { box(-0.074, -0.016, s*0.098, 0.128, 0.006, 0.008, graphit); box(-0.074, -0.016, s*0.1025, 0.120, 0.002, 0.0015, eis); }      // Schienen für den Scanbogen
      gelenkteil("Lehne", liege, 0, 0, lehne => {
        segment(0.004, 0.072, 0.132, [[0.10,0.005],[0.32,0.009],[0.62,0.004],[0.90,0.006]]);      // Lendenwölbung
        gelenkteil("Kopfstuetze", lehne, 0.076, 0, () => { segment(0.002, 0.030, 0.092, [[0.15,0.009],[0.5,0.004],[0.85,0.009]]); });
      });
      gelenkteil("Beinteil", liege, -0.068, 0, () => {
        segment(-0.004, -0.088, 0.124, [[0.12,0.006],[0.45,0.002],[0.90,0.003]]); box(-0.0925, -0.007, 0, 0.0015, 0.004, 0.090, eis);
      });
      gelenkteil("Scanbogen", liege, -0.120, -0.006, () => {
        const bogen = (r, d, mat) => mesh(new THREE.TorusGeometry(r, d, 8, 40, Math.PI).rotateY(Math.PI/2), mat);
        bogen(0.098, 0.0042, graphit); bogen(0.0935, 0.0016, eis); mesh(new THREE.CircleGeometry(0.092, 32, 0, Math.PI).rotateY(Math.PI/2), schein, "Scanfeld");
        for (const s of [-1,1]) { box(0, -0.004, s*0.098, 0.020, 0.010, 0.012, graphit); box(0, -0.004, s*0.1045, 0.012, 0.003, 0.002, bernstein); }
      });
    });
    const scannerRing = (r, d, y, mat) => mesh(new THREE.TorusGeometry(r, d, 10, 40).rotateX(Math.PI/2).scale(1.25,1,1), mat, "Scannerring", -0.545, y, 0);
    scannerRing(0.074, 0.010, 0.236, dunkel); scannerRing(0.074, 0.004, 0.226, eis); walze(-0.545, 0.258, 0, 0.012, 0.040, dunkel); box(-0.545, 0.240, 0, 0.016, 0.008, 0.140, dunkel);
    box(-0.424, 0.118, 0, 0.008, 0.170, 0.186, dunkelglas); for (const y of [0.030, 0.206]) { box(-0.430, y, 0, 0.006, 0.004, 0.170, bernstein); }
    schirm(-0.432, 0.118, 0, 0.170, 0.150, (k,b,h) => {
      k.fillStyle = "#03080e"; k.fillRect(0,0,b,h);
      const feld = (x,y,w,o,ton) => { k.fillStyle = ton; k.beginPath(); if (k.roundRect) { k.roundRect(b*x,h*y,b*w,h*o,h*0.02); } else { k.rect(b*x,h*y,b*w,h*o); } k.fill(); };
      ["#e8965a","#7f9fe0","#b9a2e6","#e8965a"].forEach((ton,i) => { feld(0.03,0.05+i*0.235,0.10,0.20,ton); });
      const x = b*0.42, mitte = k.createRadialGradient(x,h*0.5,h*0.05,x,h*0.5,h*0.5);
      mitte.addColorStop(0,"rgba(60,150,220,.45)"); mitte.addColorStop(1,"rgba(60,150,220,0)"); k.fillStyle = mitte; k.fillRect(b*0.14,0,b*0.55,h);
      const halb = [[0.026,0.235],[0.030,0.265],[0.090,0.295],[0.108,0.34],[0.118,0.45],[0.128,0.565],[0.112,0.565],[0.092,0.45],[0.080,0.375],[0.066,0.47],[0.074,0.55],[0.068,0.72],[0.052,0.93],[0.026,0.93],[0.024,0.74],[0.008,0.58]];
      k.beginPath();      // Körperscan: Umriss aus einer Hälfte, die andere gespiegelt
      halb.forEach(([dx,y]) => k.lineTo(x+b*dx,h*y)); halb.slice().reverse().forEach(([dx,y]) => k.lineTo(x-b*dx,h*y)); k.closePath();
      k.moveTo(x+b*0.036,h*0.165); k.ellipse(x,h*0.165,b*0.036,h*0.060,0,0,7);
      k.fillStyle = "rgba(88,214,240,.34)"; k.fill(); k.strokeStyle = "#7be4fa"; k.lineWidth = 2.5; k.lineJoin = "round"; k.stroke();
      k.strokeStyle = "rgba(140,190,255,.55)"; k.lineWidth = 1.5; for (const y of [0.30,0.44,0.58,0.72,0.86]) { k.beginPath(); k.ellipse(x,h*y,b*0.17,h*0.028,0,0,7); k.stroke(); }
      k.fillStyle = "#ffd08a"; k.beginPath(); k.arc(x+b*0.016,h*0.35,b*0.014,0,7); k.fill();
      k.strokeStyle = "#ff9a3c"; k.lineWidth = 3.5; k.beginPath(); k.ellipse(x,h*0.44,b*0.20,h*0.034,0,0,7); k.stroke();
      for (let i=0; i<7; i++) { feld(0.70,0.06+i*0.13,0.10+0.16*Math.abs(Math.sin(i*1.7+0.6)),0.07,["#58d6f0","#7f9fe0","#e8965a"][i%3]); }
    });
    // #515: Labor und Rechnerplatz im selben Stil: schwebende dunkle Pulte mit Glasfläche und Lichtkante, Wände abgedunkelt.
    const probe = [0x2fe0c4, 0xa77bff, 0xff9a3c].map(glimm), klar = new THREE.MeshBasicMaterial({ color:0x6fe9ff, transparent:true, opacity:0.20, depthWrite:false, toneMapped:false });
    const kugel = (x, y, z, r, mat, name) => mesh(new THREE.SphereGeometry(r, name ? 20 : 8, name ? 14 : 6), mat, name, x, y, z);
    for (const s of [-1,1]) {
      box(-0.412, 0.085, s*0.198, 0.012, 0.380, 0.186, wandDunkel); box(-0.66, 0.08, s*0.299, 0.50, 0.39, 0.003, wandDunkel); box(-0.420, 0.085, s*0.291, 0.010, 0.34, 0.004, eis);
      laengs([[-0.550,-0.002],[-0.538,0.009],[-0.480,0.011],[-0.416,0.011],[-0.416,-0.006],[-0.490,-0.013]], 0.180, graphit, 0.003, s*0.198);
      box(-0.448, -0.056, s*0.198, 0.060, 0.092, 0.150, wandDunkel); box(-0.480, -0.056, s*0.198, 0.003, 0.070, 0.004, eis);
      box(-0.5545, -0.002, s*0.198, 0.0015, 0.003, 0.168, eis); box(-0.420, 0.040, s*0.198, 0.004, 0.003, 0.165, bernstein);
    }
    // Labor: Probenkammer mit Doppelstrang, leuchtende Proben, Analysering am Schwenkarm, Molekülanzeige.
    box(-0.490, 0.0150, -0.198, 0.080, 0.002, 0.150, dunkelglas);
    walze(-0.482, 0.022, -0.252, 0.027, 0.012, graphit); walze(-0.482, 0.029, -0.252, 0.0235, 0.002, eis); walze(-0.482, 0.110, -0.252, 0.026, 0.010, graphit);
    walze(-0.482, 0.067, -0.252, 0.021, 0.076, klar).name = "Probenkammer";
    for (let i=0; i<11; i++) { for (const k of [0,1]) { const w = i*0.62 + k*Math.PI; kugel(-0.482+0.010*Math.cos(w), 0.036+i*0.0062, -0.252+0.010*Math.sin(w), 0.0030, probe[k]); } }
    box(-0.505, 0.019, -0.192, 0.026, 0.008, 0.062, graphit); probe.forEach((mat, i) => { walze(-0.505, 0.032, -0.210+i*0.018, 0.0052, 0.022, mat); });
    walze(-0.450, 0.050, -0.136, 0.0045, 0.072, stahl); box(-0.474, 0.084, -0.136, 0.054, 0.006, 0.008, graphit);
    for (const [r, d, y, mat] of [[0.020,0.0042,0.080,graphit],[0.0172,0.0014,0.0765,eis]]) { mesh(new THREE.TorusGeometry(r, d, 8, 28).rotateX(Math.PI/2), mat, "", -0.500, y, -0.136); }
    walze(-0.500, 0.017, -0.136, 0.017, 0.003, eis); walze(-0.500, 0.0185, -0.136, 0.014, 0.003, graphit); kugel(-0.500, 0.034, -0.136, 0.0065, probe[1]);
    const feldMalen = (k, b, h, x, y, w, o, ton) => { k.fillStyle = ton; k.beginPath(); if (k.roundRect) { k.roundRect(b*x,h*y,b*w,h*o,h*0.02); } else { k.rect(b*x,h*y,b*w,h*o); } k.fill(); };
    const toene = ["#e8965a","#7f9fe0","#b9a2e6","#58d6f0"];
    schirm(-0.432, 0.142, -0.198, 0.160, 0.135, (k,b,h) => {
      k.fillStyle = "#03080e"; k.fillRect(0,0,b,h); [0,1,2].forEach(i => { feldMalen(k,b,h,0.03,0.05+i*0.31,0.09,0.28,toene[(i+1)%4]); });
      const s = b*0.075, m = []; for (const [q,r] of [[0,0],[1,0],[0,1],[-1,1],[-1,0],[0,-1],[1,-1]]) { m.push([b*0.42+s*1.73*(q+r/2), h*0.36+s*1.5*r]); }
      k.lineWidth = 3; m.forEach(([x,y], n) => { k.strokeStyle = n ? "rgba(88,214,240,.75)" : "#ffb45c"; k.beginPath(); for (let i=0; i<=6; i++) { const w = Math.PI/6+i*Math.PI/3; k.lineTo(x+s*Math.cos(w), y+s*Math.sin(w)); } k.stroke();
        for (let i=0; i<6; i++) { const w = Math.PI/6+i*Math.PI/3; k.fillStyle = (i+n)%3 ? "#7be4fa" : "#c5a8ff"; k.beginPath(); k.arc(x+s*Math.cos(w), y+s*Math.sin(w), b*0.011, 0, 7); k.fill(); } });
      for (let i=0; i<6; i++) { feldMalen(k,b,h,0.74,0.06+i*0.10,0.08+0.14*Math.abs(Math.sin(i*2.1+0.8)),0.055,toene[(i+3)%4]); }
      k.strokeStyle = "#46e6d2"; k.lineWidth = 4; k.beginPath(); for (let i=0; i<=50; i++) { k.lineTo(b*(0.17+0.78*i/50), h*0.85 - h*0.07*Math.sin(i*0.5)*Math.cos(i*0.17)); } k.stroke();
    });
    // Rechnerplatz: Sternkarte, geneigte Bedienfläche mit Farbfeldern, Hologramm, Sitz in der Form der Liege.
    const pult = box(-0.508, 0.025, 0.182, 0.072, 0.004, 0.130, dunkelglas); pult.rotation.z = 0.32;
    for (let r=0; r<3; r++) { for (let i=0; i<6; i++) { const f = box(-0.532+r*0.022, 0.0195+r*0.0073, 0.130+i*0.0205, 0.015, 0.0015, i%3 ? 0.014 : 0.017, [eis, probe[1], bernstein][(i+r*2)%3]); f.rotation.z = 0.32; } }
    schirm(-0.432, 0.142, 0.198, 0.160, 0.135, (k,b,h) => {
      k.fillStyle = "#03080e"; k.fillRect(0,0,b,h);
      const v = k.createRadialGradient(b*0.42,h*0.46,0,b*0.42,h*0.46,h*0.5); v.addColorStop(0,"rgba(120,90,220,.55)"); v.addColorStop(0.5,"rgba(40,90,190,.28)"); v.addColorStop(1,"rgba(0,0,0,0)"); k.fillStyle = v; k.fillRect(0,0,b,h);
      for (let i=0; i<70; i++) { k.fillStyle = i%7 ? "rgba(200,225,255,.8)" : "#ffd08a"; const g = i%7 ? 1.6 : 3; k.fillRect(b*(0.05+0.72*((i*0.618)%1)), h*(0.05+0.80*((i*0.377)%1)), g, g); }
      k.lineWidth = 2.5; [[0.10,0.05],[0.19,0.10],[0.28,0.15]].forEach(([x,y], i) => { k.strokeStyle = ["#7be4fa","#7f9fe0","#b9a2e6"][i]; k.beginPath(); k.ellipse(b*0.42,h*0.46,b*x,h*y*1.5,-0.25,0,7); k.stroke(); });
      k.fillStyle = "#ffe2a8"; k.beginPath(); k.arc(b*0.42,h*0.46,b*0.028,0,7); k.fill(); k.fillStyle = "#58d6f0"; k.beginPath(); k.arc(b*0.60,h*0.36,b*0.018,0,7); k.fill();
      k.strokeStyle = "#ff9a3c"; k.lineWidth = 3; k.beginPath(); k.moveTo(b*0.12,h*0.80); k.quadraticCurveTo(b*0.28,h*0.62,b*0.60,h*0.36); k.stroke(); k.strokeRect(b*0.565,h*0.31,b*0.07,h*0.10);
      for (let i=0; i<7; i++) { feldMalen(k,b,h,0.82,0.05+i*0.13,0.14,0.105,toene[(i*3)%4]); } feldMalen(k,b,h,0.04,0.91,0.50,0.045,"#7f9fe0"); feldMalen(k,b,h,0.56,0.91,0.22,0.045,"#e8965a");
    });
    walze(-0.478, 0.019, 0.266, 0.019, 0.006, graphit); walze(-0.478, 0.0225, 0.266, 0.015, 0.002, eis); kugel(-0.478, 0.060, 0.266, 0.020, klar, "Hologramm"); kugel(-0.478, 0.060, 0.266, 0.008, probe[2]);
    for (const n of [0.35, -0.6]) { mesh(new THREE.TorusGeometry(0.0235, 0.0009, 5, 30).rotateX(Math.PI/2+n), eis, "", -0.478, 0.060, 0.266); }
    laengs([[-0.606,-0.034],[-0.619,0.000],[-0.614,0.040],[-0.622,0.074],[-0.630,0.072],[-0.624,0.038],[-0.630,-0.002],[-0.615,-0.042]], 0.080, schale, 0.003, 0.190);
    laengs([[-0.6165,-0.022],[-0.6275,0.000],[-0.6225,0.038],[-0.6285,0.060],[-0.6335,0.058],[-0.6285,0.036],[-0.6345,-0.002],[-0.6245,-0.024]], 0.056, graphit, 0.002, 0.190);
    for (const s of [-1,1]) { box(-0.6305, 0.020, 0.190+s*0.033, 0.002, 0.056, 0.002, eis); }
    laengs([[-0.614,-0.040],[-0.570,-0.034],[-0.538,-0.040],[-0.550,-0.050],[-0.608,-0.052]], 0.080, polster, 0.003, 0.190);
    walze(-0.580, -0.076, 0.190, 0.009, 0.050, stahl); walze(-0.580, -0.101, 0.190, 0.034, 0.007, graphit); walze(-0.580, -0.0965, 0.190, 0.026, 0.002, eis);
    // Kiste wie im Hangarbild: dunkler Korpus mit schrägen Oberkanten, helle Rahmen an beiden Enden, warme Lichtlinie, Füße.
    function kiste(x, z, lang, b, h) {
      const u = -0.099, f = 0.024, quer = (m, r) => { const l = b/2-r, o = u+h-r; return new THREE.Shape([[z-l,u+r],[z+l,u+r],[z+l,o-f],[z+l-f,o],[z-l+f,o],[z-l,o-f]].map(p => new THREE.Vector2(...p))); };
      platte(quer(0, 0.004), x, lang, oliv, [], 0.003); platte(quer(0, 0), x-0.012, 0.030, rahmen, [], 0.004); platte(quer(0, 0), x-lang+0.036, 0.030, rahmen, [], 0.004);
      platte(quer(0, 0.018), x-lang+0.002, 0.007, oliv, [], 0.002); box(x-lang-0.007, u+h*0.52, z, 0.006, 0.010, b*0.36, dunkel); box(x-lang-0.007, u+h*0.76, z+b*0.24, 0.005, 0.008, 0.014, lichtWarm);
      box(x-lang/2, u+h-0.001, z, lang-0.09, 0.006, 0.010, lichtWarm);
      for (const s of [-1,1]) { for (const q of [0.03, lang-0.03]) { box(x-q, u-0.004, z+s*(b/2-0.018), 0.028, 0.012, 0.022, stahl); } }
    }
    kiste(-0.640, -0.222, 0.20, 0.135, 0.092); kiste(-0.640, 0.224, 0.20, 0.135, 0.092);
    for (const s of [-1,1]) {
      box(-0.66, 0.08, s*0.306, 0.52, 0.40, 0.012, innen);
      box(-0.908, 0.10, s*0.387, 0.01, 0.29, 0.08, dunkel);      // Schachtboden
      walze(-0.920, 0.185, s*0.387, 0.018, 0.06, signalRot); walze(-0.920, 0.055, s*0.387, 0.013, 0.13, plasma);
      for (const y of [0.225, 0.137, -0.022]) { walze(-0.920, y, s*0.387, 0.021, 0.012, stahl); }
    }
    // Heckklappe: eigenes Teil, dreht um die Scharniere an der Unterkante und wird zur Rampe.
    const klappe = new THREE.Group(); klappe.name = "Klappe"; klappe.position.set(-0.932, -0.105, 0); gruppe.add(klappe); ziel = klappe;
    bemalen(platte(flaeche(0, 0.188, 0.584, 0.366, 0.03), 0.013, 0.026, tuer, [[0, 0.285, 0.43, 0.085, 0.025], [0, 0.045, 0.16, 0.026, 0.010]], 0.007), "Tuerblatt", -0.105, (x, r) => {
      schatten(x, r(0, 0.18, 0.43, 0.085), 25, 18); schatten(x, r(0, 0.045, 0.42, 0.105), 18, 14); schatten(x, r(0, -0.06, 0.16, 0.026), 10, 10);
      for (const s of [-1,1]) { fuge(x, r(s*0.252, 0.083, 0.035, 0.30), 10); }
    });
    platte(flaeche(0, 0.15, 0.42, 0.105, 0.018), -0.010, 0.012, tuer, [], 0.006);      // erhabenes Feld mit der Kennung
    box(0.004, 0.285, 0, 0.006, 0.10, 0.45, glas); box(0.006, 0.045, 0, 0.006, 0.04, 0.18, dunkel); box(-0.004, 0.045, 0, 0.008, 0.008, 0.13, stahl);
    box(0.016, 0.188, 0, 0.006, 0.374, 0.598, naht);      // Dichtung bis an den Türrahmen
    for (let i=0; i<9; i++) { if (i < 6 || i > 7) { box(0.021, 0.035+i*0.038, 0, 0.008, 0.010, 0.46, stahl); } }      // Trittleisten der Rampe
    for (const s of [-1,1]) {
      box(0.021, 0.188, s*0.268, 0.008, 0.35, 0.014, warn);
    }
    for (const z of [-0.2,0,0.2]) { walze(0, 0, z, 0.014, 0.10, stahl).rotation.x = Math.PI/2; }
    if (zeichnen) {
      const c = document.createElement("canvas"), x = c.getContext("2d");
      c.width = 512; c.height = 128; x.font = "700 92px Bahnschrift, Arial"; x.textAlign = "center"; x.textBaseline = "middle";
      x.fillStyle = "#26333f"; x.fillText("OD-07", 256, 68);
      mesh(new THREE.PlaneGeometry(0.252,0.063).rotateY(-Math.PI/2), new THREE.MeshBasicMaterial({ map:new THREE.CanvasTexture(c),
        transparent:true, depthWrite:false }), "Schrift", -0.0235, 0.15, 0);
    }
    buendeln();
    // #513: Zweites Rampenstück, steckt geschlossen im Türblatt und fährt bis auf den Hallenboden aus.
    const auszug = new THREE.Group(); auszug.name = "Auszug"; klappe.add(auszug); ziel = auszug;
    box(0.010, 0.190, 0, 0.005, 0.340, 0.500, tuer);
    for (let i=0; i<9; i++) { box(0.0125, 0.048+i*0.034, 0, 0.004, 0.010, 0.42, stahl); }
    for (const s of [-1,1]) { box(0.0125, 0.190, s*0.240, 0.003, 0.336, 0.012, warn); }
    box(0.010, 0.359, 0, 0.007, 0.010, 0.500, stahl); buendeln(); ziel = gruppe;
    if (zeichnen) {      // Schatten unter der Rampe, liegt auf dem Hallenboden
      const c = document.createElement("canvas"), x = c.getContext("2d"), v = x.createRadialGradient(64,64,0,64,64,64); c.width = c.height = 128;
      v.addColorStop(0,"rgba(0,5,12,.85)"); v.addColorStop(0.6,"rgba(0,5,12,.5)"); v.addColorStop(1,"rgba(0,5,12,0)"); x.fillStyle = v; x.fillRect(0,0,128,128);
      mesh(new THREE.PlaneGeometry(1.0,0.86).rotateX(-Math.PI/2), new THREE.MeshBasicMaterial({ map:new THREE.CanvasTexture(c), transparent:true, depthWrite:false, toneMapped:false }), "Rampenschatten", -1.22, 0, 0).visible = false;
    }
    for (const s of [-1,1]) { mesh(new THREE.CylinderGeometry(0.007,0.007,1,10), stahl, "Stange", 0, 0, s*0.283); }
    klappeStellen(THREE, gruppe, 0);
    for (let i=0; i<8; i++) { box(-0.66+i*0.07, 0.391, 0, 0.035, 0.012, 0.44, stahl); }
    mesh(new THREE.CylinderGeometry(0.004,0.006,0.16,8), stahl, "", -0.05, 0.44, 0.2);
    mesh(new THREE.SphereGeometry(0.05,20,10,0,7,0,1.57), stahl, "", 0.02, 0.355, -0.18);
    for (const s of [-1,1]) {
      const w = a => s > 0 ? a : 1-a, z = s*DUESE_Z;
      fleck(rumpf, 0.86, 0.91, w(0.17), w(0.215), 0.006, warm);
      positionslicht(s);
      ring(-0.996, DUESE_Y, z, DUESE_R*0.68, DUESE_R*0.035, dunkel); ring(-0.996, DUESE_Y, z, DUESE_R*0.42, DUESE_R*0.035, dunkel);
      scheibe(-1.002, DUESE_Y, z, 0, DUESE_R*0.17, stahl);
      for (const q of [-1,1]) { box(-0.996, DUESE_Y, z, 0.010, DUESE_R*1.9, DUESE_R*0.05, dunkel).rotation.x = q*0.78; }
      for (let i=0; i<6; i++) { box(-0.62+i*0.05, 0.10, s*0.487, 0.028, 0.10, 0.006, naht); }      // Kühlrippen, keine Tür
      fleck(rumpf, -0.88, 0.62, w(0.262), w(0.274), 0.002, rot); fleck(rumpf, -0.88, 0.62, w(0.279), w(0.283), 0.002, rot);
    }
    if (zeichnen) {
      lackieren(lack, 1024, 11, "#d9dcdb", "#b4bec6", [0,0.09,0.24,0.40,0.545,0.70,0.85,1],
        [0,0.065,0.145,0.185,0.25,0.315,0.355,0.435,0.5,0.565,0.645,0.685,0.75,0.815,0.855,0.935,1]);
      lackieren(gondelLack, 512, 23, "#c3cad0", "#9aa6b0", [0,0.12,0.36,0.6,0.8,1], [0,0.11,0.17,0.33,0.39,0.5,0.61,0.67,0.83,0.89,1]);
    }
    buendeln();
    return gruppe;

    // Lack mit Platten, Fugen, Nieten und Einsatzspuren. #501: Helle Kanten ersetzen das Relief; es wurde auf dem Tablet zu dunklen Zacken.
    function lackieren(mat, n, saat, grund, zweit, quer, laengs) {
      let r; const wuerfel = () => { r = r * 16807 % 2147483647; return r / 2147483647; };
      {
        const c = document.createElement("canvas"), x = c.getContext("2d");
        c.width = c.height = n; r = saat;
        x.scale(n/2048, n/2048); x.fillStyle = grund; x.fillRect(0,0,2048,2048);
        for (let i=0; i<quer.length-1; i++) {
          for (let j=0; j<laengs.length-1; j++) {
            const teilen = wuerfel() < 0.45, mitte = quer[i]+(quer[i+1]-quer[i])*(0.35+0.3*wuerfel());
            for (const [a,b] of teilen ? [[quer[i],mitte],[mitte,quer[i+1]]] : [[quer[i],quer[i+1]]]) {
              const z = wuerfel(), l = a*2048, o = (1-laengs[j+1])*2048, w = (b-a)*2048, h = (laengs[j+1]-laengs[j])*2048;
              x.fillStyle = z > 0.86 ? zweit : (z > 0.5 ? "rgba(255,255,255," : "rgba(20,34,48,") + (0.1*Math.abs(z-0.5)).toFixed(3)+")"; x.fillRect(l,o,w,h);
              x.lineWidth = 4; x.strokeStyle = "rgba(255,255,255,.6)"; x.strokeRect(l+4,o+4,w-8,h-8); x.strokeStyle = "rgba(28,40,52,.7)"; x.strokeRect(l,o,w,h);
              x.fillStyle = "rgba(40,54,68,.4)";
              if (z > 0.35) { for (let k=0; k<=5; k++) { x.fillRect(l+10+(w-24)*k/5,o+9,5,5); x.fillRect(l+10+(w-24)*k/5,o+h-14,5,5); } }
              if (z < 0.2) { for (let k=0; k<5; k++) { x.fillRect(l+w*0.3,o+h*0.3+k*9,w*0.4,4); } }
            }
          }
        }
        for (let k=0; k<220; k++) {      // Schlieren nach hinten, dichter am Heck
          const l = Math.pow(wuerfel(),1.7)*2048, o = wuerfel()*2048, w = 30+wuerfel()*180, g = x.createLinearGradient(l,0,l-w,0);
          g.addColorStop(0,"rgba(52,44,38,"+(0.05+0.12*wuerfel()).toFixed(3)+")"); g.addColorStop(1,"rgba(52,44,38,0)");
          x.fillStyle = g; x.fillRect(l-w,o,w,2+wuerfel()*5);
        }
        const t = new THREE.CanvasTexture(c); t.anisotropy = 8;
        if (THREE.SRGBColorSpace) { t.colorSpace = THREE.SRGBColorSpace; }
        mat.color.set(0xffffff); mat.map = t;
      }
    }
    // Nur unbenannte Teile: pro Material ein Zeichenauftrag.
    function buendeln() {
      const pakete = new Map();
      for (const m of ziel.children) { if (!m.name) { pakete.set(m.material, (pakete.get(m.material) || []).concat(m)); } }
      for (const [mat, teile] of pakete) {
        const pos = [], nor = [], v = new THREE.Vector3(), nm = new THREE.Matrix3();
        for (const teil of teile) {
          teil.updateMatrix(); nm.getNormalMatrix(teil.matrix);
          const g = teil.geometry, folge = g.index ? g.index.array : Array.from({ length:g.attributes.position.count }, (_, i) => i);
          for (const i of folge) {
            v.fromBufferAttribute(g.attributes.position,i).applyMatrix4(teil.matrix); pos.push(v.x,v.y,v.z);
            v.fromBufferAttribute(g.attributes.normal,i).applyMatrix3(nm).normalize(); nor.push(v.x,v.y,v.z);
          }
          ziel.remove(teil); g.dispose();
        }
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.Float32BufferAttribute(pos,3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor,3));
        mesh(g, mat, "Details");
      }
    }
  }
  // #513: Hallenboden in Modelleinheiten unter der Modellmitte, passend zu hangarPlatz. Zum Laden senkt sich das Shuttle ab.
  var HALLENBODEN = -0.458, SENKUNG = -0.09, AUSZUG = 0.29;
  // #492: auf = 0 geschlossen, 1 als Rampe unten. Die beiden Stangen halten die Klappe am Türrahmen.
  // #513: hoehe = Wippen des schwebenden Shuttles. Die Rampenkante bleibt auf dem Boden, nur der Winkel am Scharnier gleicht aus.
  function klappeStellen(THREE, modell, auf, hoehe) {
    var klappe = modell.getObjectByName("Klappe");
    if (!klappe) { return; }
    modell.position.y = SENKUNG * auf + (hoehe || 0);
    var vor = 0.364 + AUSZUG, unten = 0.0065, tief = HALLENBODEN - modell.position.y - klappe.position.y;      // Kante: vor in der Länge, unten in der Dicke
    klappe.rotation.z = (Math.atan2(unten, vor) + Math.acos(Math.max(-1, tief / Math.hypot(unten, vor)))) * Math.min(1, auf / 0.7);
    var raus = Math.max(0, Math.min(1, (auf - 0.45) / 0.55)), schatten = modell.getObjectByName("Rampenschatten");
    modell.getObjectByName("Auszug").position.y = AUSZUG * raus * raus * (3 - 2*raus);
    if (schatten) { schatten.visible = auf > 0.4; schatten.position.y = HALLENBODEN - modell.position.y + 0.002; schatten.material.opacity = Math.max(0, (auf - 0.4) / 0.6); }
    klappe.updateMatrix();
    liegeStellen(modell, Math.max(0, Math.min(1, (auf-0.35)/0.65)));
    modell.children.forEach(function (m) {
      if (m.name !== "Stange") { return; }
      var oben = new THREE.Vector3(-0.90, 0.20, m.position.z), weg = new THREE.Vector3(0.02, 0.23, m.position.z).applyMatrix4(klappe.matrix).sub(oben);
      m.scale.y = weg.length();
      m.position.copy(oben).addScaledVector(weg, 0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0), weg.normalize());
    });
  }
  // #511: hoch = 0 flach, 1 aufgerichtet: Lehne hoch, Kopfstütze gegengeneigt, Beine tiefer, Säule ausgefahren, Scanbogen über dem Körper.
  function liegeStellen(modell, hoch) {
    var u = hoch*hoch*(3-2*hoch), liege = modell.getObjectByName("Liege");
    if (!liege) { return; }
    liege.position.y = -0.030 + 0.016*u;
    [["Lehne",0.92],["Kopfstuetze",-0.38],["Beinteil",0.42]].forEach(function (t) { modell.getObjectByName(t[0]).rotation.z = t[1]*u; });
    modell.getObjectByName("Scanbogen").position.x = -0.120 + 0.092*u;
  }
  var DUESE_Y = -0.185, DUESE_Z = 0.66, DUESE_R = 0.10;      // Düsenachsen beider Detailstufen

  function lichtSetzen(mat, ton) {
    mat.color.set("#10161c"); mat.emissive.set(ton || "#000000"); mat.emissiveIntensity = ton ? 1 : 0;
  }
  // Eigene Kamera für die Halle. Ruhende Ansichten nur einmal pro Seite rendern.
  var hangarModell = null;
  function duesenPositionen(kamera, breite) {
    return [-DUESE_Z, DUESE_Z].map(function(z) {
      var ndc = new THREE.Vector3(-1, DUESE_Y, z).project(kamera);
      return {x:ndc.x * breite * 0.525, y:-ndc.y * breite * 0.2953};
    });
  }
  // Leuchtflächen der Halle spiegeln sich im Lack. Einmal berechnet; ohne sie bleibt es bei den Strahlern.
  function hallenSpiegelung(renderer) {
    try {
      var halle = new THREE.Scene(); halle.background = new THREE.Color(0x2b2622);
      [[0,6,0,8,0.2,8,0xffe2bd,5],[6,2,4,0.3,5,5,0xa9d2ff,3.5],[-7,2,-3,0.3,4,6,0xffc58c,3],[0,-5,0,12,0.2,12,0x30241c,1]].forEach(function (f) {
        var m = new THREE.Mesh(new THREE.BoxGeometry(f[3],f[4],f[5]), new THREE.MeshBasicMaterial({color:new THREE.Color(f[6]).multiplyScalar(f[7])}));
        m.position.set(f[0],f[1],f[2]); halle.add(m);
      });
      return new THREE.PMREMGenerator(renderer).fromScene(halle,0.03).texture;
    } catch (e) { return null; }
  }
  function hangarHolen() {
    if (!szene3d || hangarModell === false) { return null; }
    if (!hangarModell) {
      var renderer;
      try {
        renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
      } catch (e) { hangarModell = false; return null; }
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 0.62;
      renderer.setSize(1024, 576, false);
      var halle = new THREE.Scene(), kamera = new THREE.OrthographicCamera(-1.05,1.05,0.591,-0.591,0.1,20);
      halle.add(shuttleModell(THREE,true));
      halle.environment = hallenSpiegelung(renderer);
      halle.add(new THREE.HemisphereLight(0xdfeeff,0x3a2c22,0.5));
      function strahler(f, staerke, x, y, z) {
        var l = new THREE.DirectionalLight(f,staerke);
        l.position.set(x,y,z); halle.add(l);
      }
      strahler(0xffe6c8,2.4,-3,5,-2);
      strahler(0xb9dcff,1.6,4,3,3);
      strahler(0xffb07a,0.7,-4,0.5,3);
      hangarModell = {renderer:renderer, halle:halle, kamera:kamera, park:{}, lichter:new Set(), ton:null};
      halle.traverse(function (m) { if (m.material && m.material.name === "Licht") { hangarModell.lichter.add(m.material); } });
    }
    return hangarModell;
  }
  function hangarLicht(h, ton) {
    ton = ton || "";
    if (h.ton !== ton) { h.ton = ton; h.lichter.forEach(function (m) { lichtSetzen(m, ton); }); }
  }
  // Schubglut: heller Kern, außen die Programmfarbe. Ohne Programm ein neutrales Weißblau.
  function glut(x, y, r, ton) {
    var licht = cx.createRadialGradient(x,y,0,x,y,r), f = ton || "#9fc4d8";
    licht.addColorStop(0,"#f4ffff"); licht.addColorStop(0.35,f); licht.addColorStop(1,/^#[0-9a-f]{6}$/i.test(f) ? f + "00" : "rgba(0,0,0,0)");
    return licht;
  }
  // #370: Das Shuttle in beliebiger Lage. sicht = Drehung des Modells, wie der Betrachter es sieht.
  var LAGE_ZOOM = 0.5;
  function lageAnsicht(sicht, ton) {
    var h = hangarHolen();
    if (!h) { return null; }
    hangarLicht(h, ton);
    h.kamera.quaternion.copy(sicht).invert();
    h.kamera.position.set(0,0,5).applyQuaternion(h.kamera.quaternion);
    h.kamera.zoom = LAGE_ZOOM; h.kamera.updateProjectionMatrix();
    h.renderer.render(h.halle,h.kamera);
    return h.renderer.domElement;
  }
  // einheit = Bildpunkte je Modelleinheit; so passen großes und kleines Modell genau aufeinander.
  function lageMalen(x, y, einheit, sicht, schub, ton) {
    var bild = lageAnsicht(sicht, ton);
    if (!bild) { return; }
    var weite = einheit * 2.1 / LAGE_ZOOM, hoch = weite * 0.5625, h = hangarModell;
    cx.drawImage(bild, x - weite/2, y - hoch/2, weite, hoch);
    if (!(schub > 0)) { return; }
    cx.save(); cx.globalAlpha *= schub;
    [-DUESE_Z,DUESE_Z].forEach(function (z) {
      var n = new THREE.Vector3(-1,DUESE_Y,z).project(h.kamera), r = einheit * 0.26;
      var xD = x + n.x * weite/2, yD = y - n.y * hoch/2;
      cx.fillStyle = glut(xD,yD,r,ton); cx.fillRect(xD-r,yD-r,2*r,2*r);
    });
    cx.restore();
  }
  function hangarAnsicht(vorne, distanz, ton) {
    var h = hangarHolen(), index = (vorne ? "v" : "h") + (ton || "");
    if (!h) { return null; }
    hangarLicht(h, ton);
    if (distanz === 0 && h.park[index]) { return h.park[index]; }
    h.kamera.position.set(vorne ? 5 : -5, 0.75 + 0.45*distanz, (vorne ? -1 : 1)*(0.55 + 1.8*distanz));
    h.kamera.lookAt(0,0,0);
    // Bei schräger Sicht bleiben auch die äußeren Gondeln im Bild.
    h.kamera.zoom = 0.895 - 0.13 * distanz;
    h.kamera.updateProjectionMatrix();
    h.renderer.render(h.halle,h.kamera);
    if (distanz !== 0) { return h.renderer.domElement; }
    var bild = document.createElement("canvas");
    bild.width=1024; bild.height=576;
    bild.getContext("2d").drawImage(h.renderer.domElement,0,0);
    h.park[index]=bild;
    return bild;
  }
  function shuttleHeck(x, y, breite, nah, schub, neigung) {
    shuttleRumpf(x,y,breite,nah,schub,neigung,false);
  }
  function shuttleRumpf(x, y, breite, nah, schub, neigung, vorne, ton) {
    cx.save();
    cx.translate(x, y); cx.rotate(neigung);
    var ansicht = hangarAnsicht(vorne, 1 - nah, ton);
    if (ansicht) {
      cx.drawImage(ansicht,-breite*0.525,-breite*0.2953,breite*1.05,breite*0.5906);
      if (!vorne && schub > 0) {
        cx.globalAlpha *= schub;
        duesenPositionen(hangarModell.kamera, breite).forEach(function (punkt) {
          var xD = punkt.x, yD = punkt.y;
          cx.fillStyle=glut(xD,yD,breite*0.14,ton); cx.fillRect(xD-breite*0.15,yD-breite*0.15,breite*0.3,breite*0.3);
        });
      }
      cx.restore(); return;
    }
    cx.scale(breite / 144, breite / 144);
    function metall(y1, y2, farben) {
      var g = cx.createLinearGradient(0, y1, 0, y2);
      farben.forEach(function (f, i) { g.addColorStop(i / (farben.length - 1), f); });
      return g;
    }
    function flaeche(p, f, rand) {
      cx.beginPath(); cx.moveTo(p[0], p[1]);
      for (var j = 2; j < p.length; j += 2) { cx.lineTo(p[j], p[j+1]); }
      cx.closePath(); cx.fillStyle = f; cx.fill();
      if (rand) { cx.strokeStyle = rand; cx.lineWidth = 0.8; cx.stroke(); }
    }
    function rund(x, y, w, h, r, f) {
      cx.fillStyle = f; cx.beginPath(); cx.roundRect(x, y, w, h, r); cx.fill();
    }
    var weiss = metall(-22, 16, ["#64849c","#f4fbff","#92abba","#52677c","#19283b"]);
    var silber = metall(-10, 12, ["#ffffff","#b4c9d6","#516579","#182736"]);
    var dunkel = "#0a192a";
    [-1, 1].forEach(function (seite) {
      cx.save(); cx.scale(seite, 1);
      flaeche([15,1, 37,2, 55,-13, 61,-7, 44,12, 21,14], silber, dunkel);
      flaeche([30,5, 39,5, 54,-7, 41,9, 29,10], "#344958");
      // Zurückgesetzte Gondel mit keramischer Verkleidung und gekühltem Auslass.
      flaeche([39,-11, 45,-19, 61,-22, 69,-14, 71,-4, 66,3, 43,3], weiss, dunkel);
      rund(39,-14,33,18,8,silber); rund(40,-12,31,15,7,dunkel);
      if (vorne) {
        rund(41,-11,29,13,6,metall(-11,2,["#f0ffff","#65bada","#153b54","#081625"]));
        rund(43,-8,25,2,1,"#a3faff");
        rund(63,-16,3,2,1,seite<0?"#62ffcb":"#ff6746");
        cx.restore(); return;
      }
      rund(42,-10,27,11,5,"#11689c");
      cx.shadowColor = "#1cbfff"; cx.shadowBlur = 7 + schub * 10;
      rund(43,-9,25,9,4,"#3ddaff"); rund(44,-7,23,5,2,"#eaffff");
      cx.shadowBlur = 0;
      if (nah > 0) {
        cx.save(); cx.globalAlpha *= nah;
        for(var i=0;i<6;i++) { rund(46+i*3.6,-9,0.65,9,0.3,"#1d87b5"); }
        rund(49,-17,13,1,0.5,"#4f6176");
        rund(65,-15,3,1.8,0.8,seite<0?"#ff6746":"#62ffcb");
        cx.restore();
      }
      cx.restore();
    });
    flaeche([-35,5,-29,-12,-15,-23,15,-23,29,-12,35,5,25,16,-25,16],weiss,dunkel);
    if (vorne) {
      flaeche([-31,1,-17,-20,17,-20,31,1,19,6,-19,6],dunkel,"#142639");
      var glas = metall(-18,3,["#467697","#162f49","#061728","#23779c"]);
      [-1,1].forEach(function(seite) {
        cx.save(); cx.scale(seite,1);
        flaeche([1,-18,16,-18,27,0,1,3],glas,"#649db5");
        flaeche([4,-17,12,-17,20,0,16,0],"rgba(190,237,255,.15)");
        flaeche([0,5,31,0,24,15,0,18],silber,dunkel);
        rund(21,5,6,2,1,"#edffff"); rund(10,12,10,1,0.5,"#22435e");
        cx.restore();
      });
      rund(-7,7,14,4,2,dunkel); rund(-5,8,10,1,0.5,"#7bdcff");
      cx.restore(); return;
    }
    flaeche([-23,-14,-13,-21,13,-21,23,-14], "#1d3148");
    rund(-12,-19,24,2,1,"#86deff");
    flaeche([-32,4,-25,-10,25,-10,32,4,23,17,-23,17],silber,"#142639");
    rund(-20,-12,40,28,5,dunkel);
    rund(-18,-10,36,24,3,metall(-10,13,["#899daa","#435768","#293748"]));
    cx.save(); cx.translate(0,2); heckDetails(cx, nah); cx.restore();
    [-1,1].forEach(function (seite) {
      cx.save(); cx.scale(seite,1);
      rund(22,-5,6,14,2,dunkel);
      rund(23,-4,4,11,1,"#74eaff");
      rund(21,10,5,1.5,0.6,"#ffab40");
      cx.restore();
    });
    // Lichtkegel der beiden Impulstriebwerke, ohne Kufen oder Fahrwerk.
    if (schub > 0) {
      cx.globalCompositeOperation = "lighter";
      [-55,55].forEach(function (a) {
        var g = cx.createRadialGradient(a,-5,0,a,-5,24);
        g.addColorStop(0,"rgba(145,245,255," + schub + ")");
        g.addColorStop(1,"rgba(0,90,255,0)");
        cx.fillStyle=g; cx.fillRect(a-24,-29,48,48);
      });
    }
    cx.restore();
  }

  function startRuhe() {
    return bewegungFaktor() === 0 || (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

