"""#594/#595/#596: Aufgaben wieder starten, Limits je Gruppe, Einstufung nur aus der Einstellung."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import anzeige, chat_inspektor, chat_nachricht, chat_zuordnung, folgestart, fortsetzen as fo, leitwarte_bindung as lb
from orbitdesk import leitwarte_technik, leitwarte_ui, modi
from test_fortsetzen import welt  # noqa: F401


def board(*namen, themen=(), **mehr):
    return dict(themen=[dict(thema=t) for t in themen], worktrees=[dict(name="wt-" + n, projekt=n, branch="") for n in namen],
                issues=[dict(nummer=i, titel="Probe", labels=["projekt:" + n]) for i, n in enumerate(namen, 1)], **mehr)


def test_chat_mit_anderem_namen_und_projekt_ohne_thema():
    b = board("examtrainer", "readfree", "concertify", themen=("weiterbildung", "readfree-mobile"))
    k = lb.issue_stand(b)["karten"]
    assert [(k[n]["thema"], k[n]["startklar"]) for n in "123"] == [("weiterbildung", True), ("readfree-mobile", True), ("concertify", True)]
    b["worktrees"][0]["branch"] = "fix/examtrainer-x-9"
    grund = lb.issue_stand(b)["karten"]["1"]["grund"]
    assert "fix/examtrainer-x-9" in grund and "Kein zweiter Start" in grund
    assert lb.arbeitsplatz("weiterbildung", b["worktrees"])      # auch unter dem Namen des Chats gesperrt


def test_mehrdeutig_und_sensibel_bleiben_gesperrt(monkeypatch):
    assert lb.chat_thema("a", ["a", "A"]) == ""
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    assert "Sensibles Projekt" in lb.issue_stand(board("geheim"))["karten"]["1"]["grund"]


@pytest.mark.parametrize("eintrag, gesperrt", [
    (dict(phase="versand", ueberholt=True), False), (dict(phase="versand", ueberholt=False), True),
    (dict(phase="offen", auto=True), False), (dict(phase="quittiert"), True), (None, False)])
def test_nur_ein_laufender_folgeauftrag_sperrt(eintrag, gesperrt):
    assert folgestart.sperrt(eintrag) is gesperrt


def test_ueberholter_auftrag_weckt_nie_wieder_und_haelt_den_naechsten_nicht_auf(monkeypatch, tmp_path):
    from orbitdesk import issue_reihenfolge as ir
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    folgestart.projekt_folge.weiter_setzen("probe", True)
    assert folgestart.automatisch_vormerken("probe", 5, 1, "a" * 40)
    with folgestart._db() as db:
        db.execute("UPDATE folgestart SET phase='versand',ziel=2,text='Überholt · anderes Issue im Arbeitsordner'")
    folgestart.takt(lambda r: pytest.fail("Start"), lambda *a: pytest.fail("Versand"), weck_fn=lambda r: pytest.fail("Weckung"),
                    belegung_fn=lambda r: dict(worktrees=[dict(name="wt-probe", projekt="probe", branch="")]))
    assert folgestart.automatisch_vormerken("probe", 6, 3, "b" * 40)


def test_karte_waehlt_freies_programm_und_legt_notfalls_einen_chat_an(welt):
    e = fo.karte("alpha", 7, "Auftrag")
    assert (e.ziel, e.neu, e.grund) == ("claude", False, "")
    welt.frei = {"agy"}
    e = fo.karte("gamma", 7, "Auftrag")
    assert (e.ziel, e.neu) == ("agy", True) and "neuen Antigravity-Chat" in fo.karte_text(e) and "übernimmt von Claude" in fo.karte_text(e)
    assert "im Limit" in fo.karte("alpha", 7, "Auftrag", "codex").grund
    assert "sensibel" in fo.karte("geheim", 7, "Auftrag").grund
    assert welt.gesendet == [] and not fo._datei().exists()


def test_start_macht_zustaendig_weckt_und_startet_nie_doppelt(welt):
    ok, text = fo.karte_starten("alpha", 7, "Bitte übernimm Issue #7", "codex")
    assert ok and "Codex" in text and welt.gesendet == [("codex", "sitzung-c", "alpha", "Bitte übernimm Issue #7")]
    assert welt.umgebung.marke("alpha").startswith("codex") and modi.profil("alpha").master == modi.KONTINGENT
    ok, text = fo.karte_starten("alpha", 8, "Bitte übernimm Issue #8", "codex")
    assert not ok and "kein zweiter Start" in text and len(welt.gesendet) == 1


def test_neuer_antigravity_chat_bekommt_die_aufgabe(welt, monkeypatch):
    monkeypatch.setattr(fo.agy_senden, "neues_gespraech", lambda *a, **k: "neu-1")
    gebunden = []
    monkeypatch.setattr(chat_zuordnung, "bestaetigen", lambda *a: gebunden.append(a))
    ok, _ = fo.karte_starten("gamma", 7, "Bitte übernimm Issue #7", "agy")
    assert ok and gebunden == [("agy", "neu-1", "gamma")] and welt.gesendet == [("agy", "neu-1", "gamma", "Bitte übernimm Issue #7")]
    welt.ergebnis = chat_nachricht.SendeErgebnis(False, "fehler", "agy", "x", "nein")
    monkeypatch.setattr(fo, "SPERRFRIST_S", 0)
    ok, text = fo._neuer_chat(fo.Eintrag("gamma", 8, ziel="agy", auftrag="x"))
    assert ok == "unklar" and "nicht nachweislich" in text


def test_neuer_claude_chat_nur_im_freien_ordner(welt, monkeypatch, tmp_path):
    baum = dict(name="wt-gamma", projekt="", branch="", pfad=str(tmp_path))
    monkeypatch.setattr(fo_ld(), "worktrees_lesen", lambda *a, **k: [baum])
    monkeypatch.setattr(fo_ld(), "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(chat_zuordnung, "bestaetigen", lambda *a: None)
    fenster = []
    e = fo.Eintrag("gamma", 7, ziel="claude", auftrag="x")
    assert fo._neuer_chat(e, lambda *a: fenster.append(a))[0] == "gesendet"
    assert fenster[0][0] == "claude" and fenster[0][3:] == (str(tmp_path), 7)
    baum["branch"] = "fix/gamma-x-1"
    with pytest.raises(OSError):
        fo._neuer_chat(e, lambda *a: pytest.fail("Fenster"))


def fo_ld():
    from orbitdesk import leitwarte_daten
    return leitwarte_daten


def test_kartenstart_im_gespraech_auch_ohne_thema(welt, monkeypatch):
    from orbitdesk import leitwarte_orbi, orbi_sitzung
    monkeypatch.setattr(orbi_sitzung.Sitzung, "_themen", lambda self: ["alpha"])
    monkeypatch.setattr(lb, "startsperre", lambda t, n=None: "")
    monkeypatch.setattr(fo.agy_senden, "neues_gespraech", lambda *a, **k: "neu-1")
    monkeypatch.setattr(chat_zuordnung, "bestaetigen", lambda *a: None)
    s = orbi_sitzung.Sitzung()
    erg = leitwarte_orbi.starten(1, "agy", board=board("neuland"), vorschlagen_fn=s.plan_vorschlagen)
    assert erg["wartet"] and "neuen Antigravity-Chat" in erg["antwort"] and welt.gesendet == [] and "neuland" not in modi.lesen()
    antwort = s.antworten("ja", lambda t: None)
    assert "neuland" in antwort and len(welt.gesendet) == 1 and "Issue #1" in welt.gesendet[0][3] and "neuland" in modi.lesen()
    welt.frei = set()
    erg = leitwarte_orbi.starten(1, "claude", board=board("alpha", themen=("alpha",)), vorschlagen_fn=s.plan_vorschlagen)
    assert not erg["wartet"] and "im Limit" in erg["antwort"]


# --- #595 -------------------------------------------------------------------------

def _karte(harness, balken):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    fn = js[js.index("function aboKarteZeichnen("):js.index("function menge(")]
    code = """var NAME={},karteOffen={},texte=[];function farbe(){return ""}function messKnopf(){}
      function knoten(t,text,eltern,kl){var n={style:{},classList:{toggle:function(){}},addEventListener:function(){},pfad:((eltern&&eltern.pfad)||"")+"/"+(kl||"")};
        if(kl==="kont-spalte"){eltern.z=(eltern.z||0)+1;n.pfad+=eltern.z}
        if(text&&/fenster-name|fenster-reset/.test(kl||""))texte.push([kl,text,n.pfad]);return n}
    """ + fn + f"aboKarteZeichnen(null,{json.dumps(dict(harness=harness, balken=balken))});console.log(JSON.stringify(texte));"
    return json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8", check=True).stdout)


def _agy(gemini, claude):
    return [dict(fenster=n, prozent=p, bekannt=True) for n, p in
            (("Gemini 5h", 24), ("Gemini Woche", gemini), ("GPT/Claude 5h", 90), ("GPT/Claude Woche", claude))]


@pytest.mark.parametrize("gemini, claude, weg", [
    (31, 100, {"GPT/Claude 5h"}), (100, 40, {"Gemini 5h"}), (100, 100, {"Gemini 5h", "GPT/Claude 5h"}), (31, 40, set())])
def test_wochenlimit_blendet_nur_die_eigene_gruppe_aus(gemini, claude, weg):
    texte = _karte("agy", _agy(gemini, claude))
    namen = {t: p for kl, t, p in texte if kl == "fenster-name"}
    assert set(namen) == {"Gemini 5h", "Gemini Woche", "GPT/Claude 5h", "GPT/Claude Woche"} - weg
    assert all(("spalte1" in p) == t.startswith("Gemini") for t, p in namen.items())
    assert not [t for kl, t, _ in texte if kl == "fenster-reset"]      # #658: keine gelbe Dauerzeile


def test_andere_abos_blenden_5h_bei_voller_woche_weiter_aus():
    texte = _karte("codex", [dict(fenster="5h", prozent=3, bekannt=True), dict(fenster="Woche", prozent=100, bekannt=True)])
    assert [t for _, t, _ in texte] == ["Woche"]


def test_reset_steht_am_balken_und_auf_dem_tablet_kurz():
    """#658: Die Dauer bis zum Reset ist auch im flachen Streifen zu sehen, ohne Tippen."""
    css = leitwarte_ui.render_html()
    assert ".kont:not(.offen) .fenster-zeile .fenster-reset { flex:none;" in css
    texte = _karte("codex", [dict(fenster="Woche", prozent=100, bekannt=True, reset="in Kürze")])
    assert ["in Kürze", "/kont/fenster-zeile/fenster-reset"] in [t[1:] for t in texte]


# --- #596 -------------------------------------------------------------------------

def test_einstufung_kommt_nur_aus_der_einstellung(umgebung):
    assert anzeige.sensible_themen_lesen() == ("personal-ai-agent",) and leitwarte_technik.erlaubt("personal-ai")      # ohne Einstellung vorsichtig
    anzeige.sensible_themen_setzen([])
    assert anzeige.sensible_themen_lesen() == () and not chat_inspektor.ist_sensibles_thema("personal-ai-agent")
    assert not chat_inspektor._ist_sensibler_kontext("Personal Agent bauen") and not leitwarte_technik.erlaubt("personal-ai-agent")
    anzeige.sensible_themen_setzen(["Neues Thema"])
    assert chat_inspektor.ist_sensibles_thema("neues_thema") and not chat_inspektor.ist_sensibles_thema("personal-ai-agent")


# --- Start und Automatik einmal je Projekt -------------------------------------------

def _projektkopf(eigene, karten, weiter):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    fn = js[js.index("function projektStart("):js.index("function wartend(")] + js[js.index("function kartenStatus("):js.index("function projektDialog(")]
    code = """var aus=[],gesendet=[],gestartet=[],startWahl={},REIHE=["claude","codex"];
      function knoten(t,text,eltern,kl){var n={t:t,text:text,kl:kl,style:{setProperty:function(){}},dataset:{},h:{},attr:{},setAttribute:function(a,b){this.attr[a]=b},
        addEventListener:function(a,f){this.h[a]=f}};aus.push(n);return n}
      function kurzTitel(t){return t} function treibstoffText(h){return h} function dockZeigen(){} var kanban=[];function fokusZeigen(p){kanban.push(p)}
      function projektfolge(){return board.projektfolge} function auftragStarten(n,h){gestartet.push([n,h])}
      function folgeSenden(p,d){gesendet.push([p,d])}
      var board=""" + json.dumps(dict(projektfolge=dict(weiter=weiter), issue_stand=dict(karten=karten))) + ";" + fn + """
      projektStart(null,"probe",""" + json.dumps([dict(i=dict(nummer=n, titel="T")) for n in eigene]) + """,board);
      aus.filter(n=>n.t==="select").forEach(n=>{n.value="codex";n.h.change()});
      aus.filter(n=>n.t==="button").forEach(n=>n.h.click());
      console.log(JSON.stringify({texte:aus.filter(n=>n.text).map(n=>n.text),gesendet,gestartet,kanban,startWahl,weiter:board.projektfolge.weiter}));"""
    return json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8", check=True).stdout)


def test_projektkopf_startet_die_oberste_startbare_und_schaltet_die_automatik():
    frei, zu = dict(startklar=True, grund="", thema="probe-chat"), dict(startklar=False, grund="Noch in Arbeit")
    r = _projektkopf([5, 6, 7], {"5": zu, "6": frei, "7": frei}, [])
    assert "Als Nächstes: #6 T" in r["texte"] and r["gestartet"] == [[6, "codex"]] and r["startWahl"] == {"probe": "codex"} and r["kanban"] == ["probe"]
    assert "↻ Auto aus" in r["texte"] and r["gesendet"] == [["/api/projekt/folge", dict(projekt="probe", weiter=True)]] and r["weiter"] == ["probe"]
    r = _projektkopf([5], {"5": zu}, ["probe"])
    assert not r["gestartet"] and "↻ Auto an" in r["texte"] and r["gesendet"][0][1]["weiter"] is False
    assert not _projektkopf([5], {"5": zu}, None)["gesendet"]


def _hinweise(board, grund=""):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    fn = js[js.index("function projektHinweise("):js.index("function hinweiseZeigen(")]
    code = "var los=[],board=" + json.dumps(board) + """;function belegung(){return null} function wartend(){return []} function datum(){return "28.12."}
      function folgeSatz(f){return f?"Danach geht es weiter.":""} function auftragStarten(n,h){los.push([n,h])} function steuerAktion(a,t){los.push([a,t])}
      """ + fn + """var h=projektHinweise("probe",""" + json.dumps(grund) + """);h.forEach(x=>x.knopf&&x.knopf[1]());
      console.log(JSON.stringify([h.map(x=>[x.text,!!x.dringend,x.knopf?x.knopf[0]:"",x.mehr||[]]),los]));"""
    return json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8", check=True).stdout)


def test_wichtigster_hinweis_zuerst_und_kein_text_geht_verloren():
    """#714: Eine Zeile am Projekt, der Rest beim Antippen."""
    assert _hinweise({}) == [[], []]
    h, los = _hinweise(dict(
        folgestarts={"probe": {}}, chat_wartet={"probe": dict(text="wartet", satz="Der Chat wartet.")},
        auftrag_liegt={"probe": dict(nummer=6, text="Liegt seit 9 Minuten.")}, codexziele={"probe": dict(text="Ziel ruht", thema="probe", knopf=True)},
        anstoesse={"probe": dict(text="Braucht dich.", zeit=1, frage="Welche Farbe?", antwort="")}), "Noch in Arbeit")
    assert [x[0] for x in h] == ["Liegt seit 9 Minuten.", "Braucht dich. 28.12.", "Der Chat wartet.", "Ziel ruht", "Danach geht es weiter.", "Noch in Arbeit"]
    assert [x[1] for x in h] == [True, True, True, True, False, False] and h[1][3] == []
    assert los == [[6, "auto"], ["zielstart", "probe"]]


def test_offene_rueckfrage_ohne_issue_ueberdeckt_keinen_projektstatus():
    h, los = _hinweise(dict(anstoesse={"probe": dict(phase="nutzer", text="Entscheidung", frage="Welche Farbe?", zeit=1)},
                            codexziele={"probe": dict(text="Ziel läuft")}))
    assert h == [["Ziel läuft", False, "", []]] and not los


def test_projektkopf_ist_eine_zeile_mit_aufklappbaren_hinweisen():
    js, css = leitwarte_ui.render_js(), leitwarte_ui.render_html()
    kopf = js[js.index("function hinweiseZeigen("):js.index("function wartend(") if js.index("function wartend(") > js.index("function hinweiseZeigen(") else None]
    assert "hinweisOffen[p] = kasten.open" in kopf and "innerHTML" not in kopf


def test_aufgaben_und_projekte_scrollen_getrennt():
    """#746: Ein aufgeklapptes Projekt zeigt alle Aufgaben in einem eigenen Kasten, beide Stellen bleiben beim Auffrischen."""
    js, css = leitwarte_ui.render_js(), leitwarte_ui.render_html()
    assert "aufgabenKnopf" not in js and "alleAufgaben" not in js and ".aufgaben-mehr" not in css
    kasten = css[css.index("    .aufgaben {"):css.index("    .aufgaben > .karte")]
    assert "overflow-y:auto" in kasten and "overscroll-behavior:contain" in kasten and "max-height" in kasten
    spalte = js[js.index("function spalte("):js.index("function spalte(") + 900]
    assert spalte.index("innen[a.dataset.aufgaben] = a.scrollTop") < spalte.index("leeren(l)") < spalte.index("a.scrollTop = innen[")


def test_automatik_gilt_fuer_das_projekt_auch_bei_anderem_chatnamen(monkeypatch, tmp_path):
    from orbitdesk import folge_dienst as fd, issue_reihenfolge as ir, projekt_folge as pf
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    pf.aendern(dict(projekt="readfree", weiter=True))
    assert pf.lesen({})["weiter"] == ["readfree"]
    pf.weiter_setzen("readfree-mobile", False)
    assert pf.weiter() == {}
    pf.weiter_setzen("weiterbildung", True)
    assert list(pf.weiter()) == ["examtrainer"]
    for falsch in (dict(projekt="geheim", weiter=True), dict(projekt="a", weiter=1), dict(projekt="a", weiter=True, zu=True)):
        with pytest.raises(ValueError):
            pf.aendern(falsch)
    monkeypatch.setattr(modi, "lesen", lambda *a, **k: {"readfree-mobile": 1, "alpha": 1})
    assert (fd._chat("readfree"), fd._chat("alpha"), fd._chat("neu")) == ("readfree-mobile", "alpha", "neu")


def test_automatik_findet_etikett_mit_unterstrich_und_kurzen_ordnernamen(monkeypatch):
    from orbitdesk import folge_dienst as fd, folgestart as fs, leitwarte_daten as ld
    p = "personal-ai-agent"
    baeume = [dict(name="wt-personal-ai", projekt=None, branch=""), dict(name="wt-orbitdesk", projekt="orbitdesk", branch="x")]
    assert fd._ordner(p, baeume).name == "wt-personal-ai"
    for falsch in (baeume[1:], baeume + [dict(name="wt-personal-ai-agent", projekt=None, branch="")], baeume + [dict(name="alt", projekt=p, branch="y")]):
        with pytest.raises(fs.Warten):
            fd._ordner(p, falsch)
    issues = [dict(number=n, labels=[dict(name=l)]) for n, l in ((5, "projekt:personal_ai_agent"), (6, "projekt:orbitdesk"), (7, "claude-pc"))]
    monkeypatch.setattr(fd, "_bindung", lambda *a: ("claude", "s"))
    monkeypatch.setattr(fd, "_bereit", lambda *a: None)
    monkeypatch.setattr(fd, "mergebeleg", lambda *a: ("feat/personal-ai-agent-x-4", "b" * 40))
    monkeypatch.setattr(fd, "abraeumen", lambda repo, wt, *a: wt.name)
    monkeypatch.setattr(fd.leitwarte_aktivitaet, "aktivitaeten", lambda: [])
    monkeypatch.setattr(ld, "worktrees_lesen", lambda *a, **k: baeume)
    monkeypatch.setattr(ld, "_ausfuehren", lambda *a: json.dumps(issues))
    r = dict(projekt=p, phase="offen", pr=9, issue=4, stand="a" * 40)
    stand = fd._stand(None, r)
    assert [i["nummer"] for i in stand["issues"]] == [5] and r["hauptstand"] == "wt-personal-ai"
    r["issue"] = 5
    with pytest.raises(fs.Warten):
        fd._stand(None, r)
