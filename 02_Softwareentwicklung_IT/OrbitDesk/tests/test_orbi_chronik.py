"""#715: Der Orbi-Chat ist ein fortlaufendes Log und überlebt einen Neustart."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from master_schalter import leitwarte_orbi, leitwarte_ui, orbi_chronik as oc

T = datetime(2026, 12, 28, 15, 0, tzinfo=timezone.utc)


def _board(lage="arbeitet", nummer=7, gelandet=()):
    zeile = dict(projekt="orbitdesk", nummer=nummer, thema="Neue Karte", lage=lage, satz="Eine Frage an dich ist offen.", pr="", weiter="")
    return {"bericht": {"zeilen": [zeile] if lage else []}, "gelandet": list(gelandet)}


def _texte():
    return [e["text"] for e in oc.alle()]


def test_ereignisse_mit_uhrzeit_statt_zustand():
    oc.fortschreiben(_board(), T)
    assert _texte() == []      # beim allerersten Mal ist nichts davon neu
    oc.fortschreiben(_board(nummer=8), T + timedelta(minutes=1))
    oc.fortschreiben(_board("wartet", 8), T + timedelta(minutes=2))
    oc.fortschreiben(_board("still", 8), T + timedelta(minutes=3))
    oc.fortschreiben(_board("arbeitet", 8), T + timedelta(minutes=4))
    assert _texte() == ["orbitdesk #8 ist gestartet: Neue Karte.", "orbitdesk #8 wartet auf dich. Eine Frage an dich ist offen.",
                        "orbitdesk #8 arbeitet weiter."]
    assert oc.alle()[0]["zeit"] == "2026-12-28T15:01:00+00:00"
    assert "arbeitet weiter" in oc.text(2, T + timedelta(minutes=5)) and oc.text(2, T + timedelta(hours=9)) == ""


def test_gelandet_genau_einmal_und_ohne_flattern():
    fertig = dict(projekt="orbitdesk", titel="feat(orbitdesk): Neue Karte", gemergt=T.isoformat())
    for i in range(4):
        oc.fortschreiben(_board("wartet" if i % 2 else "arbeitet", gelandet=[fertig]), T + timedelta(minutes=i))
    assert _texte().count("Gelandet, orbitdesk: Neue Karte") == 1
    assert sum("wartet auf dich" in t for t in _texte()) == 1
    oc.fortschreiben(_board(None), T + timedelta(minutes=20))      # kurz leeres Board: danach nichts „neu gestartet“
    oc.fortschreiben(_board(gelandet=[fertig]), T + timedelta(minutes=21))
    assert not any("gestartet" in t for t in _texte())


def test_neue_aufgabe_ohne_signal_startet_erst_mit_dem_ersten_signal():
    oc.fortschreiben(_board(nummer=1), T)
    oc.fortschreiben(_board("still", 9), T + timedelta(minutes=1))
    assert _texte() == []
    oc.fortschreiben(_board("arbeitet", 9), T + timedelta(minutes=2))
    assert _texte() == ["orbitdesk #9 ist gestartet: Neue Karte."]


def test_kaputte_datei_bricht_nichts():
    oc._pfad().parent.mkdir(parents=True, exist_ok=True)
    oc._pfad().write_text("[1", encoding="utf-8")
    assert oc.fortschreiben({}, T) == [] and oc.alle() == []


def test_gespraech_ueberlebt_den_neustart_ohne_gesperrtes(monkeypatch):
    monkeypatch.setattr(oc.sprach_agent, "stt_blockiert_grund", lambda text="", **_: "gesperrt" if "geheim" in text else None)
    alt = (T - timedelta(minutes=1)).isoformat()
    sitzung = [dict(id="a-1", aeusserung="Was läuft?", antwort="Zwei Projekte.", zeit=alt, fertig=True),
               dict(id="a-2", aeusserung="geheim", antwort="x", zeit=alt, fertig=True),
               dict(id="a-3", aeusserung="lang", antwort="x", zeit=alt, fertig=True, nicht_fern=True),
               dict(id="a-4", aeusserung="noch offen", antwort="Halber Satz", zeit=alt, fertig=False),
               dict(id="a-6", aeusserung="Und weiter?", antwort="Text aus einem Chat", zeit=alt, fertig=True, nur_lokal=True),
               dict(id="a-5", aeusserung="eben", antwort="x", zeit=T.isoformat(), fertig=True)]
    assert oc.gespraeche(sitzung, T) == []
    assert [g["id"] for g in oc.gespraeche([], T)] == ["a-1", "a-6"]
    datei = oc._pfad().read_text(encoding="utf-8")
    assert not [x for x in ("geheim", "Halber Satz", "Text aus einem Chat") if x in datei]


def test_verlauf_liefert_frueheres_vor_der_sitzung(monkeypatch):
    from master_schalter import orbi_sitzung
    alt = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    oc.gespraeche([dict(id="alt-1", aeusserung="Vorhin?", antwort="Ja.", zeit=alt, fertig=True)])
    monkeypatch.setattr(orbi_sitzung, "sitzung", lambda: type("S", (), {"verlauf": [dict(id="n-1", aeusserung="Jetzt?", antwort="Auch.")]})())
    d = leitwarte_orbi.verlauf(traces_fn=list)
    assert [e["aeusserung"] for e in d["verlauf"]] == ["Vorhin?", "Jetzt?"] and d["ereignisse"] == []


def test_hinweis_behaelt_seine_erste_uhrzeit_und_der_text_bleibt_draussen():
    h = [dict(kennung="k1", text="Claude ist im Limit", art="limit")]
    assert oc.hinweise_datieren(h, T)[0]["zeit"] == oc.hinweise_datieren(h, T + timedelta(hours=2))[0]["zeit"] == "2026-12-28T15:00:00+00:00"
    assert "Limit" not in oc._pfad().read_text(encoding="utf-8")


def _teil(js, von, bis):
    a = js.index(von)
    return js[a:js.index(bis, a)]


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_nachrichten_stehen_nach_uhrzeit_und_die_leseposition_bleibt():
    js = leitwarte_ui.render_js()
    programm = """
var liste = { k: [], scrollTop: 0, scrollHeight: 0, clientHeight: 100, get firstChild() { return this.k[0] || null; }, get lastChild() { return this.k[this.k.length - 1] || null; },
  insertBefore: function (b, vor) { this.k = this.k.filter(function (x) { return x !== b; }); var i = vor ? this.k.indexOf(vor) : this.k.length;
    this.k.splice(i, 0, b); this.k.forEach(function (x, n) { x.previousSibling = liste.k[n - 1] || null; x.nextSibling = liste.k[n + 1] || null; }); this.scrollHeight = this.k.length * 50; } };
function el() { return liste; }
function knoten(t, text, eltern) { var b = { dataset: {}, text: text, offsetHeight: 44, appendChild: function (x) { b.inhalt = x; } };
  if (eltern === liste) { liste.insertBefore(b, null); } return b; }
var document = { createTextNode: function (t) { return t; } }; function lautKnopf() {} function textMitTabellen(b, t) { b.appendChild(t); } function uhrzeit() { return ""; } function datum() { return ""; }
""" + _teil(js, "  function blase(", "  function wegInfo(") + _teil(js, "  var ereignisDa = {};", "  // #430: Das Gespräch bleibt") + """
blase("b", "orbi", "", "2026-12-28T15:02:00Z"); blase("a", "orbi", "", "2026-12-28T15:00:00Z"); blase("c", "ich", "", "2026-12-28T15:03:00Z");
var e = [{ nr: 1, art: "start", text: "e", zeit: "2026-12-28T15:01:00+00:00" }];
ereignisseZeigen(e); ereignisseZeigen(e);
var folge = liste.k.map(function (x) { return x.inhalt; }).join(""), unten = liste.scrollTop;
for (var i = 0; i < 6; i++) { blase("x", "orbi", "", "2026-12-28T15:04:00Z"); }
liste.scrollTop = 20; blase("neu", "orbi hinweis", "", "2026-12-28T15:05:00Z"); var gelesen = liste.scrollTop;
blase("frage", "ich", "", "2026-12-28T15:06:00Z");
console.log(JSON.stringify([folge, unten, gelesen, liste.scrollTop === liste.scrollHeight]));
"""
    lauf = subprocess.run(["node", "-e", programm], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.returncode == 0, lauf.stderr
    folge, unten, gelesen, ende = json.loads(lauf.stdout)
    assert folge == "aebc" and unten > 0 and gelesen == 20 and ende is True


def test_kein_zustand_ueber_dem_gespraech():
    html = leitwarte_ui.render_html()
    assert 'id="bericht"' not in html and "Was ist passiert?" in html
