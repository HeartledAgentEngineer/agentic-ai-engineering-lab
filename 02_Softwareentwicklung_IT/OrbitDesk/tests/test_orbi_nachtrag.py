"""#303: Nur der geprüfte Hauptchat eines aktiven Issues erhält den Nachtrag."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from master_schalter import chat_inspektor, chat_nachricht, issue_thema, zustand
from master_schalter import orbi_nachtrag as n


@pytest.fixture
def flug(monkeypatch):
    daten = dict(stand_alter_s=1, prs=[], worktrees=[], issues=[], aktivitaet=[])
    for thema, nr, h in [("alpha", 31, "Codex"), ("beta", 42, "Claude")]:
        daten["worktrees"].append(dict(name="wt-"+thema, projekt=thema, branch=f"fix/{thema}-{nr}"))
        daten["issues"].append(dict(nummer=nr, labels=["projekt:"+thema]))
        daten["aktivitaet"].append(dict(thema=thema, worktree="wt-"+thema, harness=h, art="testen"))
    daten["aktivitaet"].append(dict(thema="alpha", worktree="wt-alpha", harness="Claude", worker=True))
    ziel = dict(thema="alpha", issue=31, worktree="wt-alpha", branch="fix/alpha-31", harness="codex")
    chat = ["codex", "12345678-1234-1234-1234-123456789abc"]
    rollen = ["codex", "codex stand1"]
    sendungen = []
    def senden(h, sid, thema, text, **kw):
        sendungen.append((h, sid, thema, text))
        return SimpleNamespace(ok=True, status="eingereiht")
    monkeypatch.setattr(chat_nachricht, "senden", senden)
    monkeypatch.setattr(zustand, "thema_sperre", lambda thema: nullcontext(True))
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: False)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda: [("alpha", *chat), ("beta", "claude", "test-beta")])
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": True})
    monkeypatch.setattr(n, "_rolle", lambda t: tuple(rollen))
    return SimpleNamespace(daten=daten, stand=lambda: daten, ziel=ziel, chat=chat, rollen=rollen,
                           senden=sendungen, post=n.Nachtraege(), text="Bitte auch den Fehlerfall prüfen.")


def vorschau(f):
    return f.post.vorschau(f.stand, f.ziel, f.text)


def test_ziel_und_nur_ein_versand_auch_bei_doppelklick(flug):
    f = flug
    v = vorschau(f)
    assert not f.senden and f.chat[1] not in str(v)
    assert v["ziel"] == f.ziel
    def freigeben(_):
        try:
            return f.post.freigeben(f.stand, v["freigabe"], f.text)["status"]
        except n.Gesperrt:
            return "gesperrt"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(freigeben, range(2))) == ["gesperrt", "wartet"]
    assert len(f.senden) == 1
    assert f.senden[0][:3] == ("codex", f.chat[1], "alpha")
    assert "#31" in f.senden[0][3] and f.text in f.senden[0][3]


@pytest.mark.parametrize("wechsel", ["chat", "rolle", "marke", "branch", "mehrdeutig", "gesperrt",
                                    "inaktiv", "sensibel", "veraltet", "text", "abgelaufen", "issue"])
def test_aenderung_verwirft_freigabe(flug, wechsel, monkeypatch):
    f = flug
    v = vorschau(f)
    if wechsel == "chat":
        f.chat[1] = "23456789-1234-1234-1234-123456789abc"
    elif wechsel == "rolle":
        f.rollen[0] = "claude"
    elif wechsel == "marke":
        f.rollen[1] = "codex stand2"
    elif wechsel == "branch":
        f.daten["worktrees"][0]["branch"] = "fix/neu-31"
    elif wechsel == "mehrdeutig":
        f.daten["aktivitaet"].append(f.daten["aktivitaet"][0])
    elif wechsel == "gesperrt":
        monkeypatch.setattr(zustand, "thema_sperre", lambda t: nullcontext(False))
    elif wechsel == "inaktiv":
        monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": False})
    elif wechsel == "sensibel":
        monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: True)
    elif wechsel == "veraltet":
        f.daten["stand_alter_s"] = 61
    elif wechsel == "text":
        f.text += "!"
    elif wechsel == "abgelaufen":
        monkeypatch.setattr(n, "monotonic", lambda: 10**12)
    elif wechsel == "issue":
        f.daten["issues"].clear()
    with pytest.raises(n.Gesperrt):
        f.post.freigeben(f.stand, v["freigabe"], f.text)
    assert not f.senden


@pytest.mark.parametrize("daten", [dict(issue=42), dict(harness="claude"), dict(harness="hermes"),
                                   dict(branch="fix/alpha-42"), dict(sitzung_id="fremd")])
def test_browser_darf_kein_anderes_ziel_bestimmen(flug, daten):
    with pytest.raises(n.Gesperrt):
        flug.post.vorschau(flug.stand, dict(flug.ziel, **daten), flug.text)
    assert not flug.senden


def test_transportfehler_keine_zweite_sendung(flug, monkeypatch):
    def unklar(*args, **kwargs):
        raise TimeoutError("INTERN")
    monkeypatch.setattr(chat_nachricht, "senden", unklar)
    v = vorschau(flug)
    erg = flug.post.freigeben(flug.stand, v["freigabe"], flug.text)
    assert erg["status"] == "unklar" and "INTERN" not in str(erg)
    with pytest.raises(n.Gesperrt):
        flug.post.freigeben(flug.stand, v["freigabe"], flug.text)


@pytest.mark.parametrize(("h", "name"), [("claude", "Claude"), ("agy", "Antigravity"), ("codex", "Codex")])
def test_aktiver_hauptchat(flug, h, name):
    f = flug
    f.daten["aktivitaet"][0]["harness"] = name
    f.ziel["harness"] = f.chat[0] = f.rollen[0] = h
    f.rollen[1] = h + " stand1"
    v = vorschau(f)
    assert f.post.freigeben(f.stand, v["freigabe"], f.text)["status"] == "wartet"
    assert len(f.senden) == 1 and f.senden[0][:3] == (h, f.chat[1], "alpha")


def test_besitz_und_feste_rolle_muessen_zusammenpassen(tmp_path, monkeypatch):
    marke = tmp_path / "alpha.master"
    monkeypatch.setattr(n.modi, "_paar_pruefen", lambda *a, **k: (None, marke))
    monkeypatch.setattr(n.modi, "profil", lambda t: SimpleNamespace(master="codex"))
    for inhalt in ("", "claude stand1", "reserviert wechsel"):
        marke.write_text(inhalt, encoding="utf-8")
        with pytest.raises(n.Gesperrt):
            n._rolle("alpha")
    marke.write_text("codex stand2", encoding="utf-8")
    assert n._rolle("alpha") == ("codex", "codex stand2")


@pytest.mark.parametrize("zweites", ["alpha", "beta"])
def test_doppelte_chatbindung_sperrt(flug, monkeypatch, zweites):
    f = flug
    sid = "test-weiterer" if zweites == "alpha" else f.chat[1]
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda: [("alpha", *f.chat), (zweites, "codex", sid)])
    with pytest.raises(n.Gesperrt):
        vorschau(f)
    assert not f.senden
