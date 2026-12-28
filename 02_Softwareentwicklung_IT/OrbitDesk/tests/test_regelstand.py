"""#599: Der nächste Auftrag nennt geänderte Regeln, einmal je Chat und Stand. Eigenes Test-Repo, keine echten Chats."""
from __future__ import annotations

import json
import subprocess

import pytest

from orbitdesk import chat_nachricht as cn, leitwarte_daten, regelstand as rs, zusammenhang

ECHT = rs.aktuell      # die Testhilfe in conftest.py schaltet den Hinweis sonst ab
SID = "00000000-0000-4000-8000-0000000000a1"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    wurzel = tmp_path / "regel-repo"
    wurzel.mkdir()

    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false", *a], cwd=wurzel,
                              capture_output=True, text=True, check=True).stdout.strip()

    def regeln(text):
        (wurzel / "AGENTS.md").write_text(text, encoding="utf-8", newline="\n")
        git("add", "AGENTS.md")
        git("commit", "-q", "-m", "regeln")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("init", "-q")
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    (tmp_path / "daten").mkdir()
    monkeypatch.setattr(leitwarte_daten, "repo_wurzel", lambda: wurzel)
    monkeypatch.setattr(rs, "aktuell", ECHT)
    regeln("# R\n\n## Git\nalt\n\n## Sprache\ndeutsch\n")
    return regeln


def _agy(texte, status="ok"):
    return lambda _sid, text, **_k: texte.append(text) or status


def test_jeder_stand_kommt_genau_einmal_und_nennt_die_abschnitte(repo):
    texte = []
    for _ in range(2):
        assert cn.senden("agy", SID, "typefree", "Bau weiter.", agy_fn=_agy(texte)).ok
    assert texte[0].startswith("Bau weiter.\n\nRegelstand: AGENTS.md wurde zuletzt am ") and texte[1] == "Bau weiter."
    repo("# R\n\n## Git\nneu\n\n## Sprache\ndeutsch\n\n## Tests\n```\n## kein Abschnitt\n```\n")
    for _ in range(2):
        cn.senden("agy", SID, "typefree", "Und jetzt?", agy_fn=_agy(texte))
    assert "Betroffen: Git, Tests. Lies diese Abschnitte vor dem Weiterarbeiten neu: git show origin/main:AGENTS.md" in texte[2]
    assert texte[3] == "Und jetzt?"
    repo("# R\n\n## Git\nneu\n")
    cn.senden("agy", SID, "typefree", "Los.", agy_fn=_agy(texte))
    assert "Sprache (entfallen), Tests (entfallen)" in texte[4]
    assert SID not in rs._pfad().read_text(encoding="utf-8"), "keine Chat-Kennung in der Merkdatei"


@pytest.mark.parametrize("harness", ["agy", "claude", "codex", "hermes"])
def test_gleicher_weg_fuer_alle_programme(repo, harness, monkeypatch, tmp_path):
    texte = []
    monkeypatch.setattr(cn, "codex_rollout_pruefen", lambda *a, **k: False)
    monkeypatch.setattr(cn, "_hermes_letzte_id", lambda *a, **k: None)
    for _ in range(2):
        erg = cn.senden(harness, SID, "typefree", "Bau weiter.", agy_fn=_agy(texte), transport=lambda b, _t: texte.append(" ".join(b)) or 0)
        assert erg.ok
        if harness == "claude":
            texte.append(json.loads((cn._sitzung_ordner("claude", SID) / f"{erg.nachricht_id}.json").read_text(encoding="utf-8"))["nachricht"])
    assert "Regelstand:" in texte[0] and "Regelstand:" not in texte[1]


def test_gescheitert_oder_zurueckgezogen_zaehlt_nicht_als_mitgegeben(repo):
    texte = []
    assert not cn.senden("agy", SID, "typefree", "Eins", agy_fn=_agy(texte, "fehler")).ok
    cn.senden("agy", SID, "typefree", "Zwei", agy_fn=_agy(texte))
    assert all("Regelstand:" in t for t in texte)
    erst = cn.senden("claude", SID, "typefree", "Drei")
    assert cn.zurueckziehen(SID, erst.nachricht_id)
    zweit = cn.senden("claude", SID, "typefree", "Vier")
    assert "Regelstand:" in (cn._sitzung_ordner("claude", SID) / f"{zweit.nachricht_id}.json").read_text(encoding="utf-8")


def test_eigene_worte_und_befehle_bleiben_unveraendert(repo):
    texte = []
    cn.senden("agy", SID, "typefree", "Meine Worte", agy_fn=_agy(texte), regeln=False)
    cn.senden("agy", SID, "typefree", "/goal clear", agy_fn=_agy(texte))
    assert texte == ["Meine Worte", "/goal clear"]
    cn.senden("agy", SID, "typefree", "Auftrag", agy_fn=_agy(texte))
    assert "Regelstand:" in texte[2], "der Hinweis ist dadurch nicht verbraucht"


def test_ohne_lesbares_repo_oder_merkdatei_geht_der_auftrag_trotzdem(repo, monkeypatch):
    texte = []
    monkeypatch.setattr(rs, "_git", lambda *a: (_ for _ in ()).throw(subprocess.TimeoutExpired("git", 1)))
    assert cn.senden("agy", SID, "typefree", "Auftrag", agy_fn=_agy(texte)).ok and texte == ["Auftrag"]


def test_beschaedigte_oder_gesperrte_merkdatei_haelt_nichts_auf_und_verliert_nichts(repo, monkeypatch):
    texte, k = [], rs._schluessel("agy", SID)
    for inhalt in ({k: {"stand": None}}, {k: {"stand": 5, "offen": 3}}, {k: 1}, [1], "x"):
        rs._pfad().write_text(json.dumps(inhalt), encoding="utf-8")
        assert cn.senden("agy", SID, "typefree", "Auftrag", agy_fn=_agy(texte)).ok
    assert len(texte) == 5 and all(t.startswith("Auftrag") for t in texte)
    cn.senden("agy", SID, "typefree", "Auftrag", agy_fn=_agy(texte))
    assert texte.pop() == "Auftrag", "die Merkdatei heilt sich beim nächsten Versand selbst"
    rs._pfad().write_text(json.dumps({"alt": {"stand": "c" * 40}}), encoding="utf-8")
    with monkeypatch.context() as gesperrt:
        gesperrt.setattr(rs.signale, "erneut_bei_sperre", lambda tun: (_ for _ in ()).throw(PermissionError()))
        assert cn.senden("agy", SID, "typefree", "Auftrag", agy_fn=_agy(texte)).ok
        rs.merken("agy", SID, "d" * 40)
    assert rs._lesen() == {"alt": {"stand": "c" * 40}}, "ein Lesefehler darf die anderen Chats nicht vergessen"


def test_zurueckgezogen_nach_einem_zweiten_auftrag_nennt_beide_aenderungen(repo):
    a, b = "a" * 40, "b" * 40
    rs.merken("claude", SID, a)
    rs.merken("claude", SID, b, "msg-1")
    rs.merken("claude", SID, "c" * 40, "msg-2")
    rs.zurueck("claude", SID, "msg-1")
    assert rs._lesen()[rs._schluessel("claude", SID)]["stand"] == a
    rs.zurueck("claude", SID, "msg-2")
    assert rs._lesen()[rs._schluessel("claude", SID)]["stand"] == a, "der spätere hebt den Stand nicht wieder an"
    rs.merken("claude", SID, b, "msg-3")
    rs.merken("claude", SID, "c" * 40, "msg-4")
    rs.zurueck("claude", SID, "msg-4")
    assert rs._lesen()[rs._schluessel("claude", SID)]["stand"] == b
    rs.zurueck("claude", SID, "msg-3")
    assert rs._lesen()[rs._schluessel("claude", SID)]["stand"] == a, "auch in umgekehrter Reihenfolge"


def test_zurueckziehen_bei_gesperrter_merkdatei_wird_nachgeholt(repo, monkeypatch):
    erst = cn.senden("claude", SID, "typefree", "Eins")
    with monkeypatch.context() as gesperrt:
        gesperrt.setattr(rs.signale, "erneut_bei_sperre", lambda tun: (_ for _ in ()).throw(PermissionError()))
        rs.zurueck("claude", SID, erst.nachricht_id)
    assert rs._nachholen
    assert "Regelstand:" in rs.hinweis("claude", SID, rs.aktuell()) and not rs._nachholen


def test_viele_abschnitte_heissen_ganz_lesen_und_der_satz_gilt_nie_als_nutzerwort(repo, tmp_path):
    cn.senden("agy", SID, "typefree", "Eins", agy_fn=_agy([]))
    repo("".join(f"## A{i}\nneu\n" for i in range(9)))
    texte = []
    cn.senden("agy", SID, "typefree", "Bau den Export", agy_fn=_agy(texte))
    assert "Lies sie ganz vor dem Weiterarbeiten neu" in texte[0] and "A0" not in texte[0]
    datei = tmp_path / "agy.jsonl"
    datei.write_text(json.dumps({"type": "USER_INPUT", "content": texte[0]}) + "\n", encoding="utf-8")
    assert zusammenhang._beitraege("agy", datei)[0] == ["Bau den Export"]
    assert rs.ohne_hinweis("Regelstand: was heißt das?") == "Regelstand: was heißt das?"


def test_alter_stand_unauffindbar_und_grenze_der_merkdatei(repo, monkeypatch):
    rs.merken("agy", SID, "a" * 40)
    satz = rs.hinweis("agy", SID, rs.aktuell())
    assert satz.startswith("Regelstand: Die Regeln in AGENTS.md haben sich auf main geändert. Lies sie ganz") and "Betroffen" not in satz
    monkeypatch.setattr(rs, "HOECHSTENS", 3)
    for i in range(5):
        rs.merken("codex", f"s{i}", "b" * 40)
    assert len(rs._lesen()) == 3 and rs.hinweis("codex", "s4", "b" * 40) == ""
