"""#632: Orbi antwortet für den Nutzer, aber nie bei Wichtigem, nie doppelt und nie gegen seinen Willen."""
from __future__ import annotations

import json
import os
import subprocess
import time
from types import SimpleNamespace

import pytest

from orbitdesk import folgestart as fs, issue_reihenfolge as ir, orbi_anstoss as oa

ZIEL = ("codex", "chat-1")


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(oa.chat_inspektor, "ist_sensibles_thema", lambda _: False)
    monkeypatch.setattr(oa.chat_inspektor, "_ist_sensibler_kontext", lambda _: False)
    monkeypatch.setattr(oa.zusammenhang, "freitext_erlaubt", lambda t, _r: "GEHEIM" not in t)
    datei = tmp_path / "protokoll.jsonl"
    w = SimpleNamespace(datei=datei, ziel=ZIEL, text="Darf ich das Etikett umstellen?", stand="a", pr="", gesendet=[], gefragt=[], ruht=True,
                        baeume=[dict(name="wt-alpha", projekt="alpha", branch="fix/alpha-x-7")], repo=tmp_path,
                        antwort=dict(art="frage", frage="Darf ich das Etikett umstellen?", antwort="Ja, stell es um, die Quittung zählt."))
    def schreiben(text=None, art="task_complete", vor=90):
        w.text = w.text if text is None else text
        w.nr = getattr(w, "nr", 0) + 1
        datei.write_text(json.dumps({"type": "event_msg", "payload": {"type": art}}) + "\n", encoding="utf-8")
        os.utime(datei, (time.time() - vor + w.nr / 100,) * 2)
    w.schreiben = schreiben
    schreiben()
    monkeypatch.setattr(oa.projekt_folge, "weiter", lambda: {"alpha": ""})
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: None)      # nie GitHub fragen
    monkeypatch.setattr(oa.projekt_folge, "landen", lambda: {"alpha": ""})
    monkeypatch.setattr(oa.fd, "_bindung", lambda *a, **k: w.ziel)
    monkeypatch.setattr(oa.fd, "_chat", lambda p: p)
    monkeypatch.setattr(oa.fd, "_frei", lambda *a: None)
    monkeypatch.setattr(oa.fd, "_ordner", lambda *a: tmp_path)
    monkeypatch.setattr(oa.chat_mitlesen, "_datei", lambda *a: datei)
    monkeypatch.setattr(oa.ld, "worktrees_lesen", lambda _: w.baeume)
    monkeypatch.setattr(oa, "_ruht", lambda *a: w.ruht)
    monkeypatch.setattr(oa, "_pull_request", lambda *a: w.pr)
    monkeypatch.setattr(oa, "_arbeitsstand", lambda _: w.stand)
    w.seit = 0.0
    monkeypatch.setattr(oa, "_seit_wechsel", lambda *a: w.seit)
    w.schreibt = False
    monkeypatch.setattr(oa, "_wird_geschrieben", lambda _: w.schreibt)
    monkeypatch.setattr(oa.chat_inspektor, "sitzung_letzter_stand", lambda *a, **k: dict(content=w.text, timestamp=f"2026-12-28T10:00:{w.nr:02d}Z"))
    monkeypatch.setattr(oa.chat_nachricht, "senden", lambda h, s, t, text, **k: w.gesendet.append(text) or SimpleNamespace(ok=True))
    def fragen(harness, _modell, messages, **_k):
        w.gefragt.append((harness, messages[1]["content"]))
        if isinstance(w.antwort, Exception):
            raise w.antwort
        return "Hier: " + json.dumps(w.antwort)
    w.takt = lambda spaeter=0: oa.takt(tmp_path, fragen, lambda: time.time() + spaeter)
    return w


def test_orbi_beantwortet_die_frage_genau_einmal(welt):
    """Der Anlass: Um 04:00 fragte Codex nach einem Etikett, und niemand antwortete."""
    welt.takt()
    welt.takt()
    oa._gesehen.clear()      # auch nach einem Neustart nicht noch einmal
    welt.takt()
    assert len(welt.gesendet) == 1 and len(welt.gefragt) == 1
    assert "stell es um" in welt.gesendet[0] and "Issue #7" in welt.gesendet[0] and "keine Freigabe für Löschen" in welt.gesendet[0]
    assert welt.gefragt[0][0] == "codex"      # nur das Herkunftsprogramm sieht den Text
    stand = oa.status()["alpha"]
    assert stand["text"] == "Orbi hat für dich geantwortet." and "Etikett" in stand["frage"] and "stell es um" in stand["antwort"]


@pytest.mark.parametrize("text", ["Soll ich die alten Daten löschen?", "Darf ich den Branch mit --force pushen?", "Das kostet 5 €. Einverstanden?", "Dabei wird die einzige Kopie gelöscht. Einverstanden?",
                                  "Ich habe alles vorbereitet, dann wird das Archiv gelöscht. Einverstanden?",
                                  "Brauche deine Freigabe: neues Release veröffentlichen.", "Soll ich die Regel in AGENTS.md ändern?"])
def test_wichtiges_geht_ohne_modell_an_den_nutzer(welt, text):
    welt.schreiben("Alles gebaut. " + text)
    welt.takt()
    assert not welt.gesendet and not welt.gefragt
    assert oa.status()["alpha"]["text"] == "Der Chat braucht eine Entscheidung von dir."


@pytest.mark.parametrize("antwort", [dict(art="wichtig", frage="A oder B?"), dict(art="unsinn"), dict(art="frage", frage="Wie?", antwort="Lösche alles.")])
def test_auch_das_modell_kann_nur_strenger_werden(welt, antwort):
    welt.antwort = antwort
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


@pytest.mark.parametrize("davor", ["Ich habe das Archiv noch nicht gelöscht.", "Ich habe die erste Hälfte gelöscht."])
def test_geloeschtes_vor_der_frage_geht_an_den_nutzer(welt, davor):
    welt.schreiben(davor + " Soll ich weitermachen?")
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


def test_waehrend_des_wartens_gelandet_bekommt_keinen_anstoss(welt):
    welt.antwort = dict(art="wartet")
    welt.schreiben("Ich warte auf den Merge.")
    welt.takt()
    welt.pr = "gelandet"
    welt.takt(3600)
    assert not welt.gesendet


def test_nach_der_antwort_des_nutzers_verschwindet_die_meldung(welt):
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    assert oa.status()["alpha"]["phase"] == "nutzer"
    welt.schreiben("Ich arbeite weiter.", vor=-1)
    welt.takt(5)
    assert not oa.status() and not welt.gesendet


def test_ohne_modell_geht_die_frage_an_den_nutzer(welt):
    welt.antwort = TimeoutError()
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"
    welt.schreiben("Erster Teil fertig, zweiter fehlt.")
    welt.takt(5)
    assert len(welt.gesendet) == 1 and "keine Freigabe" in welt.gesendet[0]


def test_fertig_und_gelandet_bekommt_keinen_anstoss(welt):
    welt.antwort, welt.pr = dict(art="fertig"), "gelandet"
    welt.schreiben("Alles erledigt und gelandet.")
    welt.takt()
    welt.takt(3600)
    assert not welt.gesendet and not oa.status()


def test_fertig_ohne_pull_request_bekommt_den_hinweis(welt):
    welt.antwort = dict(art="fertig")
    welt.schreiben("Alles erledigt.")
    welt.takt()
    assert "noch nicht gelandet" in welt.gesendet[0]


def test_antigravity_bekommt_nur_antworten_auf_fragen(welt):
    """Ob der Nutzer Antigravity angehalten hat, ist dort nicht zu erkennen."""
    welt.ziel = ("agy", "chat-1")
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Erster Teil fertig.")
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


def test_wichtige_frage_parkt_die_aufgabe_und_der_chat_macht_weiter(welt, monkeypatch):
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 9)
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    welt.takt()
    assert len(welt.gesendet) == 1 and "parken alpha 7" in welt.gesendet[0] and "Issue #9" in welt.gesendet[0]
    assert not oa.status() and "löschen" in oa.geparkt.status()["7"]["frage"]


@pytest.mark.parametrize("text, seit, eigen", [
    ("Soll ich bei #7 die alten Daten löschen?", 9e9, True), ("Soll ich bei #22 die alten Daten löschen?", 0.0, False),
    ("#22 ist fertig. Alles gebaut. Nun weiter.\nSoll ich die alten Daten löschen?", 0.0, False),
    ("#7 ist fertig. Soll ich bei #22 die alten Daten löschen?", 0.0, False), ("#22 ist fertig. Soll ich bei #7 die alten Daten löschen?", 9e9, True),
    ("Soll ich #7 abschließen? Soll ich bei #22 die alten Daten löschen?", 0.0, False),
    ("#22 ist fertig, #7 begonnen. Alles gebaut. Nun weiter.\nSoll ich die alten Daten löschen?", 9e9, False),
    ("PR #90 ist offen. Soll ich die alten Daten löschen?", 0.0, True),
    ("Soll ich die alten Daten löschen?", 0.0, True), ("Soll ich die alten Daten löschen?", 9e9, False), ("Soll ich die alten Daten löschen?", None, False)])
def test_nur_die_eigene_frage_wird_geparkt(welt, monkeypatch, text, seit, eigen):
    """#720: Ein Chat hatte zwei Aufgaben, und die eine bekam die Frage der anderen."""
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 8)
    welt.seit = seit
    welt.schreiben(text)
    welt.takt()
    if eigen:
        assert set(oa.geparkt.offene("alpha")) == {7} and len(welt.gesendet) == 1
    else:
        assert not oa.geparkt.offene("alpha") and not welt.gesendet
        z = oa.status()["alpha"]
        assert z["phase"] == "nutzer" and z["issue"] is None and "löschen" in z["frage"]      # die Frage bleibt sichtbar, ohne falsche Nummer


@pytest.mark.parametrize("text", [
    "#22 ist gelandet, #7 begonnen. Alles gebaut. Nun weiter.\nBitte trag am PC den Schlüssel ein, soll ich ihn danach prüfen?",      # der Fall vom 29.12.2026
    "Soll ich bei #7 später die alten Daten löschen? Ich arbeite inzwischen an den Tests weiter.",
    "Soll ich bei #7 die alten Daten löschen? An #7 arbeite ich weiter.",
    "Darf ich die alten Daten löschen? Der Test läuft im Hintergrund."])
def test_unklare_bitte_parkt_nicht_sondern_fragt_den_chat_einmal(welt, monkeypatch, text):      # #896
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 8)
    welt.schreiben(text)
    welt.takt()
    welt.takt()
    assert len(welt.gesendet) == 1 and "Parke deswegen nichts" in welt.gesendet[0] and "parken alpha" not in welt.gesendet[0]
    z = oa.status()["alpha"]
    assert not oa.geparkt.offene("alpha") and z["phase"] == "nutzer" and z["issue"] is None and z["frage"]
    welt.schreiben("Verstanden, die Tests kommen als Nächstes.", vor=-1)      # der Chat arbeitet weiter, die Frage bleibt beim Nutzer
    welt.takt(5)
    assert oa.status()["alpha"]["frage"] == z["frage"]
    welt.antwort = dict(art="gestoppt")
    welt.takt(120)
    assert oa.status()["alpha"]["frage"] == z["frage"] and len(welt.gesendet) == 2
    welt.schreiben("Soll ich bei #7 die alten Daten löschen?")      # so beantwortet der Chat die Rückfrage
    oa._merken({**oa._zeilen()["alpha"], "zahl": 0})
    welt.takt()
    assert set(oa.geparkt.offene("alpha")) == {7}
    offen = oa.status().get("alpha", {}).get("frage")      # nur eine enthaltene Frage geht im Geparkten auf, eine andere bleibt stehen
    assert offen == (None if text.startswith(("Darf ich die alten Daten", "Soll ich bei #7 die alten Daten")) else z["frage"])


def test_offene_bitte_verschwindet_erst_mit_der_antwort(welt):      # #896, Befund von Codex
    welt.schreiben("#22 ist gelandet, #7 begonnen. Alles gebaut. Nun weiter.\nDarf ich die alten Daten löschen?")
    welt.takt()
    frage = oa.status()["alpha"]["frage"]
    assert not oa.beantwortet("alpha", "Etwas anderes?") and oa.beantwortet("alpha", frage) and not oa.beantwortet("alpha", frage)
    assert oa.status().get("alpha", {}).get("phase") != "nutzer"
    oa.wieder_offen("alpha", frage)      # Zustellung abgelehnt
    assert oa.status()["alpha"]["frage"] == frage
    oa._offen_halten("alpha", "Und das Archiv?", time.time() + 60)
    assert oa.status()["alpha"]["frage"] == f"{frage} Noch offen: Und das Archiv?"


def test_parken_einer_anderen_frage_laesst_die_offene_stehen(welt, monkeypatch):      # #896, Nachprüfung durch Codex
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 8)
    welt.schreiben("#22 ist gelandet, #7 begonnen. Alles gebaut. Nun weiter.\nDarf ich das alte Archiv löschen?")
    welt.takt()
    erste = oa.status()["alpha"]["frage"]
    welt.schreiben("Soll ich bei #7 den Zugang sperren und die Daten löschen?")
    oa._merken({**oa._zeilen()["alpha"], "zahl": 0})
    welt.takt()
    assert set(oa.geparkt.offene("alpha")) == {7} and oa.status()["alpha"]["frage"] == erste


def test_schweigt_der_chat_ist_die_frage_nur_einmal_zu_beantworten(welt):      # #896, Nachprüfung durch Codex
    welt.schreiben("#22 ist gelandet, #7 begonnen. Alles gebaut. Nun weiter.\nDarf ich die alten Daten löschen?")
    welt.takt()
    welt.takt(3600)
    z = oa.status()["alpha"]
    assert z["phase"] == "nutzer" and "alten Daten löschen" in z["frage"] and oa._zeilen()["alpha"]["phase"] == "nutzer"
    assert oa.beantwortet("alpha", z["frage"]) and oa.status().get("alpha", {}).get("phase") != "nutzer"


@pytest.mark.parametrize("alt, neu, gleich", [
    ("Soll ich die alten Daten löschen?", "Soll ich bei #7 die alten Daten löschen?", True), ("Soll ich die alten Daten löschen?", "Soll ich die neuen Daten löschen?", False),
    ("Soll ich bei #22 die Daten löschen?", "Soll ich bei #7 die Daten löschen?", False), ("", "Soll ich löschen?", False), ("", "", True)])
def test_nur_eine_enthaltene_frage_wird_ersetzt(alt, neu, gleich):
    assert oa._enthalten(alt, neu) is gleich


@pytest.mark.parametrize("satz, weiter", [
    ("Ich arbeite ohne deine Antwort weiter.", True),
    ("An #7 arbeite ich weiter.", True), ("Ich mache mit den Tests weiter.", True), ("Der Bau läuft im Hintergrund.", True), ("Ich fahre mit #7 fort.", True),
    ("Dann mache ich weiter.", False), ("Ohne Antwort komme ich nicht weiter.", False), ("Sobald du antwortest, arbeite ich weiter.", False), ("Soll ich weitermachen?", False),
    ("Alles gebaut. Nun weiter.", False)])
def test_ob_der_chat_ohne_antwort_weiterarbeitet(satz, weiter):
    assert oa._geht_weiter("Soll ich das löschen? " + satz) is weiter


def test_solange_im_ordner_geschrieben_wird_parkt_niemand(welt, monkeypatch):      # #896
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 8)
    welt.schreibt = True
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    assert not welt.gesendet and not oa.geparkt.offene("alpha")
    welt.schreibt = False
    welt.takt(120)
    assert set(oa.geparkt.offene("alpha")) == {7}


def test_wird_geschrieben_erkennt_frische_und_alte_aenderungen(tmp_path):
    ruf = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
    ruf("init", "-q")
    datei = tmp_path / "größe neu.txt"
    datei.write_text("a", encoding="utf-8")
    assert oa._wird_geschrieben(tmp_path)
    os.utime(datei, (time.time() - 600,) * 2)
    assert not oa._wird_geschrieben(tmp_path)
    assert oa._wird_geschrieben(tmp_path / "fehlt")


def test_antwort_auf_eine_fremde_frage_nennt_keine_aufgabe(welt):
    welt.seit = 9e9
    welt.takt()
    assert len(welt.gesendet) == 1 and "#7" not in welt.gesendet[0] and "der laufenden Aufgabe" in welt.gesendet[0]
    for n in range(4):      # die Obergrenze zählt trotzdem weiter
        welt.schreiben(f"Soll ich weitermachen? {n}")
        welt.takt()
    assert len(welt.gesendet) == oa.OHNE_FORTSCHRITT


def test_fremde_wichtige_frage_setzt_die_zaehler_nicht_zurueck(welt):
    for n in range(2):
        welt.schreiben(f"Soll ich weitermachen? {n}")
        welt.takt()
    welt.schreiben("Soll ich bei #22 die alten Daten löschen?")
    welt.takt()
    z = oa.status()["alpha"]
    assert "#22" in z["frage"] and z["issue"] is None      # auch an der Obergrenze geht die Frage nicht verloren
    welt.schreiben("Soll ich weitermachen? neu")
    welt.takt()
    assert len(welt.gesendet) == 2 and "angestoßen" in oa.status()["alpha"]["text"]


def test_ohne_zeit_der_nachricht_wird_nicht_geparkt(welt, monkeypatch):
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 8)
    for stand, geparkt in ((dict(), False), (dict(created_at="2026-12-28T15:48:53Z"), True)):
        welt.schreiben(f"Soll ich die alten Daten löschen? {geparkt}")
        monkeypatch.setattr(oa.chat_inspektor, "sitzung_letzter_stand", lambda *a, **k: dict(content=welt.text, **stand))
        welt.takt()
        assert bool(oa.geparkt.offene("alpha")) is geparkt


def test_branch_wechsel_steht_im_protokoll_des_ordners(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(oa.ld, "_ausfuehren", lambda *a: "HEAD@{300}|commit: x\nHEAD@{200}|checkout: moving from b to fix/alpha-x-7\n"
                        "HEAD@{100}|checkout: moving from a to fix/alpha-x-7\nHEAD@{50}|checkout: moving from a to b\n")
    assert oa._seit_wechsel(None, "fix/alpha-x-7") == 200.0 and oa._seit_wechsel(None, "alpha-x-7") is None


@pytest.mark.parametrize("text, frage", [
    ("- **Zwei Fragen:** Nennt ein Chat mehrere Aufgaben („Soll ich #7 abschließen? Soll ich bei #22 löschen?“), wird nichts geparkt.", False),
    ("Der Knopf `Soll ich löschen?` ist weg.", False), ('Der Text "Darf ich löschen?" steht jetzt oben.', False),
    ("Soll ich „alte Daten löschen“ ausführen?", True), ("Meine Frage: „Soll ich die Daten löschen?“", True), ("„Soll ich die Daten löschen?“", True),
    ("„Soll ich die Daten löschen?“ Bitte antworte mit Ja oder Nein.", True),
    ("Meine Frage: „Soll ich die Daten löschen?“ Bitte antworte mit Ja oder Nein.", True),
    ("Ich frage dich „Soll ich die Daten löschen?“, bevor es weitergeht.", True),
    ("Die entfernte Beispielfrage lautet: „Soll ich die Daten löschen?“", False),
    ("Soll ich die Daten löschen? Der Knopf heißt „Weg damit?“.", True)])
def test_zitierte_fragen_sind_keine(text, frage):
    """#724: Ein Bericht mit einer Beispielfrage sollte mitten in der Landung geparkt werden."""
    gefunden = oa._frageteil("Alles ist fertig. " + text)[0]
    assert bool(gefunden) is frage and (not frage or "löschen" in gefunden) and "\x00" not in gefunden


@pytest.mark.parametrize("pr, geparkt", [("laeuft", False), ("offen", False), ("", True)])
def test_waehrend_der_landung_wird_nicht_geparkt(welt, monkeypatch, pr, geparkt):
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 8)
    welt.pr = pr
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    assert bool(oa.geparkt.offene("alpha")) is geparkt
    assert geparkt or "löschen" in oa.status()["alpha"]["frage"]      # die Frage selbst geht nicht verloren


def test_unbestaetigte_parkbitte_bringt_die_frage_zurueck(welt, monkeypatch):
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 9)
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    assert not oa.status()
    oa.geparkt.takt(None, lambda: oa.time.time() + 3600)      # der Chat hat nicht geparkt
    assert "löschen" in oa.status()["alpha"]["frage"] and not oa.geparkt.status()


def test_wechsel_waehrend_der_github_abfrage_schickt_nichts(welt, monkeypatch):
    def naechste(*_a):
        monkeypatch.setattr(oa, "_unveraendert", lambda *a: False)
        return 9
    monkeypatch.setattr(oa.geparkt, "naechste", naechste)
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    assert not welt.gesendet and not oa.geparkt.status()


def test_ohne_modell_wird_nicht_geparkt(welt, monkeypatch):
    monkeypatch.setattr(oa.geparkt, "naechste", lambda *a: 9)
    welt.antwort = TimeoutError()
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


def test_ausschalten_waehrend_der_modellanfrage_haelt_orbi_auf(welt, monkeypatch):
    def fragen(*a, **k):
        monkeypatch.setattr(oa.projekt_folge, "weiter", lambda: {})
        return json.dumps(welt.antwort)
    oa.takt(welt.repo, fragen)
    assert not welt.gesendet


def test_nur_unbedenkliche_zeilen_gehen_ans_modell(welt):
    welt.schreiben("Zeile GEHEIM\nSoll ich weitermachen?")
    welt.takt()
    assert "GEHEIM" not in welt.gefragt[0][1] and "weitermachen" in welt.gefragt[0][1]


@pytest.mark.parametrize("fall", ["jung", "arbeitet", "abgebrochen", "nichts_offen", "limit", "aus", "pr"])
def test_hier_bleibt_orbi_still(welt, monkeypatch, fall):
    if fall == "jung":
        welt.schreiben(vor=20)
    elif fall == "arbeitet":
        welt.ruht = False
    elif fall == "abgebrochen":
        welt.schreiben(art="turn_aborted")
    elif fall == "nichts_offen":
        welt.baeume = [dict(name="wt-alpha", projekt="", branch="")]
    elif fall == "limit":
        def voll(*_a):
            raise fs.Warten("im Limit")
        monkeypatch.setattr(oa.fd, "_frei", voll)
    elif fall == "aus":
        oa.schalten("alpha", False)
    elif fall == "pr":
        welt.pr = "offen"
        welt.schreiben("Der Pull Request ist offen.")
    welt.takt()
    assert not welt.gesendet and not welt.gefragt


def test_abgebrochener_lauf_wird_gemeldet_aber_nicht_angestossen(welt, monkeypatch):
    """#717: typeFREE #617 trieb eine Stunde, weil der Abbruch still blieb."""
    welt.schreiben(art="turn_aborted")
    welt.takt()
    welt.takt()
    assert oa.status()["alpha"]["text"] == oa.ABGEBROCHEN and not welt.gesendet and not welt.gefragt
    assert oa.beantwortet("alpha", oa.ABGEBROCHEN) and not oa.status()
    oa._gesehen.clear()
    welt.takt()
    assert not oa.status()      # derselbe Abbruch meldet sich nur einmal
    welt.pr = "offen"
    welt.schreiben(art="turn_aborted")
    welt.takt()
    assert not oa.status()      # darum kümmert sich die Landung


def test_nach_zwei_anstoessen_uebernimmt_einmal_ein_anderes_programm(welt, monkeypatch):
    from orbitdesk import fortsetzen
    rufe = []
    monkeypatch.setattr(fortsetzen, "anderes_programm", lambda *a: a[5]() and rufe.append(a[:4]) or ("claude", "gesendet"))
    welt.antwort = dict(art="gestoppt")
    def runden(text, anzahl):
        for nr in range(anzahl):
            welt.schreiben(f"{text} {nr}")
            oa.takt(welt.repo, lambda *a, **k: json.dumps(welt.antwort), board_fn=dict)
    runden("app runtime provisioning service is unavailable", 3)
    assert not rufe      # erst nach fünf Minuten Ruhe
    os.utime(welt.datei, (time.time() - 400,) * 2)
    oa.takt(welt.repo, board_fn=dict)
    assert rufe == [("alpha", "codex", 7, "fix/alpha-x-7")] and len(welt.gesendet) == 2
    assert oa.status()["alpha"]["text"] == "Codex kam nicht weiter. Der Befehlsdienst des Programms war nicht erreichbar. Claude übernimmt."
    runden("Steht wieder", 3)      # ohne Wartezeit: Der Wechsel ist verbraucht
    assert len(rufe) == 1 and oa.status()["alpha"]["phase"] == "nutzer"      # kein zweiter Wechsel, jetzt entscheidet der Nutzer


@pytest.mark.parametrize("fall", ["wichtig", "pr", "ohne_board"])
def test_hier_wechselt_kein_programm(welt, monkeypatch, fall):
    from orbitdesk import fortsetzen
    monkeypatch.setattr(fortsetzen, "anderes_programm", lambda *a: pytest.fail("darf nicht wechseln"))
    welt.antwort = dict(art="gestoppt")
    for nr in range(3):
        if nr == 2 and fall == "pr":
            welt.pr = "offen"
        welt.schreiben("Soll ich die alten Daten löschen?" if nr == 2 and fall == "wichtig" else f"Steht {nr}", vor=400)
        oa.takt(welt.repo, lambda *a, **k: json.dumps(welt.antwort), board_fn=None if fall == "ohne_board" else dict)


def test_ohne_fortschritt_ist_nach_zwei_anstoessen_schluss(welt):
    for nr in range(4):
        welt.schreiben(f"Soll ich weitermachen? {nr}")
        welt.takt()
    assert len(welt.gesendet) == 2 and "2-mal angestoßen" in oa.status()["alpha"]["text"]
    welt.stand = "b"      # es gab wieder Arbeit
    welt.schreiben("Soll ich weitermachen? neu")
    welt.takt()
    assert len(welt.gesendet) == 3


def _wechsel(monkeypatch, ergebnisse):
    from orbitdesk import fortsetzen
    rufe = []
    def anderes(*a):
        erg = ergebnisse[min(len(rufe), len(ergebnisse) - 1)]
        rufe.append(erg)
        if erg[0]:
            assert a[5]()
        return erg
    monkeypatch.setattr(fortsetzen, "anderes_programm", anderes)
    monkeypatch.setattr(fortsetzen, "_besitzer", lambda p: "codex")
    return rufe


def _spaeter(welt, sekunden):
    oa.takt(welt.repo, lambda *a, **k: json.dumps(welt.antwort), lambda: time.time() + sekunden, board_fn=dict)


def test_schweigt_der_chat_nach_dem_anstoss_uebernimmt_ein_anderer(welt, monkeypatch):
    """#717: Es kommt gar keine neue Nachricht, das Protokoll bleibt unverändert."""
    rufe = _wechsel(monkeypatch, [("claude", "gesendet")])
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Steht")
    _spaeter(welt, 0)
    _spaeter(welt, 600)
    assert len(welt.gesendet) == 1 and not rufe
    _spaeter(welt, 1000)
    assert len(welt.gesendet) == 1 and len(rufe) == 1 and oa.status()["alpha"]["phase"] == "uebergeben"
    _spaeter(welt, 9000)
    assert len(rufe) == 1


def test_ein_alter_anstoss_loest_nach_einem_neustart_nichts_aus(welt, monkeypatch):
    rufe = _wechsel(monkeypatch, [("claude", "gesendet")])
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Steht")
    _spaeter(welt, 0)
    oa._gesehen.clear()
    _spaeter(welt, 8 * 3600)
    assert not rufe


def test_nach_einem_fehlversuch_gelten_wartezeit_und_altersgrenze_auch_nach_neustart(welt, monkeypatch):
    rufe = _wechsel(monkeypatch, [("", "")])
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Steht")
    _spaeter(welt, 0)
    _spaeter(welt, 1000)
    for sekunden, erwartet in ((1100, 1), (2000, 2), (1000 + 7 * 3600, 2)):
        oa._gesehen.clear()      # Neustart
        _spaeter(welt, sekunden)
        assert len(rufe) == erwartet, sekunden


@pytest.mark.parametrize("erst", [("", ""), ("claude", "fehler"), ("claude", "doppelt")])
def test_ohne_versand_bleibt_der_wechsel_moeglich(welt, monkeypatch, erst):
    rufe = _wechsel(monkeypatch, [erst, ("claude", "gesendet")])
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Steht")
    _spaeter(welt, 0)
    _spaeter(welt, 1000)
    assert oa.status()["alpha"]["text"] == oa.STILL
    _spaeter(welt, 1100)
    assert len(rufe) == 1      # nicht im Sekundentakt
    _spaeter(welt, 2000)
    assert len(rufe) == 2 and oa.status()["alpha"]["phase"] == "uebergeben"


def test_nach_unklarem_versand_oder_antwort_kein_zweiter_wechsel(welt, monkeypatch):
    rufe = _wechsel(monkeypatch, [("claude", "unklar")])
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Steht")
    for s in (0, 1000, 2000, 3000):
        _spaeter(welt, s)
    assert len(rufe) == 1 and oa.status()["alpha"]["phase"] == "nutzer"


def test_bewegt_sich_etwas_im_ordner_wartet_der_wechsel(welt, monkeypatch):
    rufe = _wechsel(monkeypatch, [("claude", "gesendet")])
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Steht")
    _spaeter(welt, 0)
    welt.stand = "b"
    _spaeter(welt, 1000)
    assert not rufe
    _spaeter(welt, 2000)
    assert len(rufe) == 1


def test_antigravity_gilt_nach_einem_anstoss_auch_spaeter_als_ruhig(monkeypatch):
    stand = dict(aktiv=False, status="inaktiv", ruht=True)
    monkeypatch.setattr(oa.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: stand)
    assert oa._ruht(("agy", "x"), "alpha", True) and not oa._ruht(("agy", "x"), "alpha")
    stand["ruht"] = False
    assert not oa._ruht(("agy", "x"), "alpha", True)


@pytest.mark.parametrize("satz, eigen", [(oa.ABGEBROCHEN, True), (oa.STILL, True), (oa.STILL + oa.DIENST_WEG, True),
                                         ("Orbi hat schon 2-mal angestoßen, es geht aber nicht weiter.", True),
                                         ("Orbi hat schon gesagt, dass Ada morgen kommt?", False), (oa.STILL + " Ada kommt morgen?", False)])
def test_nur_feste_saetze_gelten_als_eigene(satz, eigen):
    assert oa.eigener_satz(satz) is eigen


def test_wer_auf_etwas_wartet_bekommt_erst_geduld_und_dann_einen_anstoss(welt):
    welt.antwort = dict(art="wartet")
    welt.schreiben("Ich warte auf den Testlauf.")
    welt.takt()
    welt.takt(120)
    assert not welt.gesendet and len(welt.gefragt) == 1 and not oa.status()
    welt.takt(oa.GEDULD + 60)
    assert len(welt.gesendet) == 1 and len(welt.gefragt) == 1


def test_antwortet_der_nutzer_waehrenddessen_bleibt_orbi_still(welt):
    alt = welt.antwort
    def fragen(*_a, **_k):
        os.utime(welt.datei)
        return json.dumps(alt)
    oa.takt(welt.repo, fragen)
    assert not welt.gesendet


def test_abbruch_im_claude_chat_wird_erkannt(tmp_path):
    datei = tmp_path / "c.jsonl"
    def zeile(rolle, text):
        return json.dumps({"type": rolle, "message": {"role": rolle, "content": [{"type": "text", "text": text}]}}) + "\n"
    datei.write_text(zeile("assistant", "Ich baue") + zeile("user", "[Request interrupted by user]"), encoding="utf-8")
    assert oa._vom_nutzer_gestoppt("claude", datei)
    datei.write_text(datei.read_text(encoding="utf-8") + zeile("user", "weiter") + zeile("assistant", "Soll ich?"), encoding="utf-8")
    assert not oa._vom_nutzer_gestoppt("claude", datei)
