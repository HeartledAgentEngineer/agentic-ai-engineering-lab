"""#660: Shuttles mit Pull Request warten nach der Rechtskurve vor dem Hangartor und fliegen von dort ohne Sprung ein."""
from __future__ import annotations

import pytest

from orbitdesk import leitwarte_ui
from test_leitwarte_landung_sichtbar import _lauf
from test_leitwarte_startflug import _node


def _js() -> str:
    js = leitwarte_ui.render_js()
    return """
function startRuhe() { return ruhe; } var ruhe = false;
function schwebt(sh) { return sh.zustand === "schild" && sh.fort >= FELD_EIN && !sh.rueckkehr; }
""" + js[js.index("  var TOR_T = "):js.index("  function rampeRegeln(")] + """
function pr(nr, fort) { return { zustand: "schild", pr: { nummer: nr }, fort: fort, ziel: fort, startZeit: null, orbit: {}, bahn: 0.4 }; }
function bild(sh) { return landeFlug(platz, orbitAnschluss(b, sh, Math.min(sh.fort, FELD_EIN), 1), torStrecke(sh), 0, { x: 0, tiefe: 1, tor: sh.torSeite || 0 }); }
function laufen(alle, von, bis, dran) { for (var z = von; z <= bis; z += 33) { torWarten(alle, z, dran || null); } return z; }
platz = hangarPlatz(b, 1, true);
"""


@pytest.mark.parametrize("breit, hoch", [(1180, 780), (800, 1100), (1920, 1080)])
def test_wartet_mit_der_nase_nach_vorn_und_ohne_verdecken(breit, hoch):
    erg = _node(_js() + f"""
      cv.width = {breit}; cv.height = {hoch}; var h = hallenBild(); platz = hangarPlatz(null, 1, true);
      b = {{ x: h.x + h.b*0.16, y: h.h*0.08, w: h.b*0.68, h: h.h*0.39 }};
      var alle = [pr(1, 0.86), pr(2, 0.82), pr(3, 0.78), pr(4, 0.74)]; laufen(alle, 1000, 6000);
      console.log(JSON.stringify(alle.map(function (sh) {{ var f = bild(sh), n = new THREE.Vector3(1,0,0).applyQuaternion(f.lage);
        return {{ tor: sh.tor, x: f.x, y: f.y, e: f.einheit, vorn: n.z }}; }})));""")
    da = erg[:3]
    assert [e["tor"] for e in erg] == [1, 1, 1, 0], "das vierte kreist weiter, bis ein Platz frei wird"
    assert all(e["vorn"] > 0.85 for e in da), da
    for links, rechts in zip(da[1:], da):
        assert rechts["x"] - links["x"] > 1.15 * (rechts["e"] + links["e"]), "keins verdeckt das andere"
    assert all(e["x"] - 1.2 * e["e"] > 0 and e["x"] + 1.2 * e["e"] < breit for e in da), da


def test_weg_zum_tor_und_weiter_in_den_hangar_ohne_sprung():
    erg = _node(_js() + """
      var sh = pr(1, 0.86), alle = [sh], z = 1000, alt = null, weit = 0, dreh = 0, am_tor = null;
      function takt(dran) { torWarten(alle, z, dran); z += 33; var f = bild(sh);
        if (alt) { weit = Math.max(weit, Math.hypot(f.x - alt.x, f.y - alt.y)); dreh = Math.max(dreh, f.lage.angleTo(alt.lage)); } alt = f; }
      var anfang = orbitAnschluss(b, sh, 0.86, 1), erst = bild(sh);
      for (var i = 0; i < 150; i++) { takt(null); } am_tor = sh.tor;
      for (i = 0; i < 90; i++) { sh.fort = Math.min(0.98, sh.fort + 0.033 * 0.055); takt(sh); }
      console.log(JSON.stringify({ start: Math.hypot(erst.x - anfang.x, erst.y - anfang.y), am_tor: am_tor, weit: weit, dreh: dreh, tor: sh.tor, fort: sh.fort }));""")
    assert erg["start"] < 0.5 and erg["am_tor"] == 1 and erg["tor"] == 0 and erg["fort"] == pytest.approx(0.98)
    assert erg["weit"] < 14 and erg["dreh"] < 0.3, erg


def test_naechster_rueckt_erst_nach_wenn_das_tor_frei_ist():
    erg = _node(_js() + """
      var a = pr(1, 0.86), c = pr(2, 0.82), alle = [a, c], r = []; var z = laufen(alle, 1000, 6000); r.push(c.torSeite);
      a.ziel = 0.98; a.fort = 0.89; z = laufen(alle, z, z + 1500, a); r.push(c.torSeite);
      a.fort = 0.95; laufen(alle, z, z + 6000); r.push(c.torSeite, c.tor); console.log(JSON.stringify(r));""")
    assert erg == [1, 1, 0, 1]


def test_ohne_pull_request_und_ohne_3d_bleibt_alles_wie_es_war():
    erg = _node(_js() + """
      var s = pr(1, 0.5); s.pr = null; s.zustand = "arbeit"; var g = pr(2, 0.86), r;
      laufen([s], 1000, 5000); var merk = szene3d; szene3d = null; laufen([g], 1000, 5000); szene3d = merk;
      ruhe = true; var m = pr(3, 0.86); torWarten([m], 1000, null);
      console.log(JSON.stringify([s.tor || 0, g.tor || 0, m.tor]));""")
    assert erg == [0, 0, 1]


def test_markierung_am_tor_nennt_den_stand_und_weicht_limits_und_pult_aus():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function torStufen("):js.index("  function torAnzeige(")]
    erg = _node("""
function vorDemTor(sh) { return (sh.tor || 0) > 0; } function schwebt(sh) { return !!sh.drin; }
function pruefungBestanden(sh) { return !!sh.frei; } function freigabeGrund(sh) { return sh.pr.merge === "konflikt" ? "Konflikt mit main" : "main ist weiter"; }
""" + teil + """
var stufen = [["laeuft"], ["rot"], ["gruen", "konflikt"], ["gruen", "nachziehen"], ["gruen", "bereit", 1]].map(function (z) {
  return torStufen({ ci: z[0], pr: { merge: z[1] }, frei: z[2] }).slice(1).map(function (x) { return x.join(":"); }).join(" "); });
function sh(n, o) { return Object.assign({ n: n, zustand: "schild", pr: {}, abflug: null, fort: 0.86, torPlatz: n }, o); }
var erst = [torErstes([sh(1), sh(2)]), torErstes([sh(2, { tor: 1 }), sh(1, { tor: 1 })]).n, torErstes([sh(1, { tor: 1 }), sh(5, { drin: 1, fort: 0.98 })]).n];
var feld = { x: 100, y: 80, w: 800, h: 300, dock: { y: 500 } }, karte = { x: 850, y: 0, w: 150, h: 230 };
var p = torPlatzFrei(feld, 1, 1000, 60, 118, [karte]), eng = torPlatzFrei(Object.assign({}, feld, { dock: { y: 260 } }), 1, 1000, 60, 118, [karte]);
console.log(JSON.stringify({ stufen: stufen, erst: erst, y: p.y, rechts: p.x + p.w, eng: eng }));""")
    assert erg["stufen"] == ["CI läuft:laeuft Freigabe offen:offen", "CI rot:schlecht Freigabe offen:offen",
                             "CI grün:gut Konflikt mit main:schlecht", "CI grün:gut main ist weiter:laeuft", "CI grün:gut Freigabe da:gut"]
    assert erg["erst"] == [None, 1, 5], "ohne Wartenden keine Markierung, wer schon einfliegt geht vor"
    assert erg["y"] > 230 and erg["rechts"] < 1000 and erg["eng"] is None


def test_wer_schon_weiter_vorn_steht_als_sein_platz_wartet_trotzdem_am_tor():
    erg = _node(_js() + """
      var alle = [pr(1, 0.86), pr(2, 0.82), pr(3, 0.80)]; alle[2].ziel = 0.78;      // rückt auf, ein Shuttle fliegt nie zurück
      laufen(alle, 1000, 6000); console.log(JSON.stringify(alle.map(function (sh) { return sh.tor; })));""")
    assert erg == [1, 1, 1]


def test_auffrischen_laesst_das_shuttle_am_tor_stehen():
    """#709: Jeder neue Stand baut die Shuttles neu auf. Der Platz am Tor gehört dazu."""
    _lauf("""
laden(A, [], [{ nummer: 2, branch: A, ci: "gruen" }]);
Object.assign(shuttles[0], { fort: 0.86, tor: 1, torSeite: 1, torPlatz: 1, torZeit: 900 }); const vorher = shuttles[0];
laden(A, [], [{ nummer: 2, branch: A, ci: "laeuft" }]);
const s = shuttles[0]; assert.notEqual(s, vorher);
assert.deepEqual([s.fort, s.tor, s.torSeite, s.torPlatz, s.torZeit], [0.86, 1, 1, 1, 900]);
laden(A, [pr(2, A)]); assert.equal(shuttles[0].tor, 1, "auch der Einflug beginnt am Tor");
""")


def test_verlorene_freigabe_am_tor_loest_keine_neue_runde_aus():
    _lauf("""
const kehren = [], prStufe = p => p.merge === "bereit" ? "bereit" : "loesen"; globalThis.kehreNeu = (o, von, nach) => { kehren.push([von, nach]); o.kehre = {}; };
function faellt(tor) {
  shuttles = []; bekannt = new Set(); ersterBau = true;
  laden(A, [], [{ nummer: 2, branch: A, ci: "gruen", merge: "nachziehen", pr_commit: "c" }]);
  Object.assign(shuttles[0], { fort: 0.875, tor: tor, freigabeCommit: "c", startZeit: null, orbit: {} });
  rampeRegeln(shuttles, 5000); rampeRegeln(shuttles, 5033); return shuttles[0];
}
const s = faellt(1); assert.equal(kehren.length, 0); assert.equal(s.ziel, 0.875); assert.equal(s.fort, 0.875);
assert.equal(s.freigabeCommit, ""); assert.equal(s.rueckkehr, false, "sofort wieder bereit für die nächste Freigabe");
faellt(0); assert.equal(kehren.length, 1, "wer noch im Anflug ist, kehrt wie bisher um");
""")
