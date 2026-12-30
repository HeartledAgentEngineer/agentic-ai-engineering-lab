"""#857: Ein Issue-Wunsch wird sofort zum Vorschlag, „Ja“ sofort beantwortet und genau einmal angelegt. Kein echtes GitHub, kein Modell."""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest

from orbitdesk import issue_anlegen as ia, leitwarte_daten as ld, leitwarte_orbi as lo, orbi_auftrag as oa, orbi_chronik, orbi_log, orbi_nachsehen, orbi_sitzung as os_, orbi_wunsch as ow

NAMEN = {"orbitdesk", "concertify", "typefree", "personal-ai-agent"}
SATZ = "Neues Issue für OrbitDesk: Die Schrift in der Leitwarte ist zu klein."
ENTWURF, ANLEGEN, FINDEN, LABEL, AEHNLICH = ia.entwurf, ia.anlegen, ia.finden, ia.label_fehlt, ia.aehnliche


class Gh:
    """Ein erfundenes GitHub: merkt sich jedes Anlegen und zeigt es danach in der Liste."""

    def __init__(self):
        self.issues, self.erstellt, self.antwort, self.kommt_an, self.weg = [], 0, None, True, False

    def __call__(self, befehl, cwd):
        if self.weg:
            raise subprocess.CalledProcessError(1, befehl)
        if befehl[1:3] == ["label", "list"]:
            return json.dumps([{"name": "projekt:orbitdesk"}, {"name": "projekt:concertify"}])
        if befehl[1:3] == ["issue", "list"]:
            return json.dumps(self.issues)
        assert befehl[1:3] == ["issue", "create"]
        self.erstellt += 1
        w = dict(zip(befehl[3::2], befehl[4::2]))
        nr = 500 + self.erstellt
        if self.kommt_an:
            self.issues.append({"number": nr, "title": w["--title"], "body": w["--body"], "labels": [{"name": w["--label"]}]})
        if self.antwort is not None:
            raise self.antwort
        return f"https://github.com/a/b/issues/{nr}\n"


@pytest.fixture
def gh(monkeypatch):
    g, mehr = Gh(), {"repo": Path(".")}
    monkeypatch.setattr(ia.chat_inspektor, "ist_sensibles_thema", lambda t: t == "personal-ai-agent")
    monkeypatch.setattr(ia, "projekte", lambda: set(NAMEN))
    monkeypatch.setattr(ia, "entwurf", lambda *a, **k: ENTWURF(*a, **{"pii_fn": lambda *_: [], **k, **mehr}))
    monkeypatch.setattr(ia, "anlegen", lambda *a, **k: ANLEGEN(*a, **k, **mehr, runner=g, pii_fn=lambda *_: []))
    monkeypatch.setattr(ia, "finden", lambda k: FINDEN(k, **mehr, runner=g))
    monkeypatch.setattr(ia, "label_fehlt", lambda p: LABEL(p, **mehr, runner=g))
    monkeypatch.setattr(ia, "aehnliche", lambda p, t: AEHNLICH(p, t, **mehr, runner=g))
    monkeypatch.setattr(ld, "issues_verwerfen", lambda: None)
    monkeypatch.setattr(os_.sprach_agent, "kontext_neu_anstossen", lambda: None)
    monkeypatch.setattr(orbi_nachsehen, "fragen", lambda *a, **k: pytest.fail("kein Nachsehen"))
    monkeypatch.setattr(os_.orbi_brain, "aufrufen", lambda *a, **k: pytest.fail("kein Modell"))
    monkeypatch.setattr(os_, "_SITZUNG", os_.Sitzung())
    monkeypatch.setattr(oa, "_schlafen", lambda s: None)
    monkeypatch.setattr(oa, "_stand", type(oa._stand)())
    g.wartend = []      # jeder Hintergrundlauf startet erst, wenn der Test es sagt
    monkeypatch.setattr(oa, "_im_hintergrund", g.wartend.append)
    g.alle = lambda: [g.wartend.pop(0)() for _ in list(g.wartend)]
    return g


def _frage(text, vorschlag=""):
    return lo.frage(text, vorschlag, board_fn=lambda: pytest.fail("ein Wunsch braucht keinen Stand"), nebenher=True)


# --- Erkennen --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("satz, projekt, titel", [
    (SATZ, "orbitdesk", "Die Schrift in der Leitwarte ist zu klein"),
    ("Leg bitte ein neues Issue für Orbit Desk an: Welche Fehler gibt es zeigt zu viel.", "orbitdesk", "Welche Fehler gibt es zeigt zu viel"),
    ("Die Playlist in Concertify lädt nicht. Leg dafür bitte ein Issue an.", "concertify", "Die Playlist in Concertify lädt nicht"),
    ("Kannst du zu typeFREE ein Issue anlegen, dass das Diktat zu spät startet?", "typefree", "Das Diktat zu spät startet"),
    ("Erstell mir ein Ticket für OrbitDesk. Der Harness wird beim Shuttle falsch angezeigt.", "orbitdesk", "Der Harness wird beim Shuttle falsch angezeigt"),
    ("Neue Aufgabe für OrbitDesk: Der Concertify Chat hängt in der Liste", "orbitdesk", "Der Concertify Chat hängt in der Liste"),
    ("Mir ist zu OrbitDesk etwas eingefallen: Shuttles sollen beim Landen leuchten.", "orbitdesk", "Shuttles sollen beim Landen leuchten"),
])
def test_wunsch_wird_mit_projekt_und_titel_erkannt(satz, projekt, titel):
    w = ow.erkennen(satz, lambda: NAMEN)
    assert (w.projekt, w.titel) == (projekt, titel)


@pytest.mark.parametrize("satz", [
    "Welche neuen Issues gibt es?", "Hast du ein neues Issue für OrbitDesk angelegt?", "Leg kein neues Issue für OrbitDesk an.", "Wie lege ich ein neues Issue an?",
    "Sag dem Codex Chat, er soll ein neues Issue anlegen: Schrift zu klein", "Schieb die neue Aufgabe für OrbitDesk nach oben", "Mach mir einen Überblick über die Aufgaben",
    "Ja, neues Issue für OrbitDesk: Schrift zu klein", "Starte Issue 12 in OrbitDesk", "Mach ein Issue zu.", "Soll ich ein neues Issue anlegen?",
    "Ich möchte nicht, dass du ein Issue für OrbitDesk anlegst: Die Schrift ist zu klein.", "Du sollst nie ein neues Issue für OrbitDesk anlegen: Schrift zu klein",
    "Bitte ohne ein neues Issue für OrbitDesk: Die Schrift ist zu klein", "Leg ein neues Issue für OrbitDesk an, nein, lieber nicht.",
    "Mir ist zu OrbitDesk etwas eingefallen: Shuttles leuchten beim Landen, leg aber kein Issue an."])
def test_fragen_verneinungen_und_auftraege_sind_kein_wunsch(satz):
    assert ow.erkennen(satz, lambda: NAMEN) is None


@pytest.mark.parametrize("satz", ["Neues Issue für OrbitDesk bitte", "Mach daraus ein Issue", "Leg ein neues Issue an: Schrift ist zu klein",
                                  "Leg ein Issue für OrbitDesk an: Schrift zu klein. Und starte es gleich.",
                                  "Neues Issue für OrbitDesk: erstens ist die Schrift zu klein, zweitens hängt die Liste.",
                                  "Neues Issue für OrbitDesk:\n1. Schrift zu klein\n2. Liste hängt",
                                  "Neues Issue für OrbitDesk: Schrift zu klein. Und noch ein neues Issue für Concertify: Liste leer."])
def test_unvollstaendiges_und_mehreres_ordnet_das_modell(satz):
    assert ow.erkennen(satz, lambda: NAMEN).titel == ""


@pytest.mark.parametrize("stueck", ["für für für zu ", "bitte mal ", "für a b c d e f ", "ein neues ", "Orbi, so und "])
def test_erkennung_bleibt_auch_bei_langem_text_schnell(stueck):
    ab = time.monotonic()
    for anfang in ("leg ", "bitte ", "neues issue "):
        ow.erkennen((anfang + stueck * 700)[:2000], lambda: NAMEN)
    assert time.monotonic() - ab < 2


ORDNER = "C:" + "\\Users\\"      # zusammengesetzt, damit hier kein Benutzerpfad steht
FEHLER = "Beim Speichern in OrbitDesk kommt immer eine Fehlermeldung.\nTraceback (most recent call last):\n  File \"" + ORDNER + "Ada Beispiel\\orbitdesk\\zeigen.py\", line 12\n" \
         "ValueError: Der Stand passt nicht\n" + "Danach bleibt das Fenster leer und die Karte fehlt. " * 14


def test_lange_fehlermeldung_wird_beschreibung_ohne_benutzernamen(gh):
    w = ow.erkennen(FEHLER, lambda: NAMEN)
    assert w.projekt == "orbitdesk" and w.titel == "Beim Speichern in OrbitDesk kommt immer eine Fehlermeldung"
    assert "Ada" not in w.text and "(Benutzerordner)\\orbitdesk" in w.text and "ValueError" in w.text and len(w.text) > ia.TEXT_MAX
    e = _frage(FEHLER)
    assert e["wartet"] and "gekürzt vorgelesen" in e["antwort"] and len(e["antwort"]) < 600
    _frage("ja", e["vorschlag"]), gh.alle()
    assert gh.erstellt == 1 and gh.issues[0]["body"].count("Karte fehlt") == 14
    assert ow.erkennen("Die Fehlermeldung ist weg.", lambda: NAMEN) is None and ow.erkennen(FEHLER + " Woran liegt das?", lambda: NAMEN) is None
    assert ow.erkennen("Prüf das bitte. " + FEHLER, lambda: NAMEN) is None


@pytest.mark.parametrize("pfad, bleibt", [
    (ORDNER + "Ada Beispiel4711", True), (f"Datei {ORDNER}Ada Beispiel4711 fehlt", True), (ORDNER + "Ada", False), (ORDNER + "O'Ada Beispiel4711", True), (f"'{ORDNER}Ada'", False), (f'"{ORDNER}Ada"', False),
    (ORDNER + r"Ada Beispiel4711\bild.png", False), (ORDNER.replace("\\", "/") + "Ada Beispiel4711/bild.png", False),
    (ORDNER.replace("\\", "\\\\") + r"Ada Beispiel4711\\bild.png", False)])
def test_benutzerordner_wird_ganz_entfernt_oder_haelt_das_issue_auf(gh, monkeypatch, pfad, bleibt):
    text = ow.erkennen(f"Neues Issue für OrbitDesk: Die Karte bleibt leer.\n{pfad}", lambda: NAMEN).text
    assert ("Ada" in text) is bleibt and ("Beispiel4711" in text) is bleibt
    pii_pfad = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"'`|*?<>]+", re.I)      # wie `RE_PFAD` in `werkzeuge/pii_schranke.py`
    assert bool(pii_pfad.search(text)) is bleibt, "was stehen bleibt, muss die Prüfung auf persönliche Daten anhalten"


def test_verneinung_laesst_den_wartenden_vorschlag_stehen(gh, monkeypatch):
    v = _frage(SATZ)
    e = _frage("Ich möchte nicht, dass du ein Issue für OrbitDesk anlegst: Die Liste ist leer.")      # der ganze Weg, ohne Modell
    assert e["wartet"] and "dazu lege ich nichts an" in e["antwort"] and e["vorschlag"] == v["vorschlag"]
    gh.alle()
    assert gh.erstellt == 0
    _frage("ja", v["vorschlag"]), gh.alle()
    assert gh.erstellt == 1 and "Schrift" in gh.issues[0]["title"]


# --- Vorschlag -------------------------------------------------------------------------------------------------

def test_vorschlag_steht_ohne_github_da_und_die_suche_ergaenzt_ihn(gh, monkeypatch):
    zeiten = []
    monkeypatch.setattr(orbi_log, "ereignis", lambda name, **f: zeiten.append((name, f)))
    gh.issues.append({"number": 7, "title": "OrbitDesk v0.1.2: Schrift in der Leitwarte zu klein", "body": "", "labels": [{"name": "projekt:orbitdesk"}]})
    gh.weg = True      # selbst ohne GitHub kommt der Vorschlag
    e = _frage(SATZ)
    assert e["wartet"] and "zu orbitdesk die Aufgabe „Die Schrift in der Leitwarte ist zu klein“" in e["antwort"] and e["weg"] == "planer"
    assert oa.stand(e["nebenher"]) == {"fertig": False, "art": "suche"} and gh.erstellt == 0
    gh.weg = False
    gh.alle()
    s = oa.stand(e["nebenher"])
    assert s["fertig"] and "Aufgabe 7" in s["text"] and gh.erstellt == 0
    felder = [f for n, f in zeiten if n == "dauer"]
    assert [f["teil"] for f in felder] == ["issue_vorschlag", "issue_suche"] and all(set(f) == {"teil", "ms"} and isinstance(f["ms"], int) for f in felder)


@pytest.mark.parametrize("titel,spur,hinweis", [
    ("Die Schrift in der Leitwarte ist zu klein", "Schnell", "lesbar"),
    ("Suche findet keine Treffer", "Normal", "ohne Treffer"),
    ("Nachricht zweimal senden", "Voll", "doppelt"),
])
def test_pruefplan_steht_vor_ja_auf_der_karte_und_danach_im_issue(gh, titel, spur, hinweis):
    vorher = time.monotonic()
    v = _frage(f"Neues Issue für OrbitDesk: {titel}.")
    assert time.monotonic() - vorher < 8
    karte = v["plan"][0]["text"]
    assert gh.erstellt == 0 and v["wartet"]
    assert f"Spur {spur}" in karte and "Warteschlange" in karte and "nach Version" in karte
    assert hinweis in karte and karte in v["antwort"]
    vorher = time.monotonic()
    ja = _frage("ja", v["vorschlag"])
    assert time.monotonic() - vorher < 2
    assert "Ist bestätigt" in ja["antwort"] and gh.erstellt == 0
    gh.alle()
    assert gh.erstellt == 1
    body = gh.issues[0]["body"]
    checks = re.findall(r"^- \[ \] (.+)$", body, re.M)
    assert f"Vorgeschlagene Spur: {spur}." in body
    assert len(checks) == 2 and all(p in karte for p in checks)


@pytest.mark.nur_github
def test_browser_zeigt_den_pruefplan_vor_der_freigabe(gh, tmp_path):
    import os
    import shutil
    from orbitdesk import leitwarte_ui

    chrome = shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        kandidat = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
        if not kandidat.is_file():
            pytest.skip("Kein Chromium-Browser installiert")
        chrome = str(kandidat)
    v = _frage(SATZ)
    js = leitwarte_ui.render_js()
    knoten = js[js.index("  function knoten("):js.index("  function leeren(")]
    karte = js[js.index("  var PLAN_FRIST"):js.index("  function nebenherHolen(")]
    seite = tmp_path / "vorschlag.html"
    seite.write_text("<meta charset=utf-8><title>Test</title><body><script>" + knoten + karte
                      + "planZeigen(document.body," + json.dumps({"plan": v["plan"]}) + ");"
                      + 'const k=document.querySelector(".plan-stand.wartet");'
                      + 'if(k.offsetHeight && ["Spur Schnell","lesbar","Warteschlange","wartet auf dein Ja"].every(t=>k.innerText.includes(t)))'
                      + 'document.title="Vorschlag sichtbar";</script>', encoding="utf-8")
    lauf = subprocess.run([chrome, "--headless=new", "--disable-background-networking", "--no-first-run",
                           "--user-data-dir=" + str(tmp_path / "profil"), "--dump-dom", seite.as_uri()],
                          capture_output=True, timeout=40, check=True)
    assert b"<title>Vorschlag sichtbar</title>" in lauf.stdout and gh.erstellt == 0


def test_neuer_wunsch_ersetzt_den_wartenden_vorschlag(gh):
    _frage(SATZ)
    e = _frage("Neues Issue für Concertify: Die Playlist bleibt leer.")
    assert e["antwort"].startswith("Den vorigen Vorschlag habe ich verworfen.") and "concertify" in e["antwort"]
    _frage("ja", e["vorschlag"]), gh.alle()
    assert [i["labels"][0]["name"] for i in gh.issues] == ["projekt:concertify"]


def test_sensibles_projekt_geht_nicht_den_schnellen_weg(gh, monkeypatch):
    monkeypatch.setattr(os_.sprach_agent, "stt_blockiert_grund", lambda **k: "gesperrt" if "personal" in str(k.get("text")).lower() else None)
    e = lo.frage("Neues Issue für Personal AI Agent: Der Knopf fehlt.")
    assert not e.get("wartet") and "Sensibler Modus" in e["antwort"] and not gh.wartend


def test_ohne_projekt_fragt_orbi_nur_das_modell_ohne_nachsehen(gh, monkeypatch):
    fragen = []
    monkeypatch.setattr(os_.Sitzung, "_roh_vom_modell", lambda self, *a, **k: fragen.append(1) and None)
    e = _frage("Mach daraus bitte ein Issue")
    assert fragen == [1] and "Projekt und Inhalt" in e["antwort"] and not e.get("wartet")


# --- Ja --------------------------------------------------------------------------------------------------------

def test_ja_antwortet_vor_dem_anlegen_und_das_ergebnis_kommt_in_den_chat(gh):
    v = _frage(SATZ)
    ja = _frage("ja", v["vorschlag"])
    assert gh.erstellt == 0 and "Ist bestätigt" in ja["antwort"] and [p["stand"] for p in ja["plan"]] == ["laeuft"] and not ja.get("wartet")
    gh.alle()
    s = oa.stand(ja["nebenher"])
    assert gh.erstellt == 1 and s["ok"] and "Aufgabe 501" in s["text"] and s["ereignisse"][0]["art"] == "ablauf gut"
    assert orbi_chronik.alle()[-1]["text"] == s["text"] and "Aufgabe 501" in os_.sitzung().verlauf[-1]["antwort"]


def test_doppeltes_ja_legt_nur_einmal_an(gh):
    v = _frage(SATZ)
    antworten = [_frage("ja", v["vorschlag"]), _frage("ja", v["vorschlag"]), _frage("Ja", "keiner")]
    gh.alle()
    antworten.append(_frage("ja", "keiner"))
    assert gh.erstellt == 1 and all("schon bestätigt" in a["antwort"] for a in antworten[1:])
    assert "gerade an" in antworten[2]["antwort"] and "Aufgabe 501" in antworten[3]["antwort"]


def test_zwei_ja_zur_selben_zeit(gh):
    v = _frage(SATZ)
    gh.wartend.clear()
    faeden = [threading.Thread(target=_frage, args=("ja", v["vorschlag"])) for _ in range(4)]
    [f.start() for f in faeden], [f.join() for f in faeden]
    assert len(gh.wartend) == 1
    gh.alle()
    assert gh.erstellt == 1


def test_nein_legt_nichts_an(gh):
    v = _frage(SATZ)
    _frage("nein", v["vorschlag"]), gh.alle()
    assert gh.erstellt == 0 and not oa.pfad().exists()


def test_fehlschlag_wird_klar_gemeldet(gh):
    v = _frage(SATZ)
    gh.alle()
    gh.weg = True
    ja = _frage("ja", v["vorschlag"])
    gh.alle()
    s = oa.stand(ja["nebenher"])
    assert not s["ok"] and "nicht angelegt. GitHub antwortet gerade nicht." in s["text"] and gh.erstellt == 0
    assert orbi_chronik.alle()[-1]["art"] == "ablauf rot" and oa._phase(ja["nebenher"] + "-0")[0] == "gescheitert"


@pytest.mark.parametrize("kommt_an, ok, phase", [(True, True, "fertig"), (False, False, "unklar")])
def test_unklares_ergebnis_wird_gesucht_und_nie_wiederholt(gh, kommt_an, ok, phase):
    gh.antwort, gh.kommt_an = subprocess.TimeoutExpired("gh", 20), kommt_an
    ja = _frage("ja", _frage(SATZ)["vorschlag"])
    gh.alle()
    s = oa.stand(ja["nebenher"])
    assert gh.erstellt == 1 and s["ok"] is ok and oa._phase(ja["nebenher"] + "-0")[0] == phase
    assert ("Aufgabe 501" in s["text"]) is ok and ("sende sie nicht noch einmal" in s["text"]) is not ok
    oa.aufholen()
    assert not gh.wartend and gh.erstellt == 1


def test_ohne_vormerkung_wird_nichts_angelegt(gh, monkeypatch):
    v = _frage(SATZ)
    gh.wartend.clear()
    monkeypatch.setattr(oa, "_db", lambda: (_ for _ in ()).throw(OSError("voll")))
    assert "nichts angelegt" in _frage("ja", v["vorschlag"])["antwort"] and not gh.wartend


# --- Neustart --------------------------------------------------------------------------------------------------

def _neustart(gh):
    gh.wartend.clear()
    oa._stand.clear()
    os_.zuruecksetzen()
    oa.aufholen()
    gh.alle()


def test_neustart_vor_dem_senden_legt_genau_einmal_an(gh):
    _frage("ja", _frage(SATZ)["vorschlag"])
    alter_lauf = gh.wartend[-1]
    _neustart(gh)
    assert gh.erstellt == 1 and "Aufgabe 501" in orbi_chronik.alle()[-1]["text"]
    alter_lauf()      # das alte OrbitDesk lebte noch: Der Auftrag ist vergeben
    _neustart(gh)
    assert gh.erstellt == 1 and len(orbi_chronik.alle()) == 1


@pytest.mark.parametrize("kommt_an", [True, False])
def test_neustart_nach_dem_senden_sucht_nur(gh, kommt_an):
    gh.antwort, gh.kommt_an = SystemExit(), kommt_an      # mitten im Anlegen beendet
    _frage("ja", _frage(SATZ)["vorschlag"])
    with pytest.raises(SystemExit):
        gh.alle()
    gh.antwort = None
    _neustart(gh)
    assert gh.erstellt == 1 and ("ist angelegt" if kommt_an else "sende sie nicht noch einmal") in orbi_chronik.alle()[-1]["text"]


@pytest.mark.parametrize("erreichbar", [True, False])
def test_neustart_zwischen_ergebnis_und_meldung_holt_die_meldung_nach(gh, monkeypatch, erreichbar):
    ja = _frage("ja", _frage(SATZ)["vorschlag"])
    gh.weg = not erreichbar
    with monkeypatch.context() as m:
        m.setattr(oa, "_melden", lambda *a: (_ for _ in ()).throw(SystemExit()))      # genau dazwischen beendet
        with pytest.raises(SystemExit):
            gh.alle()
    assert orbi_chronik.alle() == [] and oa._phase(ja["nebenher"] + "-0")[0] == ("fertig" if erreichbar else "gescheitert")
    _neustart(gh)
    assert [("Aufgabe 501" if erreichbar else "nicht angelegt") in e["text"] for e in orbi_chronik.alle()] == [True]
    _neustart(gh)
    assert len(orbi_chronik.alle()) == 1 and gh.erstellt == int(erreichbar)


def test_ungemeldetes_ergebnis_wird_nie_aufgeraeumt(gh):
    _frage("ja", _frage(SATZ)["vorschlag"]), gh.alle()
    with oa.closing(oa._db()) as db, db:
        db.execute("INSERT INTO auftrag SELECT 'gemeldet', 1, phase, daten, '' FROM auftrag LIMIT 1")
        db.execute("INSERT INTO auftrag SELECT 'offen', 1, phase, daten, 'Noch nicht gesagt.' FROM auftrag LIMIT 1")
    oa.starten("neu", [])
    assert oa._phase("gemeldet")[0] == "" and oa._phase("offen")[0] == "fertig"


def test_meldung_vor_dem_abhaken_unterbrochen_steht_nur_einmal_im_chat(gh):
    ja = _frage("ja", _frage(SATZ)["vorschlag"])
    gh.alle()
    with oa.closing(oa._db()) as db, db:      # gemeldet, aber noch nicht abgehakt
        db.execute("UPDATE auftrag SET ergebnis=?", (oa.stand(ja["nebenher"])["text"],))
    _neustart(gh)
    assert len(orbi_chronik.alle()) == 1


def test_altes_ja_wird_nach_langer_pause_nicht_mehr_angelegt(gh, monkeypatch):
    _frage("ja", _frage(SATZ)["vorschlag"])
    monkeypatch.setattr(oa, "_uhr", lambda: time.time() + oa.ALT_S + 60)
    _neustart(gh)
    assert gh.erstellt == 0 and "Sag sie mir bitte noch einmal" in orbi_chronik.alle()[-1]["text"]


def test_seite_holt_das_ergebnis_nur_mit_token(gh):
    import urllib.error
    import urllib.request
    from orbitdesk import mobile_server
    ja = _frage("ja", _frage(SATZ)["vorschlag"])
    gh.alle()
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token="t" * 40, status_fn=lambda: {}, zustellen_async=False, orbi_frage_fn=lambda *a: {})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/orbi/nebenher?id="
        oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def holen(kennung):
            with oeffner.open(urllib.request.Request(url + kennung, headers={"Authorization": "Bearer " + "t" * 40}), timeout=5) as r:
                return json.loads(r.read())
        assert "Aufgabe 501" in holen(ja["nebenher"])["text"] and holen("fremd") == {"fertig": True, "unbekannt": True}
        with pytest.raises(urllib.error.HTTPError) as fehler:
            oeffner.open(url + ja["nebenher"], timeout=5)
        assert fehler.value.code == 401
    finally:
        srv.shutdown()
        srv.server_close()


# --- Fernweg und Anruf -----------------------------------------------------------------------------------------

def test_vom_handy_wartet_die_antwort_auf_das_ergebnis(gh):
    v = lo.fern_frage("Neues Issue für OrbitDesk: Die Karte bleibt leer.")
    ja = lo.fern_frage("ja")
    assert v["wartet"] and "Aufgabe 501" in ja["antwort"] and gh.erstellt == 1 and not gh.wartend


def test_im_anruf_am_pc_wird_das_ergebnis_nachgesprochen(gh):
    gesagt = []
    for text in (SATZ, "ja"):
        lauf = os_.neuer_lauf()
        lauf.nebenher, lauf.nebenher_sagen = True, lambda satz, *gilt: gesagt.append(satz)
        os_.antworten(text, lambda s: None, lauf=lauf)
        gh.alle()
    assert len(gesagt) == 1 and "Aufgabe 501" in gesagt[0]


def test_nachmelden_wartet_bis_niemand_spricht(monkeypatch):
    import asyncio
    from orbitdesk import sprach_agent as sa

    async def lauf():
        p = sa.FullDuplexVoicePipeline(asyncio.get_running_loop(), kontext_cache=False)
        p._aktiv, p.zustand = True, sa.LiveAnrufZustand.SPRECHEN
        warten = asyncio.get_running_loop().run_in_executor(None, p.nachmelden, "Nicht angelegt.")
        await asyncio.sleep(0.4)
        assert p.tts_sentence_queue.empty()
        p.zustand = sa.LiveAnrufZustand.HOEREN
        await warten
        return await asyncio.wait_for(p.tts_sentence_queue.get(), 2)
    assert asyncio.run(lauf())[1] == "Nicht angelegt."


# --- Seite -----------------------------------------------------------------------------------------------------

KOPF = """
function K(t) { this.textContent = t || ""; this.kinder = []; this.k = []; var s = this; this.classList = { contains: function (x) { return s.k.indexOf(x) >= 0; },
  add: function (x) { s.k.push(x); }, remove: function (x) { s.k = s.k.filter(function (y) { return y !== x; }); } }; }
function knoten(t, text, e, k) { var n = new K(text); if (k) { n.k = k.split(" "); } e.kinder.push(n); n.firstChild = n; return n; }
var karte = new K(); karte.firstChild = new K("vorher"); var b = { querySelector: function () { return karte; } }, gesagt = [], blasen = [], gesagtNr = {}, ruf = null, vorlesenAn = true;
function ansageDarf() { return false; } function sprechen(t) { gesagt.push(t); } function laden() {} function blase(t) { blasen.push(t); } function token() { return "t"; }
function ereignisseZeigen(l) { (l || []).forEach(function (e) { blasen.push(e.text); }); }
"""


def _js(rest):
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function nebenherHolen"):js.index("  function planEnde(k, text)")]
    return json.loads(subprocess.run(["node", "-"], input=KOPF + teil + rest, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout)


def test_seite_ergaenzt_den_vorschlag_nur_solange_er_wartet():
    assert _js("""karte.k = ["wartet"]; nebenherZeigen(b, { fertig: true, art: "suche", text: "Wie 7." }); karte.k = []; nebenherZeigen(b, { fertig: true, art: "suche", text: "Zu spät." });
console.log(JSON.stringify([karte.kinder.map(function (x) { return x.textContent; }), gesagt]));""") == [["🔎 Wie 7."], ["Wie 7."]]


def test_im_tablet_anruf_wartet_die_meldung_bis_orbi_zuhoert():
    assert _js("""var gesprochen = []; function rufAntwort(l, t) { gesprochen.push(l.zustand + ":" + t); }
ruf = { zustand: "sprechen", ohr: { spricht: false } }; nachsagen("Fertig.", ""); var vorher = gesprochen.length; ruf.zustand = "hoeren";
setTimeout(function () { console.log(JSON.stringify([vorher, gesprochen, gesagt])); }, 700);""") == [0, ["hoeren:Fertig."], []]


def test_seite_meldet_den_fehlschlag_einmal_im_chat_und_als_ansage():
    kopf, klassen, blasen, gesagt = _js("""karte.k = ["laeuft"]; var d = { fertig: true, art: "anlegen", ok: false, text: "Nicht angelegt.", ereignisse: [{ nr: 3, text: "Nicht angelegt.", projekt: "x" }] };
nebenherZeigen(b, d); nebenherZeigen(b, { fertig: true, unbekannt: true }); console.log(JSON.stringify([karte.firstChild.textContent, karte.k, blasen, gesagt]));""")
    assert "nicht geklappt" in kopf and klassen == ["fehler"] and blasen == ["Nicht angelegt."] == gesagt


@pytest.mark.parametrize("spaet", [False, True])
def test_dringender_wunsch_kommt_nach_dem_ja_nach_vorn(gh, monkeypatch, tmp_path, spaet):
    from orbitdesk import issue_reihenfolge as ir
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    erste = _frage(SATZ + " Das ist dringend.")
    assert "ganz nach vorn in die Warteschlange" in erste["antwort"]
    gh.alle()
    assert not ir.PFAD.exists()      # vor dem Ja ändert sich nichts
    gh.antwort = subprocess.TimeoutExpired("gh", 1) if spaet else None
    _frage("Ja", erste["vorschlag"])
    gh.alle()
    board = {"issues": [{"nummer": n, "titel": "X v0.0.1: a", "labels": ["projekt:orbitdesk"]} for n in (3, 501)]}
    assert gh.erstellt == 1 and ir.lesen(board)["orbitdesk"] == [501, 3]


def test_mehrere_wuensche_ein_ja_und_einzelne_lassen_sich_streichen(gh):
    titel = ("Schrift ist zu klein", "Liste hängt beim Öffnen", "Farbe passt nicht")
    roh = [{"werkzeug": "aufgabe_anlegen", "args": {"thema": "orbitdesk", "titel": t}} for t in titel]
    s = os_.sitzung()
    plan = os_.orbi_planer.validieren(roh, ["orbitdesk"], "", nebenher=True)
    s._vorschlagen(plan, "drei Wünsche", os_.Lauf(), suchen=False)
    alt = s._vorschlag_kennung()
    neu = _frage("Ja, aber ohne das zweite", alt)
    assert neu["wartet"] and [p["stand"] for p in neu["plan"]] == ["wartet"] * 2 and [x["werkzeug"] for x in neu["schritte"]] == ["aufgabe_anlegen"] * 2
    assert "ohne „Liste hängt beim Öffnen“" in neu["antwort"] and gh.erstellt == 0 and neu["vorschlag"] != alt
    vorher = s.ausstehend
    for soll in (alt, "keiner"):      # „Weglassen“ auf einer alten Karte oder an einem anderen Gerät
        fremd = _frage("Ohne Nummer 2", soll)
        assert "nichts geändert" in fremd["antwort"] and s.ausstehend is vorher
    jetzt = s._vorschlag_kennung()
    for satz in ("Nicht nur das erste", "Lass das erste", "Nicht das erste weg", "Ohne das vierte", "Ohne das erste und das zweite"):
        unklar, fremd = _frage(satz, jetzt), _frage(satz, alt)
        assert unklar["wartet"] and "Welche Wünsche" in unklar["antwort"] and "gilt nicht mehr" in fremd["antwort"] and s.ausstehend is vorher
    _frage("ja", alt), gh.alle()
    assert gh.erstellt == 0      # das Ja einer alten Karte gilt nicht dem neuen Vorschlag
    ja = _frage("ja", s._vorschlag_kennung())
    gh.alle()
    assert gh.erstellt == 2 and oa.stand(ja["nebenher"])["ok"]
    assert ["Schrift ist zu klein" in gh.issues[0]["title"], "Farbe passt nicht" in gh.issues[1]["title"]] == [True, True]
