"""Tests für #927: Eingereihte Codex-Nachrichten zurückziehen oder vorziehen."""
from __future__ import annotations

from pathlib import Path

import pytest

from orbitdesk import (
    chat_inspektor,
    chat_mitlesen as cm,
    chat_nachricht as cn,
    codex_lenken,
    leitwarte_ui,
)

SID = "015accde-1234-7000-8000-000000000927"


@pytest.fixture
def codex_umgebung(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    datei = tmp_path / "chat.jsonl"
    datei.write_text("", encoding="utf-8")
    monkeypatch.setattr(cm, "_datei", lambda h, s: datei)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda thema=None, *, harness=None, **k: [("probe", "codex", SID)])
    monkeypatch.setattr(cn.codex_senden, "programm", lambda: "codex.exe")
    with cm._sperre:
        cm._quittungen.clear()
    return datei


def test_codex_danach_wartet_lokal_und_laesst_sich_zurueckziehen(codex_umgebung: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cn, "_codex_aktiv", lambda sid, thema="": True)
    gesendet = cm.senden("probe", "codex", SID, "Bitte doch erst prüfen", "danach")
    assert gesendet["ok"] is True
    assert gesendet["status"] == "danach"
    nid = gesendet["id"]
    assert nid.startswith("msg-")

    stand = cm._codex_stand("probe", SID, codex_umgebung, "m1")
    assert stand is not None and stand["status"] == "danach" and stand["id"] == nid

    # Zurückziehen entfernt die lokale Wartedatei sauber.
    erg = cm.zurueckziehen("probe", "codex", SID, nid)
    assert erg["ok"] is True and erg["status"] == "zurueckgezogen"
    assert cn.codex_wartend_stand(SID) is None

    # Erneutes Zurückziehen meldet ehrlich, dass sie bereits zurückgezogen wurde (nicht „schon beim Chat“!).
    with pytest.raises(cm.NichtGesendet, match="bereits zurückgezogen"):
        cm.zurueckziehen("probe", "codex", SID, nid)
    # Und ein Vorziehen einer zurückgezogenen Nachricht meldet dasselbe.
    with pytest.raises(cm.NichtGesendet, match="bereits zurückgezogen"):
        cm.vorziehen("probe", "codex", SID, nid)


def test_codex_danach_laesst_sich_per_turn_steer_vorziehen(codex_umgebung: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cn, "_codex_aktiv", lambda sid, thema="": True)
    erg = cn.senden("codex", SID, "probe", "Sofort wichtig!", wann=cn.DANACH, regeln=False)
    assert erg.ok and erg.status == "danach" and erg.nachricht_id

    gelenkt: list[tuple[str, str, str]] = []
    ok, status, meldung = cn.codex_vorziehen(
        SID,
        erg.nachricht_id,
        lenken_fn=lambda exe, sid, text: (gelenkt.append((exe, sid, text)), codex_lenken.ANGEKOMMEN)[1],
    )
    assert ok is True and status == "im_lauf" and "laufenden Schritt" in meldung
    assert len(gelenkt) == 1 and gelenkt[0][1] == SID and "Sofort wichtig!" in gelenkt[0][2]
    assert cn.codex_wartend_stand(SID) is None

    # Zweites Vorziehen meldet ehrlich „schon beim Chat“ (kein Doppelversand).
    ok2, _, meldung2 = cn.codex_vorziehen(SID, erg.nachricht_id)
    assert ok2 is False and "schon beim Chat" in meldung2


def test_codex_vorziehen_faellt_auf_queue_zurueck_wenn_lauf_beendet(codex_umgebung: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cn, "_codex_aktiv", lambda sid, thema="": True)
    erg = cn.senden("codex", SID, "probe", "Nachlauf-Auftrag", wann=cn.DANACH, regeln=False)
    queue_rufe: list[list[str]] = []

    ok, status, _ = cn.codex_vorziehen(
        SID,
        erg.nachricht_id,
        lenken_fn=lambda *_a: codex_lenken.KEIN_LAUF,
        transport=lambda cmd, timeout: (queue_rufe.append(list(cmd)), 0)[1],
    )
    assert ok is True and status == "eingereiht"
    assert len(queue_rufe) == 1 and "queue" in queue_rufe[0] and "--resume" in queue_rufe[0]


def test_codex_wartende_zustellen_sendet_erst_nach_laufende(codex_umgebung: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cn, "_codex_aktiv", lambda sid, thema="": True)
    erg = cn.senden("codex", SID, "probe", "Später ausführen", wann=cn.DANACH, regeln=False)
    queue_rufe: list[list[str]] = []

    # Solange Codex aktiv ist, bleibt die Nachricht lokal liegen.
    assert cn.codex_wartende_zustellen(aktiv_fn=lambda _s, _t: True, transport=lambda cmd, t: (queue_rufe.append(cmd), 0)[1]) == []
    assert queue_rufe == []
    assert cn.codex_wartend_stand(SID) is not None

    # Nach Laufende wird sie genau einmal an codex queue übergeben.
    zugestellt = cn.codex_wartende_zustellen(aktiv_fn=lambda _s, _t: False, transport=lambda cmd, t: (queue_rufe.append(cmd), 0)[1])
    assert zugestellt == [erg.nachricht_id]
    assert len(queue_rufe) == 1 and "Später ausführen" in queue_rufe[0]
    assert cn.codex_wartend_stand(SID) is None


def test_chat_ui_zeigt_zurueckziehen_und_vorziehen() -> None:
    js = leitwarte_ui.render_js()
    assert "Zurückziehen" in js
    assert "chatZurueckziehen" in js
    assert "zurueckziehen: mehr && mehr.zurueckziehen" in js


def test_codex_aktiv_fail_closed_und_kein_nachrichtenverlust_bei_startfehler(
    codex_umgebung: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Blocker-1- und Blocker-2-Regression (#927)."""
    # Blocker 1: Fehler oder unklarer Status halten die Nachricht lokal (fail-closed).
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: (_ for _ in ()).throw(OSError("kaputt")))
    assert cn._codex_aktiv(SID, "probe") is True
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": False, "status": "unbekannt"})
    assert cn._codex_aktiv(SID, "probe") is True
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": False, "status": "bereit"})
    assert cn._codex_aktiv(SID, "probe") is False

    # Blocker 2a: Wenn codex.exe gar nicht gestartet werden kann (FileNotFoundError), bleibt die Nachricht erhalten.
    monkeypatch.setattr(cn, "_codex_aktiv", lambda sid, thema="": True)
    erg = cn.senden("codex", SID, "probe", "Nicht verlieren", wann=cn.DANACH, regeln=False)
    assert erg.ok and erg.nachricht_id

    def start_fehler(_cmd, _timeout):
        raise FileNotFoundError("codex.exe fehlt")

    assert cn.codex_wartende_zustellen(aktiv_fn=lambda _s, _t: False, transport=start_fehler) == []
    assert cn.codex_wartend_stand(SID) is not None

    # Blocker 2b: Bei unklarem Exit != 0 wandert sie NICHT still nach erledigt/ und bleibt als "unklar" sichtbar.
    assert cn.codex_wartende_zustellen(aktiv_fn=lambda _s, _t: False, transport=lambda _c, _t: 1) == []
    ordner = cn._codex_ordner(SID)
    assert not (ordner / cn.ERLEDIGT / f"{erg.nachricht_id}.json").exists()
    assert (ordner / cn.UNTERWEGS / f"{erg.nachricht_id}.json").is_file()
    stand = cn.codex_wartend_stand(SID)
    assert stand is not None and stand["status"] == "unklar" and "Exit 1" in stand["meldung"]
