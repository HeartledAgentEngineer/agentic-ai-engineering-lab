  // --- 3D-Ebene (#154, Schritt 5): Three.js lokal; ohne WebGL bleibt die 2D-Szene unveraendert ---
  var szene3d = null, szene3dRect = null;
  function szene3dBauen() {
    if (!window.THREE || !window.WebGLRenderingContext) { return null; }
    var cv3 = el("orbit3d");
    if (!cv3) { return null; }
    var renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: cv3, alpha: true, antialias: sparWahl() !== "an" });
    } catch (e) { return null; }
    renderer.setClearColor(0x000000, 0);
    renderer.shadowMap.enabled = false;
    var szene = new THREE.Scene();
    var kamera = new THREE.PerspectiveCamera(38, 1, 0.1, 50);
    kamera.position.z = 2.9;
    szene.add(new THREE.AmbientLight(0x93b7d6, 0.85));
    var licht = new THREE.DirectionalLight(0xdcefff, 1.15);
    licht.position.set(-1.5, 2.5, 3); szene.add(licht);
    return {
      renderer: renderer, szene: szene, kamera: kamera, ringe: {}, kurven: {}, teile: {}
    };
  }
  function szene3dBahnKurve(bahn, aspekt) {
    var schluessel = (bahn || 0).toFixed(2) + ":" + aspekt.toFixed(2);
    if (szene3d.kurven[schluessel]) { return szene3d.kurven[schluessel]; }
    var yBasis = (0.5 - (bahn || 0)) * 0.78;
    var zBasis = -0.35 - (1 - (bahn || 0)) * 0.65;
    var span = aspekt * 0.94;
    var pts = [];
    for (var i = 0; i <= 8; i++) {
      var u = i / 8;
      var x = -span + u * span * 2;
      var bogen = Math.sin(u * Math.PI);
      pts.push(new THREE.Vector3(x, yBasis + bogen * 0.24, zBasis - (1 - bogen) * 0.35));
    }
    var kurve = new THREE.CatmullRomCurve3(pts);
    szene3d.kurven[schluessel] = kurve;
    return kurve;
  }
  // #368: Grenzen für verschobene Bahnen als Anteil der Bildhöhe (-1 unten, 1 oben): Fensterrand und Pult.
  var BAHN_OBEN = 0.82, BAHN_UNTEN = -0.72, BAHN_RAND = 0.05;
  // #683: So weit darf ein Shuttle auf dieser Bildhöhe zur Seite, damit es ganz im Glas bleibt.
  function bahnSeite(hoehe) { return 1 - 2 * glasEinzug((1 - hoehe) / 2 / szene3d.kamera.aspect) - BAHN_RAND; }
  function imGlas(p) {
    var halb = szene3dHalb(p.z), seite = bahnSeite(p.y / halb) * halb * szene3d.kamera.aspect;
    p.x = Math.max(-seite, Math.min(seite, p.x));
    return p;
  }
  function szene3dHalb(z) { return Math.tan(szene3d.kamera.fov * Math.PI / 360) * (szene3d.kamera.position.z - z); }
  function szene3dWeltPunkt(kurve, s, tOrbit) {
    var t = Math.max(0.001, Math.min(0.999, tOrbit));
    var p = kurve.getPoint(t).clone();
    var o = s && s.orbit;
    if (o && (o.hoch || o.quer)) {
      var halb = szene3dHalb(p.z);
      p.x += o.quer || 0;
      p.y = Math.max(BAHN_UNTEN * halb, Math.min(BAHN_OBEN * halb, p.y + (o.hoch || 0)));
      imGlas(p);
    }
    return p;
  }
  function szene3dFarbwert(schluessel) { return new THREE.Color(farbe(schluessel) || "#8b97a8"); }
  var MODELL_KLEIN = 0.105;
  function orbitKurs(richtung) { return Math.atan2(-richtung.z, richtung.x); }
  var ORBIT_NEIGUNG = 0.3;      // #655: gut 17 Grad, passend zur flachen Bahn im Bild; vorher 60
  function orbitLage(gier, nick, neigung) {
    // #423: Kurs, Steigen und Neigung getrennt. Der kürzeste Weg zwischen zwei Richtungen ging bei Gegenkurs über das Dach.
    // Rechts wie links ist die Oberseite zu sehen; quer dazu liegt das Schiff waagerecht.
    return new THREE.Quaternion().setFromEuler(new THREE.Euler(ORBIT_NEIGUNG * Math.cos(gier) + neigung, gier, nick, "YZX"));
  }
  // Weicher Lichtschein, der immer zum Betrachter zeigt. Alle teilen sich ein gemaltes Bild.
  function lichtschein(THREE, ton, weite, kraft, x, y, z) {
    if (!lichtschein.bild && typeof document !== "undefined" && document.createElement) {
      var c = document.createElement("canvas"), k = c.getContext("2d"), v = k.createRadialGradient(64,64,0,64,64,64);
      c.width = c.height = 128;
      [[0,1],[0.12,0.62],[0.3,0.26],[0.6,0.07],[1,0]].forEach(function (p) { v.addColorStop(p[0], "rgba(255,255,255," + p[1] + ")"); });
      k.fillStyle = v; k.fillRect(0,0,128,128); lichtschein.bild = new THREE.CanvasTexture(c);
    }
    var schein = new THREE.Sprite(new THREE.SpriteMaterial({ map:lichtschein.bild || null, color:ton, opacity:kraft, transparent:true, depthWrite:false, blending:THREE.AdditiveBlending, toneMapped:false }));
    schein.name = "Lichtschein"; schein.scale.setScalar(weite); schein.position.set(x, y, z);
    return schein;
  }
  // #523: Licht im Orbit in satter Programmfarbe. Der helle Ton der Schilder wirkt an so kleinen Lichtern fast weiß.
  function lichtTon(ton) {
    var f = new THREE.Color(ton || "#8b97a8"), h = {};
    if (ton) { f.getHSL(h); f.setHSL(h.h, 1, 0.5); }
    return f;
  }
  function szene3dTeil(s) {
    var teil = szene3d.teile[s.kennung];
    if (teil) { return teil; }
    var gruppe = new THREE.Group();
    var farbwert = szene3dFarbwert(s.harness);
    var modell = shuttleModell(THREE,false);
    gruppe.add(modell);
    var duese = new THREE.ShaderMaterial({
      uniforms:{ton:{value:farbwert.clone()},staerke:{value:1}},
      transparent:true, depthWrite:false, blending:THREE.AdditiveBlending, side:THREE.DoubleSide,
      vertexShader:"varying float v; void main(){v=uv.y;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
      fragmentShader:"uniform vec3 ton;uniform float staerke;varying float v;void main(){float a=pow(1.-v,2.);gl_FragColor=vec4(mix(ton,vec3(1.),a*a*.35),min(1.,a*1.35)*staerke);}"
    });
    // Die lokale +X-Achse zeigt zur Nase. Die beiden Kegel enden nur hinter dem Heck.
    [-DUESE_Z,DUESE_Z].forEach(function(z) {
      var strahl = new THREE.Mesh(new THREE.ConeGeometry(DUESE_R,1.6,12,1,true),duese);
      strahl.rotation.z = Math.PI/2;
      strahl.position.set(-1.8,DUESE_Y,z);
      gruppe.add(strahl);
    });
    // #523: Schein an Düse und Gondel, damit die Programmfarbe auch aus der Ferne zu erkennen ist.
    var scheine = [];
    [-DUESE_Z,DUESE_Z].forEach(function (z) {
      [[-1.15,1.7,1],[-0.5,1.3,0.6],[0.15,1.0,0.4]].forEach(function (p) {
        var schein = lichtschein(THREE, farbwert, p[1], p[2], p[0], DUESE_Y, z + Math.sign(z)*0.16);
        gruppe.add(schein); scheine.push({mat:schein.material, kraft:p[2]});
      });
    });
    szene3d.szene.add(gruppe);
    var oberflaechen = new Set();
    modell.traverse(function(m) { if (m.material) { oberflaechen.add(m.material); } });
    var materialien = Array.from(oberflaechen, function(m) {
      return {mat:m, farbe:m.color.clone(), leuchten:m.emissiveIntensity};
    });
    teil = { gruppe:gruppe, duese:duese, scheine:scheine, materialien:materialien, grau:false };
    szene3d.teile[s.kennung] = teil;
    return teil;
  }
  // #342: tiefster Punkt des unteren Rueckflug-Bogens - unter allen sichtbaren regulaeren Bahnen,
  // aber ueber dem unteren Rand der Flugflaeche (Horizont, darunter liegen die Panels).
  var BOGEN_RAND_NDC = -0.80, BOGEN_ABSTAND_NDC = 0.10;
  function szene3dBogenBoden(p, t, aspekt, bahnen) {
    var kam = szene3d.kamera, halb = Math.tan(kam.fov * Math.PI / 360), ndcMin = 1;
    bahnen.forEach(function (b) {
      ndcMin = Math.min(ndcMin, szene3dWeltPunkt(szene3dBahnKurve(b.bahn || 0, aspekt), b, t).project(kam).y);
    });
    var ndcZiel = Math.max(BOGEN_RAND_NDC, ndcMin - BOGEN_ABSTAND_NDC);
    return ndcZiel * halb * (kam.position.z - p.z);
  }
  function szene3dBogen(p, t, aspekt, bahnen, anteil) {
    if (anteil > 0) { p.y -= anteil * Math.max(0, p.y - szene3dBogenBoden(p, t, aspekt, bahnen)); }
    return p;
  }
  function szene3dFlugPunkt(kurve, s, lage, aspekt, bahnen) {
    var spanne = FELD_EIN - FELD_AUS, t = Math.max(0, Math.min(1, (lage.p - FELD_AUS) / spanne)), welt = 1.88 * aspekt / spanne;
    var p = szene3dWeltPunkt(kurve, s, t);
    p.x += lage.dx * welt; p.z -= lage.dz * welt;
    return imGlas(szene3dBogen(p, t, aspekt, bahnen, lage.tiefe));
  }
  function szene3dRueckbahn(teil, s, kurve, aspekt, bahnen) {
    // Dezente gestrichelte Vorschau des unteren Bogens bis zum Zielpunkt
    var o = s.orbit, zeigen = !!o && !!o.kehre && !o.kehre.flach;
    if (!zeigen) { if (teil.rueckbahn) { teil.rueckbahn.visible = false; } return; }
    if (!teil.rueckbahn) {
      var geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(65 * 3), 3));
      teil.rueckbahn = new THREE.Line(geo, new THREE.LineDashedMaterial({
        color: farbe(s.harness) || "#8b97a8", dashSize: 0.035, gapSize: 0.03,
        transparent: true, opacity: 0.24, depthWrite: false }));
      szene3d.szene.add(teil.rueckbahn);
    }
    var k = o.kehre, ende = kehreTeile(k).L;
    var pos = teil.rueckbahn.geometry.attributes.position;
    for (var i = 0; i <= 64; i++) {
      var q = szene3dFlugPunkt(kurve, s, kehreLage(k, k.q + (ende - k.q) * i / 64), aspekt, bahnen);
      pos.setXYZ(i, q.x, q.y, q.z);
    }
    pos.needsUpdate = true;
    teil.rueckbahn.computeLineDistances();
    teil.rueckbahn.visible = true;
  }
  // #423: Der Rahmen ist eine Grenze. 2D-Bild und 3D-Bild werden an derselben Kante abgeschnitten.
  // #683: am Hangarbild gemessen, alles in Anteilen der Fensterbreite: [Tiefe unter der Oberkante, Einzug je Seite].
  var GLAS = [[0.0091, 0.1334], [0.1685, 0.0179], [0.2320, 0.0179], [0.3220, 0.0747]], GLAS_KERBE = [0.0180, 0.334, 0.354];
  function glasEinzug(tiefe) {
    for (var i = 1; i < GLAS.length - 1 && tiefe > GLAS[i][0]; i++) { }
    var a = GLAS[i - 1], c = GLAS[i];
    return a[1] + (c[1] - a[1]) * Math.max(0, Math.min(1, (tiefe - a[0]) / (c[0] - a[0])));
  }
  function fensterKante(fb) {
    var unten = Math.min(fb.h / fb.w, GLAS[3][0]), k = GLAS_KERBE, links = [[k[2], k[0]], [k[1], GLAS[0][0]]];
    GLAS.forEach(function (g) { if (g[0] < unten) { links.push([g[1], g[0]]); } });
    links.push([glasEinzug(unten), unten]);
    return links.concat(links.slice().reverse().map(function (p) { return [1 - p[0], p[1]]; }))
      .map(function (p) { return [p[0] * fb.w, p[1] * fb.w]; });
  }
  // #883: Ändert die Konsole die Fenstergröße, bleibt jedes Shuttle zuerst genau dort, wo es zu sehen war, und fliegt dann im Raum auf
  // seinen neuen Platz: nach hinten, wenn das Fenster kleiner wird, sonst wieder nach vorn. `p` ist der Platz auf der Bahn.
  var AUSWEICH_S = 0.55;
  function ausweichen(teil, p, fb, kamera, dt, ruhig) {
    var alt = teil.rahmen, w = teil.ausweg, steil = Math.tan(kamera.fov * Math.PI / 360);
    if (alt && (alt.x !== fb.x || alt.y !== fb.y || alt.w !== fb.w || alt.h !== fb.h)) {
      var war = teil.gezeigt.clone(), halb = steil * (kamera.position.z - war.z);
      var x = alt.x + (war.x / (halb * alt.w / alt.h) + 1) * alt.w / 2, y = alt.y + (1 - war.y / halb) * alt.h / 2;
      var tiefe = Math.max(0.6, (kamera.position.z - war.z) * fb.h / alt.h);      // näher heran: im kleineren Fenster gleich groß
      halb = steil * tiefe;
      w = new THREE.Vector3(((x - fb.x) / fb.w * 2 - 1) * halb * fb.w / fb.h, (1 - (y - fb.y) / fb.h * 2) * halb, kamera.position.z - tiefe).sub(p);
    }
    if (w) { w.multiplyScalar(Math.exp(-dt / AUSWEICH_S)); if (ruhig || w.length() < 0.002) { w = null; } }
    teil.ausweg = w;
    teil.rahmen = { x: fb.x, y: fb.y, w: fb.w, h: fb.h };
    teil.gezeigt = w ? p.clone().add(w) : p.clone();
    return teil.gezeigt.clone();
  }
  function weichtAus() { return !!szene3d && Object.keys(szene3d.teile).some(function (k) { return !!szene3d.teile[k].ausweg; }); }
  function szene3dZeichnen(jetzt, fb, alle, dpr) {
    var cv3 = el("orbit3d");
    var breite = Math.max(1, Math.round(fb.w / dpr)), hoehe = Math.max(1, Math.round(fb.h / dpr));
    var links = Math.round(fb.x / dpr), oben = Math.round(fb.y / dpr);
    if (!szene3dRect || szene3dRect.foto !== hangarFotoBereit || szene3dRect.dpr !== dpr || szene3dRect.w !== breite || szene3dRect.h !== hoehe || szene3dRect.x !== links || szene3dRect.y !== oben) {
      cv3.style.left = links + "px"; cv3.style.top = oben + "px";
      cv3.style.width = breite + "px"; cv3.style.height = hoehe + "px";
      cv3.style.clipPath = hangarFotoBereit ? "polygon(" + fensterKante(fb).map(function (p) {
        return (p[0] / dpr).toFixed(1) + "px " + (p[1] / dpr).toFixed(1) + "px"; }).join(",") + ")" : "none";
      szene3d.renderer.setPixelRatio(Math.min(dpr, 1.5)); szene3d.renderer.setSize(breite, hoehe, false);
      szene3d.kamera.aspect = breite / hoehe; szene3d.kamera.updateProjectionMatrix();
      szene3dRect = { x: links, y: oben, w: breite, h: hoehe, dpr: dpr, foto: hangarFotoBereit };
    }
    var aspekt = breite / hoehe, sichtbar = {}, bahnen = [];
    alle.forEach(function (s) {
      if (s.fort > FELD_AUS && s.fort < FELD_EIN) { bahnen.push(s); }
    });
    alle.forEach(function (s) {
      var imFenster = s.fort > FELD_AUS && s.fort < FELD_EIN && s.abflug == null && !(s.tor > 0);    // im Start und vor dem Tor zeigt es das große Modell
      if (!imFenster) { return; }
      var teil = szene3dTeil(s);
      teil.gruppe.scale.setScalar(MODELL_KLEIN);
      sichtbar[s.kennung] = true;
      var imLimit = !s.bereit && ohneTreibstoff(s.harness), ton = lichtFarbe(s);
      var kurve = szene3dBahnKurve(s.bahn || 0, aspekt);
      var tOrbit = Math.max(0, Math.min(1, (s.fort - FELD_AUS) / (FELD_EIN - FELD_AUS)));
      var o = s.orbit;
      var dtZ = teil.zeit ? Math.min(0.1, Math.max(0.001, (jetzt - teil.zeit) / 1000)) : 0.033;
      teil.zeit = jetzt;
      // #423: Der Kurs folgt der geflogenen Bahn, nicht der Differenz zweier Bilder. Ohne Kehre zeigt die Nase nach rechts.
      var lage = o && o.kehre ? kehreLage(o.kehre, o.kehre.q) : { p: s.fort, dx: 0, dz: 0, gier: 0, tiefe: 0 };
      var pBasis = szene3dFlugPunkt(kurve, s, lage, aspekt, bahnen);
      var bewegt = teil.zuletzt ? pBasis.clone().sub(teil.zuletzt) : null, tempo = bewegt ? bewegt.length() / dtZ : 0;
      teil.zuletzt = pBasis.clone();
      var tangente = kurve.getTangent(Math.max(0.001, Math.min(0.999, tOrbit))).normalize();
      // Steigen und Sinken höchstens schräg (#368); in Ruhe liegt das Shuttle waagerecht, auch weit außen (#602).
      var fahrt = Math.min(1, tempo / 0.9);      // wird schon beim Bremsen waagerecht, nicht erst nach der Ankunft
      teil.fahrt = teil.fahrt === undefined ? fahrt : teil.fahrt + (fahrt - teil.fahrt) * (1 - Math.exp(-dtZ * 5));
      var steigen = tempo > 0.02 ? Math.max(-0.6, Math.min(0.6, Math.atan2(bewegt.y, Math.hypot(bewegt.x, bewegt.z)))) : 0;
      var nickZiel = steigen * fahrt;
      teil.nick = teil.nick === undefined ? nickZiel : teil.nick + (nickZiel - teil.nick) * (1 - Math.exp(-dtZ * 5));
      teil.gruppe.quaternion.copy(orbitLage(lage.gier + orbitKurs(tangente) * teil.fahrt, teil.nick, orbitBanking(s)));
      var pNow = pBasis.clone();
      if (!bewegungRuhig()) { pNow.y += Math.sin(jetzt / (imLimit ? 1300 : 900) + s.phase) * 0.008; }   // Grundschweben nur in der Hoehe
      pNow = ausweichen(teil, pNow, fb, szene3d.kamera, dtZ, bewegungRuhig());
      teil.gruppe.position.copy(pNow);
      szene3dRueckbahn(teil, s, kurve, aspekt, bahnen);
      if (teil.grau !== imLimit || teil.ton !== ton) {
        teil.grau = imLimit; teil.ton = ton;
        teil.materialien.forEach(function(m) {
          m.mat.color.copy(m.farbe);
          m.mat.emissiveIntensity = m.leuchten;
          if (m.mat.name === "Licht") { lichtSetzen(m.mat, ton && lichtTon(ton)); }
        });
      }
      var licht = lichtTon(ton);
      teil.duese.uniforms.ton.value.copy(licht);
      var schubZiel = !ton || imLimit ? 0 : (hoverShuttle === s ? 1 : 0.9);           // ruhiger Antrieb ohne Flackern
      teil.schub = (imLimit || teil.schub === undefined) ? schubZiel : teil.schub + (schubZiel - teil.schub) * Math.min(1, dtZ * 5);
      teil.duese.uniforms.staerke.value = teil.schub;
      teil.scheine.forEach(function (l) { l.mat.color.copy(licht); l.mat.opacity = l.kraft * teil.schub; });
      var ndc = pNow.clone().project(szene3d.kamera);
      s.px = fb.x + (ndc.x * 0.5 + 0.5) * fb.w;
      s.py = fb.y + (1 - (ndc.y * 0.5 + 0.5)) * fb.h;
    });
    Object.keys(szene3d.teile).forEach(function (k) {
      if (!sichtbar[k]) {
        var weg = szene3d.teile[k];
        szene3d.szene.remove(weg.gruppe);
        if (weg.rueckbahn) { szene3d.szene.remove(weg.rueckbahn); weg.rueckbahn.geometry.dispose(); weg.rueckbahn.material.dispose(); }
        weg.gruppe.traverse(function (o) {
          if (o.geometry) { o.geometry.dispose(); }
          if (o.material) { o.material.dispose(); }
        });
        delete szene3d.teile[k];
      }
    });
    // Die zarte Bahnlinie gehört zum Shuttle und wandert mit seiner Höhe.
    alle.forEach(function (s) {
      if (!sichtbar[s.kennung]) { return; }
      var stand = [(s.bahn || 0).toFixed(2), aspekt.toFixed(2), ((s.orbit && s.orbit.hoch) || 0).toFixed(3), ((s.orbit && s.orbit.quer) || 0).toFixed(3)].join(":");
      var linie = szene3d.ringe[s.kennung];
      if (linie && linie.stand === stand) { return; }
      if (!linie) {
        linie = new THREE.Line(new THREE.BufferGeometry(),
          new THREE.LineBasicMaterial({ color: 0x5a7288, transparent: true, opacity: 0.10 }));
        linie.frustumCulled = false;
        szene3d.szene.add(linie); szene3d.ringe[s.kennung] = linie;
      }
      var kurve = szene3dBahnKurve(s.bahn || 0, aspekt), punkte = [];
      for (var i = 0; i <= 64; i++) { punkte.push(szene3dWeltPunkt(kurve, s, i / 64)); }
      linie.geometry.setFromPoints(punkte); linie.stand = stand;
    });
    Object.keys(szene3d.ringe).forEach(function (k) {
      if (sichtbar[k]) { return; }
      var linie = szene3d.ringe[k];
      szene3d.szene.remove(linie); linie.geometry.dispose(); linie.material.dispose();
      delete szene3d.ringe[k];
    });
    szene3d.renderer.render(szene3d.szene, szene3d.kamera);
  }
  // #368: Wohin gehört das Shuttle, damit es genau unter der Maus steht? fort = Lage auf der Bahn, hoch = Verschiebung der Bahn.
  function orbitZielPunkt(clientX, clientY, s) {
    var r = szene3d && szene3dRect && szene3dRect.w > 10 && szene3dRect.h > 10 ? szene3dRect : null, bahn = (s && s.bahn) || 0;
    var f = r || (function (k) { return { x: k.left, y: k.top, w: k.width, h: k.height }; })(el("fenster").getBoundingClientRect());
    var rx = (clientX - f.x) / Math.max(1, f.w), ry = (clientY - f.y) / Math.max(1, f.h);
    if (rx < 0 || rx > 1 || ry < 0 || ry > 1) { return null; }
    if (!r) {
      return { fort: Math.max(0.14, Math.min(0.84, FELD_AUS + rx * (FELD_EIN - FELD_AUS))),
               hoch: (0.30 + 0.22 * bahn - Math.max(0.08, Math.min(0.80, ry))) / 0.41 };
    }
    var aspekt = r.w / r.h, kurve = szene3dBahnKurve(bahn, aspekt), spanne = FELD_EIN - FELD_AUS;
    var t0 = (0.14 - FELD_AUS) / spanne, t1 = (0.84 - FELD_AUS) / spanne, q;
    for (var i = 0; i < 24; i++) {
      q = kurve.getPoint((t0 + t1) / 2);
      if (q.x / (szene3dHalb(q.z) * aspekt) < rx * 2 - 1) { t0 = (t0 + t1) / 2; } else { t1 = (t0 + t1) / 2; }
    }
    var hoehe = Math.max(BAHN_UNTEN, Math.min(BAHN_OBEN, 1 - 2 * ry)), seite = bahnSeite(hoehe);
    var quer = Math.max(-seite, Math.min(seite, rx * 2 - 1)) * szene3dHalb(q.z) * aspekt - q.x;
    return { fort: FELD_AUS + (t0 + t1) / 2 * spanne, quer: Math.abs(quer) < 0.005 ? 0 : quer,      // nur jenseits der Bahnenden
             hoch: hoehe * szene3dHalb(q.z) - q.y };
  }
  function orbitZielAuswahl() {
    var alle = probe ? shuttles.concat([probe]) : shuttles;
    if (hervor) {
      var gewaehlt = alle.filter(function (s) { return s.kennung === hervor; })[0];
      if (gewaehlt) { return gewaehlt.kennung === "probe" || imAktivenOrbit(gewaehlt) ? gewaehlt : null; }
    }
    return probe || null;      // #423: Ohne Auswahl fliegt nichts
  }
  szene3d = szene3dBauen();

  // #517: Schauflug. Das Demo-Shuttle nutzt Start, Kehre und Landung der echten, steht aber nur während des Zeichnens in der Liste.
  // Zähler, Klicks, Listen und Server sehen es deshalb nie.
  var demo = null, DEMO_FLUG = [[0.66, 0.30], "kreis", [0.20, -0.22], [0.52, 0.12], "kreis", [0.30, 0.34], [0.80, 0]];
  function demoStarten(jetzt) {
    if (demo) { demoEnde("Demo beendet"); return; }
    if (startRuhe()) { tickerZeigen("Demo braucht Bewegung: bitte in den Einstellungen einschalten"); return; }
    demo = { kennung: "demo", name: "demo", branch: "demo", projekt: "", harness: "", taetig: null, pr: null, ci: "", bereit: true, zustand: "orbit",
             state: "", stateSeit: 0, fort: 0, ziel: 0.22, bahn: 0.44, phase: 1, orbit: orbitNeu(0.44, 0), schritt: 0, uhr: jetzt,
             startZeit: Math.max(jetzt + KLAPPE_DAUER, startFrei) };
    startFrei = demo.startZeit + START_DAUER + ANDOCK_DAUER;
    delete kranFertig[flugKennung(demo)];
    demoKnopf(); tickerZeigen("Demo: Start, Rundflug und Landung");
  }
  function demoEnde(text) {
    demo = null; demoKnopf();
    if (text) { tickerZeigen(text); }
  }
  function demoKnopf() {
    el("demo-knopf").textContent = demo ? "■ Demo beenden" : "▶ Demo";
    el("demo-knopf").setAttribute("aria-pressed", String(!!demo));
  }
  function demoWeiter(jetzt) {      // nächste Figur, sobald die letzte ausgeflogen ist
    // Der Schauflug läuft immer in vollem Tempo: Was die Einstellung „langsam“ wegnimmt, kommt hier dazu.
    var faktor = bewegungFaktor(), rest = Math.min(1, Math.max(0, (jetzt - demo.uhr) / 1000)) * (1 - faktor);
    demo.uhr = jetzt;
    for (; faktor > 0 && rest > 0.0001 && demo.startZeit == null && orbitAnflugAktiv(demo.orbit); rest -= 0.1 * faktor) { orbitSchritt(demo, Math.min(0.1, rest / faktor), false); }
    if (kranFertig[flugKennung(demo)]) { delete kranFertig[flugKennung(demo)]; demoEnde("Demo gelandet"); return; }
    if (demo.startZeit != null || demo.zustand === "gelandet" || orbitAnflugAktiv(demo.orbit)) { return; }
    var figur = DEMO_FLUG[demo.schritt++];
    if (!figur) { demo.zustand = "gelandet"; }
    else if (figur === "kreis") { kehreNeu(demo.orbit, demo.fort, demo.fort, 0, true); }
    else { orbitZielSetzen(demo, figur[0], figur[1], 0); }
  }
  el("demo-knopf").addEventListener("click", function () { demoStarten(performance.now()); });

  // Nur was sich wirklich bewegt, braucht viele Bilder. Ein Pull Request, der auf CI oder Merge wartet, gehört nicht dazu:
  // Er hielt die Seite sonst dauerhaft auf höchster Bildrate (#345).
  function inBewegung(sh, jetzt) {
    if (sh.startZeit != null || (orbitAnflugAktiv(sh.orbit) && !bewegungRuhig())) { return true; }
    if (sh.zustand === "gelandet") { return !kranFertig[flugKennung(sh)]; }
    if (sh.pr && Math.abs(sh.ziel - sh.fort) > 0.002) { return true; }      // #431, #558: rückt vor oder verlässt Platz
    return sh.state === "APPROACH_RIGHT" && jetzt - (sh.stateSeit || 0) < 8000;
  }
  var zeichenPause = 16;
  function zeichnen(jetzt) {
    // #345: Bei langen Abständen schläft die Schleife, statt 60-mal je Sekunde nur nachzusehen.
    if (zeichenPause > 60 && !document.hidden) { setTimeout(function () { requestAnimationFrame(zeichnen); }, zeichenPause - 20); }
    else { requestAnimationFrame(zeichnen); }
    if (document.hidden) { return; }
    if (demo) { demoWeiter(jetzt); }
    var echte = shuttles;
    if (demo) { shuttles = echte.concat([demo]); }
    try { bildZeichnen(jetzt); } finally { shuttles = echte; }
  }
  function bildZeichnen(jetzt) {
    // Adaptives Frame-Pacing (#169, #345): Abstände in bildAbstand, bei Interaktion, Flug oder Landung 60 FPS.
    var schnell = anrufAktiv || (jetzt - (maus.bewegt || 0) < 1200) || klappeBewegt(jetzt) || weichtAus() || shuttles.some(function (sh) { return inBewegung(sh, jetzt); }) ||
      (!!probe && orbitAnflugAktiv(probe.orbit));   // #342: Anflug fluessig mit 60 FPS, Ruhe bleibt bei 30
    var dtS = Math.min(0.1, Math.max(0.008, (jetzt - (letztes || jetzt)) / 1000));
    var echtS = Math.min(1, Math.max(0, (jetzt - (letztes || jetzt)) / 1000));   // Landung in echter Zeit, auch bei wenigen Bildern
    zeichenPause = bildAbstand(schnell, sparWahl(), document.hasFocus(), bewegungRuhig());
    if (jetzt - letztes < zeichenPause - (zeichenPause > 60 ? 20 : 0)) { return; }
    letztes = jetzt;
    wellenformZeichnen(jetzt);

    var dpr = pixelDichte();
    if (cv.width !== Math.round(innerWidth * dpr) || cv.height !== Math.round(innerHeight * dpr)) {
      cv.width = Math.round(innerWidth * dpr); cv.height = Math.round(innerHeight * dpr);
    }
    var w = cv.width, h = cv.height, b = bereich();
    var betrieb = false, alle = shuttles;
    if (probe) {
      var vorher = probe.fort;
      if (orbitAnflugAktiv(probe.orbit)) {
        orbitSchritt(probe, dtS, false);
      } else {
        probe.fort = probeFest >= 0 ? probeFest : ((jetzt - start) / 26000) % 1;
        orbitSchritt(probe, dtS, false);
      }
      if (probe.fort < vorher) { vorher = 0; }
      if ((vorher < FELD_AUS) !== (probe.fort < FELD_AUS) || (vorher < FELD_EIN) !== (probe.fort < FELD_EIN)) { blitz = 1; }
      if (probe.fort < FELD_AUS || probe.fort > FELD_EIN) { betrieb = true; }
      alle = shuttles.concat([probe]);
    }
    alle.forEach(function (sh) { if (sh.kennung !== "probe") { zustandWeiter(sh, jetzt); } });
    rampeRegeln(alle, jetzt);
    var rampe = rampenSchiff(alle);
    shuttles.forEach(function (sh) {
      var leer = sh.zustand !== "gelandet" && ohneTreibstoff(sh.harness);
      sh.abflug = null; sh.orbitAnteil = 1;
      if (sh.startZeit != null) {
        var t = (jetzt - sh.startZeit) / START_DAUER;
        if (startRuhe() || leer || sh.zustand === "gelandet" || t >= 1) {
          sh.fort = (startRuhe() || leer || t > 2) ? sh.ziel : 0.22;
          sh.startZeit = null;
          if (t >= 1 && t < 1.5) { sh.ankunft = jetzt; }
        } else {
          sh.abflug = Math.max(0, t);
          sh.orbitAnteil = weich((t - 0.78) / 0.22);
          sh.fort = 0.22 * weich(t / 0.76);
          sh.orbit.progress = sh.fort;
          return;
        }
      }
      // #423, #558: Vorwärts im Orbit; bei zurückgenommener Landefreigabe ruhig zurück vor das Schild.
      var ziel = sh.zustand === "gelandet" ? 1 : Math.max(sh.ziel, sh.rueckkehr ? 0 : Math.min(sh.fort, IM_HANGAR));
      var vorher = sh.fort;
      if (sh.orbit && sh.orbit.kehre) { orbitSchritt(sh, dtS, leer); }      // auch vor der Landung erst zu Ende fliegen
      else if (sh.zustand === "gelandet") {
        var bis = sh === rampe && !(sh.orbit && sh.orbit.seite > 0.05) ? 1 : Math.max(sh.fort, 0.86);      // #546: erst zurück über den Platz, dann aufsetzen
        sh.fort = startRuhe() ? 1 : Math.min(bis, sh.fort + echtS * (sh.fort < FELD_EIN ? 0.1 : 0.055));
      } else if (orbitAnflugAktiv(sh.orbit)) {
        orbitSchritt(sh, dtS, leer);
      } else {
        // #240: laufende Arbeit kreist weiter - am Ziel in den Kreis, unten zurueck nach links, wieder hoch.
        var kreist = !sh.bereit && sh.zustand !== "gelandet" && sh.ci !== "rot" && !leer;
        if (kreist && sh.fort > 0.999) {
          sh.fort += dtS * 0.18 * bewegungFaktor();
          if (sh.fort >= 2) { sh.fort = 0.01; }
        } else if (startRuhe() && sh.pr) { sh.fort = ziel; }
        else if (!leer || sh.pr) {      // Vorrücken und Rückkehr vor das Schild gelten auch im Limit
          if (ziel < sh.fort) {
            sh.fort += Math.max((ziel - sh.fort) * (1 - Math.exp(-echtS * 1.6)), -echtS * 0.08);
          } else {
            sh.fort += Math.min((ziel - sh.fort) * (1 - Math.exp(-echtS * 1.2)), echtS * 0.055);
          }
          if (Math.abs(ziel - sh.fort) < 0.0005) { sh.fort = ziel; }
        }
        orbitSchritt(sh, dtS, leer);
      }
      if ((vorher < FELD_AUS) !== (sh.fort < FELD_AUS) || (vorher < FELD_EIN) !== (sh.fort < FELD_EIN)) { blitz = 1; }
      if ((sh.fort < FELD_AUS || sh.fort > FELD_EIN) && Math.abs(ziel - sh.fort) > 0.002) { betrieb = true; }
    });

    if (hangarFotoBereit) {
      var sk = Math.max(w / hangarBild.naturalWidth, h / hangarBild.naturalHeight);
      var dw = hangarBild.naturalWidth * sk, dh = hangarBild.naturalHeight * sk;
      var gx = (w - dw) * 0.5, gy = 0;
      cx.drawImage(hangarBild, gx, gy, dw, dh);
      var maxUnten = b.dock && b.dock.y > 120 * dpr ? b.dock.y - 6 * dpr : h * 0.45;
      var fbY = Math.max(10 * dpr, gy + dh * 0.08);
      var fbH = Math.max(110 * dpr, Math.min(dh * 0.39, maxUnten - fbY));
      var fb = {
        x: gx + dw * 0.16, y: fbY, w: dw * 0.68, h: fbH,
        start: { x: Math.max(8 * dpr, gx + dw * 0.015), y: fbY + fbH * 0.42, w: dw * 0.135, h: fbH * 0.54 },
        lande: { x: Math.min(w - dw * 0.145, gx + dw * 0.85), y: fbY + fbH * 0.42, w: dw * 0.135, h: fbH * 0.54 },
        dock: b.dock
      };
      cx.save();
      cx.beginPath();
      fensterKante(fb).forEach(function (p, i) { cx[i ? "lineTo" : "moveTo"](fb.x + p[0], fb.y + p[1]); });
      cx.closePath(); cx.clip();
      var sa = 0.025 + 0.018 * Math.sin(jetzt / 800) + blitz * 0.22;
      cx.fillStyle = "rgba(105,195,255," + sa.toFixed(3) + ")"; cx.fillRect(fb.x, fb.y, fb.w, fb.h);
      alle.forEach(function (sh) { kondensstreifenZeichnen(fb, sh, dpr, hoverShuttle === sh); });
      alle.forEach(function (sh) { if (sh.fort > FELD_AUS && sh.fort < FELD_EIN && !szene3d) { shuttleMalen(sh, fb, jetzt, dpr); } });
      cx.restore();
      blitz *= 0.91;
      var gelandetF = 0;
      alle.forEach(function (sh) {
        if (sh.fort <= FELD_AUS || sh.fort >= FELD_EIN || sh.tor > 0) {
          if (sh.fort >= 0.999) { sh.platz = gelandetF++; }
          shuttleMalen(sh, fb, jetzt, dpr);
        }
      });
      var belegtF = plakettenHindernisse(dpr, alle);
      plakettenAuswahl(alle).forEach(function (sh) { funkspruchPlakette(sh, dpr, w, belegtF); });
    } else {
      weltraumZeichnen(b, w, h);
      // Flugbahnen bleiben im Panoramafenster (#185): Start und Landung an den Fensterkanten,
      // nicht in der Halle. Die DOM-Buchten bleiben fuer die Beschriftung bestehen.
      b.start = { x: b.x + b.w * 0.01, y: b.y + b.h * 0.30, w: b.w * 0.12, h: b.h * 0.66 };
      b.lande = { x: b.x + b.w * 0.87, y: b.y + b.h * 0.30, w: b.w * 0.12, h: b.h * 0.66 };
      cx.save(); cx.beginPath(); cx.rect(b.x, b.y, b.w, b.h); cx.clip();
      alle.forEach(function (sh) { kondensstreifenZeichnen(b, sh, dpr, hoverShuttle === sh); });
      alle.forEach(function (sh) { if (sh.fort > FELD_AUS && sh.fort < FELD_EIN && !szene3d) { shuttleMalen(sh, b, jetzt, dpr); } });
      cx.restore();
      halleZeichnen(b, w, h, dpr, jetzt, betrieb);
      feldZeichnen(b, dpr, jetzt);

      var gelandetN = 0;
      alle.forEach(function (sh) {
        if (sh.fort <= FELD_AUS || sh.fort >= FELD_EIN || sh.tor > 0) {
          if (sh.fort >= 0.999) { sh.platz = gelandetN++; }
          shuttleMalen(sh, b, jetzt, dpr);
        }
      });
      pultZeichnen(b, h, dpr);
      var belegtN = plakettenHindernisse(dpr, alle);
      plakettenAuswahl(alle).forEach(function (sh) { funkspruchPlakette(sh, dpr, w, belegtN); });
    }
    if (szene3d) { szene3dZeichnen(jetzt, fb || b, alle, dpr); }
    geparkteZeichnen(fb || b, dpr);
    ladeshuttleZeichnen(fb || b, dpr, jetzt);
    markierungZeichnen(jetzt, dpr);
  }
  function imAktivenOrbit(sh) {
    return sh.zustand !== "gelandet" && sh.abflug == null &&
      sh.fort > FELD_AUS && sh.fort < FELD_EIN;
  }
  function shuttleGetroffen(sh, x, y, dpr) {
    return (imAktivenOrbit(sh) || schwebt(sh)) && sh.px != null && sh.py != null &&
      Math.hypot(sh.px - x, sh.py - y) < (schwebt(sh) ? 120 : 26) * dpr;
  }
  function shuttleMalen(s, b, jetzt, dpr) {
    var p = bahnPunkt(b, s, s.fort), p2 = bahnPunkt(b, s, Math.min(s.fort + 0.01, 1));
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    // #194: im Hangar steht kein Shuttle - sichtbar erst knapp hinter der Fensterkante.
    if (s.state !== "CRANE_EXIT" && s.fort <= FELD_AUS + 0.001) { s.px = -9999; s.py = -9999; return; }
    if ((s.zustand === "gelandet" || s.zustand === "schild") && (s.fort >= FELD_EIN || s.tor > 0)) {
      var park = hangarPlatz(b,dpr,true), anfang = Math.min(s.fort, FELD_EIN);
      var start = orbitUebergang(b,s,anfang,dpr);
      var t = torStrecke(s);
      var anflug = weich(t), abfahrt = 0;
      if (s.state === "CRANE_EXIT") {
        abfahrt = startRuhe() ? 1 : Math.min(1, Math.max(0, (jetzt - s.stateSeit) / KRAN_DAUER));
      }
      var breite = park.breite, fern = Math.min(breite * 0.45, (szene3d ? 36 : 63) * dpr);
      var groesse = breite / (1 + (breite / fern - 1) * (1 - anflug));
      var naehe = abfahrt * abfahrt;
      groesse *= 1 + 1.6 * naehe;      // #435: fliegt an uns vorbei nach hinten rechts, ohne Anheben
      s.heckHoehe = groesse * 0.18;
      s.px = start.x + (park.x - start.x) * weich(t / 0.72) + breite * 2.5 * naehe;
      s.py = start.y + (park.y - start.y) * weich((t - 0.18) / 0.82) + breite * 0.14 * naehe;
      if (s.zustand === "schild" && !startRuhe()) { s.py += Math.sin(jetzt / 1100 + s.phase) * 2 * dpr; }      // schwebt über dem Platz
      var warte = warteVersatz(b, dpr, park, (s.orbit && s.orbit.seite) || 0);
      s.px -= warte.x; groesse /= warte.tiefe; warte.tor = s.torSeite || 0;
      var flug = szene3d && hangarHolen() ? landeFlug(park, orbitAnschluss(b,s,anfang,dpr), t, abfahrt, warte) : null, boden = park.boden, versatz = 0;
      if (flug) {
        versatz = s.zustand === "schild" && !startRuhe() ? Math.sin(jetzt / 1100 + s.phase) * 2 * dpr : 0;
        groesse = breite / flug.tiefe; boden = flug.boden;
        s.heckHoehe = groesse * 0.18; s.px = flug.x; s.py = flug.y + versatz;
      }
      hangarSchatten(s.px,boden,groesse,(s.zustand === "schild" ? 0.35 * weich((t-TOR_T)/0.3) : weich((t-0.7)/0.3))*(1-weich(abfahrt)));
      if (flug) { raumMalen(flug, versatz, 0, lichtFarbe(s), t >= 1 && !abfahrt ? "lande" : s.tor === 1 && s.torSeite % 1 === 0 && s.fort < FELD_EIN ? "tor" + s.torSeite : ""); }
      else { shuttleRumpf(s.px,s.py,groesse,weich((t-0.5)*2),0,0,true,lichtFarbe(s)); }
      return;
    }
    if (s.fort > FELD_AUS && s.fort < FELD_EIN) {
      p.y += Math.sin(jetzt / (imLimit ? 1350 : 700) + s.phase) * (imLimit ? 5.0 : 2.5) * dpr;
    }
    // #194: Flugrichtung aus dem Unterschied zweier Bahnpunkte - gilt auch auf dem Rueckweg (fort 1..2).
    var vorne = bahnPunkt(b, s, Math.min(s.fort + 0.01, 2));
    var hinten = bahnPunkt(b, s, Math.max(0, s.fort - 0.01));
    var ddx = vorne.x - hinten.x, ddy = vorne.y - hinten.y;
    if (s.letzterPunkt && Math.hypot(p.x-s.letzterPunkt.x,p.y-s.letzterPunkt.y) > 0.01) {
      ddx = p.x-s.letzterPunkt.x; ddy = p.y-s.letzterPunkt.y;
    }
    s.letzterPunkt = {x:p.x,y:p.y};
    var winkel = (Math.abs(ddx) + Math.abs(ddy) < 0.001) ? 0 : Math.atan2(ddy, ddx);
    if (s.abflug != null) { cx.globalAlpha = s.orbitAnteil; }
    shuttleZeichnen(p, s, jetzt, dpr, winkel, hoverShuttle === s);
    cx.globalAlpha = 1;
    s.px = p.x; s.py = p.y;
  }

  var orbitZiehen = null;      // #423: gegriffenes Shuttle; es fliegt erst nach dem Loslassen
  var ziehWeg = null;          // #602: { x0, y0, x, y, weit } in Bildschirmpunkten, für Finger und Maus
  function hinfliegen(sh, x, y) {
    var ziel = sh && orbitZielPunkt(x, y, sh);
    if (!ziel) { return false; }
    maus.bewegt = performance.now();
    orbitZielSetzen(sh, ziel.fort, ziel.hoch, ziel.quer);
    platzMerken(flugKennung(sh), sh.orbit);
    if (sh.kennung !== "probe") { hervor = markiert = sh.kennung; }
    karteZu = true; hoverShuttle = null; kurzinfoAktualisieren();      // freie Sicht auf den Flug
    if (!el("detailkarte").classList.contains("steuerung")) { detailZeigen(null); }
    return true;
  }
  function ziehStart(x, y) {
    var dpr = pixelDichte();
    orbitZiehen = shuttles.filter(function (sh) { return imAktivenOrbit(sh) && shuttleGetroffen(sh, x * dpr, y * dpr, dpr); })[0] || null;
    ziehWeg = orbitZiehen ? { x0: x, y0: y, x: x, y: y, weit: false } : null;
  }
  function ziehBewegen(x, y) {
    if (!ziehWeg) { return; }
    ziehWeg.x = x; ziehWeg.y = y; maus.bewegt = performance.now();
    if (!ziehWeg.weit && Math.hypot(x - ziehWeg.x0, y - ziehWeg.y0) > 12) {
      ziehWeg.weit = true; karteZu = true; hoverShuttle = null; kurzinfoAktualisieren();
    }
  }
  // Ein Wisch erzeugt im Browser keinen Klick. Ein kurzes Tippen läuft weiter über den Klick.
  window.addEventListener("touchstart", function (e) {
    orbitZiehen = null; ziehWeg = null;
    if (e.touches.length !== 1 || (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag, #kurzinfo"))) { return; }
    ziehStart(e.touches[0].clientX, e.touches[0].clientY);
  }, { passive: true });
  window.addEventListener("touchmove", function (e) {
    if (!ziehWeg) { return; }
    if (e.touches.length !== 1) { orbitZiehen = null; ziehWeg = null; return; }
    if (e.cancelable) { e.preventDefault(); }      // sonst rollt die Seite unter dem Finger
    ziehBewegen(e.touches[0].clientX, e.touches[0].clientY);
  }, { passive: false });
  window.addEventListener("touchend", function (e) {
    var sh = orbitZiehen, weg = ziehWeg; orbitZiehen = null; ziehWeg = null;
    if (!sh || !weg || !weg.weit) { return; }
    if (e.cancelable) { e.preventDefault(); }
    hinfliegen(sh, weg.x, weg.y); dockZeigen();
  }, { passive: false });
  window.addEventListener("touchcancel", function () { orbitZiehen = null; ziehWeg = null; });
  window.addEventListener("mousedown", function (e) {
    if (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag, #kurzinfo")) { return; }
    ziehStart(e.clientX, e.clientY);
  });
  window.addEventListener("mousemove", function (e) {
    if (ziehWeg && e.buttons === 0) { orbitZiehen = null; ziehWeg = null; }      // außerhalb des Fensters losgelassen
    if (ziehWeg) { ziehBewegen(e.clientX, e.clientY); if (ziehWeg.weit) { return; } }
    if (e.target && e.target.closest && e.target.closest("#kurzinfo")) { return; }      // #602: nicht unter dem Finger neu bauen
    var dpr = pixelDichte();
    maus.x = e.clientX * dpr; maus.y = e.clientY * dpr; maus.cx = e.clientX; maus.cy = e.clientY;
    maus.bewegt = performance.now();
    if (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag")) {
      hoverShuttle = null;
    } else {
      var treffer = null;
      shuttles.forEach(function (sh) { if (shuttleGetroffen(sh, maus.x, maus.y, dpr)) { treffer = sh; } });
      if (!treffer) {
        shuttles.forEach(function (sh) {
          var p = sh.plakette;
          if (!p || !(imAktivenOrbit(sh) || schwebt(sh))) { return; }
          if (maus.x >= p.x && maus.x <= p.x + p.w && maus.y >= p.y && maus.y <= p.y + p.h) { treffer = sh; }
        });
      }
      hoverShuttle = treffer;
    }
    kurzinfoAktualisieren();
  });
  window.addEventListener("click", function (e) {
    if (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag")) { return; }
    var dpr = pixelDichte(), x = e.clientX * dpr, y = e.clientY * dpr, treffer = null;
    shuttles.forEach(function (sh) { if (shuttleGetroffen(sh, x, y, dpr)) { treffer = sh; } });
    var gegriffen = orbitZiehen, gezogen = !!ziehWeg && ziehWeg.weit; orbitZiehen = null; ziehWeg = null;
    if (gezogen && gegriffen) { hinfliegen(gegriffen, e.clientX, e.clientY); dockZeigen(); return; }      // auch über einem anderen Shuttle
    if (!treffer) {
      if (hinfliegen(gegriffen || orbitZielAuswahl(), e.clientX, e.clientY)) { return; }
    }
    var zweiter = !!treffer && markiert === treffer.kennung && !karteZu;
    karteZu = false;
    hervor = markiert = treffer ? treffer.kennung : null;
    dockZeigen();
    if (!zweiter) { kurzinfoAktualisieren(); return; }
    if (treffer) {
      hoverShuttle = null; markiert = null; kurzinfoAktualisieren();      // #451: verdeckt sonst die Karte
      var daten = arbeitDetail(treffer);
      if (treffer.zustand === "gelandet") { daten.issue = null; daten.zeilen = daten.zeilen.filter(function (z) { return !/^(Lage|Es fehlt):/.test(z); }); }
      daten.zeilen.push("Zustand: " + (imHangar(treffer) ? "Im Hangar · setzt nach dem Merge auf" : schwebt(treffer) ? "Fliegt in den Hangar" : ZUSTAND_TEXT[treffer.state] || "-"));
      daten.gelandet = treffer.zustand === "gelandet" && treffer.fort >= 0.999 && treffer.worktreeVorhanden;
      if (treffer.pr) { daten.url = treffer.pr.url; }
      if (treffer.state === "IN_ORBIT" && !ohneTreibstoff(treffer.harness)) { daten.runde = treffer.kennung; }
      detailZeigen(daten);
      var k = document.querySelector('[data-kennung="' + treffer.kennung.replace(/"/g, "") + '"]');
      if (k) { k.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    }
  });

