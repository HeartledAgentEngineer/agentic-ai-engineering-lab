"""#648: Das Projektziel folgt dem zuständigen Programm. Fremde Ziele bleiben, und je Chat gibt es einen Versuch."""
from __future__ import annotations

import dataclasses
import json
import time
from types import SimpleNamespace

import pytest

from orbitdesk import issue_reihenfolge as ir, leitwarte_steuerung as steuerung, projektziel as pz, ziele

CODEX, CLAUDE, AGY = ("codex", "cx-1"), ("claude", "cl-1"), ("agy", "ag-1")


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    w = SimpleNamespace(fuehrt=CODEX, cx={}, cl=[], lage="beendet", ruht=True, frei=True, weck=[], cli=[], post=[], rpc=[], pause_geht=True, erg="geweckt", aktiv=False, seit=time.time() + 50, ok=True)
    w.ziel = ziele.Goal(thema="alpha", revision=1, aktualisiert="2026-12-28T00:00:00+00:00", titel="T", zieltext="Alle Aufgaben sind fertig")
    monkeypatch.setattr(pz.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(pz.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": w.aktiv})
    monkeypatch.setattr(pz.zusammenhang, "chat_ruht", lambda *a: w.ruht)
    monkeypatch.setattr(pz.fd, "_chat", lambda p: p)
    monkeypatch.setattr(pz.ziele, "goal_lesen", lambda t: w.ziel)

    def bindung(*_a, **_k):
        if w.fuehrt is None:
            raise pz.fs.Warten("Zuständigkeit nicht bestätigt")
        return w.fuehrt

    def frei(*_a):
        if not w.frei:
            raise pz.fs.Warten("Codex ist im Limit")
    monkeypatch.setattr(pz.fd, "_bindung", bindung)
    monkeypatch.setattr(pz.fd, "_frei", frei)
    protokoll = tmp_path / "cl-1.jsonl"
    monkeypatch.setattr(pz.claude_wecken, "_protokoll", lambda s: protokoll)
    monkeypatch.setattr(pz.claude_wecken, "_startordner", lambda p: str(tmp_path))
    monkeypatch.setattr(pz.claude_wecken, "lage", lambda s: w.lage)
    monkeypatch.setattr(pz, "_fuehrt_seit", lambda *a: w.seit)

    def notiz(**k):
        with protokoll.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "attachment", "timestamp": time.time(), "attachment": {"type": "goal_status", **k}}) + "\n")
    w.notiz = notiz
    protokoll.write_text("", encoding="utf-8")

    def wecken(s, nid, text):
        w.weck.append(text)
        if w.erg == "geweckt":
            notiz(met=False, sentinel=True, condition=text.removeprefix("/goal "))
        return w.erg

    def cli(args, ordner):
        w.cli.append(args)
        notiz(met=True, sentinel=True, condition="x")
    monkeypatch.setattr(pz.claude_wecken, "_wecken", wecken)
    monkeypatch.setattr(pz.claude_wecken, "_ausfuehren", cli)
    monkeypatch.setattr(pz.chat_nachricht, "senden", lambda h, s, t, text, **k: w.post.append((h, text)) or SimpleNamespace(ok=w.ok, status="zugestellt"))

    def rpc(auftraege):
        for methode, werte in auftraege:
            w.rpc.append(methode)
            if methode.endswith("set") and (werte["status"] != "paused" or w.pause_geht):
                w.cx.update({k: v for k, v in werte.items() if k in ("objective", "status")})
        return [dict(w.cx)]
    w.los = lambda spaeter=0: pz.abgleichen(tmp_path, "alpha", rpc=rpc, uhr=lambda: time.time() + spaeter)
    w.stand = lambda: {z["agent"]: z["stand"] for z in pz._zeilen("alpha")}
    pz._geprueft.clear()
    pz.schalten("alpha", True)
    return w


def test_ohne_schalter_passiert_nichts(welt):
    pz.schalten("alpha", False)
    welt.los()
    assert not welt.rpc and not welt.post and not welt.weck


def test_codex_bekommt_das_ziel_genau_einmal(welt):
    welt.los()
    welt.los(400)
    assert welt.cx["status"] == "active" and "Alle Aufgaben sind fertig" in welt.cx["objective"]
    assert len(welt.post) == 1 and "Besitzdatei" in welt.post[0][1] and welt.stand() == {"codex": "aktiv"}


def test_beim_wechsel_geht_das_ziel_mit_und_zurueck(welt):
    welt.los()
    welt.fuehrt = CLAUDE
    welt.los()
    assert welt.cx["status"] == "paused" and welt.weck[0].startswith("/goal Projektziel alpha")
    assert welt.stand() == {"codex": "angehalten", "claude": "aktiv"}
    welt.fuehrt = CODEX
    welt.los()
    assert welt.cli == [["-p", "--resume", "cl-1", "/goal clear"]] and welt.cx["status"] == "active"
    assert welt.stand() == {"claude": "angehalten", "codex": "aktiv"}


def test_laesst_sich_das_alte_nicht_anhalten_beginnt_kein_neues(welt):
    welt.los()
    welt.fuehrt, welt.pause_geht = CLAUDE, False
    with pytest.raises(pz.fs.Warten):
        welt.los()
    assert not welt.weck and welt.stand() == {"codex": "aktiv"}


def test_ein_eigenes_ziel_bleibt(welt):
    welt.cx = {"objective": "Von Hand", "status": "active"}
    welt.los()
    assert welt.cx == {"objective": "Von Hand", "status": "active"} and welt.stand() == {"codex": "eigenes"}
    welt.fuehrt = CLAUDE
    welt.notiz(met=False, condition="Auch von Hand")
    welt.los()
    assert not welt.weck and welt.stand()["claude"] == "eigenes" and welt.cx["status"] == "active"


def test_nachtraeglich_ersetztes_ziel_wird_nicht_angehalten(welt):
    welt.los()
    welt.cx = {"objective": "Von Hand", "status": "active"}
    pz.schalten("alpha", False)
    welt.los()
    assert welt.cx["status"] == "active" and welt.stand() == {"codex": "angehalten"}


def test_ausschalten_haelt_an_und_loeschen_auch(welt):
    welt.los()
    welt.ziel = None
    welt.los()
    assert welt.cx["status"] == "paused"


def test_offener_claude_chat_und_antigravity_bekommen_eine_nachricht(welt):
    welt.fuehrt, welt.lage = CLAUDE, "ruht"
    welt.los()
    welt.los()
    welt.fuehrt = AGY
    welt.los()
    assert [h for h, _t in welt.post] == ["claude", "agy"] and not welt.weck and not welt.cli


def test_hermes_bekommt_nichts(welt):
    welt.fuehrt = ("hermes", "h-1")
    welt.los()
    assert not welt.post and not welt.stand()


@pytest.mark.parametrize("feld,wert", [("ruht", False), ("frei", False), ("fuehrt", None)])
def test_wartet_statt_zu_stoeren(welt, feld, wert):
    setattr(welt, feld, wert)
    with pytest.raises(pz.fs.Warten):
        welt.los()
    assert not welt.post and not welt.stand()


def test_erreichtes_ziel_beginnt_nicht_von_vorn(welt):
    welt.fuehrt = CLAUDE
    welt.los()
    welt.notiz(met=True, condition=welt.weck[0].removeprefix("/goal "))
    welt.los(400)
    assert welt.stand() == {"claude": "erreicht"}
    welt.fuehrt = CODEX
    welt.los(500)
    assert "codex" not in welt.stand() and len(welt.weck) == 1


def test_im_chat_beendetes_ziel_bleibt_beendet(welt):
    welt.fuehrt = CLAUDE
    welt.los()
    welt.notiz(met=True, sentinel=True, condition=welt.weck[0].removeprefix("/goal "))
    welt.los(400)
    welt.los(900)
    assert welt.stand() == {"claude": "beendet"} and len(welt.weck) == 1


def test_eben_noch_aktiver_claude_chat_verbraucht_keinen_versuch(welt):
    welt.fuehrt, welt.erg = CLAUDE, ""
    with pytest.raises(pz.fs.Warten):
        welt.los()
    assert not welt.stand()


def test_geaenderter_text_ersetzt_das_eigene_ziel(welt):
    welt.los()
    welt.ziel = dataclasses.replace(welt.ziel, zieltext="Neues Ziel")
    welt.los()
    assert "Neues Ziel" in welt.cx["objective"] and len(pz._zeilen("alpha")) == 1


def test_keine_sonderzeichen_fuer_die_batchdatei(welt):
    welt.ziel = dataclasses.replace(welt.ziel, zieltext='a" & del x | more > y < z ^ %PATH% !x! `b`\nneue Zeile ' + "lang " * 900)
    text = pz.bedingung("alpha", welt.ziel)
    assert not set('"&|<>^%!`\n\r') & set(text) and len(text) < 2200 and "neue Zeile" in text and "gekürzt" in text


def test_status_verraet_den_text_nicht(welt):
    assert "wartet" in pz.status()["alpha"]
    welt.los()
    assert pz.status() == {"alpha": "Ziel läuft in Codex."}


def test_schalter_zeigt_das_ziel_und_verlangt_eines(welt):
    assert "zielmit" in steuerung.ARTEN and "zielmit" in steuerung.THEMEN_ARTEN
    frage = steuerung._zielmit_aktion("alpha", True).frage
    assert "Alle Aufgaben sind fertig" in frage and "2026-12-28" in frage and "Kontingent" in frage
    welt.ziel = None
    with pytest.raises(steuerung.SteuerFehler, match="Ziel bearbeiten"):
        steuerung._zielmit_aktion("alpha", True)
    with pytest.raises(steuerung.SteuerFehler):
        steuerung._zielmit_aktion("geheim", True)


def test_solange_der_alte_claude_chat_arbeitet_beginnt_kein_neuer(welt):
    welt.fuehrt = CLAUDE
    welt.los()
    welt.fuehrt, welt.lage, welt.seit = CODEX, "arbeitet", 0.0
    for _ in range(2):
        with pytest.raises(pz.fs.Warten):
            welt.los()
    assert not welt.cx and [h for h, t in welt.post if "angehalten" in t] == ["claude"], "einmal Bescheid sagen"
    welt.notiz(met=True, condition=welt.weck[0].removeprefix("/goal "))
    welt.los()
    assert welt.stand() == {"claude": "angehalten", "codex": "aktiv"}, "nach dem Wechsel erfüllt heißt nicht erreicht"


def test_ein_ruhender_alter_chat_haelt_das_neue_nicht_auf(welt):
    welt.fuehrt = CLAUDE
    welt.los()
    welt.fuehrt, welt.lage = CODEX, "ruht"
    welt.los()
    assert welt.stand() == {"claude": "anhalten", "codex": "aktiv"}


def test_ausschalten_erreicht_auch_einen_offenen_claude_chat(welt):
    welt.fuehrt = CLAUDE
    welt.los()
    pz.schalten("alpha", False)
    welt.lage = "ruht"
    welt.los()
    welt.los()
    assert len(welt.post) == 1 and "angehalten" in welt.post[0][1] and welt.stand() == {"claude": "anhalten"}


def test_ausschalten_sagt_einem_laufenden_chat_ohne_eigenes_ziel_bescheid(welt):
    welt.fuehrt = AGY
    welt.los()
    welt.aktiv = True
    pz.schalten("alpha", False)
    with pytest.raises(pz.fs.Warten):
        welt.los()
    assert len(welt.post) == 2 and "angehalten" in welt.post[1][1] and welt.stand() == {"agy": "anhalten"}
    welt.aktiv = False
    welt.los()
    assert len(welt.post) == 2 and welt.stand() == {"agy": "angehalten"}


@pytest.mark.parametrize("alt", [AGY, CLAUDE])
def test_neues_programm_wartet_bis_der_benachrichtigte_chat_ruht(welt, alt):
    welt.fuehrt, welt.lage = alt, "ruht"
    welt.los()
    welt.aktiv, welt.fuehrt = True, CODEX
    for _ in range(2):
        with pytest.raises(pz.fs.Warten):
            welt.los()
    assert not welt.cx and len(welt.post) == 2
    welt.aktiv = False
    welt.los()
    assert welt.stand() == {alt[0]: "angehalten", "codex": "aktiv"}


def test_schlafender_codex_chat_gilt_nicht_als_laufend(welt):
    welt.ok = False
    welt.los()
    assert welt.cx["status"] == "paused" and welt.stand() == {"codex": "fehler"}


def test_misslingt_auch_das_pausieren_steht_nirgends_laeuft(welt):
    welt.ok, welt.pause_geht = False, False
    with pytest.raises(pz.fs.Warten):
        welt.los()
    assert welt.stand() == {"codex": "anhalten"} and "läuft" not in pz.status()["alpha"]
    pz.schalten("alpha", False)
    welt.pause_geht = True
    welt.los()
    assert welt.cx["status"] == "paused" and welt.stand() == {"codex": "angehalten"}


def test_kurz_vor_dem_wechsel_erreichtes_ziel_beginnt_nicht_neu(welt):
    welt.los()
    welt.cx.update(status="complete", updatedAt=time.time() - 10)
    welt.fuehrt = CLAUDE
    welt.los()
    assert welt.stand() == {"codex": "erreicht"} and not welt.weck
