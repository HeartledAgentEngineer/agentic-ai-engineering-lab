"""#808: Orbis Plan zeigt, was wartet, was erledigt ist und was nie ausgeführt wurde."""
from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

from orbitdesk import leitwarte_orbi, leitwarte_ui

KOPF = """
function E(k) { this.k = (k || "").split(" "); this.kinder = []; this.dataset = {}; this.textContent = ""; var ich = this;
  this.classList = { contains: function (x) { return ich.k.indexOf(x) >= 0; }, remove: function (x) { ich.k = ich.k.filter(function (y) { return y !== x; }); } }; }
E.prototype.querySelector = function (s) { return this.kinder.filter(function (x) { return x.k.indexOf(s.slice(1)) >= 0; })[0]; };
E.prototype.remove = function () { this.parentNode.kinder.splice(this.parentNode.kinder.indexOf(this), 1); };
E.prototype.addEventListener = function (_, f) { this.klick = f; };
E.prototype.removeChild = function (x) { x.remove(); };
Object.defineProperty(E.prototype, "firstChild", { get: function () { return this.kinder[0]; } });
var gezeigterVorschlag = "", alle = [], uhren = [], gefragt = [];
function knoten(t, text, eltern, k) { var e = new E(k); e.textContent = text || ""; e.parentNode = eltern; eltern.kinder.push(e); alle.push(e); return e; }
function setTimeout(f, ms) { uhren.push([f, ms]); } function el() { return {}; } function fragen(t) { gefragt.push(t); }
var document = { querySelectorAll: function (s) { return alle.filter(function (e) { return e.k.indexOf(s.indexOf("orbi-ja") > 0 ? "orbi-ja" : "plan-stand") >= 0 && (s.indexOf("wartet") < 0 || e.k.indexOf("wartet") >= 0) && e.parentNode.kinder.indexOf(e) >= 0; }); } };
function plan(d) { var b = new E("blase"); planAlt(d); planZeigen(b, d); if (d.wartet) { bestaetigen(b, "ausführen", d.vorschlag, d.loeschen); } return b; }
function lage(b) { return [b.kinder[0].kinder.map(function (x) { return x.textContent; }), !!b.querySelector(".orbi-ja")]; }
var zwei = [{ text: "alpha antworten", stand: "wartet" }, { text: "Aufgabe anlegen", stand: "wartet" }];
"""


def _js(rest):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var PLAN_FRIST"):js.index("  function spalte(id, eintraege")]
    return json.loads(subprocess.run(["node", "-"], input=KOPF + teil + rest, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout)


def test_wartender_plan_sagt_dass_nichts_lief_und_hat_den_knopf():
    (zeilen, knopf), (nachher, weg), ms = _js("""var b = plan({ wartet: true, vorschlag: "v", plan: zwei }); var vor = lage(b); uhren[0][0]();
console.log(JSON.stringify([vor, lage(b), uhren[0][1]]));""")
    assert zeilen == ["Noch nichts ausgeführt. 2 Schritte warten auf dein Ja.", "⏳ alpha antworten", "⏳ Aufgabe anlegen"] and knopf
    assert nachher[0] == "Abgelaufen. Von hier aus wurde nichts ausgeführt." and not weg
    from orbitdesk.orbi_sitzung import PLAN_FRIST_S
    assert ms == PLAN_FRIST_S * 1000


def test_ergebnis_je_schritt_und_der_alte_plan_ist_beantwortet():
    alt, neu = _js("""var a = plan({ wartet: true, vorschlag: "v", plan: zwei });
var b = plan({ weg: "bestaetigung", plan_offen: "", plan: [{ text: "gesendet", stand: "erledigt" }, { text: "Chat schläft", stand: "gescheitert" }, { text: "Rest", stand: "offen" }] });
console.log(JSON.stringify([lage(a), lage(b)]));""")
    assert alt[0][0] == "Beantwortet, das Ergebnis steht darunter." and not alt[1]
    assert neu[0] == ["1 von 3 erledigt, 1 gescheitert, 1 nicht ausgeführt.", "✅ gesendet", "❌ Chat schläft", "⏸ Rest"] and not neu[1]


def test_neuer_plan_ersetzt_den_alten_und_eine_statusfrage_laesst_ihn_stehen():
    assert _js("""var a = plan({ wartet: true, vorschlag: "v", plan: zwei }); plan({ weg: "lokal", plan_offen: "v" }); var b = lage(a)[0][0]; plan({ wartet: true, vorschlag: "w", plan_offen: "w", plan: zwei });
console.log(JSON.stringify([b, lage(a)[0][0]]));""") == ["Noch nichts ausgeführt. 2 Schritte warten auf dein Ja.", "Gilt nicht mehr, der neue Vorschlag steht darunter."]


def test_loeschen_braucht_den_eigenen_knopf():
    assert _js("""var b = plan({ wartet: true, loeschen: true, plan: [zwei[0]] }); b.querySelector(".orbi-ja").kinder[0].klick(); console.log(JSON.stringify(gefragt));""") == ["ja, löschen"]


def test_schnittstelle_liefert_den_plan():
    lauf = SimpleNamespace(weg=("planer", "-"), eintrag={}, wartet=True, vorschlag="v", loeschen=True, plan_stand=[{"text": "x", "stand": "wartet"}])
    d = leitwarte_orbi.frage("Tu was", antworten_fn=lambda *a, **k: "Passt das?", lauf_fn=lambda: lauf)
    assert d["plan"] == lauf.plan_stand and d["wartet"] and d["loeschen"]


def test_verworfen_ohne_neuen_plan_steht_nicht_mehr_als_wartend_da():
    """Fortsetzen und Durchgang verwerfen einen Plan, ohne selbst Schritte zu liefern."""
    assert _js("""var a = plan({ wartet: true, vorschlag: "v", plan: zwei }); plan({ weg: "lokal", intent: "fortsetzen", wartet: true, vorschlag: "f", plan_offen: "f" });
var c = plan({ wartet: true, vorschlag: "x", plan_offen: "x", plan: zwei }); plan({ weg: "lokal", intent: "durchgang", plan_offen: "" });
console.log(JSON.stringify([lage(a)[0][0], lage(a)[1], lage(c)[0][0], lage(c)[1]]));""") == [
        "Gilt nicht mehr, der neue Vorschlag steht darunter.", False, "Gilt nicht mehr. Von hier aus wurde nichts ausgeführt.", False]


def test_loeschplan_wartet_nach_blossem_ja_weiter_und_behaelt_den_knopf():
    assert _js("""var b = plan({ wartet: true, loeschen: true, vorschlag: "v", plan_offen: "v", plan: [zwei[0]] }); b.querySelector(".orbi-ja").remove();
plan({ weg: "bestaetigung", plan_offen: "v" }); var l = lage(b); b.querySelector(".orbi-ja").kinder[0].klick();
console.log(JSON.stringify([l[0][0], l[1], gezeigterVorschlag, gefragt]));""") == ["Noch nichts ausgeführt. Ein Schritt wartet auf dein Ja.", True, "v", ["ja, löschen"]]


def test_der_pc_sagt_nach_jedem_lauf_was_noch_wartet(monkeypatch):
    from orbitdesk import orbi_planer, orbi_sitzung as os_
    s = os_.Sitzung()
    monkeypatch.setattr(s, "_themen", lambda: ["alpha"])

    def fragen(text, loeschen=False):
        lauf = os_.Lauf(stt_ms=0)
        s.antworten(text, lambda x: None, lauf=lauf)
        return lauf
    schritt = orbi_planer.Schritt("thema_loeschen", {"thema": "alpha"})
    s._setze_ausstehend((orbi_planer.Plan((schritt,)), os_._uhr(), "Lösch alpha"), os_.Lauf())
    offen = s._vorschlag_kennung()
    assert offen and fragen("Ja").plan_offen == offen, "ein bloßes Ja löscht nichts und der Plan wartet weiter"
    assert fragen("Nein").plan_offen == ""


def test_jeder_neue_wunsch_laesst_sich_einzeln_weglassen():      # 857
    mit, ohne, gefragt = _js("""function weg(b) { return b.kinder[0].kinder.slice(1).map(function (z) { return z.kinder.length; }); }
var auf = [{ werkzeug: "aufgabe_anlegen" }, { werkzeug: "aufgabe_anlegen" }];
var a = plan({ wartet: true, vorschlag: "v", plan: zwei, schritte: auf }), c = plan({ wartet: true, vorschlag: "w", plan: zwei, schritte: [auf[0], { werkzeug: "chat_anweisen" }] });
a.kinder[0].kinder[2].kinder[0].klick();
console.log(JSON.stringify([weg(a), weg(c), gefragt]));""")
    assert mit == [1, 1] and ohne == [0, 0] and gefragt == ["Ohne Nummer 2"]
