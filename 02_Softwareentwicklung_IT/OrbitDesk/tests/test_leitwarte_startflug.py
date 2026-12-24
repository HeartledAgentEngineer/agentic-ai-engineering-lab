"""#370: Ein durchgehender Start vom Dock in den Orbit, runde Gondeln, das nächste Shuttle dockt von links hinten an."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from master_schalter import leitwarte_ui


def _js() -> str:
    return leitwarte_ui.render_js()


def _node(probe: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = _js()

    def stueck(von: str, bis: str) -> str:
        return js[js.index(von):js.index(bis)]

    quelle = "\n".join([
        "const THREE = require('./three.min.js'); var cx = null, hangarModell = null;",
        "THREE.WebGLRenderer = class { setSize(){} render(s,c){ c.updateMatrixWorld(); s.updateMatrixWorld(); } };",
        "function weich(t) { t = Math.max(0, Math.min(1, t)); return t*t*(3-2*t); }",
        "function orbitBanking() { return 0; }",
        "var FELD_AUS = 0.12, FELD_EIN = 0.88;",
        next(z for z in js.splitlines() if z.startswith("  var START_DAUER")),
        "var kamera = new THREE.PerspectiveCamera(38, 900/250, 0.1, 50); kamera.position.z = 2.9; kamera.updateMatrixWorld();",
        "var szene3d = { kamera: kamera, kurven: {} };",
        stueck("function shuttleModell(", "// Eigene Kamera"),
        stueck("  function hallenSpiegelung(", "  function hangarAnsicht("),
        stueck("  function orbitAnschluss(", "  function dockt("),
        stueck("  function szene3dBahnKurve(", "  function szene3dTeil("),
        "var b = { x: 260, y: 40, w: 900, h: 250 }, platz = { x: 280, y: 420, breite: 510 }, s = { bahn: 0.4 };",
        "var an = orbitAnschluss(b, s, 0.22, 1), park = parkLage();",
        probe,
    ])
    lauf = subprocess.run([node, "-"], input=quelle, cwd=Path(leitwarte_ui.__file__).parent / "vendor",
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_flug_beginnt_am_dock_und_endet_genau_beim_kleinen_modell():
    erg = _node("""
      var a = startFlug(platz, an, park, 0), e = startFlug(platz, an, park, 1);
      console.log(JSON.stringify([Math.hypot(a.x-platz.x, a.y-platz.y), a.einheit - platz.breite*PARK_EINHEIT, a.sicht.angleTo(park),
        Math.hypot(e.x-an.x, e.y-an.y), e.einheit - an.einheit, e.sicht.angleTo(an.sicht)]));""")
    assert max(abs(w) for w in erg) < 1e-3


def test_flug_springt_nirgends_und_wird_stetig_kleiner():
    erg = _node("""
      var vor = startFlug(platz, an, park, 0), weg = 0, dreh = 0, kleiner = true, n = 168;
      for (var i = 1; i <= n; i++) {
        var j = startFlug(platz, an, park, i/n);
        weg = Math.max(weg, Math.hypot(j.x-vor.x, j.y-vor.y)); dreh = Math.max(dreh, j.sicht.angleTo(vor.sicht));
        kleiner = kleiner && j.einheit < vor.einheit; vor = j;
      }
      console.log(JSON.stringify({ weg: weg, dreh: dreh, kleiner: kleiner }));""")
    assert erg["kleiner"] and erg["weg"] < 8 and erg["dreh"] < 0.05


def test_groesse_und_lage_passen_zur_orbitkamera():
    """Bug und Heck des großen Modells liegen am Ende dort, wo die Orbitkamera sie zeigt."""
    erg = _node("""
      var kurve = szene3dBahnKurve(0.4, 900/250), t = 0.10/0.76, ort = szene3dWeltPunkt(kurve, s, t, 0);
      var r = kurve.getTangent(t).normalize(), lage = orbitLage(orbitKurs(r), Math.asin(r.y), 0);
      function orbit(p) { var n = p.clone().multiplyScalar(MODELL_KLEIN).applyQuaternion(lage).add(ort).project(kamera);
        return [b.x + (n.x+1)*b.w/2, b.y + (1-n.y)*b.h/2]; }
      function gross(p) { var q = p.clone().applyQuaternion(an.sicht); return [an.x + q.x*an.einheit, an.y - q.y*an.einheit]; }
      var weit = [[1,-0.15,0],[-0.95,0,0],[-1,DUESE_Y,DUESE_Z],[-1,DUESE_Y,-DUESE_Z]].map(function (p) {
        var v = new THREE.Vector3(p[0],p[1],p[2]), o = orbit(v), g = gross(v); return Math.hypot(o[0]-g[0], o[1]-g[1]); });
      console.log(JSON.stringify([Math.max.apply(null, weit), an.einheit]));""")
    assert erg[0] < erg[1] * 0.35      # Weitwinkel am Bildrand streckt etwas, sichtbar springt nichts


def test_grosses_modell_ist_in_keiner_lage_abgeschnitten():
    erg = _node("""
      var max = 0;
      function pruefen(sicht) {
        lageAnsicht(sicht);
        hangarModell.halle.children[0].children.forEach(function (m) {
          var pos = m.geometry.attributes.position;
          for (var i = 0; i < pos.count; i += 3) {
            var p = new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(m.matrixWorld).project(hangarModell.kamera);
            max = Math.max(max, Math.abs(p.x), Math.abs(p.y));
          }
        });
      }
      [0.05, 0.4, 0.95].forEach(function (bahn) {
        var ziel = orbitAnschluss(b, { bahn: bahn }, 0.22, 1);
        for (var i = 0; i <= 10; i++) { pruefen(startFlug(platz, ziel, park, i/10).sicht); pruefen(andockFlug(platz, park, i/10).sicht); }
      });
      console.log(JSON.stringify(max));""")
    assert 0.3 < erg < 1


def test_naechstes_shuttle_kommt_von_links_hinten():
    erg = _node("""
      var a = andockFlug(platz, park, 0), e = andockFlug(platz, park, 1);
      console.log(JSON.stringify([a.x + a.einheit / PARK_EINHEIT / 2 < 0, a.y > platz.y, a.einheit > 1.8 * e.einheit,      // #435: außerhalb, nah am Betrachter
       
        Math.abs(e.x - platz.x) + Math.abs(e.y - platz.y) + e.sicht.angleTo(park) < 1e-3]));""")
    assert erg == [True, True, True, True]


def test_gondeln_sind_rund_flach_und_laufen_gerade_aus():
    erg = _node("""
      var modell = shuttleModell(THREE, true), gondeln = modell.children.filter(function (m) { return m.name === "Gondel"; });
      console.log(JSON.stringify(gondeln.map(function (m) {
        var pos = m.geometry.attributes.position, ringe = {}, hoch = 0, breit = 0, schief = 0;
        for (var i = 0; i < pos.count; i++) { var x = pos.getX(i).toFixed(3); (ringe[x] = ringe[x] || []).push([pos.getY(i), pos.getZ(i)]); }
        Object.values(ringe).forEach(function (r) {
          var y = r.map(function (p) { return p[0]; }), z = r.map(function (p) { return p[1]; });
          hoch = Math.max(hoch, Math.max.apply(null, y) - Math.min.apply(null, y)); breit = Math.max(breit, Math.max.apply(null, z) - Math.min.apply(null, z));
          schief = Math.max(schief, Math.abs((Math.max.apply(null, y) + Math.min.apply(null, y)) / 2 - DUESE_Y));
        });
        return { ecken: Math.min.apply(null, Object.values(ringe).map(function (r) { return r.length; })), hoch: hoch, breit: breit, schief: schief };
      })));""")
    assert len(erg) == 2
    for gondel in erg:
        assert gondel["ecken"] >= 16 and gondel["schief"] < 1e-6 and 0.6 < gondel["hoch"] / gondel["breit"] < 0.85


def test_kein_doppeltes_shuttle_und_naechster_start_wartet_aufs_andocken():
    js = _js()
    assert "&& s.abflug == null;    // im Start zeigt es das große Modell" in js
    assert "startFrei = n.startZeit + START_DAUER + ANDOCK_DAUER;" in js
    assert "var schnell = anrufAktiv" in js and "dockt(jetzt) ||" in js
