"""#847: Bricht Claude Code den Hook ab, geht die Nachricht nicht verloren. Angekommen ist erst, was im Protokoll steht."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import chat_nachricht as cn, claude_hook, claude_wecken as cw

SID = "abcdef12-0000-4000-8000-000000000847"


@pytest.fixture()
def chat(tmp_path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setattr(cw.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(cn, "_ANGEKOMMEN", set())
    monkeypatch.setattr(cn, "_BEGONNEN", set())
    (daten / "zuordnung.json").write_text(json.dumps({f"claude:{SID}": "alpha"}), encoding="utf-8")
    protokoll = tmp_path / ".claude/projects/alpha" / f"{SID}.jsonl"
    protokoll.parent.mkdir(parents=True)
    protokoll.write_text(_zeile("user", "davor", -900), encoding="utf-8")
    return protokoll


def _zeile(art, text, sekunden=0):
    return json.dumps({"type": art, "timestamp": (datetime.now(timezone.utc) + timedelta(seconds=sekunden)).isoformat(), "inhalt": text}) + "\n"


def _anhaengen(protokoll, art, text):
    with protokoll.open("a", encoding="utf-8") as f:
        f.write(_zeile(art, text))


def _uebergeben(vor=120.0):
    """Der Hook gibt aus und bestätigt. Ob Claude Code die Ausgabe übernommen hat, weiß er nicht."""
    nid = cn.senden("claude", SID, "alpha", "Bitte ein X nach rechts oben").nachricht_id
    datei = cn._sitzung_ordner("claude", SID) / f"{nid}.json"
    roh = json.loads(datei.read_text(encoding="utf-8"))
    datei.write_text(json.dumps({**roh, "zeit": (datetime.now(timezone.utc) - timedelta(seconds=vor + 5)).isoformat()}), encoding="utf-8")
    _abholen()
    _altern(nid, vor)
    return nid


def _abholen():
    aus: list[str] = []
    claude_hook.verarbeiten(json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": SID}).encode(), ausgabe=aus.append)
    return aus


def _altern(nid, sekunden):
    os.utime(cn._sitzung_ordner("claude", SID) / cn.ERLEDIGT / f"{nid}.json", (time.time() - sekunden,) * 2)


def test_abgebrochener_hook_die_nachricht_kommt_wieder_und_dann_nur_einmal(chat, monkeypatch):
    monkeypatch.setattr(cw, "_ausfuehren", lambda *_a, **_k: "[]")
    monkeypatch.setattr(cw, "_liste", None)
    monkeypatch.setattr(cw, "_vorher", [])
    monkeypatch.setattr(cw, "_im_limit", lambda _t: True)
    rufe = []
    monkeypatch.setattr(cn, "_wecke_claude_signal", lambda sid, _z: rufe.append(sid))
    nid = _uebergeben()
    _anhaengen(chat, "assistant", f"schreibt selbst über {nid}")
    assert "noch geprüft" in cn.nachricht_stand(SID, nid, protokoll=chat)["meldung"]
    cw.takt()
    assert cn.liegt_noch(SID, nid) and rufe == [SID]
    assert cn.nachricht_stand(SID, nid, protokoll=chat)["meldung"].startswith("Kam nicht an")
    assert nid in _abholen()[0]
    _anhaengen(chat, "attachment", f"[OrbitDesk-Auftrag {nid}]")
    _altern(nid, 120)
    cw.takt()
    assert not cn.liegt_noch(SID, nid) and _abholen() == []
    assert cn.nachricht_stand(SID, nid, protokoll=chat)["meldung"].startswith("Im Chat angekommen")


@pytest.mark.parametrize("fall", ["angekommen", "wartet_im_programm", "frisch", "alt", "kein_protokoll"])
def test_ohne_beleg_fuer_den_verlust_bleibt_alles_liegen(chat, fall):
    nid = _uebergeben({"frisch": 5.0, "alt": cn.ANKUNFT_FENSTER + 60}.get(fall, 120.0))
    if fall in ("angekommen", "wartet_im_programm"):
        _anhaengen(chat, "user" if fall == "angekommen" else "queue-operation", nid)
    assert cn.verlorene_zurueckholen(SID, None if fall == "kein_protokoll" else chat) == []
    assert cn.ist_zugestellt(SID, nid)


def test_abgebrochener_hook_im_protokoll_ist_kein_beleg(chat):
    nid = _uebergeben()
    with chat.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "attachment", "timestamp": datetime.now(timezone.utc).isoformat(), "attachment": {"type": "hook_cancelled", "stdout": nid}}) + "\n")
    assert cn.verlorene_zurueckholen(SID, chat) == [nid]


def test_nach_drei_versuchen_steht_es_ehrlich_da(chat):
    nid = _uebergeben()
    for _ in range(cn.VERSUCHE - 1):
        assert cn.verlorene_zurueckholen(SID, chat) == [nid]
        assert len(_abholen()) == 1
        _altern(nid, 120)
    assert cn.verlorene_zurueckholen(SID, chat) == [] and not cn.liegt_noch(SID, nid)
    stand = cn.nachricht_stand(SID, nid, protokoll=chat)
    assert stand["status"] == "nicht_angekommen" and "noch einmal senden" in stand["meldung"]


def test_zurueckgezogenes_kommt_nie_wieder(chat):
    nid = cn.senden("claude", SID, "alpha", "doch nicht").nachricht_id
    assert cn.zurueckziehen(SID, nid)
    _altern(nid, 120)
    assert cn.verlorene_zurueckholen(SID, chat) == [] and _abholen() == []


def test_ein_verspaeteter_hook_beginnt_keine_uebergabe(chat, monkeypatch):
    nid = cn.senden("claude", SID, "alpha", "später").nachricht_id
    monkeypatch.setattr(claude_hook, "_prozessalter", lambda: claude_hook.ZU_SPAET_S + 1)
    assert _abholen() == [] and cn.liegt_noch(SID, nid)


@pytest.mark.skipif(os.name != "nt", reason="Prozesszeiten gibt es so nur unter Windows")
def test_prozessalter_zaehlt_nur_im_eigenen_prozess():
    assert claude_hook._prozessalter() == 0.0
    aus = subprocess.run([sys.executable, "-c", "import time; from orbitdesk import claude_hook as h; h._ALTER_ZAEHLT = True; time.sleep(.3); print(h._prozessalter())"],
                         capture_output=True, text=True, timeout=60, check=True, env={**os.environ, "PYTHONPATH": str(Path(cn.__file__).parents[1])}).stdout
    assert 0.3 <= float(aus) < 50


@pytest.mark.parametrize("alte", [1, 300])
def test_alte_zeilen_hinter_der_nachricht_loesen_keine_zweite_zustellung_aus(chat, alte):
    """#862: Beim Komprimieren schreibt Claude Code ältere Zeilen mit ihrer alten Uhrzeit ans Ende."""
    nid = _uebergeben()
    _anhaengen(chat, "user", f"kam an {nid}")
    with chat.open("a", encoding="utf-8") as f:
        f.writelines(_zeile("user", "von früher", -700) for _ in range(alte))
    assert cn.verlorene_zurueckholen(SID, chat) == [] and not cn.liegt_noch(SID, nid)


def test_verlorenes_kommt_trotz_alter_zeilen_wieder_und_die_suche_endet(chat):
    nid = _uebergeben()
    with chat.open("a", encoding="utf-8") as f:
        f.writelines(_zeile("user", "von früher", -700) for _ in range(cn.ANKUNFT_ALTE + 5))
    chat.write_text("kein json" + chr(10) + chat.read_text(encoding="utf-8"), encoding="utf-8")
    assert cn.verlorene_zurueckholen(SID, chat) == [nid] and cn.liegt_noch(SID, nid)
