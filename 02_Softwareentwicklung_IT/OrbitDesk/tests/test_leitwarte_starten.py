"""#103: Auftrag aus einer Karte starten (Planaufbau, Route, Oberfläche)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from master_schalter import leitwarte_orbi as lo, leitwarte_ui, mobile_server

TOKEN = "t" * 40   # pii-schranke: erlaubt (synthetisches Test-Token)
BOARD = {
    "themen": [{"thema": "orbitdesk"}, {"thema": "typefree"}, {"thema": "typefree-mobile"}],
    "issues": [
        {"nummer": 12, "titel": "feat(orbitdesk): Startknopf", "labels": ["claude-pc"],
         "url": "https://github.com/a/b/issues/12"},
        {"nummer": 13, "titel": "typefree-mobile: Diktat", "labels": [], "url": ""},
        {"nummer": 14, "titel": "Ohne Projekt im Titel", "labels": [], "url": ""},
    ],
}


class Vorschlag:
    def __init__(self):
        self.aufrufe = []

    def __call__(self, aeusserung, roh, on_sentence):
        self.aufrufe.append((aeusserung, roh))
        on_sentence("Ich würde starten. Soll ich?")
        return {"antwort": "Ich würde starten. Soll ich?", "wartet": True,
                "schritte": [{"werkzeug": roh[0]["werkzeug"], "thema": roh[0]["args"]["thema"], "ok": None}]}


def test_thema_aus_titel_laengster_name_zuerst():
    themen = [t["thema"] for t in BOARD["themen"]]
    assert lo.thema_fuer_issue(BOARD["issues"][0], themen) == "orbitdesk"
    assert lo.thema_fuer_issue(BOARD["issues"][1], themen) == "typefree-mobile"
    assert lo.thema_fuer_issue(BOARD["issues"][2], themen) == ""


def test_automatisch_geht_an_den_router():
    v = Vorschlag()
    erg = lo.starten(12, "auto", board=BOARD, vorschlagen_fn=v)
    aeusserung, roh = v.aufrufe[0]
    assert roh[0]["werkzeug"] == "auftrag_delegieren" and roh[0]["args"]["thema"] == "orbitdesk"
    nachricht = roh[0]["args"]["nachricht"]
    assert "#12" in nachricht and "Startknopf" in nachricht and "Closes #12" in nachricht
    assert "https://github.com/a/b/issues/12" in nachricht and "Kapazität" in aeusserung
    assert erg["wartet"] is True and erg["thema"] == "orbitdesk" and erg["schritte"][0]["werkzeug"] == "auftrag_delegieren"


def test_gewaehlter_harness_geht_an_seinen_chat():
    v = Vorschlag()
    lo.starten(13, "hermes", board=BOARD, vorschlagen_fn=v)
    aeusserung, roh = v.aufrufe[0]
    assert roh[0]["werkzeug"] == "chat_anweisen"
    assert roh[0]["args"]["harness"] == "hermes" and roh[0]["args"]["thema"] == "typefree-mobile"
    assert "Hermes" in aeusserung


@pytest.mark.parametrize("nummer, harness, teil", [
    (12, "gpt", "Treibstoff"), (99, "auto", "nicht auf dem Board"), (14, "auto", "kein Thema"),
    (True, "auto", "Nummer"), ("12", "auto", "Nummer"),
])
def test_ungueltiges_wird_abgelehnt_ohne_vorschlag(nummer, harness, teil):
    v = Vorschlag()
    with pytest.raises(lo.FrageFehler, match=teil):
        lo.starten(nummer, harness, board=BOARD, vorschlagen_fn=v)
    assert v.aufrufe == []


@pytest.fixture()
def server():
    v = Vorschlag()
    srv = mobile_server.OrbitDeskWebServer(
        "127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, board_fn=lambda: BOARD,
        starten_fn=lambda n, h, board: lo.starten(n, h, board=board, vorschlagen_fn=v))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/api/orbi/starten", v
    srv.shutdown()
    srv.server_close()


def _post(url, body, token: str | None = TOKEN, kopf=None):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {}),
               **(kopf or {})}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=5) as antwort:
            return antwort.status, json.loads(antwort.read())
    except urllib.error.HTTPError as fehler:
        return fehler.code, json.loads(fehler.read() or b"{}")


def test_route_baut_den_auftrag_aus_dem_board(server):
    url, v = server
    code, erg = _post(url, {"issue": 12, "harness": "codex", "titel": "fremder Text"})
    assert code == 200 and erg["wartet"] is True
    assert "fremder Text" not in v.aufrufe[0][1][0]["args"]["nachricht"]   # nur Board-Daten gehen an den Harness


def test_route_schuetzt_token_origin_und_eingaben(server):
    url, v = server
    assert _post(url, {"issue": 12, "harness": "auto"}, token=None)[0] == 401
    assert _post(url, {"issue": 12, "harness": "auto"}, kopf={"Origin": "http://fremd.example"})[0] == 403
    code, erg = _post(url, {"issue": 12, "harness": "gpt"})
    assert code == 400 and "Treibstoff" in erg["fehler"]
    assert _post(url, {"issue": 99, "harness": "auto"})[0] == 400
    assert v.aufrufe == []


def test_oberflaeche_hat_start_und_bestaetigung():
    js = leitwarte_ui.render_js()
    for teil in ("/api/orbi/starten", "startLeiste", "🚀 Starten", "✅ Ja, starten", "⚡ Automatisch", "bestaetigen"):
        assert teil in js, teil


# --- #107: Seite zeigt den Start nur, wenn dieselbe Regel wie im Server ein Thema findet ------------------
def _seiten_regel(js: str) -> str:
    start = js.index("function themaFuer(")
    ende = js.index("// ende themaFuer", start)
    return js[start:ende]


def test_seitenregel_entspricht_der_serverregel():
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    themen = ["orbitdesk", "typefree", "typefree-mobile"]
    faelle = [
        {"titel": "feat(orbitdesk): Startknopf", "labels": []},
        {"titel": "typefree-mobile: Diktat", "labels": []},
        {"titel": "Concertify: Testreste aufräumen", "labels": []},      # Projekt ohne Orbi-Thema
        {"titel": "Ohne Projekt", "labels": ["typefree"]},
    ]
    skript = (_seiten_regel(leitwarte_ui.render_js())
              + f"\nconsole.log(JSON.stringify({json.dumps(faelle)}.map(function (i) "
              + f"{{ return themaFuer(i, {json.dumps(themen)}); }})));")
    seite = json.loads(subprocess.run([node, "-e", skript], capture_output=True, text=True, check=True).stdout)
    assert seite == [lo.thema_fuer_issue(i, themen) for i in faelle] == ["orbitdesk", "typefree-mobile", "", "typefree"]


def test_startleiste_haengt_an_jeder_karte():
    js = leitwarte_ui.render_js()
    assert "startLeiste(k, e.i.nummer);" in js
    assert "if (thema) { startLeiste(k, e.i.nummer); }" not in js
