"""Tests: Shuttle-Form im Star-Trek-Stil (#194)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_2d_shuttle_hat_rumpf_und_zwei_gondeln():
    js = _js()
    assert "Star-Trek-Anmutung (#194): runder Rumpf mit zwei Plasma-Gondeln" in js
    assert "[-8.4, 8.4].forEach" in js
    assert "cx.ellipse(0, 0, 12 * g, 4.6 * g" in js


def test_3d_shuttle_hat_gondeln_mit_leuchtspitze():
    js = _js()
    assert "shuttleModell(THREE,true)" in js
    assert "shuttleModell(THREE,false)" in js
    assert "DUESE_Y = -0.30, DUESE_Z = 0.545" in js      # #443: tief und dicht am Rumpf
    assert "Plasmaduese" in js
    assert "duesenPositionen(hangarModell.kamera, breite)" in js
    assert "emissive: 0x00b8e6" in js


def test_kein_flugzeug_mehr():
    js = _js()
    assert "kein Star-Trek-Nachbau" not in js


def test_kabine_und_gondeln_in_beiden_detailstufen():
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from master_schalter import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("Geometrieprüfung benötigt Node")
    js = _js()
    modell = js[js.index("function shuttleModell("):js.index("// Eigene Kamera")]
    probe = """
const THREE=require('./three.min.js'), assert=require('node:assert/strict');
const nah=shuttleModell(THREE,true), fern=shuttleModell(THREE,false);
function messen(obj) {
    const rumpf=obj.getObjectByName('Kabine'), fenster=obj.getObjectByName('Frontglas');
    assert.ok(rumpf && fenster);
    const geo=rumpf.geometry.attributes.position, bug=[];
    for (let i=0;i<geo.count;i++) if (geo.getX(i)>0.99) bug.push(geo.getZ(i));
    assert.ok(Math.max(...bug)-Math.min(...bug)>0.62);
    let box=new THREE.Box3().setFromObject(rumpf);
    assert.ok(box.max.y-box.min.y>0.63);
    assert.ok(new THREE.Box3().setFromObject(fenster).getSize(new THREE.Vector3()).z>0.65);
    const duesen=obj.children.filter(m=>m.name==='Plasmaduese');
    assert.equal(duesen.length,2);
    for(const [i,m] of duesen.entries()){
        const c=new THREE.Box3().setFromObject(m).getCenter(new THREE.Vector3());
        assert.ok(Math.abs(c.z-[-DUESE_Z,DUESE_Z][i])<0.001 && Math.abs(c.y-DUESE_Y)<0.001 && c.x<-0.98);
    }
    const g=new THREE.Box3().setFromObject(obj.children.filter(m=>m.name==='Gondel')[1]);
    assert.ok(g.min.z<box.max.z && g.max.z<0.70 && g.max.y<-0.15);      // anliegend und tief, kein Steg nach außen
    return [...box.min.toArray(),...box.max.toArray()].map(v=>+v.toFixed(2));
}
assert.deepEqual(messen(nah),messen(fern));
assert.ok(nah.children.length>fern.children.length);
assert.ok(fern.children.length<=24);
"""
    subprocess.run([node, "-"], input=(modell+probe).encode(), cwd=Path(leitwarte_ui.__file__).parent / "vendor",
                   capture_output=True, check=True)


def test_beide_hangarkameras_zeigen_alle_modellpunkte():
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from master_schalter import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("Geometrieprüfung benötigt Node")
    js = _js()
    source = js[js.index("function shuttleModell("):js.index("function shuttleHeck(")]
    probe = """
const THREE=require('./three.min.js'),szene3d=true;
THREE.WebGLRenderer=class{setSize(){}render(s,c){c.updateMatrixWorld();s.updateMatrixWorld()}};
let maxX=0,maxY=0;
for(const vorne of [true,false]){
 for(let i=1;i<=101;i++){
   hangarAnsicht(vorne,i/101);
   for(const obj of hangarModell.halle.children[0].children){
     let pos=obj.geometry.attributes.position;
     for(let j=0;j<pos.count;j++) {
        const p=new THREE.Vector3().fromBufferAttribute(pos,j).applyMatrix4(obj.matrixWorld).project(hangarModell.kamera);
        maxX=Math.max(maxX,Math.abs(p.x));maxY=Math.max(maxY,Math.abs(p.y));
     }
   }
 }
}

if(!(maxX>0 && maxY>0 && Math.max(maxX,maxY)<1))process.exitCode=1;
"""
    subprocess.run([node, "-"], input=(source+probe).encode(), cwd=Path(leitwarte_ui.__file__).parent / "vendor",
                   check=True)


def test_licht_nur_bei_arbeitendem_programm():
    """#443: Farbe des arbeitenden Programms; wartend, treibend oder im Limit bleibt das Shuttle dunkel."""
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("benötigt Node")
    js = _js()
    quelle = js[js.index("function lichtFarbe("):js.index("function shuttleModell(")]
    probe = """
const assert=require('assert'); let limit=false;
const ohneTreibstoff=()=>limit, farbe=h=>({claude:'#f0905f',codex:'#46d17a'})[h];
assert.equal(lichtFarbe({harness:'claude',taetig:{art:'testen'}}),'#f0905f');
assert.equal(lichtFarbe({harness:'codex',taetig:{art:'schreiben'}}),'#46d17a');
assert.equal(lichtFarbe({harness:'claude',taetig:{art:'wartet'}}),'');
assert.equal(lichtFarbe({harness:''}),''); assert.equal(lichtFarbe({harness:'fremd'}),'');
limit=true; assert.equal(lichtFarbe({harness:'claude',taetig:{art:'testen'}}),'');
"""
    subprocess.run([node, "-"], input=(quelle + probe).encode(), check=True, timeout=30)
