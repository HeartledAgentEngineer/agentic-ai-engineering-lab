  // #491: Das Hangarbild (16:9) füllt die Breite, oben bündig. Seine Schienen laufen in der Mitte auf 37,9 % der Höhe zusammen.
  function hallenBild() {
    var breit = Math.max(cv.width, cv.height * 16 / 9);
    return {x: (cv.width - breit) / 2, b: breit, h: breit * 9 / 16};
  }
  function hangarPlatz(b, dpr, rechts) {
    var bild = hallenBild(), breite = Math.min(cv.width * 0.335, bild.b * 0.22);
    var rand = breite * 0.8;
    var boden = bild.h * 0.56;      // #491: steht auf dem Boden des Hangarbilds, auf jedem Bildformat an derselben Stelle
    return {x: rechts ? cv.width - rand : rand, y: boden - breite * 0.205, boden: boden, breite: breite};
  }
  function hangarSchatten(x, boden, breite, a) {
      cx.save(); cx.globalAlpha = a; cx.translate(x,boden); cx.scale(1,0.19);
      var g = cx.createRadialGradient(0,0,0,0,0,breite*0.52);
      g.addColorStop(0,"rgba(0,6,14,.92)"); g.addColorStop(0.65,"rgba(0,6,14,.58)"); g.addColorStop(1,"rgba(0,6,14,0)");
      cx.fillStyle=g; cx.fillRect(-breite,-breite,2*breite,2*breite);
      cx.restore();
    }
  function orbitUebergang(b, s, fort, dpr) {
      var ziel = bahnPunkt(b,s,fort);
      if (szene3d) {
        var kurve = szene3dBahnKurve(s.bahn, Math.round(b.w/dpr) / Math.max(1,Math.round(b.h/dpr)));
        var ndc = szene3dWeltPunkt(kurve, s, (fort - FELD_AUS)/(FELD_EIN - FELD_AUS), 0).project(szene3d.kamera);
        ziel.x = b.x + (ndc.x + 1) * b.w / 2;
        ziel.y = b.y + (1 - ndc.y) * b.h / 2;
      }
      return ziel;
  }
  // Wo, wie groß und in welcher Lage das kleine Modell im Orbit erscheint.
  function orbitAnschluss(b, s, fort, dpr) {
    var kamera = szene3d.kamera, t = (fort - FELD_AUS)/(FELD_EIN - FELD_AUS);
    var kurve = szene3dBahnKurve(s.bahn || 0, Math.round(b.w/dpr) / Math.max(1,Math.round(b.h/dpr)));
    var ort = szene3dWeltPunkt(kurve, s, t, 0), richtung = kurve.getTangent(t).normalize();
    function bild(p) { var n = p.clone().project(kamera); return {x: b.x + (n.x + 1) * b.w/2, y: b.y + (1 - n.y) * b.h/2}; }
    var ziel = bild(ort), davor = bild(ort.clone().addScaledVector(richtung, -0.1)), lang = Math.hypot(ziel.x-davor.x, ziel.y-davor.y) || 1;
    var blick = new THREE.PerspectiveCamera();
    blick.position.copy(kamera.position); blick.lookAt(ort);
    return {x: ziel.x, y: ziel.y, fenster: b, richtung: richtung, kurs: {x: (ziel.x-davor.x)/lang, y: (ziel.y-davor.y)/lang},
            einheit: MODELL_KLEIN * b.h / (2 * Math.tan(kamera.fov * Math.PI/360) * (kamera.position.z - ort.z)),
            sicht: blick.quaternion.clone().invert().multiply(orbitLage(orbitKurs(richtung), Math.asin(Math.max(-1, Math.min(1, richtung.y))), 0))};
  }
  // #491: Große Shuttles stehen und fliegen im Raum des Hangarbilds. Der Betrachter ist im Ursprung und schaut nach -z zum Fenster,
  // die Plätze liegen eine Einheit vor ihm. Der Bug zeigt immer entlang der Bahn, deshalb driftet nichts zur Seite.
  function raumMitte() { var bild = hallenBild(); return {x: bild.x + bild.b / 2, y: bild.h * 0.379, f: bild.b * 0.65}; }
  function raumOrt(x, y, tiefe) {
    var m = raumMitte();
    return new THREE.Vector3((x - m.x) / m.f * tiefe, -(y - m.y) / m.f * tiefe, -tiefe);
  }
  function raumBlick(ort) {
    var blick = new THREE.PerspectiveCamera();
    blick.lookAt(ort);
    return blick.quaternion;
  }
  function raumBild(platz, ort, richtung, rolle) {      // rolle: 1 wie im Orbit zur Seite geneigt, 0 waagerecht
    var m = raumMitte(), tiefe = -ort.z, r = richtung.clone().normalize(), nick = Math.asin(Math.max(-1, Math.min(1, r.y)));
    return {x: m.x + ort.x / tiefe * m.f, y: m.y - ort.y / tiefe * m.f, einheit: platz.breite * PARK_EINHEIT / tiefe, tiefe: tiefe,
            boden: m.y + (platz.boden - m.y) / tiefe, ort: ort,
            lage: orbitLage(orbitKurs(r), nick, -ORBIT_NEIGUNG * Math.cos(orbitKurs(r)) * (1 - rolle))};
  }
  function raumAnschluss(platz, anschluss) {
    var weit = platz.breite * PARK_EINHEIT / anschluss.einheit, ort = raumOrt(anschluss.x, anschluss.y, weit);
    return {weit: weit, ort: ort, lage: raumBlick(ort).clone().multiply(anschluss.sicht)};
  }
  // Kamera mit dem Fluchtpunkt des Hangarbilds, nur auf den Ausschnitt um das Shuttle gerichtet. Gerechnet wird in Modelleinheiten.
  function raumKamera(flug) {
    var m = raumMitte(), einheit = flug.einheit * flug.tiefe / m.f, fern = flug.tiefe / einheit, um = flug.lage.clone().invert();
    var halb = 1.5 * m.f / Math.max(0.5, fern - 1.3), k = raumKamera.k || (raumKamera.k = new THREE.PerspectiveCamera());
    var x0 = Math.max(0, flug.x - halb), x1 = Math.min(cv.width, flug.x + halb);
    var y0 = Math.max(0, flug.y - halb * 0.8), y1 = Math.min(cv.height, flug.y + halb * 0.8);
    if (x1 - x0 < 1 || y1 - y0 < 1) { return null; }
    var nah = Math.max(0.05, fern - 2.5), z = nah / m.f;
    k.position.copy(flug.ort).multiplyScalar(-1 / einheit).applyQuaternion(um);
    k.quaternion.copy(um);
    k.projectionMatrix.makePerspective((x0 - m.x) * z, (x1 - m.x) * z, (m.y - y0) * z, (m.y - y1) * z, nah, fern + 3);
    k.projectionMatrixInverse.copy(k.projectionMatrix).invert();
    k.updateMatrixWorld();
    return {kamera: k, x: x0, y: y0, b: x1 - x0, h: y1 - y0};
  }
  // merken: ein stehendes Shuttle wird nur einmal gerechnet.
  function raumMalen(flug, versatz, schub, ton, merken, klappe, hoehe) {
    var h = hangarHolen(), a = raumKamera(flug);
    if (!h || !a) { return; }
    var index = merken ? merken + (ton || "") : "", passt = [flug.x, flug.y, flug.einheit, cv.width, cv.height].join(), bild = index && h.park[index];
    if (!bild || bild.passt !== passt) {
      hangarLicht(h, ton);
      if (klappe) { klappeStellen(THREE, h.halle.children[0], klappe, hoehe); }
      h.renderer.render(h.halle, a.kamera);
      if (klappe) { klappeStellen(THREE, h.halle.children[0], 0); }      // jede andere Ansicht zeigt sie geschlossen
      bild = h.renderer.domElement;
      if (index) {
        bild = document.createElement("canvas"); bild.width = 1024; bild.height = 576; bild.passt = passt;
        bild.getContext("2d").drawImage(h.renderer.domElement, 0, 0);
        h.park[index] = bild;
      }
    }
    cx.drawImage(bild, a.x, a.y + versatz, a.b, a.h);
    if (!(schub > 0)) { return; }
    cx.save(); cx.globalAlpha *= schub;
    [-DUESE_Z,DUESE_Z].forEach(function (z) {
      var n = new THREE.Vector3(-1,DUESE_Y,z).project(a.kamera), r = flug.einheit * 0.26;
      var xD = a.x + (n.x + 1) * a.b / 2, yD = a.y + versatz + (1 - n.y) * a.h / 2;
      if (Math.abs(n.z) > 1) { return; }
      cx.fillStyle = glut(xD,yD,r,ton); cx.fillRect(xD-r,yD-r,2*r,2*r);
    });
    cx.restore();
  }
  function parkFlug(platz) { return raumBild(platz, raumOrt(platz.x, platz.y, 1), new THREE.Vector3(0,0,-1), 0); }
  // Geradeaus zum Fenster hinaus, weit nach links ausholen (#681), dann in einer Rechtskurve genau auf Ort, Größe und Lage des kleinen Modells. t: 0 bis 1.
  // #880: Je niedriger das Fenster hinter dem Pult, desto kleiner der Bogen. Das kleine Shuttle bleibt neben der schrägen Torkante.
  var startBogen = {};
  function startWeite(platz, anschluss) {
    var b = anschluss.fenster, index = [platz.x, platz.y, platz.breite, anschluss.x, anschluss.y, b && b.y, b && b.h].map(Math.round).join();
    if (startBogen.index === index) { return startBogen.weite; }
    function luft(f) { return (f.x - f.einheit - b.x) / b.w - glasEinzug((f.y - b.y) / b.w); }
    var beste = -1e9, weite = 0.42, klein = platz.breite * PARK_EINHEIT * 0.5, genug = b ? Math.min(0.06, 0.6 * luft(anschluss)) : 0;
    for (var w = 0.42; b && w > 0.03; w -= 0.05) {
      var wenig = 1e9;
      for (var i = 30; i <= 100; i += 2) {
        var f = startFlug(platz, anschluss, i / 100, w);
        if (f.einheit < klein && f.y < b.y + b.h) { wenig = Math.min(wenig, luft(f)); }
      }
      if (wenig > beste) { beste = wenig; weite = w; }
      if (wenig >= genug) { break; }
    }
    startBogen = { index: index, weite: weite };
    return weite;
  }
  function startFlug(platz, anschluss, t, weite) {
    var ziel = raumAnschluss(platz, anschluss), von = raumOrt(platz.x, platz.y, 1);
    var quer = anschluss.richtung.clone(); quer.z = Math.min(0, quer.z);      // kommt am Ende nicht noch einmal auf uns zu
    var hinaus = von.clone().add(new THREE.Vector3(0, 0, -0.3 * ziel.weit));
    var bahn = new THREE.CubicBezierCurve3(von, hinaus, ziel.ort.clone().addScaledVector(quer, -(weite || startWeite(platz, anschluss)) * ziel.weit), ziel.ort);
    if (t <= 0) { return parkFlug(platz); }
    var u = Math.min(1, t * t * (2.2 - 1.2 * t)), f = raumBild(platz, bahn.getPoint(u), bahn.getTangent(u), weich((t - 0.3) / 0.7));
    f.lage.slerp(ziel.lage, weich((t - 0.5) / 0.5));
    return f;
  }
  // Vom Ende der Umlaufbahn in einer Kurve herein, das letzte Stück geradeaus auf uns zu; der Abflug geht genauso weiter,
  // rechts an uns vorbei nach hinten. t: Anflug 0 bis 1, abfahrt: 0 bis 1.
  // #546: Ein Warteplatz liegt links und etwas tiefer im Hangar, damit Landeplatz und Startplatz frei bleiben.
  function warteVersatz(b, dpr, park, seite) {
    var links = hangarPlatz(b,dpr,false), raum = (park.x - links.x) / park.breite - 0.95;
    WARTEPLAETZE = raum >= 1.3 ? 2 : 1;      // im Hochformat ist nur Platz für eins
    var schritt = Math.max(0.6, Math.min(0.98, raum / WARTEPLAETZE));
    return {x: schritt * park.breite * seite, tiefe: 1 + 0.25 * Math.min(1, seite)};
  }
  function landeFlug(platz, anschluss, t, abfahrt, warte) {
    var vorn = new THREE.Vector3(0,0,1), ziel = raumOrt(platz.x, platz.y, 1);
    if (abfahrt > 0) { return raumBild(platz, ziel.addScaledVector(vorn, 0.9 * abfahrt * abfahrt), vorn, 0); }
    var start = raumAnschluss(platz, anschluss);
    var bahn = new THREE.CubicBezierCurve3(start.ort, start.ort.clone().addScaledVector(anschluss.richtung, start.weit * 0.12),
                                           ziel.clone().addScaledVector(vorn, -2.2), ziel);
    var u = 1 - Math.pow(1 - Math.max(0, Math.min(1, t)), 2.4), ort = bahn.getPoint(u);
    if (warte && warte.x > 0) { ort.add(raumOrt(platz.x - warte.x, platz.y, warte.tiefe)).sub(ziel); }
    if (warte && warte.tor > 0) {      // #660: weitere Wartende links daneben und etwas weiter hinten, nie voreinander
      var hin = weich(t / 0.38);
      ort.x -= 2.9 * platz.breite * PARK_EINHEIT / raumMitte().f * warte.tor * hin;
      ort.multiplyScalar(1 + 0.12 * warte.tor * hin);
    }
    var f = raumBild(platz, ort, bahn.getTangent(u), 1 - weich(t / 0.45));
    f.lage = start.lage.slerp(f.lage, weich(t / 0.12));
    return f;
  }
  // #435: Hinter dem Betrachter liegt der Parkplatz. Von dort fliegt das nächste Shuttle links an uns vorbei geradeaus nach vorn
  // auf den Startplatz; deshalb ist es am Anfang größer und außerhalb des Bildes.
  function andockFlug(platz, t) {
    var a = 1 - Math.pow(1 - Math.max(0, Math.min(1, t)), 2), ort = raumOrt(platz.x, platz.y, 1);
    ort.z = -0.1 - 0.9 * a;
    var f = raumBild(platz, ort, new THREE.Vector3(0,0,-1), 0);
    f.anteil = a;
    return f;
  }
  // #492: Nach dem Andocken geht die Klappe auf, vor dem Abflug wieder zu.
  function klappeAuf(jetzt) {
    var auf = weich((jetzt - parkSeit - (parkSeit ? ANDOCK_DAUER : 0)) / KLAPPE_DAUER);
    shuttles.forEach(function (s) { if (s.startZeit != null) { auf = Math.min(auf, weich((s.startZeit - jetzt) / KLAPPE_DAUER)); } });
    return auf;
  }
  function klappeBewegt(jetzt) { return parkSeit > 0 && jetzt - parkSeit < ANDOCK_DAUER + KLAPPE_DAUER; }
  function dockt(jetzt) { return parkSeit > 0 && jetzt - parkSeit < ANDOCK_DAUER; }
  // #634: Geparkte Shuttles stehen verkleinert in der Hangarmitte, darunter liegt die Karte mit der Frage.
  function geparkteZeichnen(b, dpr) {
    var liste = geparktListe();
    if (!liste.length || !hangarHolen()) { return; }
    var vorbild = hangarPlatz(b, dpr, false), breite = vorbild.breite * 0.5;
    liste.forEach(function (z, i) {
      if (z.phase === "gebeten") { return; }      // fliegt noch oben
      var x = cv.width / 2 + (i - (liste.length - 1) / 2) * breite * 1.5, boden = vorbild.boden * 0.86;
      var platz = {x: x, y: boden - breite * 0.205, boden: boden, breite: breite};
      hangarSchatten(x, boden, breite, 0.8);
      raumMalen(parkFlug(platz), 0, 0, "", "geparkt" + i);
    });
  }
  function ladeshuttleZeichnen(b, dpr, jetzt) {
    if (!hangarHolen()) { ladeshuttleFlach(b, dpr, jetzt); return; }
    var platz = hangarPlatz(b,dpr,false), belegt = false, ruhe = startRuhe();
    shuttles.forEach(function (s) {
      if (s.abflug != null && s.abflug > 0) {
        belegt = true; parkSeit = jetzt;
        var f = startFlug(platz, orbitAnschluss(b,s,0.22,dpr), s.abflug);
        hangarSchatten(platz.x,platz.boden,platz.breite,1 - weich(s.abflug * 3));
        raumMalen(f, 0, Math.min(0.85, s.abflug * 5), lichtFarbe(s));
        s.px = f.x; s.py = f.y;
      } else if (s.ankunft && jetzt - s.ankunft < 300 && s.fort > FELD_AUS && s.fort < FELD_EIN) {
        // Kurz nachblenden: Licht und Farbe des großen Modells gehen weich in das kleine über.
        var an = orbitAnschluss(b,s,s.fort,dpr);
        cx.save(); cx.globalAlpha = 1 - (jetzt - s.ankunft) / 300;
        lageMalen(s.px, s.py, an.einheit, an.sicht, 0.85, lichtFarbe(s));
        cx.restore();
      }
    });
    if (belegt) { return; }
    if (!ruhe && dockt(jetzt)) {
      var d = andockFlug(platz, (jetzt - parkSeit) / ANDOCK_DAUER);
      hangarSchatten(d.x,d.boden,platz.breite / d.tiefe,d.anteil);
      raumMalen(d, 0, 0.35 * (1 - d.anteil));
      return;
    }
    hangarSchatten(platz.x,platz.boden,platz.breite,1);
    // #513: Wippen in neun Stufen. Jede wird einmal gerechnet und gemerkt, ein Schritt ist etwa ein halber Bildpunkt.
    var auf = klappeAuf(jetzt), stufe = ruhe ? 0 : Math.round(4 * Math.sin(jetzt/900) * Math.max(0, Math.min(1, (jetzt - parkSeit - ANDOCK_DAUER - KLAPPE_DAUER) / 1500)));
    raumMalen(parkFlug(platz), 0, 0, "", auf === 1 ? "offen" + stufe : auf === 0 ? "start" : "", auf, 0.004 * stufe * auf);
  }
  // Ersatz ohne WebGL: gezeichnetes Heck mit Überblendung.
  function ladeshuttleFlach(b, dpr, jetzt) {
    var k = b.dock || rechteck("konsole");
    var {x,y,boden,breite} = hangarPlatz(b,dpr,false);
    var ruhe = startRuhe(), belegt = false;
    function schatten(a) { hangarSchatten(x,boden,breite,a); }
    shuttles.forEach(function (s) {
      if (s.abflug == null) { return; }
      var t = s.abflug;
      if (t <= 0) { return; }
      belegt = true;
      var ziel = orbitUebergang(b,s,0.22,dpr);
      var weg = weich((t - 0.38) / 0.62), distanz = weich((t - 0.12) / 0.88);
      var ende = Math.min(breite * 0.45, (szene3d ? 36 : 63) * dpr);
      var groesse = breite / (1 + (breite / ende - 1) * distanz);
      var frei = Math.min(y, k.y - breite * 0.29);
      var px = x + (ziel.x - x) * weg;
      var py = y + (frei - y) * weich(t / 0.42) + (ziel.y - frei) * weg;
      parkSeit = jetzt;
      schatten(1 - weich(t * 3));
      cx.save(); cx.globalAlpha = 1 - s.orbitAnteil;
      shuttleHeck(px,py,groesse,1-weich(t*1.6),Math.sin(Math.PI*t),0.16*Math.sin(Math.PI*weg));
      cx.restore();
      s.px = px; s.py = py;
    });
    if (!belegt) {
      cx.save();
      if (parkSeit && !ruhe) { cx.globalAlpha = weich((jetzt - parkSeit) / 600); }
      schatten(cx.globalAlpha);
      shuttleHeck(x,y+(ruhe ? 0 : 1.4*dpr*Math.sin(jetzt/820)),breite,1,0,0);
      cx.restore();
    }
  }

  function shuttlesBauen() {
    var neu = [], jeProjekt = {}, namen = {}, aktuell = new Set(), ruhend = {};
    Object.values((board && board.geparkt) || {}).forEach(function (z) { if (z.phase === "geparkt" || z.phase === "beantwortet") { ruhend[z.branch] = true; } });
    var fluege = ((board && board.worktrees) || []).slice();
    fluege.forEach(function (w) { namen[flugKennung(w)] = true; });
    // Bei zeitgleichem Aufräumen den laufenden Anflug bis zum Kranende erhalten.
    shuttles.forEach(function (alt) {
      if (namen[flugKennung(alt)] || kranFertig[flugKennung(alt)]) { return; }
      if (ruhend[alt.branch]) { return; }      // #700: geparkt steht nur in der Parkliste, auch wenn der Ordner schon weiterarbeitet
      if (zustandVon(alt) === "gelandet" || prVon(alt)) {
        if (alt.worktreeVorhanden) { alt.ohneBaum = performance.now(); }      // #424: gerade aufgeräumt, der Merge wird gleich gemeldet
        delete alt.vermisst; fluege.push(alt); return;
      }
      if (alt.zustand === "gelandet") { return; }
      alt.vermisst = alt.vermisst || performance.now();
      if (performance.now() - alt.vermisst < WARTE_AUF_MERGE) { fluege.push(alt); }
    });
    var landung = board ? gewuenschteLandung() : null;
    if (landung && !fluege.some(function (w) { return w.landung === landung.nummer; })) {
      var flug = { name: "landung-" + landung.nummer, branch: landung.branch, projekt: landung.projekt, landung: landung.nummer };
      shuttles = shuttles.filter(function (sh) { return flugKennung(sh) !== flugKennung(flug); });
      fluege.push(flug);
    }
    fluege = fluege.concat(externeFluege(fluege));      // #369: auch ohne Arbeitsordner auf diesem PC
    var schonDa = new Set(shuttles.map(flugKennung)), vorhanden = new Set(fluege.map(flugKennung));
    Object.keys(kranFertig).forEach(function (k) { if (!vorhanden.has(k)) { delete kranFertig[k]; } });
    fluege = fluegeWaehlen(fluege);
    fluege.forEach(function (w) {
      if (!w.branch || w.branch === "main" || w.branch === "detached" || kranFertig[flugKennung(w)]) { return; }
      var pr = (!w.landung && prVon(w)) || ((board && board.gelandet) || []).find(function (eintrag) {
        return w.landung ? eintrag.nummer === w.landung : eintrag.branch === w.branch;
      });
      if (!w.vermisst) {                             // Wartet auf die Merge-Meldung: war schon belegt.
        if (!pr && !angefangen(w)) { return; }      // #369: Alles Angefangene fliegt, sonst nichts.
      }
      aktuell.add(flugKennung(w));
      if (!sichtbar(w.projekt)) { return; }
      if (!w.landung && zustandVon(w) === "gelandet" && !schonDa.has(flugKennung(w))) { return; }      // alter Merge: keine Geister-Landung
      var z = zustandVon(w), n = jeProjekt[w.projekt] = (jeProjekt[w.projekt] || 0) + 1;
      var taet = w.vermisst ? null : taetigkeitVon(w.projekt, w.name, w.branch);      // #700: der Ordner arbeitet längst an etwas anderem
      // #194: nur belegte Arbeit faerbt das Shuttle, laufende oder die letzte (#654).
      // Ohne Beleg bleibt es neutral, statt die Projektrolle (z. B. Claude) zu behaupten.
      var aktiverHarness = (taet && harnessSchluessel(taet.harness)) || letzterHarness(w);
      neu.push({
        commits: w.commits, git: w.landung ? "" : gitStand(w), vermisst: w.vermisst, ohneBaum: w.ohneBaum, landung: w.landung,
        ungesichert: w.ungesichert, ungepusht: w.ungepusht, eigene: w.eigene, git_zeit: w.git_zeit,
        worktreeVorhanden: !!namen[flugKennung(w)],
        kennung: (namen[flugKennung(w)] ? "w" + w.name : "l" + w.name + "-" + w.branch).replace(/"/g, ""), name: w.name, branch: w.branch || "detached", projekt: w.projekt || "",
        harness: aktiverHarness, zustand: z, ci: pr ? pr.ci : "", pr: pr || null, taetig: taet,
        ziel: z === "gelandet" ? 1 : w.vermisst ? w.ziel : z !== "schild" ? 0.25 + ((hash(w.name) + (n - 1) * 0.37) % 1) * 0.5 :
              pr && landePlatz(pr.nummer) ? Math.max(0.8, 0.87 - (landePlatz(pr.nummer).platz - 1) * 0.025) :
              pr && pr.ci === "gruen" ? 0.86 : 0.8,
        bahn: (hash(w.projekt || w.name) + (n - 1) * 0.09) % 1, phase: hash(w.name + "p") * 6.28,
        state: "", stateSeit: 0, orbit: null
      });
    });
    var vorher = new Map(shuttles.map(function (sh) { return [flugKennung(sh), sh]; }));
    neu.forEach(function (n) {
      var flug = flugKennung(n), alt = vorher.get(flug);
      var anflug = !alt && n.zustand === "gelandet" && !!n.landung;
      n.fort = alt ? alt.fort : anflug ? 0.3 : n.ziel;
      if (n.pr && n.zustand === "gelandet" && (alt ? alt.zustand !== "gelandet" : anflug)) { tickerZeigen("Landung: #" + n.pr.nummer + " " + n.pr.titel); }
      if (alt && n.zustand === "schild" && alt.pr && n.pr && alt.pr.nummer === n.pr.nummer) {
        n.freigabeCommit = alt.freigabeCommit;
        n.warteAufAbruf = alt.warteAufAbruf;
        n.freigabeGrund = alt.freigabeGrund;
        n.rueckkehr = alt.rueckkehr;
      }
      if (alt) { n.startZeit = alt.startZeit; }
      else if (!ersterBau && !bekannt.has(flug) && n.zustand !== "gelandet" && !startRuhe()) {
        n.startZeit = Math.max(performance.now() + KLAPPE_DAUER, startFrei);      // erst die Klappe zu
        startFrei = n.startZeit + START_DAUER + ANDOCK_DAUER;
        n.fort = 0;
      }
      if (alt) { n.state = alt.state; n.stateSeit = alt.stateSeit; n.orbit = alt.orbit; }
      if (alt && alt.tor) { n.tor = alt.tor; n.torSeite = alt.torSeite; n.torPlatz = alt.torPlatz; n.torZeit = alt.torZeit; }      // #709: bleibt am Tor
      if (!n.orbit) {
        n.orbit = orbitNeu(n.bahn, n.fort, flug);
        if (n.zustand === "orbit" && n.orbit.wunsch !== undefined && n.startZeit == null) { n.fort = n.orbit.wunsch; }
      }
      // #342: Der angeklickte Platz gilt auch nach dem Neuladen des Boards, bis ein Pull Request den Anflug uebernimmt.
      if ((n.zustand === "orbit" || n.zustand === "schild" && n.orbit.wartePlatz) && n.orbit.wunsch !== undefined) { n.ziel = n.orbit.wunsch; }
    });
    bekannt = aktuell;
    shuttles = neu;
    hangarZeigen();
    ersterBau = false;
  }
  // #424: Pro Projekt fliegt höchstens ein Auftrag. Eine PR-Liste allein ist keine laufende Arbeit.
  var EXTERN_FRISCH = 12 * 3600000;
  function externBelegt(p) {      // Arbeit ohne Ordner auf diesem PC (Cloud, Handy): nur mit frischem, landefähigem Pull Request
    return !!p && !p.entwurf && ["entwurf", "konflikt", "gelandet"].indexOf(p.merge) < 0 &&
      !/^dependabot\//.test(p.branch || "") && Date.now() - Date.parse(p.aktualisiert) < EXTERN_FRISCH;
  }
  function fluegeWaehlen(fluege) {
    var lokal = {}, beste = {};
    ((board && board.worktrees) || []).forEach(function (w) { lokal[flugKennung(w)] = true; });
    function frei(w) { return w.landung || w.vermisst || zustandVon(w) === "gelandet"; }      // Landungen enden von selbst
    fluege.forEach(function (w) {
      if (frei(w)) { return; }
      var kennung = flugKennung(w);
      var geradeWeg = w.ohneBaum && performance.now() - w.ohneBaum < WARTE_AUF_MERGE;
      var rang = !lokal[kennung] ? (geradeWeg || externBelegt(prVon(w)) ? 1 : 0) : !angefangen(w) ? 0 : taetigkeitVon(w.projekt, w.name) ? 3 : 2;
      if (!rang) { return; }
      if (shuttles.some(function (s) { return flugKennung(s) === kennung; })) { rang += 0.5; }      // Neuladen tauscht nicht
      var platz = projektKey(w.projekt) || kennung;
      if (!beste[platz] || rang > beste[platz].rang) { beste[platz] = { rang: rang, w: w }; }
    });
    var gewaehlt = Object.keys(beste).map(function (k) { return beste[k].w; });
    return fluege.filter(function (w) { return frei(w) || gewaehlt.indexOf(w) >= 0; });
  }
  function externeFluege(fluege) {
    return ((board && board.prs) || []).filter(function (p) {
      return p.branch && zustandVon(p) !== "gelandet" && !fluege.some(function (w) { return w.branch === p.branch; });
    }).map(function (p) { return { name: "pr-" + p.nummer, branch: p.branch, projekt: p.projekt }; });
  }
  function fliegendeBranches() {
    var alle = ((board && board.worktrees) || []).slice(), an = {};
    fluegeWaehlen(alle.concat(externeFluege(alle))).forEach(function (w) { if (zustandVon(w) !== "gelandet") { an[w.branch] = true; } });
    return an;
  }
  // #804: Was länger als einen Tag liegt, steht mit Zahl am Knopf „In Arbeit“. Bei Updates zählt das Anlegen.
  function liegtTage(p) {
    var ab = Date.parse((/^dependabot\//.test(p.branch || "") && p.erstellt) || p.aktualisiert);
    return ab ? Math.max(0, Math.floor((Date.now() - ab) / 86400000)) : 0;
  }
  function liegend(prs) { return prs.filter(liegtTage).length; }
  function parkGrund(p) {
    var g = [/^dependabot\//.test(p.branch || "") && "Automatisches Update", (p.entwurf || p.merge === "entwurf") && "Entwurf",
      p.merge === "konflikt" && "Konflikt mit main", p.merge === "nachziehen" && "main fehlt", p.ci === "rot" && "Prüfung rot"].filter(Boolean);
    if (!g.length) { g.push(externBelegt(p) ? "Im Projekt läuft gerade etwas anderes" : "Liegt bereit"); }
    if (liegtTage(p)) { g.push("liegt seit " + liegtTage(p) + (liegtTage(p) === 1 ? " Tag" : " Tagen")); }
    return g.concat("zuletzt geändert " + (datum(p.aktualisiert) || "unbekannt")).join(" · ");
  }
  // --- Orbit-Physik (#170, Spec Abschnitt 7): Vorwaerts-Heading, Banking, HOLDING_LOOP & REPOSITION_LOOP ---
  function bewegungWahl() {
    try { return localStorage.getItem("orbitdesk_bewegung") || "langsam"; }
    catch (e) { return (typeof window === "undefined") ? "normal" : "langsam"; }
  }
  function bewegungFaktor() {
    // #194: Shuttles stehen still, ausser Sebastian laesst sie bewegen.
    var w = bewegungWahl();
    return w === "aus" ? 0 : (w === "langsam" ? 0.3 : 1);
  }
  // #345: Sparmodus. „automatisch“ spart nur, solange du in einem anderen Programm arbeitest.
  function sparWahl() {
    try { return localStorage.getItem("orbitdesk_sparen") || "auto"; } catch (e) { return "auto"; }
  }
  function pixelDichte() {
    var dichte = window.devicePixelRatio || 1;
    return sparWahl() === "an" ? Math.min(dichte, 1) : dichte;
  }
  function bildAbstand(schnell, wahl, imVordergrund, steht) {
    // Millisekunden zwischen zwei Bildern. Start, Landung, Maus und Anruf gelten als schnell.
    if (schnell) { return wahl === "an" ? 33 : 16; }
    if (wahl === "aus") { return 33; }
    if (steht) { return 250; }
    return wahl === "an" || !imVordergrund ? 100 : 50;
  }
  function sparAnwenden() { document.documentElement.classList.toggle("sparen", sparWahl() === "an"); }
  function anzeigeWaehlen(inh) {
    function zeile(text, optionen, schluessel, aktuell, danach) {
      var z = knoten("div", undefined, inh, "steuer-zeile");
      knoten("span", text, z);
      auswahl(z, optionen, aktuell, function (v) {
        try { localStorage.setItem(schluessel, v); } catch (e) {}
        if (danach) { danach(); }
      }).setAttribute("aria-label", text);
    }
    zeile("Bewegung der Shuttles", [{ wert: "aus", text: "aus" }, { wert: "langsam", text: "langsam" }, { wert: "normal", text: "normal" }],
      "orbitdesk_bewegung", bewegungWahl());
    zeile("Sparmodus (weniger Last für den PC)", [{ wert: "auto", text: "automatisch" }, { wert: "an", text: "an" }, { wert: "aus", text: "aus" }],
      "orbitdesk_sparen", sparWahl(), sparAnwenden);
  }
  if (typeof document !== "undefined") { handyReiter(); layoutRegler(); }
  if (typeof document !== "undefined") { orbiBrainLaden(); }
  function orbiBrainLaden() {
    // #198: Auswahl, welcher Harness Orbis Gehirn ist
    var wahl = el("orbi-brain");
    if (!wahl) { return; }
    // #391: Reihenfolge der Automatik. Die ersten drei laufen über das Abo, Hermes kostet wenige Cent.
    var namen = { "": "Automatik (erstes freies)", claude: "Claude · Opus 5.6", codex: "Codex · GPT 6.3 Astra",
                  antigravity: "Antigravity · Gemini", hermes: "Hermes · DeepSeek (wenige Cent)" };
    Object.keys(namen).forEach(function (schluessel) {
      var opt = document.createElement("option");
      opt.value = schluessel; opt.textContent = namen[schluessel];
      wahl.appendChild(opt);
    });
    fetch("/api/orbi/brain", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var modus = (d && d.modus && d.modus !== "auto") ? d.modus : "";
        if (!(modus in namen)) {      // frühere Einstellung bleibt sichtbar, bis er neu wählt
          var alt = document.createElement("option");
          alt.value = modus; alt.textContent = "Bisher: " + modus; wahl.appendChild(alt);
        }
        wahl.value = modus;
      })
      .catch(function () {});
    wahl.addEventListener("change", function () {
      fetch("/api/orbi/brain", {
        method: "POST",
        headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
        body: JSON.stringify({ modus: wahl.value || "auto" })
      }).catch(function () {});
    });
  }
  function handyReiter() {      // #826: Die Wahl steht am Pult und übersteht Auffrischen und Neuladen. Sichtbar wird sie nur in schmalen Fenstern.
    var pultEl = el("konsole"), knoepfe = Array.prototype.slice.call(el("handy-reiter").children);
    function waehlen(name) {
      if (!knoepfe.some(function (k) { return k.dataset.spalte === name; })) { name = "orbi"; }
      pultEl.dataset.spalte = name;
      knoepfe.forEach(function (k) { k.setAttribute("aria-selected", String(k.dataset.spalte === name)); });
      try { localStorage.setItem("orbitdesk_handy_spalte", name); } catch (e) {}
    }
    knoepfe.forEach(function (k) { k.addEventListener("click", function () { waehlen(k.dataset.spalte); }); });
    var gemerkt = "orbi";
    try { gemerkt = localStorage.getItem("orbitdesk_handy_spalte") || "orbi"; } catch (e2) {}
    waehlen(gemerkt);
  }
  function layoutRegler() {
    var kern = el("konsole-kern");
    if (!kern) { return; }
    var spalten = [], griffe = [], rechtsZu = false, linksZu = false, knopf = el("gelandet-toggle"), knopfLinks = el("links-toggle");
    try { rechtsZu = localStorage.getItem("orbitdesk_rechts_zu") === "1"; linksZu = localStorage.getItem("orbitdesk_links_zu") === "1"; } catch (e0) {}
    Array.prototype.forEach.call(kern.children, function (k) {
      if (String(k.className || "").indexOf("trenner") < 0) { spalten.push(k); }
    });
    if (spalten.length < 2) { return; }
    var breiten = [];
    try {
      var gespeichert = JSON.parse(localStorage.getItem("orbitdesk_spalten") || "null");
      if (gespeichert && gespeichert.length === spalten.length) { breiten = gespeichert; }
    } catch (e) {}
    if (!breiten.length) { breiten = spalten.map(function () { return 100 / spalten.length; }); }
    function anwenden() {
      // #194: Trenner (je 14 px) liegen im selben Flex-Fluss - ohne Abzug laeuft die letzte Spalte
      // ueber den Pultrand hinaus ("nur der Vordergrund bewegt sich").
      // #426: Ist die rechte Spalte zu, teilen sich die übrigen ihren Platz im bisherigen Verhältnis; ihre Breite bleibt gemerkt.
      var erste = linksZu ? 1 : 0, letzte = spalten.length - 1 - (rechtsZu ? 1 : 0), voll = sichtbarerAnteil();
      spalten.forEach(function (sp, i) {
        var abzug = (i < letzte ? 14 : 0) + (i === (pultDruck < 0 ? erste : letzte) ? Math.abs(pultDruck) : 0);      // der Druck trifft nur die äußere Spalte
        sp.style.display = i > letzte || i < erste ? "none" : "";
        sp.style.flex = !pultDruck ? "0 0 calc(" + (breiten[i] * 100 / voll).toFixed(2) + "% - " + abzug + "px)" : "0 0 calc((100% + " + Math.abs(pultDruck) + "px) * " + (breiten[i] / voll).toFixed(4) + " - " + abzug + "px)";
      });
      griffe.forEach(function (g) { g.teil.style.display = g.i < letzte && g.i >= erste ? "" : "none"; });
      knopfLinks.textContent = linksZu ? "❯" : "❮";
      knopfLinks.title = linksZu ? "Was noch kommt einblenden" : "Was noch kommt ausblenden"; knopfLinks.setAttribute("aria-label", knopfLinks.title);
      knopfLinks.setAttribute("aria-expanded", String(!linksZu));
      knopf.textContent = rechtsZu ? "❮" : "❯";      // zeigt, wohin die Spalte geht
      knopf.title = rechtsZu ? "Angekommen einblenden" : "Angekommen ausblenden"; knopf.setAttribute("aria-label", knopf.title);
      knopf.setAttribute("aria-expanded", String(!rechtsZu));
      try { localStorage.setItem("orbitdesk_spalten", JSON.stringify(breiten)); } catch (e2) {}
    }
    function sichtbarerAnteil() {
      return breiten.reduce(function (s, b, i) { return s + (rechtsZu && i === breiten.length - 1 || linksZu && i === 0 ? 0 : b); }, 0) || 100;
    }
    function trennerNach(i) {
      var griff = document.createElement("div");
      griffe.push({ i: i, teil: griff });
      griff.className = "trenner";
      griff.setAttribute("role", "separator");
      griff.title = "Ziehen: Breite aendern";
      griff.addEventListener("mousedown", function (ev) {
        ev.preventDefault();
        var startX = ev.clientX, start = breiten.slice(), gesamt = kern.getBoundingClientRect().width || 1;
        function bewegen(e2) {
          var d = (e2.clientX - startX) / gesamt * sichtbarerAnteil();
          var a = start[i] + d, b = start[i + 1] - d, summe = start[i] + start[i + 1];
          if (a < 10) { a = 10; b = summe - 10; }
          if (b < 10) { b = 10; a = summe - 10; }
          breiten[i] = a; breiten[i + 1] = b; anwenden();
        }
        function los() {
          window.removeEventListener("mousemove", bewegen);
          window.removeEventListener("mouseup", los);
          pultQuerZeigen();
        }
        window.addEventListener("mousemove", bewegen);
        window.addEventListener("mouseup", los);
      });
      kern.insertBefore(griff, spalten[i + 1]);
    }
    for (var i = spalten.length - 2; i >= 0; i--) { trennerNach(i); }
    pultSpalten = { anwenden: anwenden, nachgiebig: function (seite, breite) {      // so weit gibt die äußere Spalte nach
      if (window.innerWidth <= 900) { return 0; }      // dort liegen die Spalten zum Wischen nebeneinander
      var i = seite < 0 ? (linksZu ? 1 : 0) : spalten.length - 1 - (rechtsZu ? 1 : 0);
      return Math.max(0, (breite - 30) * breiten[i] / sichtbarerAnteil() - 14 - (linksZu && rechtsZu ? 300 : SPALTE_MIN));
    }, zu: function () {      // so viel der Breite gibt eine eingeklappte Seite frei
      if (window.innerWidth <= 900) { return { links: 0, rechts: 0 }; }
      var alle = breiten.reduce(function (s, b) { return s + b; }, 0) || 100;
      return { links: linksZu ? breiten[0] / alle : 0, rechts: rechtsZu ? breiten[breiten.length - 1] / alle : 0 };
    } };
    pultQuerZeigen();
    knopfLinks.addEventListener("click", function () {
      linksZu = !linksZu;
      try { if (linksZu) { localStorage.setItem("orbitdesk_links_zu", "1"); } else { localStorage.removeItem("orbitdesk_links_zu"); } } catch (e4) {}
      pultQuerZeigen();
    });
    knopf.addEventListener("click", function () {      // derselbe Knopf öffnet und schließt, der Fokus bleibt also stehen
      rechtsZu = !rechtsZu;
      try { if (rechtsZu) { localStorage.setItem("orbitdesk_rechts_zu", "1"); } else { localStorage.removeItem("orbitdesk_rechts_zu"); } } catch (e3) {}
      pultQuerZeigen();
    });
  }
  // #368: Angeklickte Plätze (Lage und Höhe der Bahn) je Shuttle, damit sie auch ein Neuladen überstehen.
  function plaetzeLesen() {
    try { return JSON.parse(localStorage.getItem("orbitdesk_plaetze") || "{}") || {}; } catch (e) { return {}; }
  }
  function platzMerken(kennung, o) {
    try {
      var alle = plaetzeLesen();
      delete alle[kennung];
      alle[kennung] = { p: o.wunsch, h: o.hochZiel === null ? o.hoch : o.hochZiel, q: o.querZiel === null ? o.quer : o.querZiel };
      Object.keys(alle).slice(0, -40).forEach(function (k) { delete alle[k]; });
      localStorage.setItem("orbitdesk_plaetze", JSON.stringify(alle));
    } catch (e) {}
  }
  var BAHN_ACHSEN = ["hoch", "quer"];
  function orbitNeu(laneIndex, progress, kennung) {
    var p = Math.max(0, Math.min(1, progress || 0));
    var o = { laneIndex: laneIndex || 0, progress: p, targetProgress: null, maneuver: "CRUISE",
              kehre: null, vel: 0, tiefe: 0,
              hoch: 0, hochZiel: null, hochVel: 0, quer: 0, querZiel: null, querVel: 0 };   // Verschiebung der ganzen Bahn (#368)
    var platz = kennung ? plaetzeLesen()[kennung] : null;
    if (platz && isFinite(platz.p) && isFinite(platz.h) && platz.p !== null) {
      o.wunsch = Math.max(0.14, Math.min(0.84, platz.p)); o.hoch = Number(platz.h); o.quer = Number(platz.q) || 0;
    }
    return o;
  }
  // #342: Anflug als kritisch gedaempfte Feder - weich anfahren und abbremsen, Geschwindigkeit bleibt bei
  // erneutem Klick erhalten (kein Sprung). Exakte Loesung, daher stabil fuer jede Schrittweite.
  var ANFLUG_OMEGA = 2.6, TIEFE_VOLL = 0.12;
  function federSchritt(x, v, ziel, omega, dt) {
    var d = x - ziel, e = Math.exp(-omega * dt), c = v + omega * d;
    return { x: ziel + (d + c * dt) * e, v: (v - omega * c * dt) * e };
  }
  function bewegungRuhig() {
    return bewegungFaktor() === 0 ||
      (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  }
  // #423: Nach links geht es nur über eine Kehre: Halbkreis in die Tiefe, unten zurück, Halbkreis wieder nach vorn.
  // Der Flug endet mit der Nase nach rechts, das Schiff dreht also nie im Stand. Längen in Bahnanteilen.
  var KEHRE_RADIUS = 0.055, KEHRE_TEMPO = 0.15, STRECKE_TEMPO = 0.5, KEHRE_SCHUB = 0.6, KEHRE_BREMSE = 0.15;
  function kehreNeu(o, von, nach, tempo, flach) {
    o.kehre = { von: von, nach: nach, rechts: 0, q: 0, v: tempo || 0, flach: !!flach, rest: 0, restAb: 0, danach: null };
    o.maneuver = flach ? "HOLDING_LOOP" : "REPOSITION_LOOP";
  }
  function kehreTeile(k) {      // Ende des ersten Halbkreises, der Strecke nach links, des zweiten Halbkreises und des Flugs
    var A = Math.PI * KEHRE_RADIUS, B = A + Math.max(0, k.von - k.nach);
    return { A: A, B: B, C: B + A, L: B + A + k.rechts };
  }
  function kehreTiefe(k, q) {
    var T = kehreTeile(k), e = 0.45 * T.C, hub = k.flach ? 0 : Math.min(1, (k.von - k.nach) / TIEFE_VOLL);
    return q >= T.C ? 0 : hub * weich(q / e) * weich((T.C - q) / e);
  }
  function kehreLage(k, q) {      // p: Platz auf der Bahn, dx/dz: seitlicher Versatz und Tiefe des Bogens, gier: Kurs (0 = rechts)
    var T = kehreTeile(k), R = KEHRE_RADIUS, w, l;
    if (q < T.A) { w = q / R; l = { p: k.von, dx: R * Math.sin(w), dz: R * (1 - Math.cos(w)), gier: w }; }
    else if (q < T.B) { l = { p: k.von - (q - T.A), dx: 0, dz: 2 * R, gier: Math.PI }; }
    else if (q < T.C) { w = (q - T.B) / R; l = { p: k.nach, dx: -R * Math.sin(w), dz: R * (1 + Math.cos(w)), gier: Math.PI + w }; }
    else { l = { p: k.nach + (q - T.C), dx: 0, dz: 0, gier: 2 * Math.PI }; }
    l.tiefe = kehreTiefe(k, q) + (k.rest && q < T.C ? k.rest * (1 - weich(2 * (q - k.restAb) / (T.C - k.restAb))) : 0);
    return l;
  }
  function kehreUmlenken(o, ziel) {      // Neues Ziel mitten im Flug: Ort, Kurs und Tempo bleiben, nur der Weg danach ändert sich
    var k = o.kehre, T = kehreTeile(k), jetzt = kehreLage(k, k.q);
    if (k.q < T.B) {
      k.nach = Math.min(jetzt.p, ziel); k.rechts = Math.max(0, ziel - k.nach); k.flach = false; k.danach = null;
      k.rest = 0; k.rest = jetzt.tiefe - kehreTiefe(k, k.q); k.restAb = k.q;
      o.maneuver = "REPOSITION_LOOP";
    } else if (k.q < T.C) {
      k.danach = ziel < k.nach - 0.015 ? ziel : null;
      k.rechts = k.danach === null ? Math.max(0, ziel - k.nach) : 0;
    } else if (ziel >= jetzt.p) { k.rechts = ziel - k.nach; }
    else { kehreNeu(o, jetzt.p, ziel, k.v); }
  }
  function kehreSchritt(s, dt) {
    var o = s.orbit, k = o.kehre, T = kehreTeile(k), vz = KEHRE_TEMPO, alt = o.progress;
    if (k.q > T.A && k.q < T.B) { vz = Math.sqrt(vz * vz + 2 * KEHRE_SCHUB * Math.min(k.q - T.A, T.B - k.q)); }
    else if (k.q > T.C) { vz = Math.sqrt(vz * vz + 2 * KEHRE_SCHUB * (k.q - T.C)); }
    vz = Math.min(vz, STRECKE_TEMPO, k.danach === null ? Math.sqrt(2 * KEHRE_BREMSE * Math.max(0, T.L - k.q)) : STRECKE_TEMPO);
    k.v = k.v > vz ? Math.max(vz, k.v - 1.5 * dt) : Math.min(vz, k.v + KEHRE_SCHUB * dt);
    k.q += Math.max(k.v, 0.01) * dt;
    if (k.q >= T.L - 0.0002) {
      if (k.danach !== null) { kehreNeu(o, k.nach, k.danach, k.v); return; }
      orbitAnkommen(s, k.nach + k.rechts);
      return;
    }
    var l = kehreLage(k, k.q);
    o.progress = l.p; o.tiefe = l.tiefe; o.vel = (l.p - alt) / dt;
    s.fort = l.p; s.ziel = o.targetProgress !== null ? o.targetProgress : l.p;
  }
  function orbitAnkommen(s, p) {
    var o = s.orbit;
    o.kehre = null; o.progress = p; s.fort = p; s.ziel = p;
    o.targetProgress = null; o.maneuver = "CRUISE"; o.vel = 0; o.tiefe = 0;
  }
  function orbitZielSetzen(s, zielProgress, hoch, quer) {
    if (!s) { return null; }
    if (!s.orbit) { s.orbit = orbitNeu(s.bahn || 0, s.fort || 0.4); }
    var ziel = Math.max(0.14, Math.min(0.84, zielProgress));
    var o = s.orbit;
    o.targetProgress = ziel; o.wunsch = ziel;   // wunsch bleibt nach der Ankunft: siehe shuttlesBauen
    o.wartePlatz = !!s.pr;                      // #423: auch ein wartender Pull Request behält den gewählten Platz
    if (hoch !== undefined) { o.hochZiel = hoch; o.querZiel = quer || 0; }
    if (bewegungRuhig()) { orbitSofort(s); return o; }      // Bewegung reduziert: ohne Flug direkt an den Zielpunkt
    if (o.kehre && o.kehre.q > 0) { kehreUmlenken(o, ziel); return o; }
    if (ziel < o.progress - 0.015) { kehreNeu(o, o.progress, ziel, Math.max(0, o.vel || 0)); return o; }
    o.kehre = null; o.maneuver = "CRUISE";
    // Faehrt das Schiff schon schnell auf das neue Ziel zu, bremst die Feder entsprechend kraeftiger,
    // damit es nicht ueber den Punkt hinausschwingt (kritisch gedaempft bleibt monoton, wenn |v| <= omega*Weg).
    var weg = Math.abs(o.progress - ziel), aufZiel = (ziel - o.progress) * (o.vel || 0) > 0;
    o.omega = aufZiel && weg > 1e-6 ? Math.max(ANFLUG_OMEGA, Math.abs(o.vel) / weg) : ANFLUG_OMEGA;
    return o;
  }
  function orbitSofort(s) {
    var o = s.orbit, k = o.kehre;
    orbitAnkommen(s, o.targetProgress !== null ? o.targetProgress : k ? k.nach + k.rechts : o.progress);
    BAHN_ACHSEN.forEach(function (a) { if (o[a + "Ziel"] !== null) { o[a] = o[a + "Ziel"]; o[a + "Ziel"] = null; o[a + "Vel"] = 0; } });
  }
  // #368: Eine Runde fliegt ein Shuttle nur über „Runde drehen“ in seiner Karte, nie von allein.
  function orbitRunde(s) {
    if (!s || !s.orbit || s.state !== "IN_ORBIT" || bewegungRuhig() || orbitAnflugAktiv(s.orbit)) { return false; }
    kehreNeu(s.orbit, s.orbit.progress, s.orbit.progress, 0, true);      // #423: ein waagerechter Kreis in die Tiefe
    return true;
  }
  function orbitAnflugAktiv(o) { return !!o && (o.hochZiel != null || o.querZiel != null || orbitLaengsAktiv(o)); }
  function orbitLaengsAktiv(o) { return !!o && (!!o.kehre || o.targetProgress !== null || Math.abs(o.vel || 0) > 0.0005); }
  function orbitSchritt(s, dtS, imLimit) {
    if (!s) { return; }
    if (!s.orbit) { s.orbit = orbitNeu(s.bahn || 0, s.fort || 0); }
    var o = s.orbit;
    if (!orbitAnflugAktiv(o)) { o.maneuver = "CRUISE"; o.progress = s.fort; return; }
    if (bewegungRuhig()) { orbitSofort(s); return; }
    var dt = Math.max(0.001, Math.min(0.1, dtS || 0.033)) * bewegungFaktor();
    BAHN_ACHSEN.forEach(function (a) {
      var ziel = o[a + "Ziel"];
      if (ziel == null) { return; }
      var f = federSchritt(o[a], o[a + "Vel"], ziel, ANFLUG_OMEGA, dt), da = Math.abs(ziel - f.x) < 0.002 && Math.abs(f.v) < 0.01;
      o[a] = da ? ziel : f.x; o[a + "Vel"] = da ? 0 : f.v; o[a + "Ziel"] = da ? null : ziel;
    });
    if (o.kehre) { kehreSchritt(s, dt); return; }
    if (!orbitLaengsAktiv(o)) { o.progress = s.fort; return; }
    var zielP = o.targetProgress !== null ? o.targetProgress : o.progress;
    var fp = federSchritt(o.progress, o.vel || 0, zielP, o.omega || ANFLUG_OMEGA, dt);
    o.progress = fp.x; o.vel = fp.v; s.fort = o.progress; s.ziel = zielP;
    if (Math.abs(zielP - o.progress) < 0.002 && Math.abs(o.vel) < 0.01) { orbitAnkommen(s, zielP); }
  }
  function orbitBanking(s) {      // Schräglage in die Kurve, am Anfang und Ende der Kurve null
    var k = s && s.orbit && s.orbit.kehre;
    return k ? -0.3 * Math.abs(Math.sin(kehreLage(k, k.q).gier)) * Math.min(1, k.v / KEHRE_TEMPO) : 0;
  }
  // ende orbitPhysik
  // #273: freier Rand neben dem Pult. Unter 96 px passt kein Text mehr, dann entfällt er.
  function pultRandMessen() {
    var rand = Math.max(0, Math.round(el("konsole").getBoundingClientRect().left));
    document.body.classList.toggle("pult-breit", rand < 96);
    document.body.style.setProperty("--pult-rand", rand + "px");
    if (!el("ticker").classList.contains("hidden")) { tickerPlatz(el("ticker"), el("leiste-links"), el("leiste-rechts"), el("konsole")); }      // #692: rückt mit, wenn das Pult aufgeht
  }
  if (window.ResizeObserver) {
    var randWache = new ResizeObserver(pultRandMessen);
    randWache.observe(el("konsole")); randWache.observe(el("ui"));
  }
  pultRandMessen();
  // #476: So hoch darf das Pult werden, ohne die Karten darüber zu verdecken. 34 px brauchen seine Knöpfe.
  function pultPlatz(pult, karten) {
    var unten = 0;
    karten.forEach(function (r) {
      if (r.height > 0 && r.right > pult.left && r.left < pult.right) { unten = Math.max(unten, r.bottom); }
    });
    return Math.max(PULT_KLEIN_AB, Math.floor(pult.bottom - unten - 34));
  }
  function pultPlatzMessen() {
    var karten = Array.prototype.map.call(document.querySelectorAll("#leiste-links .kont:not(.offen), #leiste-rechts .kont:not(.offen)"),
      function (k) { return k.getBoundingClientRect(); });
    el("konsole").style.setProperty("--pult-max", pultPlatz(el("konsole").getBoundingClientRect(), karten) + "px");
  }
  if (window.ResizeObserver) {
    var platzWache = new ResizeObserver(pultPlatzMessen);
    ["konsole", "ui", "leiste-links", "leiste-rechts"].forEach(function (id) { platzWache.observe(el(id)); });
  }
  pultPlatzMessen();
  // #481: Griff und Trenner hören auf die Maus. Der Finger zieht sie über dieselben Ereignisse.
  (function fingerZiehen() {
    var aktiv = null;
    function maus(ziel, art, ev) {
      ziel.dispatchEvent(new MouseEvent(art, { bubbles: true, cancelable: true, clientX: ev.clientX, clientY: ev.clientY, button: 0 }));
    }
    document.addEventListener("pointerdown", function (ev) {
      var griff = ev.pointerType !== "mouse" && ev.target.closest && ev.target.closest("#pult-griff, .trenner");
      if (griff && aktiv === null) { aktiv = ev.pointerId; maus(griff, "mousedown", ev); }
    });
    window.addEventListener("pointermove", function (ev) { if (ev.pointerId === aktiv) { maus(window, "mousemove", ev); } });
    ["pointerup", "pointercancel"].forEach(function (art) {
      window.addEventListener(art, function (ev) { if (ev.pointerId === aktiv) { aktiv = null; maus(window, "mouseup", ev); } });
    });
  })();
  function rechteck(id) {
    var r = el(id).getBoundingClientRect(), dpr = pixelDichte();
    return { x: r.left * dpr, y: r.top * dpr, w: r.width * dpr, h: r.height * dpr };
  }
  function bereich() {
    var o = rechteck("fenster"), a = rechteck("bucht-start"), z = rechteck("bucht-lande"), d = rechteck("konsole");
    if (o.w < 50 || a.w < 10) {
      a = { x: 0, y: o.y + o.h * 0.7, w: o.w * 0.15, h: o.h * 0.3 }; z = { x: o.x + o.w * 0.85, y: a.y, w: a.w, h: a.h };
    }
    return { x: o.x, y: o.y, w: o.w, h: o.h, start: a, lande: z, dock: d };
  }
  function weich(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }
  var FELD_AUS = 0.12, FELD_EIN = 0.88;
  function catmullPunkt(P, t) {
    // Catmull-Rom durch alle Wegpunkte; t in [0,1] ueber die ganze Punktkette.
    var nSeg = P.length - 1;
    var u = Math.max(0, Math.min(0.9999, t)) * nSeg;
    var iSeg = Math.floor(u), tK = u - iSeg;
    var q0 = P[Math.max(0, iSeg - 1)], q1 = P[iSeg],
        q2 = P[Math.min(nSeg, iSeg + 1)], q3 = P[Math.min(nSeg, iSeg + 2)];
    var t2 = tK * tK, t3 = t2 * tK;
    return {
      x: 0.5 * ((2 * q1.x) + (-q0.x + q2.x) * tK + (2 * q0.x - 5 * q1.x + 4 * q2.x - q3.x) * t2 +
                (-q0.x + 3 * q1.x - 3 * q2.x + q3.x) * t3),
      y: 0.5 * ((2 * q1.y) + (-q0.y + q2.y) * tK + (2 * q0.y - 5 * q1.y + 4 * q2.y - q3.y) * t2 +
                (-q0.y + 3 * q1.y - 3 * q2.y + q3.y) * t3)
    };
  }
  function bahnPunkt(b, s, fort) {
    var A = { x: b.start.x + b.start.w * 0.5, y: b.start.y + b.start.h * 0.68 };
    var D = { x: b.lande.x + b.lande.w * 0.5, y: b.lande.y + b.lande.h * 0.68 };
    var B = { x: b.x + b.w * 0.14, y: b.y + b.h * 0.88 }, C = { x: b.x + b.w * 0.86, y: b.y + b.h * 0.88 };
    var hoehe = b.y + b.h * (0.16 + 0.54 * s.bahn);
    var L0 = { x: b.x + b.w * 0.08, y: hoehe }, L1 = { x: b.x + b.w * 0.92, y: hoehe };
    // #194: durchgehend gerundete Bahn (Catmull-Rom durch alle Wegpunkte) - keine Ecken mehr.
    // #194: Bahn nach Sebastians Beschreibung - links aus dem Hangar, Linkskurve, schmale Rechtskurve,
    // fast gerade ueber das Fenster, am rechten Rand leicht hinaus, Rechts- dann Linkskurve in die Bucht.
    var laneY = b.y + b.h * Math.max(0.08, Math.min(0.80, 0.30 + 0.22 * s.bahn - ((s.orbit && s.orbit.hoch) || 0) * 0.41));
    var L0 = { x: b.x + b.w * 0.30, y: laneY }, L1 = { x: b.x + b.w * 0.70, y: laneY };
    // #194: Bahn nach Sebastians Beschreibung - links aus dem Hangar, Linkskurve, schmale Rechtskurve,
    // fast gerade ueber das Fenster, am rechten Rand leicht hinaus, Rechts- dann Linkskurve in die Bucht.
    var B1 = { x: b.x + b.w * 0.085, y: b.y + b.h * 0.80 };
    var B2 = { x: b.x + b.w * 0.13, y: laneY + b.h * 0.10 };
    var C1 = { x: b.x + b.w * 0.86, y: laneY + b.h * 0.05 };
    var C2 = { x: b.x + b.w * 0.94, y: laneY + b.h * 0.19 };
    var C3 = { x: b.x + b.w * 0.97, y: laneY + b.h * 0.36 };
    var P = [A, B1, B2, L0, L1, C1, C2, C3, D];
    // #240: Rueckweg - im Kreis am Ziel vorbei, unten nach links, links wieder hoch zum Start.
    if (fort > 1) {
      var R0 = { x: b.x + b.w * 0.88, y: b.y + b.h * 1.04 };
      var R1 = { x: b.x + b.w * 0.55, y: b.y + b.h * 1.02 };
      var R2 = { x: b.x + b.w * 0.10, y: b.y + b.h * 0.985 };
      var pr = catmullPunkt([D, R0, R1, R2, A], Math.min(fort, 2) - 1);
      pr.gr = 0.56; pr.draussen = true;
      return pr;
    }
    var p = catmullPunkt(P, fort);
    var gr = 0.64;
    if (fort <= FELD_AUS) { gr = 1.6 - 0.8 * (fort / FELD_AUS); }
    else if (fort > FELD_EIN) { gr = 0.86 + 0.7 * ((fort - FELD_EIN) / (1 - FELD_EIN)); }
    p.gr = gr; p.draussen = fort > FELD_AUS && fort < FELD_EIN;
    return p;
  }

  var blitz = 0;
  var bekannt = new Set(), startFrei = 0, parkSeit = 0;
  // #370: Flug vom Dock in den Orbit, danach dockt das nächste Shuttle an. Erst dann ist der nächste Start frei.
  var START_DAUER = 2800, ANDOCK_DAUER = 2600, KLAPPE_DAUER = 2000, PARK_EINHEIT = 0.895 / 2;
  var probe = /[?&]probeflug\b/.test(location.search) ?
    { kennung: "probe", name: "wt-probeflug", branch: "feat/orbitdesk-probe", projekt: "orbitdesk",
      harness: "claude", zustand: "orbit", state: "IN_ORBIT", ci: "", fort: 0, bahn: 0.44, phase: 1,
      orbit: null, taetig: { art: "schreiben", text: "Codet Feature …", harness: "claude" } } : null;
  var probeFest = (/[?&]probeflug=([0-9.]+)/.exec(location.search) || [0, -1])[1] * 1;
  function hallePolygon(punkte, stil) {
    cx.fillStyle = stil; cx.beginPath(); cx.moveTo(punkte[0][0], punkte[0][1]);
    for (var i = 1; i < punkte.length; i++) { cx.lineTo(punkte[i][0], punkte[i][1]); }
    cx.closePath(); cx.fill();
  }
  function weltraumZeichnen(b, w, h) {
    cx.fillStyle = "#02050c"; cx.fillRect(0, 0, w, h);
    var px = b.x + b.w * 0.55, py = b.y + b.h * 2.35, pr = b.h * 1.75;
    var atm = cx.createRadialGradient(px, py, pr * 0.96, px, py, pr * 1.12);
    atm.addColorStop(0, "rgba(100,185,255,.68)"); atm.addColorStop(1, "rgba(90,170,255,0)");
    cx.fillStyle = atm; cx.beginPath(); cx.arc(px, py, pr * 1.12, 0, 7); cx.fill();
    var pl = cx.createRadialGradient(px - pr * 0.25, py - pr * 0.55, pr * 0.2, px, py, pr);
    pl.addColorStop(0, "#316da3"); pl.addColorStop(0.6, "#133252"); pl.addColorStop(1, "#050d18");
    cx.fillStyle = pl; cx.beginPath(); cx.arc(px, py, pr, 0, 7); cx.fill();
  }
  function halleZeichnen(b, w, h, dpr, jetzt, betrieb) {
    var o = { l: b.x, r: b.x + b.w, o: b.y, u: b.y + b.h };
    var decke = cx.createLinearGradient(0, 0, 0, o.o);
    decke.addColorStop(0, "#0b1322"); decke.addColorStop(1, "#162338");
    hallePolygon([[0, 0], [w, 0], [o.r, o.o], [o.l, o.o]], decke);
    var wandL = cx.createLinearGradient(0, 0, o.l, 0);
    wandL.addColorStop(0, "#070c17"); wandL.addColorStop(1, "#182640");
    hallePolygon([[0, 0], [o.l, o.o], [o.l, o.u], [0, h]], wandL);
    var wandR = cx.createLinearGradient(w, 0, o.r, 0);
    wandR.addColorStop(0, "#070c17"); wandR.addColorStop(1, "#182640");
    hallePolygon([[w, 0], [o.r, o.o], [o.r, o.u], [w, h]], wandR);
    var boden = cx.createLinearGradient(0, o.u, 0, h);
    boden.addColorStop(0, "#1b2a44"); boden.addColorStop(1, "#0a1220");
    hallePolygon([[o.l, o.u], [o.r, o.u], [w, h], [0, h]], boden);
    cx.strokeStyle = "rgba(130,180,240,.13)"; cx.lineWidth = 1.5 * dpr;
    [0.22, 0.48, 0.74].forEach(function (f) {
      var xl = o.l * f, xr = w - (w - o.r) * f, yo = o.o * f, yu = h - (h - o.u) * f;
      cx.beginPath(); cx.moveTo(xl, yo); cx.lineTo(xl, yu); cx.lineTo(xr, yu); cx.lineTo(xr, yo); cx.lineTo(xl, yo); cx.stroke();
    });
    var mitte = (o.l + o.r) / 2;
    [-1, 1].forEach(function (seite) {
      for (var n = 0; n < 12; n++) {
        var f = n / 12, x = w / 2 + seite * w * 0.34 * (1 - f) + (mitte - w / 2) * f + seite * (o.r - o.l) * 0.34 * f;
        var y = h - (h - o.u) * f;
        var an = betrieb ? Math.max(0, Math.sin((f * 12 - jetzt / 90) * 0.7)) : 0.28;
        cx.fillStyle = "rgba(95,180,255," + (0.16 + 0.72 * an) + ")";
        cx.beginPath(); cx.arc(x, y, (2.4 - 1.4 * f) * dpr, 0, 7); cx.fill();
      }
    });
  }
  function feldZeichnen(b, dpr, jetzt) {
    var a = 0.05 + 0.025 * Math.sin(jetzt / 700) + blitz * 0.24;
    cx.fillStyle = "rgba(110,185,255," + a + ")"; cx.fillRect(b.x, b.y, b.w, b.h);
    var rand = cx.createLinearGradient(b.x, 0, b.x + b.w, 0);
    rand.addColorStop(0, "rgba(140,205,255,.82)"); rand.addColorStop(0.5, "rgba(140,205,255,.22)");
    rand.addColorStop(1, "rgba(140,205,255,.82)");
    cx.strokeStyle = rand; cx.lineWidth = 2.5 * dpr; cx.strokeRect(b.x, b.y, b.w, b.h);
    blitz *= 0.92;
  }
  function pultZeichnen(b, h, dpr) {
    var d = b.dock; if (!d || d.w < 10) { return; }
    var oben = d.y + d.h - 6 * dpr;
    var g = cx.createLinearGradient(0, oben, 0, h);
    g.addColorStop(0, "#182742"); g.addColorStop(1, "#050a14");
    hallePolygon([[d.x - 28 * dpr, oben], [d.x + d.w + 28 * dpr, oben], [d.x + d.w + 96 * dpr, h], [d.x - 96 * dpr, h]], g);
    cx.strokeStyle = "rgba(110,205,255,.45)"; cx.lineWidth = 1.8 * dpr;
    cx.beginPath(); cx.moveTo(d.x - 28 * dpr, oben); cx.lineTo(d.x + d.w + 28 * dpr, oben); cx.stroke();
  }
  function kondensstreifenZeichnen(b, s, dpr, istHover) {
    if (s.abflug != null || szene3d) { return; }
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    var f = imLimit ? "#7b8798" : farbe(s.harness);
    cx.strokeStyle = f;
    cx.globalAlpha = imLimit ? (istHover ? 0.34 : 0.12) : (istHover ? 0.56 : 0.24);
    cx.lineWidth = (istHover ? 2.4 : 1.2) * dpr;
    // #194: gestrichelte Gesamtbahn nur bei Hover zeigen - sonst liegen lauter Linien im Bild.
    if (istHover) {
      cx.setLineDash([4 * dpr, 6 * dpr]);
      cx.beginPath();
      for (var k = 0; k <= 30; k++) {
        var q = bahnPunkt(b, s, 0.12 + 0.76 * k / 30);
        if (k === 0) { cx.moveTo(q.x, q.y); } else { cx.lineTo(q.x, q.y); }
      }
      cx.stroke();
      cx.setLineDash([]);
    }
    cx.globalAlpha = 1;
  }
  function rotKurz(g) { var t = g.test ? testName(g.test) : g.pruefung; return t.length > 38 ? t.slice(0, 37) + "…" : t; }
  // #343: Plakette trennt Chat (aktiv / zuletzt / keiner) und GitHub-Phase; auch ohne Farbe eindeutig.
  function plakettenStand(s, imLimit) {
    var aktiv = s.taetig && s.fort < 0.999 ? s.taetig : null, z = aktiv ? null : letzterChatBeleg(s);
    var gelandet = s.zustand === "gelandet";
    var agent = aktiv ? (NAME[harnessSchluessel(aktiv.harness)] || aktiv.harness) : "";
    var chat = imLimit ? "⚠ " + (NAME[s.harness] || "Harness") + " im Limit · öffnen für Übergabe" :
      aktiv ? taetigWort(aktiv) + " · " + vorZeit(aktiv.zeit) :
      gelandet ? (z && s.fort < 0.999 ? zuletztWort(z) + (NAME[harnessSchluessel(z.harness)] || z.harness) + " · " + vorZeit(z.zeit) : "") : arbeitsLage(s).text;
    var github;
    if (s.zustand === "gelandet") {
      github = s.fort < 0.999 ? "Gemergt · im Landeanflug" : s.worktreeVorhanden ? "✓ Gelandet · Worktree aufräumen" : "✓ Gelandet";
    } else if (s.pr) {
      var ciText = s.ci === "gruen" ? s.pr.beleg && s.pr.beleg.art === "uebersprungen" ? "CI grün, Projekttests übersprungen" : "CI grün" : s.ci === "rot" ? "CI rot" : s.ci === "laeuft" ? "CI läuft" : "ohne CI";
      // #444: eine Aufgabe, eine Nummer. #431, #558: Freigabe und tatsächlicher Zustand bleiben getrennt.
      var widerrufen = s.rueckkehr || (!schwebt(s) && s.warteAufAbruf && board && s.warteAufAbruf === board.github_abruf);
      github = widerrufen ? "Freigabe zurückgenommen · " + (s.freigabeGrund || freigabeGrund(s)) :
        schwebt(s) && !imHangar(s) ? "Fliegt in den Hangar" :
        schwebt(s) && !pruefungBestanden(s) ? "Im Hangar · " + (freigabeWeg(s) ? s.freigabeGrund || freigabeGrund(s) : "Stand wird aktualisiert") :
        imHangar(s) ? "Im Hangar · " + mergePhase(s.pr, aktiv) :
        s.ci === "laeuft" ? "Wartet auf die Prüfung" :
        s.ci === "gruen" && s.pr.merge === "nachziehen" && !s.pr.entwurf ? "Wartet · Branch aktualisieren" :
        standVeraltetFuerEinflug(s) ? "Vor dem Schild · Stand veraltet" :
        s.ci === "rot" && board && (board.ci_gruende || {})[s.pr.nummer] ? "Prüfung rot · " + rotKurz(board.ci_gruende[s.pr.nummer]) :
        s.ci === "gruen" && s.pr.merge === "bereit" && !s.pr.entwurf && !s.pr.freigabe_fehlt && !(aktiv && aktiv.art === "wartet") ? "Darf ich landen? · " + (s.pr.beleg && s.pr.beleg.art === "uebersprungen" ? "Projekttests übersprungen" : "Alles grün") :
        "Pull Request · " + ciText + " · " + mergePhase(s.pr, aktiv);
    } else {
      github = s.vermisst ? "Arbeitsplatz frei · Merge wird geprüft" :
        s.eigene === 0 && s.ungesichert === 0 ? "Noch nichts geändert" : "";
    }
    var wNr = s.issue || (s.branch && (/-(\d+)$/.exec(s.branch) || [])[1]);
    var wartetInfo = !gelandet && wNr && board && (board.wartende_issues || {})[wNr];      // #926
    if (wartetInfo) {
      github = "⏳ " + wartetInfo.text + (github ? " · " + github : "");
    }
    return { agent: agent, chat: chat, github: github, historisch: !!z,
             randHarness: aktiv ? s.harness : z ? harnessSchluessel(z.harness) : "" };
  }
  function plakettenAuswahl(alle) {
    if (texteAus) { alle.forEach(function (s) { s.plakette = null; }); return []; }      // auch keine unsichtbaren Klickflächen
    var kandidaten = alle.filter(function (s) { return s.abflug == null && !s.bereit && s.px != null && s.py != null; });
    kandidaten.sort(function (a, b) {
      function rang(s) {
        var r = 0;
        if (hoverShuttle === s || hervor === s.kennung) { r += 1000; }
        if (s.taetig && s.fort < 0.999) { r += 300; }
        if (ohneTreibstoff(s.harness)) { r += 200; }
        if (s.pr) { r += 120; }
        if (s.fort > FELD_AUS && s.fort < FELD_EIN) { r += 60; }
        return r;
      }
      return rang(b) - rang(a);
    });
    return kandidaten.slice(0, 8);
  }
  // #369: Erst nach oben, dann unter das Shuttle, dann zur Seite, bis nichts verdeckt wird.
  function plakettenPlatz(x, y, unten, breite, hoehe, bild, rand, andere) {
    function frei(px, py) {
      return !andere.some(function (r) { return !(px + breite < r.x || px > r.x + r.w || py + hoehe < r.y || py > r.y + r.h); });
    }
    for (var stufe = 0; stufe < 9; stufe++) {
      var seite = Math.ceil(stufe / 2) * (stufe % 2 ? 1 : -1) * breite * 0.6;
      var px = Math.max(rand, Math.min(bild - breite - rand, x + seite));
      for (var py = y; py >= rand; py -= hoehe + rand * 0.6) { if (frei(px, py)) { return { x: px, y: py }; } }
      if (frei(px, rand)) { return { x: px, y: rand }; }
      if (frei(px, unten)) { return { x: px, y: unten }; }
    }
    return { x: x, y: y, eng: true };
  }
  // Kontingent-Karten und Pult liegen über der Zeichnung: dort wäre eine Plakette unsichtbar. Shuttles bleiben frei (#368).
  function plakettenHindernisse(dpr, alle) {
    var schiffe = (alle || []).filter(function (s) { return s.px > 0 && imAktivenOrbit(s); }).map(function (s) {
      if (s.tor > 0 && s.heckHoehe) { var gr = s.heckHoehe / 0.18; return { x: s.px - gr * 0.5, y: s.py - s.heckHoehe, w: gr, h: 2 * s.heckHoehe }; }      // #660: groß vor dem Tor
      return { x: s.px - 20 * dpr, y: s.py - 11 * dpr, w: 40 * dpr, h: 22 * dpr };
    });
    return schiffe.concat(Array.prototype.map.call(document.querySelectorAll("#leiste-links .kont, #leiste-rechts .kont, #konsole"), function (k) {
      var r = k.getBoundingClientRect();
      return { x: r.left * dpr, y: r.top * dpr, w: r.width * dpr, h: r.height * dpr };
    }));
  }
  // #766: Jedes Shuttle vor dem Tor trägt seinen Stand selbst. Farbe und Füllung zeigen ihn, den Grund nennt die Zeile darüber.
  var TOR_TON = { gut: "#46d17a", laeuft: "#f5b942", schlecht: "#ff6b6b", offen: "#6b7a8c" };
  function torLichter(s) {
    if (s.zustand !== "schild" || !s.pr || !(vorDemTor(s) || schwebt(s))) { return []; }
    var ci = { gruen: "gut", rot: "schlecht", laeuft: "laeuft" }[s.ci] || "offen";
    var frei = pruefungBestanden(s) ? "gut" : s.pr.merge === "konflikt" ? "schlecht" : s.ci === "gruen" ? "laeuft" : "offen";
    return [["Prüfung" + (pruefZahl(s.pr) ? " " + pruefZahl(s.pr) : ""), ci], ["Freigabe", frei]];
  }
  function plaketteKurz(text, platz) {      // #868: lieber gekürzt als gestaucht
    if (cx.measureText(text).width <= platz) { return text; }
    while (text.length > 4 && cx.measureText(text + "…").width > platz) { text = text.slice(0, -1); }
    return text.trimEnd() + "…";
  }
  function funkspruchPlakette(s, dpr, w, belegt) {
    if (s.state === "CRANE_EXIT") { return; }
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    var st = plakettenStand(s, imLimit);
    // Aktiv: volle Harness-Farbe. Historisch: nur dezenter, gestrichelter Rand. Ohne Zuordnung: neutral.
    var farbeRand = imLimit ? "#f5b942" : st.randHarness ? farbe(st.randHarness) : "#6b7a8c";
    var issue = issueVon(s);
    var kopf = (issue ? "#" + issue.nummer + " " : "") + (s.projekt || s.name) + (st.agent ? " · " + st.agent : "");
    // #868: kleiner. Vor dem Tor zählt der Stand auf GitHub, im Orbit der Agent und eine Zeile Stand. Der Rest steht beim Antippen.
    var amTor = torLichter(s).length > 0, github = [st.github, s.pr && s.pr.spur && "Spur " + s.pr.spur].filter(Boolean).join(" · ");      // #664
    var zeilen = (amTor ? [github || st.chat] : [st.chat, github || (s.worktreeVorhanden && s.git)]).filter(Boolean);
    var schritte = amTor && s.pr.pruefungen ? s.pr.pruefungen.liste : [];
    var f1 = Math.round(11 * dpr), f2 = Math.round(10 * dpr);
    cx.font = "700 " + f1 + "px Segoe UI, sans-serif";
    var w1 = cx.measureText(kopf).width;
    cx.font = "500 " + f2 + "px Segoe UI, sans-serif";
    var lichter = torLichter(s), schritt = lichter.map(function (l) { return cx.measureText(l[0]).width + 22 * dpr; });
    var padX = 9 * dpr, dach = s.py - (s.heckHoehe || 12 * dpr), bw, bh, platz;
    function messen() {
      var w2 = Math.max.apply(null, [0].concat(zeilen.map(function (z) { return cx.measureText(z).width; })));
      bw = Math.min(220 * dpr, Math.max(w1, w2, schritt.reduce(function (n, b) { return n + b; }, 0) - 12 * dpr) + padX * 2 + 6 * dpr);
      bh = (19 + 13 * zeilen.length + (lichter.length ? 15 : 0) + (schritte.length ? 9 : 0)) * dpr;
      platz = plakettenPlatz(Math.max(8 * dpr, Math.min(w - bw - 8 * dpr, s.px - bw * 0.5)), Math.max(8 * dpr, dach - bh - 12 * dpr), s.py + (s.heckHoehe || 12 * dpr) + 12 * dpr, bw, bh, w, 8 * dpr, belegt);
    }
    if (lichter.length && w < 480 * dpr) { zeilen = []; }      // Handybreite: nur Name und Lichter, der Rest steht beim Antippen
    messen();
    if (platz.eng && lichter.length && zeilen.length) { zeilen = []; messen(); }
    if (platz.eng && lichter.length) { s.plakette = null; return; }      // läge nur unlesbar über einer anderen
    var bx = platz.x, by = platz.y;
    belegt.push({ x: bx, y: by, w: bw, h: bh });
    s.plakette = { x: bx, y: by, w: bw, h: bh };  // fuer Hover: Plakette zeigen, was das Symbol bedeutet
    // Feine Funk-Linie von Plakette zum Shuttle
    cx.save();
    cx.strokeStyle = farbeRand; cx.globalAlpha = imLimit ? 0.8 : 0.6; cx.lineWidth = 1.2 * dpr;
    var darunter = by > s.py;
    cx.beginPath(); cx.moveTo(bx + bw * 0.5, darunter ? by : by + bh);
    cx.lineTo(s.px, darunter ? 2 * s.py - dach : dach); cx.stroke();
    // Abgerundete halbtransparente Plakette
    var rad = 7 * dpr;
    cx.globalAlpha = 0.90;
    cx.fillStyle = imLimit ? "rgba(28, 22, 12, 0.90)" : "rgba(6, 17, 32, 0.86)";
    cx.beginPath();
    cx.moveTo(bx + rad, by); cx.lineTo(bx + bw - rad, by); cx.quadraticCurveTo(bx + bw, by, bx + bw, by + rad);
    cx.lineTo(bx + bw, by + bh - rad); cx.quadraticCurveTo(bx + bw, by + bh, bx + bw - rad, by + bh);
    cx.lineTo(bx + rad, by + bh); cx.quadraticCurveTo(bx, by + bh, bx, by + bh - rad);
    cx.lineTo(bx, by + rad); cx.quadraticCurveTo(bx, by, bx + rad, by);
    cx.closePath(); cx.fill();
    if (st.historisch && !imLimit) { cx.setLineDash([3 * dpr, 3 * dpr]); cx.globalAlpha = 0.55; }
    cx.strokeStyle = farbeRand; cx.lineWidth = (hoverShuttle === s ? 2.0 : 1.2) * dpr; cx.stroke();
    cx.setLineDash([]);
    // Harness-Leuchtpunkt links: voll nur bei belegter Aktivität, sonst hohler Ring
    cx.globalAlpha = 1;
    cx.beginPath(); cx.arc(bx + 8 * dpr, by + 10.5 * dpr, 3.2 * dpr, 0, 7);
    if (st.randHarness && !st.historisch) { cx.fillStyle = farbeRand; cx.fill(); }
    else { cx.strokeStyle = farbeRand; cx.lineWidth = 1.2 * dpr; cx.stroke(); }
    cx.fillStyle = "#eef7ff"; cx.font = "700 " + f1 + "px Segoe UI, sans-serif";
    cx.fillText(plaketteKurz(kopf, bw - 22 * dpr), bx + 15 * dpr, by + 13.5 * dpr);
    cx.font = "500 " + f2 + "px Segoe UI, sans-serif";
    zeilen.forEach(function (text, n) {
      cx.fillStyle = text === s.git || (imLimit && text === st.chat) ? "#ffd275" : text === st.chat ? "#b8d9f8" : "#cfe3f5";
      cx.fillText(plaketteKurz(text, bw - 16 * dpr), bx + 8 * dpr, by + (26.5 + 12.7 * n) * dpr);
    });
    var lx = bx + 11 * dpr, ly = by + (28.5 + 12.7 * zeilen.length) * dpr;
    lichter.forEach(function (l, n) {
      cx.fillStyle = cx.strokeStyle = TOR_TON[l[1]]; cx.lineWidth = 1.4 * dpr;
      cx.beginPath(); cx.arc(lx, ly - 3.5 * dpr, 3.2 * dpr, 0, 7);
      if (l[1] === "offen") { cx.stroke(); } else { cx.fill(); }
      cx.fillStyle = "#cfe3f5"; cx.fillText(l[0], lx + 7 * dpr, ly);
      lx += schritt[n];
    });
    if (schritte.length) {      // #961: kompakter Fortschrittsbalken statt vieler Einzelpunkte
      var teile = pruefBalkenTeile(schritte), tx = bx + padX, ty = ly + 4.5 * dpr, tb = Math.max(24 * dpr, bw - padX * 2), th = 4.5 * dpr, tr = th * 0.5;
      cx.save();
      cx.beginPath();
      cx.moveTo(tx + tr, ty); cx.lineTo(tx + tb - tr, ty); cx.quadraticCurveTo(tx + tb, ty, tx + tb, ty + tr);
      cx.quadraticCurveTo(tx + tb, ty + th, tx + tb - tr, ty + th); cx.lineTo(tx + tr, ty + th);
      cx.quadraticCurveTo(tx, ty + th, tx, ty + tr); cx.quadraticCurveTo(tx, ty, tx + tr, ty);
      cx.closePath();
      cx.fillStyle = "rgba(110, 150, 195, 0.24)"; cx.fill();
      cx.clip();
      var ox = tx;
      [[teile.gut, TOR_TON.gut], [teile.rot, TOR_TON.schlecht], [teile.laeuft, TOR_TON.laeuft]].forEach(function (seg) {
        if (!seg[0]) { return; }
        var sw = tb * seg[0];
        cx.fillStyle = seg[1]; cx.fillRect(ox, ty, sw, th);
        ox += sw;
      });
      cx.restore();
    }
    cx.restore();
  }
  function pruefBalkenTeile(liste) {      // #961: Anteile für den Fortschrittsbalken am Shuttle
    var n = (liste && liste.length) || 0, gut = 0, rot = 0, laeuft = 0;
    if (!n) { return { gut: 0, rot: 0, laeuft: 0, wartet: 0 }; }
    liste.forEach(function (p) {
      if (p.stand === "gut") { gut += 1; } else if (p.stand === "rot") { rot += 1; } else if (p.stand === "laeuft") { laeuft += 1; }
    });
    return { gut: gut / n, rot: rot / n, laeuft: laeuft / n, wartet: (n - gut - rot - laeuft) / n };
  }
  function shuttleZeichnen(p, s, t, dpr, winkel, istHover) {
    var ue = s.bereit ? null : uebergabeZustand(s.projekt, t);
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    var f = (ue && ue.farbe) || farbe(s.harness);
    var skal = Math.max(1.0, Math.min(cv.width, cv.height) / (860 * dpr));
    var g = 1.45 * dpr * p.gr * skal;
    var antrieb = imLimit ? 0 : (ue ? ue.antrieb : 1);
    cx.save(); cx.translate(p.x, p.y);
    // #194: Nase zeigt immer in Flugrichtung; nach links nur senkrecht spiegeln (nie auf dem Kopf,
    // nie waagerecht gespiegelt - das liess das Shuttle rueckwaerts wirken).
    if (Math.abs(winkel) > Math.PI * 0.5) {
      cx.rotate(winkel);
      cx.scale(1, -1);
    } else {
      cx.rotate(winkel);
    }
    var basis = cx.globalAlpha;
    if (!s.bereit && !imLimit) {
      // Rückwärtiger Strahl im lokalen Koordinatensystem, auch auf der Rückbahn.
      var schweif = cx.createLinearGradient(-57*g,0,-13.2*g,0);
      schweif.addColorStop(0,"transparent"); schweif.addColorStop(1,f);
      cx.fillStyle = schweif;
      [-1,1].forEach(function(seite) {
        var dy = seite * 8.4*g;
        cx.beginPath(); cx.moveTo(-57*g,dy); cx.lineTo(-13.2*g,dy-1.6*g);
        cx.lineTo(-13.2*g,dy+1.6*g); cx.closePath(); cx.fill();
      });
      // Harness-Aura + Antriebsglühen (leuchtet in Harness-Farbe)
      var aura = cx.createRadialGradient(0, 0, 4 * g, 0, 0, 36 * g);
      aura.addColorStop(0, f); aura.addColorStop(1, "rgba(0,0,0,0)");
      cx.globalAlpha = basis * (istHover ? 0.42 : 0.22) * Math.max(0.25, antrieb);
      cx.fillStyle = aura; cx.beginPath(); cx.arc(0, 0, 36 * g, 0, 7); cx.fill();
      var gl = 22 * g * (0.6 + 0.4 * antrieb);
      var glut = cx.createRadialGradient(-20 * g, 0, 0, -20 * g, 0, gl);
      glut.addColorStop(0, f); glut.addColorStop(1, "rgba(0,0,0,0)");
      cx.globalAlpha = basis * Math.min(1, (s.zustand === "gelandet" ? 0.18 : 0.72 + 0.25 * Math.sin(t / 120 + s.phase)) * antrieb);
      cx.fillStyle = glut; cx.beginPath(); cx.arc(-20 * g, 0, gl, 0, 7); cx.fill(); cx.globalAlpha = basis;
    }
    {
      // Star-Trek-Anmutung (#194): runder Rumpf mit zwei Plasma-Gondeln an Pylonen
      var rumpf = "#dce7f5";
      cx.fillStyle = rumpf;
      cx.beginPath(); cx.ellipse(0, 0, 12 * g, 4.6 * g, 0, 0, 7); cx.fill();
      cx.beginPath(); cx.moveTo(12.5 * g, 0); cx.lineTo(6 * g, -3.4 * g); cx.lineTo(6 * g, 3.4 * g); cx.closePath(); cx.fill();
      cx.strokeStyle = rumpf; cx.lineWidth = 1.8 * g;
      cx.beginPath(); cx.moveTo(-2 * g, -2.8 * g); cx.lineTo(-6 * g, -7.4 * g); cx.stroke();
      cx.beginPath(); cx.moveTo(-2 * g, 2.8 * g); cx.lineTo(-6 * g, 7.4 * g); cx.stroke();
      [-8.4, 8.4].forEach(function (gy) {
        cx.fillStyle = "#c3d2e6";
        cx.beginPath(); cx.ellipse(-7 * g, gy * g, 7.4 * g, 2.4 * g, 0, 0, 7); cx.fill();
        cx.fillStyle = f;
        // Triebwerksaustritt zeigt nach HINTEN (-x) - das Shuttle fliegt nach rechts.
        cx.beginPath(); cx.ellipse(-13.2 * g, gy * g, 2.2 * g, 2.2 * g, 0, 0, 7); cx.fill();
      });
      if (istHover || hervor === s.kennung) {
        cx.strokeStyle = imLimit ? "#f5b942" : f; cx.lineWidth = 2.2 * dpr;
        cx.beginPath(); cx.ellipse(-1 * g, 0, 13.5 * g, 11 * g, 0, 0, 7); cx.stroke();
      }
    }
    cx.restore();
    if (imLimit && Math.sin(t / 320) > 0) {
      cx.strokeStyle = "rgba(245,185,66,.85)"; cx.lineWidth = 1.6 * dpr;
      cx.setLineDash([4 * dpr, 4 * dpr]);
      cx.beginPath(); cx.arc(p.x, p.y, 24 * dpr * p.gr, 0, 7); cx.stroke();
      cx.setLineDash([]);
    }
  }
  function wellenformZeichnen(jetzt) {
    var w = wfCv.width, h = wfCv.height, mitte = h * 0.5;
    wfCx.clearRect(0, 0, w, h);
    var n = 32, st = w / n;
    for (var i = 0; i < n; i++) {
      var fenster = Math.sin((i / n) * Math.PI);
      var amp = ruf && !anrufSpricht      // #834: die Welle zeigt, was das Mikrofon wirklich hört
        ? (0.06 + 0.9 * Math.min(1, Math.sqrt(ruf.pegel || 0) * 3.2) * (0.6 + 0.4 * Math.abs(Math.sin(jetzt / 110 + i * 0.9)))) * fenster
        : anrufAktiv || ruf
        ? (0.24 + 0.72 * Math.abs(Math.sin(jetzt / (anrufSpricht ? 85 : 170) + i * 0.55))) * fenster
        : (0.10 + 0.13 * Math.sin(jetzt / 520 + i * 0.4)) * fenster;
      var bh = Math.max(2, amp * h * 0.88);
      wfCx.fillStyle = anrufSpricht ? "rgba(95,190,255,0.9)" : "rgba(245,172,72,0.88)";
      wfCx.fillRect(i * st + 1, mitte - bh * 0.5, Math.max(2, st - 2.5), bh);
    }
  }

  // #451: Nur, was nicht schon auf der Plakette steht. Tätigkeit, Programm und Dateizahl stehen dort.
  function commitText(betreff) { return String(betreff || "").replace(/^\w+(\([^)]*\))?!?:\s*/, ""); }
  function kurzinfoZeilen(s, issue) {
    var zeilen = [];
    if (issue && issue.kurz && issue.kurz.worum) { zeilen.push(["worum", issue.kurz.worum]); }
    if (s.zustand !== "gelandet" && !s.ohneBaum && Number.isInteger(s.eigene)) {
      (s.commits || []).forEach(function (c) { zeilen.push(["commit", zeitKurz(c.zeit) + "  " + commitText(c.betreff)]); });
      if (!s.eigene) { zeilen.push(["commit", "Noch keine Commits."]); }
      else if (s.ungesichert) {
        zeilen.push(["leise", "Seitdem " + s.ungesichert + (s.ungesichert === 1 ? " Datei" : " Dateien") + " geändert."]);
      }
    }
    if (s.pr) {
      var hl = landePlatz(s.pr.nummer);
      zeilen.push(["leise", "Pull Request " + s.pr.nummer + (hl ? " · 🛬 Landereihe Platz " + hl.platz + " · " + hl.hinweis : "")]);
    }
    return zeilen;
  }
  var hoverShuttle = null;
  // #494: Der erste Klick oder Tipp markiert nur und lässt die kleine Karte stehen, der zweite auf dasselbe Shuttle öffnet alles.
  var markiert = null, karteFuer = null;
  var karteZu = false;      // #602: Wer das markierte Shuttle fliegen lässt, will es sehen. Erneutes Antippen zeigt die Karte wieder.
  function markiertesShuttle() {
    return markiert ? shuttles.filter(function (s) { return s.kennung === markiert && (imAktivenOrbit(s) || schwebt(s)); })[0] || null : null;
  }
  function kurzinfoAktualisieren() {
    var box = el("kurzinfo"), s = hoverShuttle || (karteZu ? null : markiertesShuttle());
    karteFuer = s;
    if (!s) { box.classList.add("hidden"); return; }
    leeren(box);
    knoten("b", arbeitName(s), box);
    if (texteAus) {
      var st = plakettenStand(s, !s.bereit && ohneTreibstoff(s.harness));
      [st.agent, st.chat, st.github, s.worktreeVorhanden && s.git].filter(Boolean).forEach(function (t) { knoten("div", t, box); });
    }
    kurzinfoZeilen(s, issueVon(s)).forEach(function (z) { knoten("div", z[1], box, z[0]); });
    if (s.kennung === markiert && s.projekt) {      // #602: nur an der stehenden Karte, unter der Maus wandert sie mit
      var hin = knoten("button", "Kanban + Chat", box); hin.type = "button";
      hin.addEventListener("click", function (ev) {
        ev.stopPropagation();
        hoverShuttle = null; markiert = null; kurzinfoAktualisieren();
        fokusZeigen(s.projekt, arbeitDetail(s).harness);
      });
    }
    knoten("div", s.kennung === markiert ? "Nochmal antippen öffnet alles" : "Antippen markiert", box, "leise");
    box.classList.remove("hidden");
    kurzinfoSetzen();
  }
  // Unter dem Zeiger steht die Karte an der Maus, sonst neben dem markierten Shuttle. Sie bleibt immer ganz im Bild.
  function kurzinfoSetzen() {
    var box = el("kurzinfo"), dpr = pixelDichte(), beiMaus = !!hoverShuttle && hoverShuttle.kennung !== markiert;
    if (!karteFuer) { return; }
    var x = beiMaus ? maus.cx : karteFuer.px / dpr, y = beiMaus ? maus.cy : karteFuer.py / dpr, ab = beiMaus ? 14 : schwebt(karteFuer) ? 90 : 34;
    var links = x + ab + box.offsetWidth > innerWidth - 8 ? x - ab - box.offsetWidth : x + ab;
    box.style.left = Math.max(8, links) + "px";
    box.style.top = Math.max(8, Math.min(innerHeight - box.offsetHeight - 8, y - 18)) + "px";
  }
  function ziehZeichnen(dpr) {      // #602: Linie zum Ziel, solange gezogen wird
    var s = orbitZiehen, w = ziehWeg;
    if (!s || !w || !w.weit || s.px == null) { return; }
    var geht = !!orbitZielPunkt(w.x, w.y, s), x = w.x * dpr, y = w.y * dpr;
    cx.save();
    cx.strokeStyle = geht ? "#8fe3ff" : "#ff9c8f"; cx.lineWidth = 2 * dpr; cx.globalAlpha = 0.9;
    cx.setLineDash([7 * dpr, 6 * dpr]);
    cx.beginPath(); cx.moveTo(s.px, s.py); cx.lineTo(x, y); cx.stroke();
    cx.setLineDash([]);
    cx.beginPath(); cx.arc(x, y, 24 * dpr, 0, Math.PI * 2); cx.stroke();
    cx.beginPath(); cx.arc(x, y, 4 * dpr, 0, Math.PI * 2); cx.stroke();
    cx.restore();
  }
  function markierungZeichnen(jetzt, dpr) {
    ziehZeichnen(dpr);
    var s = markiertesShuttle();
    if (markiert && !s && !hoverShuttle && karteFuer) { kurzinfoAktualisieren(); }      // gelandet oder verschwunden
    if (!s || s.px == null) { return; }
    var r = (schwebt(s) ? 105 : 25) * dpr;
    cx.save();
    cx.strokeStyle = "#bfe6ff"; cx.lineWidth = 1.8 * dpr; cx.globalAlpha = 0.85;
    for (var i = 0; i < 4; i++) { cx.beginPath(); cx.arc(s.px, s.py, r, i * Math.PI / 2 + 0.45, (i + 1) * Math.PI / 2 - 0.45); cx.stroke(); }
    cx.restore();
    if (karteFuer === s) { kurzinfoSetzen(); }
  }

  // #494: Wer nur die Shuttles sehen will, blendet die Textkästen aus. Die Karte des markierten Shuttles bleibt.
  var texteAus = false;
  try { texteAus = localStorage.getItem("orbitdesk_texte_aus") === "1"; } catch (e) {}
  function texteStellen(aus) {
    texteAus = aus;
    try { if (aus) { localStorage.setItem("orbitdesk_texte_aus", "1"); } else { localStorage.removeItem("orbitdesk_texte_aus"); } } catch (e) {}
    el("texte-toggle").textContent = aus ? "Texte einblenden" : "Texte ausblenden";
    el("texte-toggle").setAttribute("aria-pressed", String(aus));
  }
  texteStellen(texteAus);
  el("texte-toggle").addEventListener("click", function () { texteStellen(!texteAus); kurzinfoAktualisieren(); });

