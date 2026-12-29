"""#841: Schlüssel und Budgets direkt bei OpenRouter. Alles mit erfundenen Daten, ohne Netz und ohne Windows-Tresor."""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import urllib.error
from datetime import datetime, timedelta

import pytest

from orbitdesk import hermes_kosten, leitwarte_ui, openrouter_konto as ok

GUT = "sk-or-" + "v1-" + "a1" * 20      # erfunden  # pii-schranke: erlaubt
JETZT = datetime(2026, 12, 29, 8, 0).astimezone()


class Tresor:
    def __init__(self, wert=""):
        self.wert = wert

    def lesen(self):
        return self.wert

    def schreiben(self, wert):
        self.wert = wert

    def loeschen(self):
        self.wert = ""


def _zeile(name, **mehr):
    return {"name": name, "label": "sk-or-v1-abc...123", "hash": "f" * 64, "disabled": False, "usage": 20.0, "usage_daily": 0.5, "usage_weekly": 2.0,
            "usage_monthly": 9.0, "limit": 10, "limit_remaining": 1.0, "limit_reset": "monthly", **mehr}


def _konto(tmp_path, *, zeilen=None, tresor=None, fehler=None, rufe=None):
    zeilen = [_zeile("Hermes Agent"), _zeile("Orbi", limit=None, limit_remaining=None, limit_reset=None)] if zeilen is None else zeilen

    def holen(pfad, schluessel):
        if rufe is not None:
            rufe.append((pfad, schluessel))
        if fehler:
            raise fehler
        if pfad == "/credits":
            return {"data": {"total_credits": 50, "total_usage": 42.5}}
        ab = int(pfad.split("offset=")[1])
        return {"data": zeilen[ab:ab + 100]}
    return ok.Konto(tmp_path / "konto.json", tresor=tresor or Tresor(), holen=holen, uhr=lambda: JETZT)


def _http(code):
    return urllib.error.HTTPError("https://openrouter.ai", code, "geheim " + GUT, {}, io.BytesIO(b"geheim"))


def test_eintragen_prueft_speichert_und_legt_keinen_schluessel_in_die_datei(tmp_path):
    tresor = Tresor()
    k = _konto(tmp_path, tresor=tresor)
    k.eintragen("  " + GUT + "\n")
    text = k.datei.read_text(encoding="utf-8")
    assert tresor.wert == GUT and "sk-or" not in text and "ffff" not in text
    s = k.stand()
    assert s["guthaben"] == 7.5 and not s["veraltet"] and s["liste"][0] == {
        "name": "Hermes Agent", "aus": False, "tag": 0.5, "woche": 2.0, "monat": 9.0, "usd": 20.0, "budget": 10.0, "rest": 1.0, "je": "monat"}
    assert s["liste"][1]["budget"] is None and s["liste"][1]["je"] == ""


@pytest.mark.parametrize("code, wort", [(401, "abgelaufen"), (403, "Management Key"), (429, "Pause"), (500, "500")])
def test_ein_abgelehnter_schluessel_ersetzt_den_alten_nicht_und_steht_in_keiner_meldung(tmp_path, code, wort):
    tresor = Tresor("alt")
    with pytest.raises(ok.KontoFehler) as fehler:
        _konto(tmp_path, tresor=tresor, fehler=_http(code)).eintragen(GUT)
    assert wort in str(fehler.value) and "sk-or" not in str(fehler.value) and fehler.value.__cause__ is None and tresor.wert == "alt"


def test_falsche_form_geht_nicht_ins_netz(tmp_path):
    rufe = []
    for wert in ("", "hallo", "sk-or-kurz", GUT + "\r\nX: y"):
        with pytest.raises(ok.KontoFehler):
            _konto(tmp_path, rufe=rufe).eintragen(wert)
    assert rufe == []


def test_viele_schluessel_kommen_ueber_mehrere_seiten(tmp_path):
    k = _konto(tmp_path, zeilen=[_zeile(f"k{i}") for i in range(230)])
    k.eintragen(GUT)
    assert len(k.stand()["liste"]) == 230


def test_auffrischen_ohne_schluessel_fragt_nie_und_ein_fehler_behaelt_den_stand(tmp_path):
    rufe = []
    assert _konto(tmp_path, rufe=rufe).auffrischen() is False and rufe == []
    k = _konto(tmp_path, tresor=Tresor())
    k.eintragen(GUT)
    assert k.auffrischen() is False      # noch frisch
    k.uhr = lambda: JETZT + timedelta(hours=2)
    k.holen = lambda *_a: (_ for _ in ()).throw(OSError("weg"))
    assert k.auffrischen() is False and k.stand()["veraltet"] and "nicht erreichbar" in k.stand()["fehler"] and k.lage()["verbunden"]
    k.entfernen()
    assert k.stand() is None and k.tresor.wert == "" and k.lage() == {"verbunden": False, "fehler": "", "zeit": None, "anzahl": 0}


def test_scheitert_die_datei_sagt_die_meldung_was_wirklich_gilt(tmp_path, monkeypatch):
    k = _konto(tmp_path, tresor=Tresor())
    k.eintragen(GUT)
    neu = GUT + "b"

    def kaputt(*_a, **_k):
        raise OSError("gesperrt")
    monkeypatch.setattr(ok.signale, "_atomar_schreiben", kaputt)
    with pytest.raises(ok.KontoFehler, match="neue Schlüssel ist gespeichert"):
        k.eintragen(neu)
    assert k.tresor.wert == neu and k.stand() is None      # kein alter Stand unter neuem Schlüssel
    monkeypatch.setattr(type(k.datei), "unlink", kaputt)
    with pytest.raises(ok.KontoFehler, match="nichts geändert"):
        k.entfernen()
    with pytest.raises(ok.KontoFehler, match="nichts geändert"):      # alte Datei gesperrt: der alte Schlüssel bleibt
        k.eintragen(GUT)
    assert k.tresor.wert == neu


def test_eine_umleitung_bekommt_den_schluessel_nie():
    assert ok._KeineUmleitung().redirect_request(None, None, 302, "", {}, "https://fremd.example") is None


def test_kostenansicht_nimmt_den_direkten_stand_und_schuetzt_namen(tmp_path):
    konto = _konto(tmp_path, zeilen=[_zeile("Hermes Agent"), _zeile("sk-or-v1-abcdef", usage_monthly=30), _zeile("Aus", disabled=True, usage_monthly=0)])
    konto.eintragen(GUT)
    k = hermes_kosten.Kosten(tmp_path / "x", tmp_path / "y", tmp_path / "z", eigene_preise=tmp_path / "e", uhr=lambda: JETZT, konto=konto)
    s = k.chats("woche")["schluessel"]      # auch ohne Protokoll von Hermes
    assert s["direkt"] and s["quelle"] == "OpenRouter" and s["guthaben"] == 7.5 and "sk-or" not in json.dumps(s)
    assert [(e["name"], e["hermes"], e["aus"]) for e in s["liste"]] == [("Schlüssel ohne Namen", False, False), ("Hermes Agent", True, False), ("Aus", False, True)]
    assert k._verbrauch() == (20.0, JETZT.timestamp())


def test_ansicht_zeigt_summen_budget_und_fuehrt_zu_den_chats():
    if not shutil.which("node"):
        pytest.skip("Node fehlt")
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function kostenDirektZeigen("):js.index("  function kostenSchluesselZeigen(")]
    probe = """
function knoten(t, text, e, k) { var n = { t: t, text: text, k: k || "", kinder: [], attr: {}, style: {}, setAttribute: function (a, b) { n.attr[a] = b; },
  addEventListener: function (_, f) { n.klick = f; }, focus: function () { n.fokus = true; }, scrollIntoView: function () { n.gerollt = true; } }; if (e) { e.kinder.push(n); } return n; }
var liste = knoten("div"), kopf = {}, box = { open: true, querySelector: function () { return kopf; } }, inhalt = knoten("div");
function el() { return liste; } function kostenBetrag(w) { return w === null || w === undefined ? "unbekannt" : w.toFixed(2); }
function alles(n) { return [n].concat.apply([n], n.kinder.map(alles)); }
kostenDirektZeigen({ zeit: "2026-12-29T08:00:00+01:00", veraltet: true, fehler: "Pause.", guthaben: 7.5, liste: [
  { name: "Hermes Agent", hermes: true, aus: false, tag: 0.5, woche: 2, monat: 9, usd: 20, budget: 10, rest: 1, je: "monat" },
  { name: "Orbi", hermes: false, aus: false, tag: 0.25, woche: 1, monat: 1, usd: 1, budget: null, rest: null, je: "" }] }, box, inhalt);
var n = alles(inhalt), knopf = n.filter(function (x) { return x.klick; })[0], balken = n.filter(function (x) { return x.attr.role === "meter"; })[0];
knopf.klick();
console.log(JSON.stringify([kopf.textContent, n.map(function (x) { return x.text || ""; }).join("|"), balken.attr["aria-valuenow"], box.open, liste.fokus === true]));
"""
    kopf, text, balken, offen, fokus = json.loads(subprocess.run(["node", "-"], input=teil + probe, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert "heute 0.75" in kopf and "Monat 10.00" in kopf and "Guthaben 7.50" in kopf and "veraltet" in kopf
    assert "1.00 von 10.00 übrig" in text and "ohne Budget" in text and "Pause." in text and balken == "90" and offen is False and fokus


def test_schluessel_kommt_nur_am_pc_herein_und_nie_zurueck(tmp_path, monkeypatch):
    import http.client
    import threading

    from orbitdesk import mobile_server, tablet_zugang
    konto = _konto(tmp_path)
    monkeypatch.setattr(ok, "_standard", konto)
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token="t" * 32, entscheidungen_pfad=tmp_path / "e.json")
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def senden(daten, token="t" * 32):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        c.request("POST", "/api/kosten/openrouter", json.dumps(daten), {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")
    try:
        assert senden({"schluessel": GUT}, "falsch")[0] == 401 and senden({"schluessel": 5})[0] == 400
        status, text = senden({"schluessel": GUT})
        assert status == 200 and json.loads(text)["anzahl"] == 2 and "sk-or" not in text
        assert senden({"schluessel": "quatsch"})[0] == 409 and konto.tresor.wert == GUT
        assert senden({"schluessel": "   "})[0] == 409 and senden({"entfernen": "ja"})[0] == 400 and konto.tresor.wert == GUT
        assert senden({"entfernen": True})[0] == 200 and konto.tresor.wert == ""
        monkeypatch.setattr(mobile_server._OrbitDeskHandler, "_vom_pc", lambda self: False)
        assert senden({"schluessel": GUT})[0] == 403
        monkeypatch.undo()
    finally:
        srv.shutdown()
        srv.server_close()
    assert "/api/kosten/openrouter" not in tablet_zugang.STEUERN_SENDEN
