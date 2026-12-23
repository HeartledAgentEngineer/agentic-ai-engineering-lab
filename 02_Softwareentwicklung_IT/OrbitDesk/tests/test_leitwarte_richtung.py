"""Tests: Shuttle zeigt mit dem Triebwerk nach hinten (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_2d_triebwerk_leuchtet_hinten():
    js = _js()
    assert "cx.ellipse(-13.2 * g, gy * g" in js
    assert "cx.ellipse(0.4 * g, gy * g" not in js


def test_3d_triebwerk_leuchtet_hinten():
    """Die echten Kegel müssen vom Düsenaustritt bis zur Spitze rückwärts zeigen."""
    import shutil
    import subprocess
    from pathlib import Path

    import pytest
    from master_schalter import leitwarte_ui

    js = _js()
    assert "strahl.position.set(-1.8,-0.035,z)" in js
    assert "pBasis.clone().sub(teil.zuletzt)" in js            # #342: Kurs ohne Grundschweben
    assert "teil.gruppe.quaternion.rotateTowards(zielLage" in js  # #342: weich, mit begrenzter Drehrate
    node = shutil.which("node")
    if not node:
        pytest.skip("Für den Geometrietest ist Node.js erforderlich")
    vendor = Path(leitwarte_ui.__file__).parent / "vendor"
    # Echte Modell-, Flug- und Szenenfunktionen mit der mitgelieferten Three.js
    # ausführen. Nur die Ausgabe auf den Bildschirm wird ersetzt.
    modell = js[js.index("function shuttleModell("):js.index("// Eigene Kamera")]
    szene = js[js.index("function szene3dFarbwert("):js.index("function orbitRayProgress(")]
    probe = """
const THREE = require('./three.min.js'), assert = require('node:assert/strict');
const farbe = () => '#16b777', el = () => ({style:{}}), orbitBanking = () => 0.31;
const szene3d = {szene:new THREE.Scene(), kamera:new THREE.PerspectiveCamera(),
    renderer:{render(){}}, ringe:{'0.00:1.00':true}, teile:{}};
const szene3dRect={x:0,y:0,w:100,h:100,dpr:1}, hoverShuttle=null;
const FELD_AUS=0.1, FELD_EIN=0.9;
const szene3dBahnKurve=()=>({getTangent:()=>new THREE.Vector3(1,0,0), getPoint:()=>new THREE.Vector3()});
let punkt, limit=false;
const szene3dWeltPunkt=()=>punkt.clone(), ohneTreibstoff=()=>limit;
const s={kennung:'probe',fort:0.5,phase:0}, rect={x:0,y:0,w:100,h:100};
// #342: Die Lage dreht weich und mit begrenzter Rate - nach kurzer gleichmaessiger Fahrt zeigt sie exakt.
let jetzt=1000;
punkt=new THREE.Vector3(0,0,0);
szene3dZeichnen(jetzt,rect,[s],1);
for(const xyz of [[1,0,0],[-1,0,0],[-1,0.3,0.5],[1,0.7,-1.5]]) {
    const v=new THREE.Vector3(...xyz).normalize();
    for(let i=0;i<90;i++) { punkt=punkt.clone().addScaledVector(v,0.01); jetzt+=33; szene3dZeichnen(jetzt,rect,[s],1); }
    const teil=szene3d.teile.probe, gruppe=teil.gruppe;
    gruppe.updateMatrixWorld(true);
    const jets=gruppe.children.filter(m=>m.material===teil.duese);
    assert.deepEqual(jets.map(m=>m.position.z),[-0.82,0.82]);
    {
        assert.ok(teil.duese.uniforms.staerke.value>0);
        for(const m of jets) {
            const h=m.geometry.parameters.height/2;
            const start=m.localToWorld(new THREE.Vector3(0,-h,0));
            const ende=m.localToWorld(new THREE.Vector3(0,h,0));
            const duese=gruppe.localToWorld(new THREE.Vector3(-1,-0.035,m.position.z));
            assert.ok(start.distanceTo(duese)<1e-6);
            assert.ok(ende.sub(start).normalize().dot(v)<-0.999);
        }
    }
}
limit=true;
punkt=new THREE.Vector3(1,1,1);
szene3dZeichnen(0,rect,[s],1);
assert.equal(szene3d.teile.probe.duese.uniforms.staerke.value,0);
for(const m of szene3d.teile.probe.materialien) {
    assert.equal(m.mat.color.getHSL({}).s,0);
    assert.equal(m.mat.emissiveIntensity,0);
}
limit=false;
szene3dZeichnen(0,rect,[s],1);
assert.ok(szene3d.teile.probe.materialien.every(m=>m.mat.color.equals(m.farbe)));
szene3dZeichnen(0,rect,[],1);
assert.equal(Object.keys(szene3d.teile).length,0);
"""
    subprocess.run([node, "-"], input=(modell + szene + probe).encode(),
                   cwd=vendor, check=True, timeout=60)
