"""#471: OrbitDesk sagt, wenn ein Update hängt und warum."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from orbitdesk import eigener_stand as es, leitwarte_steuerung as ls

T = 1_800_000_000.0


@pytest.fixture(autouse=True)
def leer(monkeypatch):
    monkeypatch.setattr(es, "_stand", {})


@pytest.fixture()
def repo(tmp_path):
    datei = tmp_path / es._DATEI
    datei.parent.mkdir(parents=True)
    datei.write_text('__version__ = "0.11.9"\n', encoding="utf-8")
    (tmp_path / ".git").mkdir()
    return tmp_path


def lies(repo, version, zeit=T):
    es.takt(repo, lambda: zeit, lambda *_: f'"""Paket"""\n__version__ = "{version}"\n')


def sperren(repo, alter):
    datei = es.sperrdatei(repo)
    datei.write_bytes(b"")
    os.utime(datei, (T - alter, T - alter))
    return datei


def nach_geduld(laufend, zeit=T):
    assert es.status(lambda: zeit, laufend) is None      # direkt nach einem Merge ist das normal
    return es.status(lambda: zeit + 601, laufend)


def test_alles_aktuell_sagt_nichts(repo):
    assert es.status(lambda: T, "0.11.9") is None      # noch nie gelesen
    lies(repo, "0.11.9")
    assert nach_geduld("0.11.9") is None


def test_fehlendes_abholen_wird_genannt(repo):
    lies(repo, "0.11.10")      # 10 ist mehr als 9, auch wenn der Text kleiner ist
    s = nach_geduld("0.11.9")
    assert s["lage"] == "pull" and "0.11.10" in s["text"] and "Abholen" in s["text"] and not s["sperre"]


def test_die_sperre_ist_der_grund(repo):
    lies(repo, "0.12.0")
    sperren(repo, 3 * 3600)
    s = nach_geduld("0.11.9")
    assert s["lage"] == "pull" and s["sperre"] and "seit 3 Stunden gesperrt" in s["text"] and "Abholen" not in s["text"]


def test_neustart_fehlt(repo):
    lies(repo, "0.11.9")
    s = nach_geduld("0.11.8")
    assert s["lage"] == "neustart" and "0.11.9 liegt bereit" in s["text"]


def test_ein_entwicklungsstand_vor_github_ist_kein_rueckstand(repo):
    lies(repo, "0.11.8")
    assert nach_geduld("0.12.0") is None


def test_alte_sperre_allein_meldet_sich_und_eine_frische_nicht(repo):
    lies(repo, "0.11.9")
    sperren(repo, 30)
    assert es.status(lambda: T, "0.11.9") is None
    sperren(repo, 1200)
    assert es.status(lambda: T, "0.11.9")["lage"] == "sperre"


def test_github_nicht_erreichbar_behauptet_nichts_veraltetes(repo):
    lies(repo, "0.12.0")
    with pytest.raises(OSError):
        es.takt(repo, lambda: T + 700, lambda *_: (_ for _ in ()).throw(OSError()))
    assert es.status(lambda: T + 4000, "0.11.9") is None


def test_github_wird_hoechstens_alle_zehn_minuten_gefragt(repo):
    rufe = []
    for zeit in (T, T + 30, T + 599, T + 601):
        es.takt(repo, lambda: zeit, lambda *a: rufe.append(a) or "")
    assert len(rufe) == 2


def test_beiseitelegen_nur_alt_und_ohne_laufendes_git(repo):
    ruhig, uhr = (lambda: False), (lambda: T)
    assert "keine Sperrdatei" in es.sperre_loesen(repo, uhr, ruhig)
    datei = sperren(repo, 60)
    assert "erst eine Minute alt" in es.sperre_loesen(repo, uhr, ruhig) and datei.exists()
    sperren(repo, 1200)
    assert "läuft ein Git-Befehl" in es.sperre_loesen(repo, uhr, lambda: True) and datei.exists()
    assert es.sperre_loesen(repo, uhr, ruhig) == ""
    assert not datei.exists() and [p.name for p in (repo / ".git").iterdir()] == [f"index.lock.beiseite-{int(T)}"]


def test_eine_neue_sperre_bleibt_liegen(repo):
    datei = sperren(repo, 1200)

    def git_kommt_dazwischen():
        datei.write_bytes(b"neu")
        return False
    assert "gerade geändert" in es.sperre_loesen(repo, lambda: T, git_kommt_dazwischen) and datei.read_bytes() == b"neu"


def test_nicht_feststellbar_gilt_als_laufend(monkeypatch):
    monkeypatch.setattr(es.hook_reste, "_api", lambda: None)
    monkeypatch.setattr(es.hook_reste, "_liste", lambda _k: {})
    assert es.git_laeuft()


def test_erst_die_frage_dann_die_tat(repo, monkeypatch):
    datei = es.sperrdatei(repo)
    datei.write_bytes(b"")
    os.utime(datei, (T, T))      # nach der echten Uhr längst alt oder in der Zukunft, deshalb unten fest
    monkeypatch.setattr(ls.leitwarte_daten, "repo_wurzel", lambda: repo)
    monkeypatch.setattr(ls.eigener_stand, "sperre_pruefen", lambda r: (datei.stat(), ""))
    geloest = []
    monkeypatch.setattr(ls.eigener_stand, "sperre_loesen", lambda r, **kw: geloest.append(r) or "")
    erst = ls.ausfuehren({"art": "git_sperre"}, lambda: SimpleNamespace())
    assert erst["wartet"] and "nicht gelöscht" in erst["frage"] and not geloest
    assert ls.ausfuehren({"art": "git_sperre", "bestaetigt": True, "wert": erst["beleg"]}, lambda: SimpleNamespace())["ok"] and geloest == [repo]
    monkeypatch.setattr(ls.eigener_stand, "sperre_pruefen", lambda r: (None, "Im Hauptordner liegt keine Sperrdatei."))
    with pytest.raises(ls.SteuerFehler, match="keine Sperrdatei"):
        ls.ausfuehren({"art": "git_sperre"}, lambda: SimpleNamespace())

def test_kein_ueberschreiben(repo):
    datei = sperren(repo, 1200)
    sicherung = datei.with_name(f"index.lock.beiseite-{int(T)}")
    sicherung.write_bytes(b"schon da")
    assert es.sperre_loesen(repo, lambda: T, lambda: False)
    assert sicherung.read_bytes() == b"schon da" and datei.exists()


def test_bestaetigung_nur_fuer_gezeigte_datei(repo, monkeypatch):
    datei = sperren(repo, 1200)
    monkeypatch.setattr(ls.leitwarte_daten, "repo_wurzel", lambda: repo)
    monkeypatch.setattr(es, "sperre_pruefen", lambda r, *args: (datei.stat(), ""))
    def senden(**daten):
        return ls.ausfuehren({"art": "git_sperre", **daten}, lambda: SimpleNamespace())
    erst = senden()
    datei.write_bytes(b"andere Sperre")
    with pytest.raises(ls.SteuerFehler, match="geändert"):
        senden(bestaetigt=True, wert=erst["beleg"])
    assert datei.read_bytes() == b"andere Sperre"


def test_bestaetigung_ohne_beleg(repo, monkeypatch):
    datei = sperren(repo, 1200)
    monkeypatch.setattr(ls.leitwarte_daten, "repo_wurzel", lambda: repo)
    monkeypatch.setattr(es, "sperre_pruefen", lambda r, *args: (datei.stat(), ""))
    with pytest.raises(ls.SteuerFehler, match="geändert"):
        ls.ausfuehren({"art": "git_sperre", "bestaetigt": True}, lambda: SimpleNamespace())
    assert datei.exists()

def test_letzter_abgleich_vor_dem_umbenennen(repo):
    datei = sperren(repo, 1200)
    vorher = es.sperrbeleg(datei.stat())
    datei.write_bytes(b"andere Sperre")
    os.utime(datei, (T - 1200, T - 1200))
    assert "geändert" in es.sperre_loesen(repo, lambda: T, lambda: False, beleg=vorher)
    assert datei.read_bytes() == b"andere Sperre"


def test_oberflaeche_sendet_beleg_nach_bestaetigung():
    from pathlib import Path
    from orbitdesk import leitwarte_ui
    code = Path(leitwarte_ui.__file__).read_text(encoding="utf-8")
    aktion = code.split("function steuerAktion(", 1)[1].split("function steuerLokal(", 1)[0]
    assert aktion.index("daten.wert = x.d.beleg") < aktion.index("daten.bestaetigt = true") < aktion.rindex("steuerPost(daten)")
