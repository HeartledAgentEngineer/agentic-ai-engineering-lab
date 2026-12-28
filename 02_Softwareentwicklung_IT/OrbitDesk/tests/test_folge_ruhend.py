"""#682 · Ruhende Projekte starten von allein. Keine echten Chats, Arbeitskopien oder GitHub-Zugriffe."""
import json

import pytest

from orbitdesk import folge_dienst as fd, folgestart as fs, issue_reihenfolge as ir, projekt_folge as pf, rechner

ZIEL = ("codex", "test-empfang")


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(fs.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(fd, "_ruhe_zuletzt", [0.0])
    from orbitdesk import geparkt
    monkeypatch.setattr(geparkt, "ohne_geparkte", lambda _t, issues: [i for i in issues if i["number"] != 99])
    for p in ("probe", "zwei"):
        pf.weiter_setzen(p, True)


def _issues(*paare):
    return json.dumps([dict(number=n, title=f"X v0.{n}: T", labels=[dict(name="projekt:" + p)], body="") for p, n in paare])


def _board(projekt, *nummern):
    return dict(worktrees=[dict(name="wt-" + projekt, branch="", projekt="")], aktivitaet=[],
                issues=[dict(nummer=n, titel="", labels=["projekt:" + projekt]) for n in nummern])


def test_nur_freigegebene_mit_offener_aufgabe_und_hoechstens_einmal(welt):
    uhr = iter([1.0, 2.0, 500.0, 500.0, 900.0, 900.0, 900.0]).__next__
    aufrufe = []

    def run(cmd, _ort):
        aufrufe.append(cmd)
        return antwort[0]

    antwort = [_issues(("probe", 3), ("zwei", 99), ("fremd", 5))]
    assert fd.ruhende(None, run, uhr) == ["probe"]      # zwei hat nur eine geparkte Aufgabe, fremd ist nicht freigegeben
    assert fd.ruhende(None, run, uhr) == [] and len(aufrufe) == 1      # nicht alle 30 Sekunden bei GitHub nachfragen
    assert fd.ruhende(None, run, uhr) == []      # schon vorgemerkt
    assert fs.status()["probe"]["pr"] is None and fs.status()["probe"]["auto"]
    antwort[0] = _issues(("fremd", 5))
    fd.ruhende(None, run, uhr)
    assert not fs.status(), "ohne offene Aufgabe verschwindet der Hinweis"


def test_es_startet_eines_zur_zeit_in_der_reihenfolge_der_warteschlange(welt):
    fs.ruhend_vormerken("probe")
    fs.ruhend_vormerken("zwei")
    pf.aendern({"folge": ["zwei", "probe"]})
    gesendet = []

    def stand(r):
        r["bindung"] = ZIEL
        return _board(r["projekt"], 3 if r["projekt"] == "probe" else 7)

    def senden(r, nr):
        gesendet.append((r["projekt"], nr))
        return "zugestellt"

    fs.takt(stand, senden)
    assert gesendet == [("zwei", 7)] and fs.status()["probe"]["text"] == "Gerade startet ein anderes Projekt"
    fs.takt(stand, senden)
    assert gesendet == [("zwei", 7)], "ein verschickter Auftrag geht nie doppelt hinaus"
    with fs._db() as db:
        db.execute("UPDATE folgestart SET phase='fertig' WHERE projekt='zwei'")
    fs.takt(stand, senden)
    assert gesendet == [("zwei", 7), ("probe", 3)]


def test_haengender_auftrag_blockiert_die_anderen_nicht_fuer_immer(welt):
    fs.ruhend_vormerken("zwei")
    fs.ruhend_vormerken("probe")
    with fs._db() as db:
        db.execute("UPDATE folgestart SET phase='versand',zeit='2026-01-01T00:00:00+00:00' WHERE projekt='zwei'")
        assert not fs._anderes_startet(db, "probe")
        db.execute("UPDATE folgestart SET zeit=? WHERE projekt='zwei'", (fs._jetzt_iso(),))
        assert fs._anderes_startet(db, "probe")


def test_frischer_merge_loest_den_ruheauftrag_ab(welt):
    fs.ruhend_vormerken("probe")
    assert fs.automatisch_vormerken("probe", 12, 1, "a" * 40)
    assert fs.status()["probe"]["pr"] == 12


def test_angenommener_startauftrag_wird_nicht_durch_einen_alten_merge_ersetzt(welt):
    """Codex: Sonst ginge dieselbe Aufgabe ein zweites Mal hinaus."""
    fs.ruhend_vormerken("probe")
    for phase in ("versand", "quittiert"):
        with fs._db() as db:
            db.execute("UPDATE folgestart SET phase=?,ziel=3", (phase,))
        assert not fs.automatisch_vormerken("probe", 12, 1, "a" * 40)
    assert fs.automatisch_vormerken("probe", 13, 3, "a" * 40), "ist genau diese Aufgabe gemergt, geht es weiter"


def test_ueberholter_startauftrag_weicht_nur_einem_neueren_merge(welt):
    """Codex, Runde 2: Ein alter, erst jetzt entdeckter Merge hätte dieselbe Aufgabe erneut verschickt."""
    fs.ruhend_vormerken("probe")
    with fs._db() as db:
        db.execute("UPDATE folgestart SET phase='versand',ziel=3,text='Überholt · anderes Issue im Arbeitsordner',zeit='2026-12-28T12:00:00+00:00'")
    assert not fs.automatisch_vormerken("probe", 12, 1, "a" * 40, "2026-12-28T11:59:00Z")
    assert not fs.automatisch_vormerken("probe", 12, 1, "a" * 40)
    assert fs.automatisch_vormerken("probe", 12, 1, "a" * 40, "2026-12-28T12:30:00Z")


def test_ausschalten_gilt_auch_fuer_den_weg_nach_einem_merge(welt):
    pf.weiter_setzen("probe", False)
    assert not fs.automatisch_vormerken("probe", 12, 1, "a" * 40, "2026-12-28T12:30:00Z") and not fs.status()


def test_ausschalten_waehrend_der_abfrage_verhindert_den_start(welt):
    """Codex: Der Schalter wurde vor der GitHub-Abfrage gelesen, danach nicht mehr."""
    def run(_cmd, _ort):
        pf.weiter_setzen("probe", False)
        return _issues(("probe", 3))

    assert fd.ruhende(None, run, lambda: 1.0) == [] and not fs.status()
    pf.weiter_setzen("probe", True)
    fs.ruhend_vormerken("probe")
    with fs._db() as db:
        db.execute("DELETE FROM projektweiter WHERE projekt='probe'")
    gesendet = []
    fs.takt(lambda r: r.update(bindung=ZIEL) or _board("probe", 3), lambda r, nr: gesendet.append(nr))
    assert not gesendet and "nicht freigegeben" in fs.status()["probe"]["text"]


def test_sensible_projekte_nie(welt):
    with pytest.raises(ValueError):
        fs.ruhend_vormerken("geheim")


@pytest.mark.parametrize("frei, wartet", [(0.3, True), (5.0, False), (None, False)])
def test_knapper_speicher_haelt_nur_ruhende_auf(welt, monkeypatch, frei, wartet):
    monkeypatch.setattr(rechner, "speicher_frei_gb", lambda: frei)
    monkeypatch.setattr(fd, "_bindung", lambda *_a, **_k: (_ for _ in ()).throw(fs.Warten("weiter geprüft")))
    r = dict(projekt="probe", pr=fs.RUHE_AB, phase="offen", erlaubt=fs.ALLE)
    with pytest.raises(fs.Warten, match="Arbeitsspeicher zu knapp" if wartet else "weiter geprüft"):
        fd._stand(None, r)
    with pytest.raises(fs.Warten, match="weiter geprüft"):
        fd._stand(None, {**r, "pr": 8})


@pytest.mark.parametrize("branch, kopf, fremd, ok", [
    ("", "b", False, True), ("fix/probe-1", "a", False, True), ("fix/probe-1", "b", False, False), ("fix/probe-1", "a", True, False)])
def test_alter_zweig_nur_mit_beleg_fuer_genau_diesen_stand(branch, kopf, fremd, ok):
    """Ein frisch angelegter Zweig ohne eigenen Commit liegt auch auf main. Ohne Pull Request bleibt er unberührt."""
    def run(cmd, _ort):
        if cmd[0] == "gh":
            return json.dumps([dict(headRefOid="a", isCrossRepository=fremd)])
        return branch if "--show-current" in cmd else kopf

    if ok:
        assert fd._fertiger_zweig(None, None, run) == ((branch, kopf) if branch else ("", ""))
    else:
        with pytest.raises(fs.Warten, match="anders belegt"):
            fd._fertiger_zweig(None, None, run)


def test_auftrag_nennt_keine_erfundene_pr_nummer(welt, monkeypatch, tmp_path):
    texte = []
    monkeypatch.setattr(fd, "_vor_dem_senden", lambda *_a: (ZIEL, tmp_path / "wt-probe"))
    monkeypatch.setattr(fd, "_chat", lambda t: t)
    monkeypatch.setattr(fd.chat_nachricht, "senden", lambda *a, **_k: texte.append(a[3]) or type("V", (), dict(ok=True, status="zugestellt"))())
    fd._senden(None, dict(projekt="probe", pr=fs.RUHE_AB, bindung=ZIEL), 3)
    assert "PR #" not in texte[0] and "ruht gerade" in texte[0] and f"quittieren probe {fs.RUHE_AB} 3" in texte[0]


def test_speicherabfrage_liefert_zahl_oder_nichts():
    frei = rechner.speicher_frei_gb()
    assert frei is None or 0 <= frei < 4096
