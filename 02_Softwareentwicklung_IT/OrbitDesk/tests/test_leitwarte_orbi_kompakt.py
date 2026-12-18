"""Tests: Orbi-Bereich kompakt (#186)."""


def _html():
    from master_schalter import leitwarte_ui
    return leitwarte_ui.render_html()


def test_gehirn_sitzt_in_der_anrufzeile():
    html = _html()
    assert 'for="orbi-brain"' in html
    assert 'id="orbi-brain"' in html
    assert 'id="orbi-gehirn"' not in html


def test_ueberschrift_ist_kurz():
    html = _html()
    assert ">Orbi<" in html
    assert "Orbi (Superagent)</span>" not in html


def test_schnellfragen_kleiner():
    html = _html()
    assert "#orbi .schnell button { font-size:.66rem" in html
    assert "#orbi-brain { flex:0 1 42%" in html


def test_schmales_pult_reserviert_platz_fuer_karten_und_modellwahl():
    html = _html()
    assert "#orbi { container-type:inline-size;" in html
    assert "#wellenform { flex:1 1 0; min-width:0;" in html
    assert "#orbi-brain { flex:0 0 165px;" in html
    schmal = html.split("@container (max-width:330px) {", 1)[1].split("@media", 1)[0]
    assert ".voice-box { flex-wrap:wrap;" in schmal
    assert "#wellenform { flex:1 1 50px;" in schmal
    assert "#orbi-brain { flex:1 0 100%;" in schmal
    pult = html.split("@media (max-width: 1180px) {", 1)[1].split("</style>", 1)[0]
    assert "grid-template-rows:max(290px, 24vh) 1fr;" in pult
    assert "#konsole { width:96vw;" in pult
