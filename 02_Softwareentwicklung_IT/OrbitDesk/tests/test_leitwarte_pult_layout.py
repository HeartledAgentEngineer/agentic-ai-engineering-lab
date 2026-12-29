"""Tests: Pult-Layout - ziehbare Trenner, keine Kopfbar, Scrollbalken (#194)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_kopfbar_ist_weg():
    assert "#energie { display:none !important; }" in _html()


def test_spalten_werden_am_trenner_gezogen():
    html = _html()
    js = _js()
    assert ".trenner { flex:0 0 14px; cursor:col-resize" in html
    assert '#konsole-kern { display:flex; gap:0; min-height:0; }' in html
    assert "function trennerNach(i)" in js
    assert "orbitdesk_spalten" in js
    assert "#spalten-regler" not in html


def test_scrollbalken_im_superagent_look():
    html = _html()
    assert "*::-webkit-scrollbar {" in html
    assert "*::-webkit-scrollbar-thumb { background:linear-gradient" in html


def test_antigravity_und_hermes_rechts():
    assert '|| s.indexOf("agy") >= 0' in _js()

def test_handy_zeigt_eine_spalte_und_merkt_sie_sich():      # 826
    import json
    import shutil
    import subprocess
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    code = js[js.index("  function handyReiter()"):js.index("  function layoutRegler()")]
    probe = """
    function knopf(n) { return { dataset: { spalte: n }, a: {}, setAttribute: function (k, w) { this.a[k] = w; }, addEventListener: function (e, f) { this.klick = f; } }; }
    var speicher = { orbitdesk_handy_spalte: START }, localStorage = { getItem: k => speicher[k] || null, setItem: (k, w) => { speicher[k] = w; } };
    var pult = { dataset: {} }, reiter = [knopf("kommt"), knopf("orbi"), knopf("da")];
    function el(id) { return id === "konsole" ? pult : { children: reiter }; }
    CODE
    handyReiter(); var anfang = pult.dataset.spalte; reiter[2].klick();
    process.stdout.write(JSON.stringify([anfang, pult.dataset.spalte, speicher.orbitdesk_handy_spalte, reiter.map(r => r.a["aria-selected"])]));
    """
    for start, erwartet in (("kommt", "kommt"), ("", "orbi"), ("unfug", "orbi")):
        lauf = subprocess.run([shutil.which("node"), "-"], input=probe.replace("CODE", code).replace("START", json.dumps(start)), capture_output=True, encoding="utf-8", timeout=20)
        assert lauf.stdout, lauf.stderr[-800:]
        assert json.loads(lauf.stdout) == [erwartet, "da", "da", ["false", "false", "true"]]
