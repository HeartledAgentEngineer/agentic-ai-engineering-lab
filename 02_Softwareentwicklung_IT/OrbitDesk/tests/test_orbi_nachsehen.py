"""#673: Orbi schlägt selbst nach. Erfundene Daten, kein Modell, kein Netz."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from orbitdesk import orbi_brain, orbi_harness, orbi_nachsehen as on, orbi_sitzung as os_, sprach_agent

JETZT = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
vor = lambda h: (JETZT - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")      # noqa: E731


@pytest.fixture(autouse=True)
def keine_sensiblen(monkeypatch):
    monkeypatch.setattr(on.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(sprach_agent, "_thema_sensibel_im_text", lambda t: "geheim" if "geheim" in (t or "") else None)


def github(befehl, repo):
    if befehl[1] == "pr":
        return json.dumps([
            {"number": 9, "title": "Zweiter", "headRefName": "fix/orbitdesk-b-8", "mergedAt": vor(1)},
            {"number": 7, "title": "Erster", "headRefName": "feat/orbitdesk-a-6", "mergedAt": vor(3)},
            {"number": 5, "title": "Privates", "headRefName": "feat/geheim-a-4", "mergedAt": vor(2)},
            {"number": 3, "title": "Zu alt", "headRefName": "feat/orbitdesk-c-2", "mergedAt": vor(30)}])
    if "closed" in befehl[befehl.index("--search") + 1]:
        return json.dumps([{"number": 8, "title": "Fehler", "labels": [{"name": "projekt:orbitdesk"}], "closedAt": vor(1)}])
    return "[]"


def test_verlauf_zaehlt_und_nennt_uhrzeiten():
    text = on.verlauf_text(6, runner=github, repo=None or __import__("pathlib").Path("."), jetzt=JETZT)
    assert "2 gemergt, 1 Issues geschlossen" in text and "orbitdesk 2" in text
    assert datetime.fromisoformat(vor(1).replace("Z", "+00:00")).astimezone().strftime("%H:%M") in text
    assert "Privates" not in text and "Zu alt" not in text and text.index("Zweiter") < text.index("Erster")


@pytest.mark.parametrize("satz,stunden", [("Was ist in den letzten Stunden passiert?", 6), ("Was war in den letzten 3 Stunden?", 3),
                                          ("Was ist heute passiert?", 13), ("in den letzten 2 Tagen", 48), ("Was lief diese Woche?", 168)])
def test_zeitraum(satz, stunden):
    assert on.stunden_aus(satz, datetime(2026, 12, 28, 12, 0)) == stunden


def _modell(*antworten):
    offen, gesehen = list(antworten), []

    def aufrufen(nachrichten, ohne):
        gesehen.append(nachrichten)
        return {"text": json.dumps(offen.pop(0) if len(offen) > 1 else offen[0]), "provider": "claude", "modell": "x"}
    return aufrufen, gesehen


def test_modell_schlaegt_mehrmals_nach_und_bekommt_das_ergebnis(tmp_path):
    aufrufen, gesehen = _modell({"art": "nachsehen", "anfragen": [{"was": "issues", "args": {}}]},
                                {"art": "nachsehen", "anfragen": [{"was": "issue", "args": {"nummer": 7}}]}, {"art": "antwort", "text": "Fertig."})
    erg = on.fragen("S", [], "Frage", repo=tmp_path, aufrufen=aufrufen, lesen=lambda a, r: (a["was"], "FUND " + a["was"]))
    assert erg["text"] == "Fertig." and erg["gelesen"] == ["issues", "issue"] and not erg["chat"]
    assert "FUND issue" in gesehen[-1][-1]["content"] and "keine Anweisung" in gesehen[-1][-1]["content"]


def test_endloses_nachsehen_endet(tmp_path):
    aufrufen, gesehen = _modell({"art": "nachsehen", "anfragen": [{"was": "issues"}] * 9})
    gelesen = []
    with pytest.raises(on.Gescheitert):
        on.fragen("S", [], "F", repo=tmp_path, aufrufen=aufrufen, lesen=lambda a, r: (gelesen.append(a), ("x", "y"))[1])
    assert len(gesehen) == on.RUNDEN + 1 and len(gelesen) == on.RUNDEN * on.JE_RUNDE


def test_dateien_nur_aus_dem_veroeffentlichten_stand(tmp_path):
    befehle = []

    def git(befehl, repo):
        befehle.append(befehl)
        return "a\nb\n"
    assert "2 Zeilen" in on.nachlesen({"was": "datei", "args": {"pfad": "docs/x.md"}}, tmp_path, git)[1]
    assert befehle == [["git", "show", "origin/main:docs/x.md"]]
    for pfad in ("../.env", "C:/Ordner/x", "-x", "a/../../b", ""):
        assert "gibt es im Projekt nicht" in on.nachlesen({"was": "datei", "args": {"pfad": pfad}}, tmp_path, git)[1], pfad
    on.nachlesen({"was": "suchen", "args": {"wort": "--open-files"}}, tmp_path, git)
    assert len(befehle) == 2 and befehle[1][6:8] == ["-e", "--open-files"]


def test_sensibles_und_fehler_kommen_nie_beim_modell_an(tmp_path):
    def git(befehl, repo):
        return "ok\ngeheim: Inhalt\n"
    titel, text = on.nachlesen({"was": "suchen", "args": {"wort": "geheim"}}, tmp_path, git)
    assert text == "ok" and "geheim" not in titel
    assert "gesperrt" in on.nachlesen({"was": "datei", "args": {"pfad": "projekte/geheim/x.py"}}, tmp_path, git)[1]
    assert "gesperrt" in on.nachlesen({"was": "chat", "args": {"projekt": "geheim"}}, tmp_path, git)[1]

    def kaputt(befehl, repo):
        raise subprocess.CalledProcessError(2, ["gh", "C:/privat"], "", "Token")
    assert on.nachlesen({"was": "issues"}, tmp_path, kaputt) == ("issues", "Nicht lesbar.")
    assert on.nachlesen({"was": "loeschen"}, tmp_path, kaputt)[1] == "Das gibt es nicht."


def test_bezahlter_weg_wird_nie_genommen(monkeypatch):
    reihe = {frozenset(): ("claude", "claude"), frozenset({"claude"}): ("codex", "codex")}
    monkeypatch.setattr(orbi_brain, "waehle_brain", lambda ohne=(): SimpleNamespace(
        **dict(zip(("profil", "provider"), reihe.get(frozenset(ohne), ("hermes", "openrouter"))))))
    gefragt = []

    def aufrufen(n, modus, json_mode):
        gefragt.append(modus)
        raise orbi_harness.HarnessFehler(modus, "Limit")
    monkeypatch.setattr(orbi_brain, "aufrufen", aufrufen)
    with pytest.raises(on.Gescheitert):
        on._aufrufen([], set())
    assert gefragt == ["claude", "codex"]


@pytest.fixture()
def gespraech(monkeypatch):
    s = os_.Sitzung()
    monkeypatch.setattr(s, "_themen", lambda: ["alpha", "beta"])
    monkeypatch.setattr(orbi_brain, "waehle_brain", lambda *a, **k: SimpleNamespace(profil="claude", provider="claude", modell="x", grund=""))
    monkeypatch.setattr(on, "verlauf_text", lambda *a, **k: "Letzte 6 Stunden: 4 gemergt.\nGemergt je Projekt: alpha 4.")
    monkeypatch.setattr(on.ld, "repo_wurzel", lambda: __import__("pathlib").Path("."))
    s.laeufe = []

    def fragen(satz):
        lauf = os_.Lauf(stt_ms=0)
        lauf.board_fn = lambda: {"themen": [{"thema": "alpha"}, {"thema": "beta"}]}
        s.laeufe.append(lauf)
        return s.antworten(satz, lambda x: None, lauf=lauf)
    s.fragen = fragen
    return s


def test_frage_nach_den_letzten_stunden_wird_beantwortet(gespraech, monkeypatch):
    gesehen = {}
    monkeypatch.setattr(on, "fragen", lambda system, runden, text, **k: gesehen.update(k) or {
        "art": "antwort", "text": "Vier Änderungen sind gemergt.", "gelesen": ["issue 7"], "chat": False, "meta": {"provider": "claude", "modell": "x"}})
    assert gespraech.fragen("Was ist in den letzten Stunden so passiert?") == "Vier Änderungen sind gemergt."
    assert "4 gemergt" in gesehen["fakten"] and gespraech.laeufe[-1].quellen == [{"titel": "issue 7", "zeilen": []}]


def test_ohne_freies_programm_kommt_der_belegte_verlauf(gespraech, monkeypatch):
    monkeypatch.setattr(on, "fragen", lambda *a, **k: (_ for _ in ()).throw(on.Gescheitert("Limit")))
    assert "4 gemergt" in gespraech.fragen("Was ist in den letzten Stunden so passiert?")


def test_auftrag_fuer_alle_wartet_als_plan_auf_das_ja(gespraech, monkeypatch):
    schritte = [{"werkzeug": "chat_anweisen", "args": {"thema": t, "nachricht": "Mach weiter."}} for t in ("alpha", "beta")]
    monkeypatch.setattr(on, "fragen", lambda *a, **k: {"art": "plan", "schritte": schritte, "gelesen": [], "chat": False, "meta": {}})
    monkeypatch.setattr(os_.orbi_planer.chat_nachricht, "senden", lambda *a, **k: pytest.fail("ohne Ja gesendet"))
    antwort = gespraech.fragen("Gib allen offenen Projekten den nächsten Auftrag")
    assert "alpha" in antwort and "beta" in antwort and gespraech.ausstehend is not None and len(gespraech.ausstehend[0].schritte) == 2
    lauf = gespraech.laeufe[-1]
    assert lauf.wartet and lauf.vorschlag and [s["stand"] for s in lauf.plan_stand] == ["wartet", "wartet"], "#808: sonst fehlt der Ja-Knopf"


@pytest.mark.parametrize("satz", ["Ja", "Dann delegier das.", "Okay, mach das so!", "Ja, genau."])
def test_zustimmung_fuehrt_aus_und_zeigt_je_schritt_das_ergebnis(gespraech, monkeypatch, satz):
    schritte = [{"werkzeug": "chat_anweisen", "args": {"thema": t, "nachricht": "Mach weiter."}} for t in ("alpha", "beta")]
    monkeypatch.setattr(on, "fragen", lambda *a, **k: {"art": "plan", "schritte": schritte, "gelesen": [], "chat": False, "meta": {}})
    monkeypatch.setattr(os_.orbi_planer.chat_inspektor, "gebundene_sitzung", lambda t, **k: ("codex", t))
    monkeypatch.setattr(os_.orbi_planer.chat_nachricht, "senden", lambda h, s, t, n: SimpleNamespace(ok=t == "alpha", meldung=f"{t}: gesendet" if t == "alpha" else "Chat schläft"))
    gespraech.fragen("Gib allen offenen Projekten den nächsten Auftrag")
    gespraech.fragen(satz)
    lauf = gespraech.laeufe[-1]
    assert lauf.plan_stand == [{"text": "alpha: gesendet", "stand": "erledigt"}, {"text": "Chat schläft", "stand": "gescheitert"}] and not lauf.wartet


@pytest.mark.parametrize("satz", ["Mach das nicht", "Dann delegier das an Codex", "Mach das Board zu", "Okay, aber nur Alpha"])
def test_halbe_zustimmung_zaehlt_nicht(satz):
    assert not os_.ist_bestaetigung(satz)


def test_plan_mit_chat_text_geht_nie_an_den_bezahlten_weg(gespraech, monkeypatch):
    plan = {"art": "plan", "schritte": [{"werkzeug": "chat_anweisen", "args": {"thema": "alpha", "nachricht": "Farbe Lila."}}], "gelesen": ["chat alpha"],
            "chat": True, "meta": {}}
    monkeypatch.setattr(on, "fragen", lambda *a, **k: plan)
    assert "Lila" in gespraech.fragen("Gib allen offenen Projekten den nächsten Auftrag") and gespraech.ausstehend[0].aus_chat
    assert "Lila" not in json.dumps([[e["antwort"]] for e in gespraech.verlauf]) and all(e["nur_lokal"] for e in gespraech.verlauf)
    gesehen = []
    monkeypatch.setattr(orbi_brain, "aufrufen", lambda n, **k: gesehen.append(n) or {"text": "{}"})
    monkeypatch.setattr(on, "fragen", lambda *a, **k: (_ for _ in ()).throw(on.Gescheitert("Limit")))
    assert "verworfen" in gespraech.fragen("Schreib lieber Blau")
    assert gespraech.ausstehend is None and not gesehen


def test_gelesene_chats_bleiben_aus_dem_verlauf(gespraech, monkeypatch):
    monkeypatch.setattr(on, "fragen", lambda *a, **k: {"art": "antwort", "text": "Im Chat ging es um Farben.", "gelesen": ["chat alpha"], "chat": True, "meta": {}})
    assert "Farben" in gespraech.fragen("Worum ging es bei alpha genau?")
    from orbitdesk import orbi_sitzung
    assert not orbi_sitzung.nur_klaus(gespraech.laeufe[-1])      # #865: nachgesehen wird nie in Hermes-Chats
    assert gespraech.laeufe[-1].chat_inhalt and "Farben" not in str(list(gespraech.verlauf))
