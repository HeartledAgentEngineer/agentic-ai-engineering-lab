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


def test_text_von_hermes_erreicht_die_google_stimmen_nie(monkeypatch, tmp_path):
    from orbitdesk import leitwarte_orbi, orbi_sitzung
    datei = tmp_path / "x.pcm"
    datei.write_bytes(b"\1\0" * 400)
    verlauf = [dict(aeusserung="a", antwort="Der Chat sagt: **Lila** Knöpfe sind fertig.", nur_klaus=True), dict(aeusserung="b", antwort="Alpha arbeitet gerade am Export.")]
    monkeypatch.setattr(orbi_sitzung, "sitzung", lambda: type("S", (), {"verlauf": verlauf})())
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: None)
    gerufen = []
    for stimme in ("sadaltager", "erinome"):
        with pytest.raises(os_.StimmeFehler) as f:
            os_.ton("Lila Knöpfe sind fertig.", stimme, lambda *a: gerufen.append(a))
        assert f.value.status == 403 and not gerufen
        assert os_.ton("Alpha arbeitet gerade am Export.", stimme, lambda *a: datei)
    assert os_.ton("Lila Knöpfe sind fertig.", "klaus", lambda *a: datei)
    monkeypatch.setattr(orbi_sitzung, "sitzung", lambda: None)      # nicht prüfbar
    with pytest.raises(os_.StimmeFehler):
        os_.ton("Alpha arbeitet gerade am Export.", "erinome", lambda *a: gerufen.append(a))
    assert [e.get("nur_klaus") for e in leitwarte_orbi.verlauf(verlauf_fn=lambda: verlauf, traces_fn=list)["verlauf"]] == [True, None]
    lauf = type("L", (), {"chat_inhalt": True, "eintrag": {}})()
    assert leitwarte_orbi.frage("x", antworten_fn=lambda *a, **k: "Text", lauf_fn=lambda: lauf)["nur_klaus"] is True
    lauf.ohne_hermes = True      # belegt nur aus Claude, Codex oder Antigravity
    assert "nur_klaus" not in leitwarte_orbi.frage("x", antworten_fn=lambda *a, **k: "Text", lauf_fn=lambda: lauf)


def test_oberflaeche_gibt_nur_freies_an_den_sprachdienst():
    js = leitwarte_ui.render_js()
    assert "lautKnopf(b, text, !pcStimme)" in js, "ohne ausdrückliche Freigabe liest Klaus"
    assert "vorlesen(x.d.antwort, x.d.nur_klaus)" in js and "e.zeit, !e.nur_klaus)" in js


def test_hermes_beitraege_im_projektchat_liest_nur_klaus():
    js = leitwarte_ui.render_js()
    assert 'lautKnopf(z, b.text, b.harness === "hermes")' in js and 'stimmWahl.id = "stimme"' in js
    assert js.count("speechSynthesis.cancel()") == 1, "Anhalten gilt immer für beide Wege"


@pytest.mark.parametrize("werkzeug, klaus", [("chat_detail_lesen", True), ("offene_chats_fragen", True), ("thema_ansage", True), ("limit_reset", False)])
def test_ein_plan_der_chats_liest_geht_nie_an_die_google_stimmen(monkeypatch, werkzeug, klaus):
    """#865: Auch wenn vorher nur in Claude-Chats nachgesehen wurde, kann der Plan danach einen Hermes-Chat lesen."""
    from types import SimpleNamespace as N

    from orbitdesk import orbi_planer, orbi_sitzung
    schritt = N(werkzeug=werkzeug, args={}, zusammenfassung=lambda: {})
    plan = N(aus_chat=False, fortsetzen="", startprojekt="", startnummer=0, nur_lesend=True, schritte=(schritt,))
    monkeypatch.setattr(orbi_planer, "ausfuehren", lambda _: N(ok=True, ergebnisse=[(schritt, N(ok=True, text="Hermes sagt etwas"))], offen=(), text=lambda: "Hermes sagt etwas"))
    lauf, eintrag = N(chat_inhalt=False, ohne_hermes=True), {}
    s = N(_abschliessen=lambda ausgabe, antwort, *a, **k: antwort)
    assert orbi_sitzung.Sitzung._ausfuehren(s, plan, N(lauf=lauf, eintrag=eintrag)) == "Hermes sagt etwas"
    assert orbi_sitzung.nur_klaus(lauf) is klaus


def test_ohne_vorlesbaren_text_nennt_der_knopf_den_grund():
    js = leitwarte_ui.render_js()
    knopf = js[js.index("  function lautKnopf("):js.index("  // #691: Neues aus dem Kurzbericht")]
    assert "Hier gibt es keinen Text zum Vorlesen" in knopf and "tickerZeigen(k.title)" in knopf


def test_der_server_sperrt_eine_auskunft_auch_wenn_der_verlauf_nur_werkzeugnamen_kennt(monkeypatch):
    """#865: Der Verlauf hält bei Auskünften nur „Auskunft gegeben: …“ fest. Eine direkte Anfrage an eine Google-Stimme bleibt trotzdem gesperrt."""
    from types import SimpleNamespace as N

    from orbitdesk import orbi_sitzung
    os_._NUR_KLAUS.clear()
    monkeypatch.setattr(orbi_sitzung, "sitzung", lambda: N(verlauf=[{"nur_klaus": True, "antwort": "Auskunft gegeben: chat_detail_lesen"}]))
    assert os_._von_hermes("Der Lauf ist seit heute früh fertig.") is False
    os_.nur_klaus_merken("Zum Stand: Der Lauf ist seit **heute früh** fertig. Mehr steht im Chat.")
    assert os_._von_hermes("Der Lauf ist seit heute früh fertig.") is True
    os_._NUR_KLAUS.clear()
