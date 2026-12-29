"""#866: Der Weg einer Aufgabe vom Pull Request bis zum Aufräumen, als Zeile im Chat und als Ansage."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from orbitdesk import leitwarte_ui, orbi_chronik as oc
from test_leitwarte_vorlesen import _js

T = datetime(2026, 12, 29, 5, 0, tzinfo=timezone.utc)


def _pr(ci="", commit="a", merge="blockiert", frei=False, rot=(), branch="feat/orbitdesk-karte-8", nummer=900):
    return dict(nummer=nummer, branch=branch, projekt="orbitdesk", ci=ci, pr_commit=commit, merge=merge, landung=dict(frei=frei), rot=[dict(name=n) for n in rot])


def _lauf(*staende):
    for i, s in enumerate([{"prs": [_pr(nummer=1, branch="feat/orbitdesk-alt-1")]}, *staende]):
        oc.fortschreiben(s, T + timedelta(minutes=i))
    return [e["text"] for e in oc.alle()]


def test_ganzer_weg_mit_nacharbeit():
    gelandet = dict(nummer=900, branch="feat/orbitdesk-karte-8", projekt="orbitdesk", titel="feat(orbitdesk): Karte", gemergt=(T + timedelta(minutes=8)).isoformat())
    assert _lauf({"prs": [_pr("laeuft")]}, {"prs": [_pr("laeuft")]}, {"prs": [_pr("rot", rot=["Tests (orbi, Windows, Python 3.12)", "OrbitDesk ok"])]}, {"prs": [_pr("laeuft", "b")]},
                 {"prs": [_pr("gruen", "b", "nachziehen", True)]}, {"prs": [_pr("laeuft", "c")]}, {"prs": [_pr("gruen", "c", "bereit", True)]},
                 {"gelandet": [dict(gelandet, aufzuraeumen=True)]}, {"gelandet": [dict(gelandet, aufzuraeumen=False)]}, {"gelandet": [dict(gelandet, aufzuraeumen=False)]}) == [
        "orbitdesk #8 hat einen Pull Request. Die Prüfung läuft.",
        "orbitdesk #8: Prüfung fehlgeschlagen, Tests orbi. Es geht zurück in die Nacharbeit.",
        "orbitdesk #8: Nachgearbeitet, die Prüfung läuft erneut.",
        "orbitdesk #8: Alle Prüfungen bestanden.",
        "orbitdesk #8: Die Prüfung läuft noch einmal.",
        "orbitdesk #8: Alle Prüfungen bestanden, Landeerlaubnis erteilt.",
        "Gelandet, orbitdesk: Karte",
        "orbitdesk #8: Aufgeräumt, der Branch ist weg. Der Arbeitsordner bleibt für die nächste Aufgabe."]
    assert {e.get("projekt") for e in oc.alle() if e["art"].startswith("ablauf")} == {"orbitdesk"}


def test_beim_ersten_mal_und_ohne_aufgabe_bleibt_es_still():
    oc.fortschreiben({"prs": [_pr("gruen", merge="bereit", frei=True)]}, T)
    oc.fortschreiben({"prs": [_pr("gruen", merge="bereit", frei=True), _pr("rot", branch="dependabot/pip/x", nummer=901)]}, T + timedelta(minutes=1))
    oc.fortschreiben({"prs": [], "gelandet": [dict(nummer=5, branch="feat/orbitdesk-alt-5", projekt="orbitdesk", titel="x", gemergt="", aufzuraeumen=False)]}, T + timedelta(minutes=2))
    assert oc.alle() == []


def test_liegengebliebenes_einmal_und_hakt_nicht_doppelt():
    gelandet = dict(nummer=900, branch="feat/orbitdesk-karte-8", projekt="orbitdesk", titel="Karte", gemergt=(T - timedelta(hours=1)).isoformat(), aufzuraeumen=True)
    zeile = dict(projekt="orbitdesk", nummer=8, thema="Karte", lage="hakt", satz="Prüfung rot.")
    texte = _lauf({"prs": [_pr("laeuft")]}, {"prs": [_pr("rot")], "bericht": {"zeilen": [zeile]}}, {"gelandet": [gelandet]}, {"gelandet": [gelandet]})
    assert sum("Noch nicht aufgeräumt" in t for t in texte) == 1 and not any("Nacharbeit" in t for t in texte) and any("hakt" in t for t in texte)


def test_nur_neues_wird_gesprochen_und_im_projekt_nur_dessen_weg():
    assert _js("""stimmeWahl = "geraet"; ansagenAn = true;
function e(nr, projekt, text, art) { return { nr: nr, projekt: projekt, text: text, art: art || "ablauf" }; }
var l = [e(1, "alpha", "Alt.")]; ablaufAnsagen(l); l.push(e(2, "alpha", "Eins."), e(3, "beta", "Zwei."), e(4, "alpha", "Schon gesagt.", "hakt")); ablaufAnsagen(l); ablaufAnsagen(l);
ablaufAn = true; fokusProjekt = "be-ta"; l.push(e(5, "alpha", "Fremd."), e(6, "beta", "Drei.")); ablaufAnsagen(l);
ansagenAn = false; fokusProjekt = ""; l.push(e(7, "beta", "Zu.")); ablaufAnsagen(l); console.log(JSON.stringify(texte()));""") == ["Eins.", "Zwei.", "Drei."]


def test_nach_dem_neuladen_wird_nachgeholt_was_dazwischen_geschah():
    kopf = """localStorage = { d: {}, getItem: function (k) { return this.d[k] || null; }, setItem: function (k, v) { this.d[k] = v; } };
stimmeWahl = "geraet"; ansagenAn = true; var shuttles = [], uhr = 1000000; Date.now = function () { return uhr; };
var b1 = { kopf: "", zeilen: [], gelandet: [] }, b2 = { kopf: "", zeilen: [], gelandet: [{ projekt: "alpha", titel: "Karte", zeit: "z" }] }, l = [{ nr: 1, projekt: "alpha", art: "ablauf", text: "Alt." }];
ansagen(b1); ablaufAnsagen(l); l.push({ nr: 2, projekt: "alpha", art: "ablauf", text: "Neu." });
function neuLaden(ms) { uhr += ms; gesagt = []; ansageStand = null; ablaufNr = null; ansageHolen(); ansagen(b2); ablaufAnsagen(l); return texte().join(" "); }
"""
    assert _js(kopf + 'console.log(JSON.stringify([neuLaden(20000), neuLaden(20000)]));') == ["Gelandet, alpha: Karte. Der Merge ist durch. Neu.", ""]
    assert _js(kopf + 'console.log(JSON.stringify(neuLaden(700000)));') == ""      # nach langer Pause nichts Altes


def test_gesperrter_ton_wartet_auf_einen_tipp_und_verfaellt():
    kopf = """stimmeWahl = "klaus"; ansagenAn = true; var uhr = 0, sichtbar = [], runden = 0, tipp = 30; Date.now = function () { return uhr; };
setTimeout = function (f, ms) { uhr += ms; if (++runden === tipp) { tonRaum.state = "running"; } f(); }; tonRaum = new window.AudioContext(); tonRaum.state = "suspended"; tonRaum.resume = async function () {};
el = function (id) { return { classList: { toggle: function (_, weg) { if (id === "ton-sperre") { sichtbar.push(!weg); } } } }; };
"""
    ende = '(async function () { sprechen("Eins.", 300); await tonKette; console.log(JSON.stringify([gespielt.length, sichtbar[0], gemeldet.length])); })();'
    assert _js(kopf + ende) == [1, True, 0]
    assert _js(kopf + "tipp = -1; window.speechSynthesis = null; " + ende) == [0, True, 1]


def test_schalter_steht_im_projektchat():
    html = leitwarte_ui.render_html()
    assert 'id="ablauf-vorlesen"' in html[html.index('id="mitlesen"'):html.index('id="mitlesen-liste"')]
