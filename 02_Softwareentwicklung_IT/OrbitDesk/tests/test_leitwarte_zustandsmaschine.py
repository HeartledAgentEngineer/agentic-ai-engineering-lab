"""Tests: Shuttle-Zustandsmaschine und FIFO-Rampe (#168)."""


def _js():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_js()


def test_zustaende_und_zeiten_sind_definiert():
    js = _js()
    for teil in ("function zustandWeiter", "var KRAN_MS = 6000", "KRAN_DAUER = 1500",
                 "LOADING_LEFT", "IN_ORBIT", "APPROACH_RIGHT", "UNLOADING_RIGHT", "CRANE_EXIT",
                 "var ZUSTAND_TEXT"):
        assert teil in js, teil


def test_uebergaenge_nur_vorwaerts():
    js = _js()
    # Gelandet wird zu UNLOADING/CRANE und nie zurueck in den Orbit.
    assert 'if (s.state !== "UNLOADING_RIGHT" && s.state !== "CRANE_EXIT")' in js
    assert "jetzt - s.stateSeit >= KRAN_MS" in js


def test_fifo_rampe_haelt_weitere_shuttles_zurueck():
    js = _js()
    assert "function rampeRegeln" in js
    assert "sh.ziel = rampe ? 0.80 : 0.86;" in js
    assert 'alle.forEach(function (sh) { if (sh.kennung !== "probe") { zustandWeiter(sh, jetzt); } });' in js


def test_kran_raeumt_nach_der_landung_ab():
    js = _js()
    assert "kranFertig[sh.name] = true" in js
    assert "delete kranFertig[k]" in js
    assert 'if (s.state === "CRANE_EXIT")' in js


def test_detailkarte_zeigt_den_zustand():
    js = _js()
    assert '"Zustand: " + (ZUSTAND_TEXT[treffer.state] || "-")' in js


def test_merge_landet_auch_wenn_der_worktree_schon_entfernt_wurde():
    js = _js()
    assert 'zustandVon(alt) === "gelandet"' in js
    assert "fluege.push(alt)" in js
    assert 'if (s.fort < 0.999) { return "Gemergt · im Landeanflug"; }' in js
    assert 's.worktreeVorhanden ? "✓ Gelandet · Worktree aufräumen" : "✓ Gelandet"' in js
    assert 'sh.zustand !== "gelandet" && sh.state === "APPROACH_RIGHT"' in js
