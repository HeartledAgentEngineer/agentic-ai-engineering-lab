"""#96: Board-Daten vorhalten und im Hintergrund erneuern."""
from master_schalter import leitwarte_daten, mobile_server


class _Uhr:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class _Faden:
    """Startet sofort im selben Faden (deterministisch) und zählt Starts."""
    starts = 0

    def __init__(self, target, daemon):
        self.target = target

    def start(self):
        _Faden.starts += 1
        self.target()


def _vorhalter(werte, uhr, faden=_Faden):
    aufrufe = []

    def fn():
        aufrufe.append(1)
        wert = werte[min(len(aufrufe), len(werte)) - 1]
        if isinstance(wert, Exception):
            raise wert
        return wert
    return leitwarte_daten.Vorhalter(fn, max_alter_s=20, uhr=uhr, faden=faden), aufrufe


def test_erster_abruf_laedt_danach_sofort_aus_dem_vorrat():
    uhr = _Uhr()
    v, aufrufe = _vorhalter([{"n": 1}], uhr)
    assert v.holen() == {"n": 1, "stand_alter_s": 0.0}
    uhr.t += 5
    assert v.holen() == {"n": 1, "stand_alter_s": 5.0}
    assert len(aufrufe) == 1


def test_alter_stand_wird_geliefert_und_im_hintergrund_erneuert():
    uhr = _Uhr()
    gestartet = []

    class Merker:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            gestartet.append(self.target)
    v, aufrufe = _vorhalter([{"n": 1}, {"n": 2}], uhr, faden=Merker)
    v.holen()
    uhr.t += 30
    assert v.holen()["n"] == 1                 # sofort der alte Stand
    assert len(gestartet) == 1
    assert v.holen()["n"] == 1 and len(gestartet) == 1   # kein zweiter Lauf, solange einer läuft
    gestartet[0]()                              # Hintergrundlauf endet
    assert v.holen() == {"n": 2, "stand_alter_s": 0.0}
    assert len(aufrufe) == 2


def test_fehler_im_hintergrund_behaelt_den_alten_stand():
    uhr = _Uhr()
    v, aufrufe = _vorhalter([{"n": 1}, RuntimeError("gh weg"), {"n": 3}], uhr)
    v.holen()
    uhr.t += 30
    assert v.holen()["n"] == 1                 # Erneuerung scheitert, alter Stand bleibt
    uhr.t += 1
    assert v.holen()["n"] == 1                 # nächster Abruf stößt erneut an (liefert noch den alten Stand) …
    assert v.holen()["n"] == 3 and len(aufrufe) == 3   # … und danach den neuen


def test_vorwaermen_fuellt_den_vorrat():
    uhr = _Uhr()
    v, aufrufe = _vorhalter([{"n": 7}], uhr)
    v.vorwaermen()
    assert len(aufrufe) == 1 and v.holen()["n"] == 7 and len(aufrufe) == 1


def test_server_haelt_nur_das_echte_board_vor(tmp_path):
    eigen = mobile_server.server_erstellen("127.0.0.1", 0, token="t" * 40, entscheidungen_pfad=tmp_path / "e.jsonl",
                                           board_fn=lambda: {"x": 1}, zustellen_async=False)
    echt = mobile_server.server_erstellen("127.0.0.1", 0, token="t" * 40, entscheidungen_pfad=tmp_path / "e.jsonl",
                                          zustellen_async=False)
    try:
        assert eigen.board_vorhalter is None and eigen.board_fn() == {"x": 1}
        assert isinstance(echt.board_vorhalter, leitwarte_daten.Vorhalter)
        assert echt.board_fn == echt.board_vorhalter.holen
    finally:
        eigen.server_close()
        echt.server_close()
