"""Orbis Stimmen im Browser (#772): Prüfung vor dem Versand und der Weg vom Tablet bis zum Ton. Kein echter Sprachdienst."""
import http.client
import json
import threading

import pytest

from orbitdesk import leitwarte_ui, mobile_server, orbi_stimme as os_, sprach_agent, tablet_zugang as tz

TOKEN = "t" * 40


def test_prueft_vor_dem_versand(monkeypatch, tmp_path):
    gerufen, datei = [], tmp_path / "x.pcm"
    datei.write_bytes(b"\1\0" * 400)

    def erzeugen(text, profil):
        gerufen.append((text, profil[2]))
        return datei
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: "gesperrt" if "geheim" in k["text"] else None)
    assert os_.ton("Hallo", "erinome", erzeugen) == datei.read_bytes() and gerufen == [("Hallo", "erinome")]
    for text, stimme, status in (("", "klaus", 400), (None, "klaus", 400), ("x" * 601, "klaus", 413), ("Hallo", "fremd", 400), ("Hallo", ["klaus"], 400), ("geheim", "klaus", 403)):
        with pytest.raises(os_.StimmeFehler) as f:
            os_.ton(text, stimme, erzeugen)
        assert f.value.status == status
    assert len(gerufen) == 1, "Abgelehntes erreicht den Dienst nie"
    with pytest.raises(os_.StimmeFehler) as f:
        os_.ton("Hallo", "klaus", lambda *a: None)
    assert f.value.status == 502


def test_weg_vom_tablet_bis_zum_ton(monkeypatch, tmp_path):
    datei = tmp_path / "x.pcm"
    datei.write_bytes(b"\1\0" * 400)
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: None)
    monkeypatch.setattr(sprach_agent.klaus_engine, "pcm_erzeugen", lambda text, profil=None: datei)
    pc = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []})
    pfad = tmp_path / "tablet.json"
    tablet = tz.TabletZugang("100.64.0.7", 0, ziel_port=pc.server_address[1], pfad=pfad, ziel_token_fn=lambda: TOKEN, steuern=True)
    for s in (pc, tablet):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    schluessel = tz.schluessel_anlegen(pfad)

    def ruf(daten, zugang=schluessel):
        v = http.client.HTTPConnection("127.0.0.1", tablet.server_address[1], timeout=5)
        v.request("POST", "/api/orbi/stimme", body=json.dumps(daten), headers={"X-Forwarded-For": "100.64.0.7", "Authorization": "Bearer " + zugang, "Content-Type": "application/json"})
        a = v.getresponse()
        ergebnis = a.status, a.read()
        v.close()
        return ergebnis
    try:
        assert ruf({"text": "Hallo", "stimme": "klaus"}) == (200, datei.read_bytes())
        assert ruf({"text": "Hallo", "stimme": "fremd"})[0] == 400 and ruf({"text": "Hallo", "stimme": "klaus"}, "falsch")[0] == 401
    finally:
        for s in (tablet, pc):
            s.shutdown()
            s.server_close()


def test_antwort_mit_chatinhalt_erreicht_den_sprachdienst_nie(monkeypatch, tmp_path):
    from orbitdesk import leitwarte_orbi, orbi_sitzung
    datei = tmp_path / "x.pcm"
    datei.write_bytes(b"\1\0" * 400)
    verlauf = [dict(aeusserung="a", antwort="Der Chat sagt: **Lila** Knöpfe sind fertig.", nur_geraet=True), dict(aeusserung="b", antwort="Alpha arbeitet gerade am Export.")]
    monkeypatch.setattr(orbi_sitzung, "sitzung", lambda: type("S", (), {"verlauf": verlauf})())
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: None)
    gerufen = []
    with pytest.raises(os_.StimmeFehler) as f:
        os_.ton("Lila Knöpfe sind fertig.", "klaus", lambda *a: gerufen.append(a))
    assert f.value.status == 403 and not gerufen
    assert os_.ton("Alpha arbeitet gerade am Export.", "klaus", lambda *a: datei)
    assert [e.get("nur_geraet") for e in leitwarte_orbi.verlauf(verlauf_fn=lambda: verlauf, traces_fn=list)["verlauf"]] == [True, None]
    lauf = type("L", (), {"chat_inhalt": True, "eintrag": {}})()
    assert leitwarte_orbi.frage("x", antworten_fn=lambda *a, **k: "Text", lauf_fn=lambda: lauf)["nur_geraet"] is True


def test_oberflaeche_gibt_nur_freies_an_den_sprachdienst():
    js = leitwarte_ui.render_js()
    assert "lautKnopf(b, text, !pcStimme)" in js, "ohne ausdrückliche Freigabe liest das Gerät"
    assert "vorlesen(x.d.antwort, true, false, x.d.nur_geraet)" in js and "e.zeit, !e.nur_geraet)" in js


def test_chattexte_liest_nur_das_geraet():
    js = leitwarte_ui.render_js()
    assert "lautKnopf(z, b.text, true)" in js and 'id="stimme"' in leitwarte_ui.render_html()
    assert js.count("speechSynthesis.cancel()") == 1, "Anhalten gilt immer für beide Wege"
