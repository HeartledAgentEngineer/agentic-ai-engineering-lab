"""#843: Eine Nachricht sofort in den laufenden Schritt oder erst danach. Erfundene Chats, kein echter Versand."""
from __future__ import annotations

import io
import json
import struct
from types import SimpleNamespace

import pytest

from orbitdesk import chat_inspektor, chat_mitlesen as cm, chat_nachricht as cn, claude_hook, codex_lenken as cl, status

SID = "11111111-0000-4000-8000-000000000843"


# --- Claude Code ---------------------------------------------------------------------------------------------------

@pytest.fixture
def claude(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setattr(cn, "hat_claude_watch", lambda s: True)
    monkeypatch.setattr(cn, "_wecke_claude_signal", lambda *a: None)
    status.schreiben("claude", SID, status.ARBEITET, "PostToolUse")

    def hook(ereignis):
        aus = []
        claude_hook.verarbeiten(json.dumps({"hook_event_name": ereignis, "session_id": SID}).encode(), ausgabe=aus.append)
        return "".join(aus)
    return SimpleNamespace(hook=hook, senden=lambda text, wann: cn.senden("claude", SID, "probe", text, regeln=False, wann=wann).nachricht_id)


def test_sofort_kommt_im_laufenden_schritt_an(claude):
    claude.senden("Bitte kurz halten", cn.SOFORT)
    assert "Bitte kurz halten" in claude.hook("PostToolUse") and claude.hook("Stop") == ""


def test_danach_wartet_auf_das_ende_und_kommt_genau_einmal(claude):
    nid = claude.senden("Dann die Doku", cn.DANACH)
    assert claude.hook("PostToolUse") == "" and cn.nachricht_stand(SID, nid)["status"] == "danach"
    ende = json.loads(claude.hook("Stop"))
    assert ende["decision"] == "block" and "Dann die Doku" in ende["reason"]
    assert claude.hook("PostToolUse") == "" and cn.ist_zugestellt(SID, nid)


def test_danach_laesst_sich_vorziehen_ohne_doppelt_anzukommen(claude):
    nid = claude.senden("Doch jetzt", cn.DANACH)
    assert claude.hook("PostToolUse") == "" and cn.vorziehen(SID, nid)
    assert "Doch jetzt" in claude.hook("PostToolUse") and claude.hook("Stop") == ""
    assert cn.vorziehen(SID, nid) is False and cn.vorziehen(SID, "../x") is None and cn.vorziehen(SID, "msg-gibt-es-nicht") is None


def test_vorziehen_meldet_unterwegs_nicht_als_angekommen(claude):      # Befund von Codex, Runde 2
    nid = claude.senden("Doch jetzt", cn.DANACH)
    [eintrag] = cn.beanspruchen(SID, cn.vormerken("claude", SID))
    assert cn.vorziehen(SID, nid) is None
    cn.bestaetigen(SID, [eintrag])
    assert cn.vorziehen(SID, nid) is False


def test_vorziehen_bei_belegter_sperre_sagt_nicht_schon_angekommen(claude, monkeypatch):      # Befund von Codex
    from contextlib import nullcontext
    nid = claude.senden("Doch jetzt", cn.DANACH)
    monkeypatch.setattr(cn, "_anspruch_sperre", lambda o: nullcontext(False))
    assert cn.vorziehen(SID, nid) is None and cn.nachricht_stand(SID, nid)["status"] == "danach"


def test_danach_an_einen_ruhenden_chat_weckt_wie_bisher(claude):
    status.schreiben("claude", SID, status.RUHT, "Stop")
    claude.senden("Weiter", cn.DANACH)
    from orbitdesk import claude_vorlauf
    ereignis = json.dumps({"hook_event_name": "FileChanged", "session_id": SID, "file_path": str(claude_vorlauf.signalpfad(SID))}).encode()
    assert [n["nachricht"] for n in cn.file_changed_vormerken(ereignis)] == ["Weiter"]
    status.schreiben("claude", SID, status.ARBEITET, "PostToolUse")
    assert cn.file_changed_vormerken(ereignis) == []


# --- Codex ---------------------------------------------------------------------------------------------------------

class _Dienst:
    """Erfundener App-Server: liest maskierte Rahmen und antwortet nach Drehbuch."""

    def __init__(self, *antworten):
        self.antworten, self.anfragen, self.aus = list(antworten), [], io.BytesIO(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")

    def write(self, daten):
        if daten.startswith(b"GET "):
            return
        n, i = daten[1] & 127, 2
        if n == 126:
            n, i = struct.unpack(">H", daten[2:4])[0], 4
        maske, inhalt = daten[i:i + 4], daten[i + 4:]
        assert len(inhalt) == n and daten[1] & 128      # ein Client muss maskieren
        nachricht = json.loads(bytes(b ^ maske[k % 4] for k, b in enumerate(inhalt)))
        if "id" not in nachricht:
            return
        self.anfragen.append((nachricht["method"], nachricht["params"]))
        antwort = {} if nachricht["method"] == "initialize" else self.antworten.pop(0)
        if antwort is None:
            return      # Verbindung reißt ab
        roh = json.dumps({"id": nachricht["id"], **({"error": {"message": "nein"}} if antwort == "nein" else {"result": antwort})}).encode()
        stelle = self.aus.tell()
        self.aus.seek(0, 2)
        ereignis = json.dumps({"method": "thread/status/changed", "params": {}}).encode()
        for teil in (ereignis, roh):      # Meldungen dazwischen werden übergangen, lange Antworten kommen in zwei Rahmen
            halb = len(teil) // 2
            for art, stueck in ((1, teil[:halb]), (128, teil[halb:])):
                laenge = bytes([len(stueck)]) if len(stueck) < 126 else b"\x7e" + struct.pack(">H", len(stueck))
                self.aus.write(bytes([art | (1 if art == 1 else 0)]) + laenge + stueck)
        self.aus.seek(stelle)

    def flush(self):
        pass


def _chat(art="active", lauf="inProgress"):
    return {"thread": {"status": {"type": art}, "turns": [{"id": "alt", "status": "completed"}, {"id": "lauf-2", "status": lauf, "items": ["x" * 400]}]}}


@pytest.mark.parametrize("antworten, ergebnis, gesendet", [
    ((_chat(), {"turnId": "lauf-2"}), cl.ANGEKOMMEN, True),
    ((_chat(), "nein"), cl.KEIN_LAUF, True),                      # Lauf war gerade zu Ende
    ((_chat(), {}), cl.UNKLAR, True), ((_chat(), {"turnId": "fremd"}), cl.UNKLAR, True), ((_chat(), ["x"]), cl.UNKLAR, True),      # kein klares Nein
    ((_chat("idle", "completed"),), cl.KEIN_LAUF, False),
    (("nein",), cl.KEIN_LAUF, False)])
def test_codex_nimmt_die_nachricht_nur_in_den_genannten_lauf(antworten, ergebnis, gesendet):
    dienst, merker = _Dienst(*antworten), []
    assert cl._im_gespraech(cl._Verbindung(dienst, dienst.aus), SID, "Kürzer bitte", merker) == ergebnis
    assert bool(merker) is gesendet
    if gesendet:
        methode, werte = dienst.anfragen[-1]
        assert methode == "turn/steer" and werte["expectedTurnId"] == "lauf-2" and werte["input"] == [{"type": "text", "text": "Kürzer bitte"}]


@pytest.mark.parametrize("antworten, ergebnis", [((None,), cl.KEIN_LAUF), ((_chat(), None), cl.UNKLAR)])
def test_abbruch_vor_dem_senden_ist_sicher_danach_unklar(monkeypatch, antworten, ergebnis):
    dienst = _Dienst(*antworten)
    prozess = SimpleNamespace(stdin=dienst, stdout=dienst.aus, kill=lambda: None, wait=lambda: 0)
    dienst.close = lambda: None
    monkeypatch.setattr(cl.subprocess, "Popen", lambda *a, **k: prozess)
    assert cl.mitten_im_lauf("codex.exe", SID, "Hallo") == ergebnis


@pytest.mark.parametrize("wann, lage, eingereiht, status_", [
    (cn.SOFORT, cl.ANGEKOMMEN, 0, "im_lauf"), (cn.SOFORT, cl.UNKLAR, 0, "unklar"), (cn.SOFORT, cl.KEIN_LAUF, 1, "eingereiht"), (cn.DANACH, None, 1, "eingereiht"),
    ("", None, 1, "eingereiht")])
def test_codex_reiht_nur_ein_wenn_sicher_nichts_ankam(monkeypatch, wann, lage, eingereiht, status_):
    def mitten(*a):
        assert lage is not None, "nicht gewünscht"
        return lage
    monkeypatch.setattr(cl, "mitten_im_lauf", mitten)
    monkeypatch.setattr(cn, "codex_rollout_pruefen", lambda *a, **k: False)
    monkeypatch.setattr(cn, "_codex_aktiv", lambda *a, **k: False)
    rufe = []
    erg = cn.senden("codex", SID, "probe", "Hallo", regeln=False, wann=wann, transport=lambda b, t: rufe.append(b) or 0)
    assert len(rufe) == eingereiht and erg.status == status_ and erg.ok is (status_ != "unklar")


# --- Weg aus der Oberfläche ----------------------------------------------------------------------------------------

@pytest.fixture
def weg(tmp_path, monkeypatch):
    datei = tmp_path / "chat.jsonl"
    datei.write_text("", encoding="utf-8")
    w = SimpleNamespace(harness="claude", rufe=[], status="eingereiht")
    monkeypatch.setattr(cm, "_datei", lambda h, s: datei)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda thema=None, *, harness=None, **k: [("probe", w.harness, SID)])
    monkeypatch.setattr(cn, "senden", lambda *a, **k: w.rufe.append(k) or SimpleNamespace(ok=True, status=w.status))
    return w


@pytest.mark.parametrize("harness, wann, erwartet", [("claude", "", "sofort"), ("codex", "", "sofort"), ("codex", "danach", "danach"), ("agy", "sofort", None),
                                                     ("hermes", "danach", None)])
def test_voreinstellung_ist_sofort_und_nur_wo_es_geht(weg, harness, wann, erwartet):
    weg.harness = harness
    cm.senden("probe", harness, SID, "Hallo", wann)
    assert weg.rufe[0].get("wann") == erwartet


def test_anzeige_sagt_wann_der_chat_sie_liest(weg, monkeypatch):
    assert "laufenden Schritt fertig" in cm.senden("probe", "claude", SID, "Hallo", "danach")["meldung"]
    with pytest.raises(cm.NichtGesendet):
        cm.senden("probe", "claude", SID, "Hallo", "irgendwann")
    monkeypatch.setattr(cn, "vorziehen", lambda s, n: {"msg-1": True, "msg-2": False}.get(n))
    assert cm.vorziehen("probe", "claude", SID, "msg-1")["ok"]
    with pytest.raises(cm.NichtGesendet, match="schon beim Chat"):
        cm.vorziehen("probe", "claude", SID, "msg-2")
    with pytest.raises(cm.NichtGesendet, match="ging gerade nicht"):
        cm.vorziehen("probe", "claude", SID, "msg-3")
    weg.harness, weg.status = "codex", "im_lauf"
    assert cm.senden("probe", "codex", SID, "Hallo")["meldung"] == "Im laufenden Schritt angekommen."
