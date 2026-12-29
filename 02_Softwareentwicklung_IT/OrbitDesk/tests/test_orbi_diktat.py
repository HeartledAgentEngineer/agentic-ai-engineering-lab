"""#525: Nachricht vom Tablet sprechen. Ohne Mikrofon, ohne Netz, mit erzeugten Tönen."""
from __future__ import annotations

import http.client
import io
import json
import threading
import wave

import pytest

from orbitdesk import leitwarte_ui, mobile_server, orbi_diktat as od, sprach_agent, tablet_zugang as tz

TOKEN = "t" * 40   # pii-schranke: erlaubt (synthetisches Test-Token)


def ton(sekunden=1.0, rate=16000, kanaele=1):
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(kanaele)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x10\x00" * int(sekunden * rate) * kanaele)
    return puffer.getvalue()


@pytest.fixture(autouse=True)
def offen(monkeypatch):
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **_: None)
    monkeypatch.setattr(sprach_agent, "STT_LETZTER_FEHLER", None)


def test_aufnahme_wird_text():
    assert od.umwandeln(ton(), stt=lambda b: "Was ist offen?") == "Was ist offen?"
    assert len(ton(od.HOECHSTENS_S)) <= od.MAX_BYTES


@pytest.mark.parametrize("aufnahme, status", [(b"kein ton", 400), (ton(rate=8000), 400), (ton(kanaele=2), 400), (ton(63), 413), (ton(0.1), 422)])
def test_ungueltiges_erreicht_den_dienst_nie(aufnahme, status):
    with pytest.raises(od.DiktatFehler) as f:
        od.umwandeln(aufnahme, stt=lambda b: pytest.fail("darf nicht gerufen werden"))
    assert f.value.status == status


def test_sensibel_modus_sperrt_vor_dem_senden(monkeypatch):
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **_: "gesperrt")
    with pytest.raises(od.DiktatFehler) as f:
        od.umwandeln(ton(), stt=lambda b: pytest.fail("darf nicht gerufen werden"))
    assert f.value.status == 403


def test_stille_und_ausfall_sind_verschiedene_saetze(monkeypatch):
    monkeypatch.setattr(sprach_agent, "transkribiere_wav_bytes", lambda b: "")
    with pytest.raises(od.DiktatFehler, match="nichts gehört"):
        od.umwandeln(ton())
    monkeypatch.setattr(sprach_agent, "STT_LETZTER_FEHLER", "HTTP500")
    with pytest.raises(od.DiktatFehler, match="klappt gerade nicht"):
        od.umwandeln(ton())
    assert not od._EINE_ZUR_ZEIT.locked()


def test_weg_vom_tablet_bis_zum_text(monkeypatch, tmp_path):
    monkeypatch.setattr(sprach_agent, "transkribiere_wav_bytes", lambda b: "Hallo Orbi")
    gefragt = []
    pc = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, orbi_frage_fn=lambda t, *a: gefragt.append(t) or {})
    pfad = tmp_path / "tablet.json"
    tablet = tz.TabletZugang("100.64.0.7", 0, ziel_port=pc.server_address[1], pfad=pfad, ziel_token_fn=lambda: TOKEN, steuern=True)
    for s in (pc, tablet):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    kopf = {"X-Forwarded-For": "100.64.0.7", "Authorization": "Bearer " + tz.schluessel_anlegen(pfad), "Content-Type": "audio/wav"}

    def ruf(inhalt, **mehr):
        v = http.client.HTTPConnection("127.0.0.1", tablet.server_address[1], timeout=5)
        v.request("POST", "/api/orbi/diktat", body=inhalt, headers=dict(kopf, **mehr))
        a = v.getresponse()
        ergebnis = a.status, json.loads(a.read())
        v.close()
        return ergebnis
    try:
        assert ruf(ton(5)) == (200, {"text": "Hallo Orbi"}), "größer als andere Anfragen des Tablets"
        assert ruf(b"x" * 500)[0] == 400
        assert ruf(b"", **{"Content-Length": str(od.MAX_BYTES + 1)})[0] == 413
        assert ruf(ton(), **{"Content-Type": "text/plain"})[0] == 415
        assert ruf(ton(), Authorization="Bearer falsch")[0] == 401
        assert gefragt == [], "Umwandeln sendet nichts an Orbi"
    finally:
        for s in (tablet, pc):
            s.shutdown()
            s.server_close()


def test_abgelehnte_lange_aufnahme_nennt_den_grund(monkeypatch, tmp_path):
    """#731: Ohne den Inhalt zu lesen, setzt Windows die Verbindung zurück; statt des Grundes käme ein Abbruch oder 502."""
    monkeypatch.setattr(sprach_agent, "transkribiere_wav_bytes", lambda b: pytest.fail("darf nicht gerufen werden"))
    pc = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []})
    pfad = tmp_path / "tablet.json"
    tablet = tz.TabletZugang("100.64.0.7", 0, ziel_port=pc.server_address[1], pfad=pfad, ziel_token_fn=lambda: TOKEN, steuern=True)
    monkeypatch.setattr(tz, "MAX_FEHLVERSUCHE", 99)
    for s in (pc, tablet):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    schluessel = tz.schluessel_anlegen(pfad)
    lang = ton(od.HOECHSTENS_S - 1)

    def ruf(server, zugang, typ):
        v = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
        try:
            v.request("POST", "/api/orbi/diktat", body=lang, headers={"X-Forwarded-For": "100.64.0.7", "Authorization": "Bearer " + zugang, "Content-Type": typ})
            return v.getresponse().status
        except OSError as fehler:
            return type(fehler).__name__
        finally:
            v.close()
    try:
        assert {ruf(pc, TOKEN, "text/plain") for _ in range(8)} == {415}
        assert {ruf(tablet, schluessel, "text/plain") for _ in range(8)} == {415}
        assert {ruf(tablet, "falsch", "audio/wav") for _ in range(8)} == {401}
    finally:
        for s in (tablet, pc):
            s.shutdown()
            s.server_close()


def test_oberflaeche_sendet_nie_von_selbst():
    js = leitwarte_ui.render_js()
    fertig = js[js.index("async function diktatFertig"):js.index('el("diktat").addEventListener')]
    assert "fragen(" not in fertig and "submit" not in fertig and "feld.value" in fertig
    assert "!diktat) { location.reload()" in js, "ein Neuladen bricht keine Aufnahme ab"
    html = leitwarte_ui.render_html()
    assert 'id="diktat"' in html and 'id="vorlesen"' in html


def _chat_diktat(ablauf):
    """#780: Aufnahme im Projektchat, mit nachgestelltem Mikrofon und Dienst."""
    import json
    import subprocess
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var diktat = null, DIKTAT_S"):js.index("  async function alsWav(")] + js[js.index("  async function diktatFertig("):js.index("  // --- Anruf auf diesem Ger")]
    kopf = """
var ruf = null, felder = {}, status = [], orbi = [], gesendet = 0, verlauf = { projekt: "alpha" }, antwort = { ok: true, d: { text: "Bitte weiter." } }, takte = [], jetzt = 0; Date.now = function () { return jetzt; };
function el(n) { return felder[n] = felder[n] || { value: "", offsetParent: {}, classList: { toggle: function () {} }, zeit: { textContent: "" }, querySelector: function () { return this.zeit; }, setAttribute: function (k, w) { this[k] = w; }, focus: function () {}, requestSubmit: function () { ab.push([n, el("orbi-text").value]); }, addEventListener: function (_, f) { this.klick = f; } }; }
function blase(t) { orbi.push(t); } function chatStatus(t) { status.push(t); } function chatKnopf() { el("chat-los").frei = !!(el("chat-text").value.trim() || diktat); }
var ab = []; function chatSenden() { if (diktatSenden(DIKTAT_CHAT)) { return; } ab.push(["chat", el("chat-text").value]); }
function schnellZeigen() {} function stille() {} function token() { return "x"; } async function alsWav() { return "wav"; } function setInterval(f) { takte.push(f); return 1; } function clearInterval() {}
var spur = { an: true, stop: function () { this.an = false; } };
Object.defineProperty(globalThis, "navigator", { value: { mediaDevices: { getUserMedia: async function () { return { getTracks: function () { return [spur]; } }; } } }, configurable: true });
function MediaRecorder() { this.state = "inactive"; this.start = function () { this.state = "recording"; }; this.stop = function () { this.state = "inactive"; this.onstop(); }; } var window = { MediaRecorder: MediaRecorder };
async function fetch() { gesendet++; return { ok: antwort.ok, json: async function () { return antwort.d; } }; }
async function ruhe() { for (var i = 0; i < 40; i++) { await null; } }
"""
    aus = subprocess.run(["node", "-"], input=kopf + teil + "\n(async function () { " + ablauf + " })();", capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
    return json.loads(aus)


def test_mikrofon_im_projektchat_fuellt_nur_das_feld():
    assert _chat_diktat("""el("chat-text").value = "Hallo."; el("chat-diktat").klick(); await ruhe(); el("chat-diktat").klick(); await ruhe();
console.log(JSON.stringify([el("chat-text").value, el("chat-los").frei, el("orbi-text").value, spur.an, el("chat-diktat").zeit.textContent, el("chat-diktat")["aria-label"], diktat]));""") == [
        "Hallo. Bitte weiter.", True, "", False, "", "Nachricht an diesen Chat sprechen", None]
    assert 'id="chat-diktat"' in leitwarte_ui.render_html()


def test_fehler_stehen_beim_chat_und_nicht_bei_orbi():
    assert _chat_diktat("""antwort = { ok: false, d: { fehler: "Ich habe nichts gehört." } }; el("chat-diktat").klick(); await ruhe(); el("chat-diktat").klick(); await ruhe();
console.log(JSON.stringify([status, orbi, el("chat-text").value]));""") == [["🎙 Ich habe nichts gehört."], [], ""]


def test_projektwechsel_beendet_die_aufnahme_und_verwirft_sie():
    assert _chat_diktat("""el("chat-diktat").klick(); await ruhe(); verlauf = { projekt: "beta" }; takte[0](); await ruhe(); var a = [spur.an, gesendet, diktat];
el("chat-diktat").klick(); await ruhe(); el("chat-diktat").klick(); verlauf = { projekt: "gamma" }; await ruhe(); console.log(JSON.stringify([a, gesendet, el("chat-text").value]));""") == [[False, 0, None], 1, ""]


def test_senden_waehrend_der_aufnahme_schickt_mit_einem_klick_ab():
    assert _chat_diktat("""el("chat-diktat").klick(); chatSenden(); await ruhe(); var a = [ab.length, el("chat-los").frei, !!diktat]; chatSenden(); await ruhe();
el("diktat").klick(); await ruhe(); var falsch = diktatSenden(DIKTAT_CHAT); diktatSenden(DIKTAT_ORBI); await ruhe();
console.log(JSON.stringify([a, ab, falsch, spur.an, diktat]));""") == [
        [0, True, True], [["chat", "Bitte weiter."], ["orbi-form", "Bitte weiter."]], False, False, None]


def test_ohne_erkannten_text_oder_nach_projektwechsel_geht_nichts_hinaus():
    assert _chat_diktat("""antwort = { ok: false, d: { fehler: "Ich habe nichts gehört." } }; el("chat-diktat").klick(); await ruhe(); chatSenden(); await ruhe();
antwort = { ok: true, d: { text: "Text" } }; el("chat-diktat").klick(); await ruhe(); chatSenden(); verlauf = { projekt: "gamma" }; await ruhe();
console.log(JSON.stringify([ab, status]));""") == [[], ["🎙 Ich habe nichts gehört."]]
