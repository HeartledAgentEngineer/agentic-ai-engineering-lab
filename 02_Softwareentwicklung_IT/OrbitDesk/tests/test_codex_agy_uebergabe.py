"""Tests für #960: Vollautomatische Übergabe Codex -> Antigravity (Besitzumschreibung + Wecken ohne Rückfrage)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import (
    agy_automatik,
    agy_senden,
    anzeige,
    assistent,
    assistent_vorgaenge as av,
    automatik,
    besitz,
    chat_zuordnung,
    kaskade,
    modi,
    paare,
    postfach,
    signale,
    zusammenhang,
)

JETZT = datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc)
AGY_CHAT = "28e7af50-b7c1-4fce-b2db-429d72bc0905"
CODEX_CHAT = "015accde-1234-7000-8000-000000000960"
HEAD = "a" * 40


@pytest.fixture
def repo_umgebung(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "codex"))
    return repo


def _thema_vorbereiten(repo: Path, thema: str = "orbitdesk") -> Path:
    laufend = paare.laufend_bilden(thema)
    paare.setzen(thema, CODEX_CHAT, laufend, aktiv=True)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    uebergabe = repo / laufend
    uebergabe.parent.mkdir(parents=True, exist_ok=True)
    uebergabe.write_text(
        f"Übergabebereit: ja · {(JETZT - timedelta(minutes=2)).isoformat()} · {HEAD[:8]}\n# Stand\n",
        encoding="utf-8",
    )
    modi.master_setzen(thema, modi.KONTINGENT, repo=repo)
    master = besitz.pfad(repo, laufend)
    besitz.schreiben(master, f"codex {(JETZT - timedelta(hours=1)).isoformat()} assistent {thema} alt-960")
    anzeige.automatik_setzen(True)
    return master


def test_codex_limit_schreibt_besitz_vor_wecken_auf_agy_und_weckt_ohne_rueckfrage(
    repo_umgebung: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master = _thema_vorbereiten(repo_umgebung, "orbitdesk")
    ereignisse: list[tuple[str, str, list[str]]] = []

    def fake_agy_lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        # Zum Zeitpunkt des Weckens muss die Besitzdatei bereits auf agy stehen!
        aktueller_besitz = besitz.besitzer(besitz.lesen(master))
        ereignisse.append((aktueller_besitz, befehl[-1], list(befehl)))
        return 0, "{}"

    def fake_git(cwd: Path, args: list[str]) -> str:
        if args[:2] == ["rev-parse", "HEAD"]:
            return HEAD
        return ""

    monkeypatch.setattr(zusammenhang, "noch_ruhig", lambda *a, **k: "")
    monkeypatch.setattr(zusammenhang, "vor_zustellung", lambda *a, **k: True)
    monkeypatch.setattr(zusammenhang, "abloesen", lambda *a, **k: None)

    verf = {
        "claude": kaskade.HarnessStand("claude", kaskade.LIMIT, "Woche 100 %", max_prozent=100.0, reset=JETZT + timedelta(days=2)),
        "codex": kaskade.HarnessStand("codex", kaskade.LIMIT, "5h 100 %", max_prozent=100.0, reset=JETZT + timedelta(hours=3)),
        "agy": kaskade.HarnessStand("agy", kaskade.FREI, "Gemini 12 %", max_prozent=12.0, reset=None),
        "hermes": kaskade.HarnessStand("hermes", kaskade.FREI, "API", max_prozent=0.0, reset=None),
    }

    def fortsetzer(vorgang_id: str, **kwargs):
        return assistent.fortsetzen(vorgang_id, agy_transport=fake_agy_lauf, **kwargs)

    staende = kaskade.lauf(
        JETZT,
        repo=repo_umgebung,
        verfuegbarkeiten_fn=lambda thema="": verf,
        warte=lambda _s: None,
        head=HEAD,
        git=fake_git,
        fortsetzer=fortsetzer,
        an=True,
    )
    assert staende and staende[0].thema == "orbitdesk"

    # 1. Besitzdatei wurde VOR dem Wecken auf agy umgeschrieben
    assert len(ereignisse) == 1
    besitz_beim_wecken, nachrichtentext, befehl = ereignisse[0]
    assert besitz_beim_wecken == "agy"
    assert "--as-user" in befehl
    assert postfach.ZUSATZ_AUTOMATIK_WEITER in nachrichtentext
    assert "ohne Rückfrage" in nachrichtentext

    # 2. Postfach-Abholung enthält denselben klaren Automatik-Zusatz
    abgeholt = postfach.abholen("agy", AGY_CHAT, repo=repo_umgebung)
    assert len(abgeholt) == 1
    assert postfach.ZUSATZ_AUTOMATIK_WEITER in abgeholt[0].text

    # 3. Antigravity quittiert erfolgreich ohne Besitzkonflikt
    vorgang = av.lesen_geprueft()[-1]
    assert vorgang.ziel == "agy"
    quittiert = av.quittieren(vorgang.id, "neu", repo=repo_umgebung, jetzt=JETZT + timedelta(seconds=5))
    assert quittiert.phase == "bestaetigt"


def test_assistent_wecken_agy_fallback_ohne_as_user(repo_umgebung: Path) -> None:
    aufrufe: list[list[str]] = []

    def lauf_mit_fallback(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        aufrufe.append(list(befehl))
        if "--as-user" in befehl:
            return 1, '{"error": "not a sidecar"}'
        return 0, "{}"

    erg = agy_senden.nachricht_senden(AGY_CHAT, "Test-Übergabe", titel="OrbitDesk: orbitdesk", lauf=lauf_mit_fallback, als_user=True)
    assert erg == "ok"
    assert len(aufrufe) == 2
    assert "--as-user" in aufrufe[0]
    assert "--as-user" not in aufrufe[1]


def test_uebergabe_prompt_weist_ohne_rueckfrage_an() -> None:
    prompt = agy_senden.uebergabe_prompt("orbitdesk", ".hermes/uebergabe/laufend/orbitdesk.md", quelle="Codex")
    assert "auf `agy` umgeschrieben" in prompt
    assert "ohne Rückfrage" in prompt
    assert "Kette: Codex → Antigravity" in prompt


def test_neuer_agy_chat_wird_passiv_angelegt_und_erst_nach_besitzwechsel_geweckt(
    repo_umgebung: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Blocker-Regression (#960): neuer Antigravity-Chat startet ohne Arbeitsauftrag; Wecken erfolgt erst nach Besitzwechsel."""
    thema = "orbitdesk"
    laufend = paare.laufend_bilden(thema)
    paare.setzen(thema, CODEX_CHAT, laufend, aktiv=True)
    # Bewusst KEIN gebundener agy-Chat vorhanden!
    uebergabe = repo_umgebung / laufend
    uebergabe.parent.mkdir(parents=True, exist_ok=True)
    uebergabe.write_text(
        f"Übergabebereit: ja · {(JETZT - timedelta(minutes=2)).isoformat()} · {HEAD[:8]}\n# Stand\n",
        encoding="utf-8",
    )
    modi.master_setzen(thema, modi.KONTINGENT, repo=repo_umgebung)
    master = besitz.pfad(repo_umgebung, laufend)
    besitz.schreiben(master, f"codex {(JETZT - timedelta(hours=1)).isoformat()} assistent {thema} alt-960")
    anzeige.automatik_setzen(True)
    anzeige.auto_chat_anlegen_setzen(True)

    aufrufe: list[tuple[str, str, str]] = []
    neuer_chat_id = "cccccccc-3333-4333-8333-333333333333"

    def fake_agy_lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        aktueller_besitz = besitz.besitzer(besitz.lesen(master))
        aktion = "new-conversation" if "new-conversation" in befehl else "send-message"
        aufrufe.append((aktion, aktueller_besitz, befehl[-1]))
        if aktion == "new-conversation":
            return 0, f'{{"conversationId": "{neuer_chat_id}"}}'
        return 0, "{}"

    def fake_git(cwd: Path, args: list[str]) -> str:
        if args[:2] == ["rev-parse", "HEAD"]:
            return HEAD
        return ""

    monkeypatch.setattr(zusammenhang, "noch_ruhig", lambda *a, **k: "")
    monkeypatch.setattr(zusammenhang, "vor_zustellung", lambda *a, **k: True)
    monkeypatch.setattr(zusammenhang, "abloesen", lambda *a, **k: None)
    monkeypatch.setattr(agy_senden, "_standard_lauf", fake_agy_lauf)
    monkeypatch.setattr(
        agy_senden,
        "_befehl_und_umgebung",
        lambda umgebung=None, datei=None: (["agentapi"], {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:42", "ANTIGRAVITY_CSRF_TOKEN": "t"}),
    )

    verf = {
        "claude": kaskade.HarnessStand("claude", kaskade.LIMIT, "Woche 100 %", max_prozent=100.0, reset=JETZT + timedelta(days=2)),
        "codex": kaskade.HarnessStand("codex", kaskade.LIMIT, "5h 100 %", max_prozent=100.0, reset=JETZT + timedelta(hours=3)),
        "agy": kaskade.HarnessStand("agy", kaskade.FREI, "Gemini 12 %", max_prozent=12.0, reset=None),
        "hermes": kaskade.HarnessStand("hermes", kaskade.FREI, "API", max_prozent=0.0, reset=None),
    }

    staende = kaskade.lauf(
        JETZT,
        repo=repo_umgebung,
        verfuegbarkeiten_fn=lambda thema="": verf,
        warte=lambda _s: None,
        head=HEAD,
        git=fake_git,
        an=True,
        auto_chat_anlegen=True,
    )
    assert staende and staende[0].thema == thema
    assert len(aufrufe) == 2

    # 1. new-conversation lief passiv (kein vorzeitiger Postfach-/Quittierungsauftrag)
    assert aufrufe[0][0] == "new-conversation"
    assert "noch keinen Schritt beginnen" in aufrufe[0][2]
    assert "masterwechsel postfach" not in aufrufe[0][2]
    assert "masterwechsel quittieren" not in aufrufe[0][2]

    # 2. Erst danach wurde Besitz auf agy umgeschrieben und der eigentliche Weckauftrag gesendet
    assert aufrufe[1][0] == "send-message"
    assert aufrufe[1][1] == "agy"
    assert postfach.ZUSATZ_AUTOMATIK_WEITER in aufrufe[1][2]

    # 3. Quittung gelingt sofort
    vorgang = av.lesen_geprueft()[-1]
    quittiert = av.quittieren(vorgang.id, "neu", repo=repo_umgebung, jetzt=JETZT + timedelta(seconds=5))
    assert quittiert.phase == "bestaetigt"


def test_agy_automatik_legt_neuen_chat_ebenfalls_passiv_vor_besitzwechsel_an(
    repo_umgebung: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Runde-2-Blocker-Regression (#960): auch `agy_automatik.lauf` nutzt `nur_anlegen=True` vor dem Besitzwechsel."""
    thema = "typefree"
    laufend = paare.laufend_bilden(thema)
    paare.setzen(thema, CODEX_CHAT, laufend, aktiv=True)
    uebergabe = repo_umgebung / laufend
    uebergabe.parent.mkdir(parents=True, exist_ok=True)
    uebergabe.write_text(f"Übergabebereit: ja · {JETZT.isoformat()} · {HEAD[:8]}\n# Stand\n", encoding="utf-8")
    modi.master_setzen(thema, modi.KONTINGENT, repo=repo_umgebung)
    master = besitz.pfad(repo_umgebung, laufend)
    besitz.schreiben(master, f"codex {(JETZT - timedelta(hours=1)).isoformat()} assistent {thema} alt-960")
    anzeige.automatik_setzen(True)

    aufrufe: list[tuple[str, str, str]] = []
    neuer_chat_id = "dddddddd-4444-4444-8444-444444444444"

    def fake_agy_lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        aktueller_besitz = besitz.besitzer(besitz.lesen(master))
        aktion = "new-conversation" if "new-conversation" in befehl else "send-message"
        aufrufe.append((aktion, aktueller_besitz, befehl[-1]))
        if aktion == "new-conversation":
            return 0, f'{{"conversationId": "{neuer_chat_id}"}}'
        return 0, "{}"

    monkeypatch.setattr(zusammenhang, "vor_zustellung", lambda *a, **k: True)
    monkeypatch.setattr(agy_senden, "_standard_lauf", fake_agy_lauf)
    monkeypatch.setattr(
        agy_senden,
        "_befehl_und_umgebung",
        lambda umgebung=None, datei=None: (["agentapi"], {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:42", "ANTIGRAVITY_CSRF_TOKEN": "t"}),
    )

    messung = automatik.Messung(
        signale.Kontingent("Claude", (signale.Fenster("Woche", 100.0, JETZT + timedelta(days=2)),), stand=JETZT - timedelta(minutes=1)),
        signale.Kontingent("Codex", (signale.Fenster("5h", 100.0, JETZT + timedelta(hours=3)),), stand=JETZT - timedelta(minutes=1)),
    )
    staende = agy_automatik.lauf(JETZT, repo=repo_umgebung, messung=messung, schwelle=95, an=True)
    assert staende and staende[0].thema == thema
    assert len(aufrufe) == 2
    assert aufrufe[0][0] == "new-conversation"
    assert aufrufe[0][1] == "codex"
    assert "noch keinen Schritt beginnen" in aufrufe[0][2]
    assert "masterwechsel postfach" not in aufrufe[0][2]
    assert aufrufe[1][0] == "send-message"
    assert aufrufe[1][1] == "agy"
