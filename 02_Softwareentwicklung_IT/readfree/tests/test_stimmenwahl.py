"""Stimmenwahl im Tray: Klaus ist Standard, die Wahl gilt bis zum Neustart."""
import types

import pytest

import ausgabe
import readfree as mv


class Bauer:
    def __init__(self, fehler=None):
        self.namen = []
        self.fehler = fehler

    def __call__(self, name):
        self.namen.append(name)
        if self.fehler:
            raise self.fehler
        return types.SimpleNamespace(name=name, dateiendung='mp3')


def test_neue_wahl_beginnt_immer_mit_klaus():
    assert mv.TtsWahl(Bauer()).stimme == 'klaus'


def test_tts_wird_einmal_gebaut_und_wiederverwendet():
    bauer = Bauer()
    wahl = mv.TtsWahl(bauer)
    assert wahl.holen() is wahl.holen()
    assert bauer.namen == ['klaus']


def test_wechsel_baut_das_tts_fuer_die_neue_stimme():
    bauer = Bauer()
    wahl = mv.TtsWahl(bauer)
    wahl.holen()
    wahl.waehlen('sadaltager')
    assert wahl.holen().name == 'sadaltager'
    assert bauer.namen == ['klaus', 'sadaltager']


def test_unbekannte_stimme_faellt_auf_klaus():
    wahl = mv.TtsWahl(Bauer())
    wahl.waehlen('erinome')
    wahl.waehlen('quatsch')
    assert wahl.stimme == 'klaus'


def test_wechsel_meldet_sich_nur_bei_echter_aenderung():
    gemeldet = []
    wahl = mv.TtsWahl(Bauer(), bei_wechsel=gemeldet.append)
    wahl.waehlen('klaus')
    wahl.waehlen('erinome')
    wahl.waehlen('erinome')
    assert gemeldet == ['erinome']


def test_fehlgeschlagener_bau_wird_nicht_gemerkt():
    bauer = Bauer(fehler=ausgabe.TtsFehler('Client fehlt'))
    wahl = mv.TtsWahl(bauer)
    for _ in range(2):
        with pytest.raises(ausgabe.TtsFehler):
            wahl.holen()
    assert bauer.namen == ['klaus', 'klaus']


def test_google_stimmen_tragen_den_hinweis_im_menue():
    assert mv.menue_text('klaus') == 'Klaus (Standard)'
    for name in ('sadaltager', 'erinome'):
        assert mv.menue_text(name).endswith('(Google, nichts Persönliches)')


def test_tooltip_nennt_die_aktive_stimme():
    assert mv.tooltip('klaus') == 'readFREE: Klaus liest vor'
    assert mv.tooltip('erinome') == 'readFREE: Erinome liest vor (Google)'


def test_tray_untermenue_stimme_waehlt_per_klick(monkeypatch):
    pystray = pytest.importorskip('pystray')
    erstellt = {}

    class FakeIcon:
        def __init__(self, name, bild, titel, menue):
            erstellt.update(titel=titel, menue=menue)

        def run_detached(self):
            pass

    monkeypatch.setattr(pystray, 'Icon', FakeIcon)
    wahl = mv.TtsWahl(Bauer())
    vorleser = types.SimpleNamespace(laeuft=False, stoppen=lambda: None)
    mv.tray_starten(vorleser, lambda: None, wahl)

    assert erstellt['titel'] == 'readFREE: Klaus liest vor'
    stimme = next(e for e in erstellt['menue'].items if e.text == 'Stimme')
    eintraege = list(stimme.submenu.items)
    assert [e.text for e in eintraege] == ['Klaus (Standard)', 'Sadaltager (Google, nichts Persönliches)',
                                          'Erinome (Google, nichts Persönliches)']
    assert all(e.radio for e in eintraege)
    assert [e.checked for e in eintraege] == [True, False, False]
    eintraege[2](None)
    assert wahl.stimme == 'erinome'
    assert [e.checked for e in eintraege] == [False, False, True]


class FakeSignal:
    def belegen(self):
        return 'handle'

    def freigeben(self, handle):
        pass

    def stopp_gesetzt(self):
        return False


def test_sitzung_uebernimmt_die_dateiendung_der_stimme(tmp_path):
    tts = types.SimpleNamespace(erzeuge=lambda block: b'', dateiendung='wav')
    fabrik = mv.baue_sitzung_fabrik(lambda: tts, FakeSignal(), tmp_path)
    assert fabrik(['eins'], lambda *a: None).endung == 'wav'


def test_aufraeumen_loescht_auch_wav_bloecke_bei_stopp(tmp_path):
    tts = types.SimpleNamespace(erzeuge=lambda block: b'RIFF', dateiendung='wav')
    fabrik = mv.baue_sitzung_fabrik(lambda: tts, FakeSignal(), tmp_path)
    sitzung = fabrik(['eins', 'zwei'], lambda *a: None)
    block = tmp_path / f'{sitzung._kennung}_0002.wav'
    block.write_bytes(b'RIFF')
    sitzung._aufraeumen()
    assert not block.exists()


def test_stimmenwechsel_greift_ab_naechstem_ungepufferten_absatz_ohne_doppelte_erzeugung(tmp_path):
    import threading
    import kern

    erzeugt = []
    block_gespielt = []
    weiter_block0 = threading.Event()
    gepuffert = threading.Event()

    class WahlBauer:
        def __call__(self, name):
            endung = 'mp3' if name == 'klaus' else 'wav'

            def erzeuge(block):
                erzeugt.append((name, block))
                if len(erzeugt) == 2:
                    gepuffert.set()
                return f'{name}:{block}'.encode('utf-8')

            return types.SimpleNamespace(name=name, erzeuge=erzeuge, dateiendung=endung)

    wahl = mv.TtsWahl(WahlBauer())

    class FakeSpieler:
        def oeffnen(self, pfad):
            self._pfad = pfad
            block_gespielt.append(pfad.name)

        def spielen(self):
            pass

        def laeuft(self):
            if len(block_gespielt) == 1:
                return not weiter_block0.is_set()
            return False

        def stoppen(self):
            pass

        def schliessen(self):
            pass

    def tts_fuer_absatz():
        aktuell = wahl.holen()
        return aktuell.erzeuge, aktuell.dateiendung

    bloecke = ['Absatz eins.', 'Absatz zwei.', 'Absatz drei.', 'Absatz vier.']
    absaetze = [0, 1, 2, 3]
    sitzung = kern.Sitzung(
        bloecke,
        wahl.holen().erzeuge,
        FakeSpieler,
        tmp_path,
        vorlauf=1,
        takt=0.01,
        endung=wahl.holen().dateiendung,
        absaetze=absaetze,
        tts_quelle=tts_fuer_absatz,
    )
    sitzung.starten()
    assert gepuffert.wait(2.0)
    # Blöcke 0 und 1 (Absatz 0 und 1) sind bereits mit Klaus gepuffert.
    # Jetzt wechseln wir auf Erinome: kein Block darf doppelt erzeugt werden,
    # und Absatz 2 & 3 kommen dann mit Erinome (.wav).
    wahl.waehlen('erinome')
    weiter_block0.set()
    assert sitzung.warten(5.0)

    assert erzeugt == [
        ('klaus', 'Absatz eins.'),
        ('klaus', 'Absatz zwei.'),
        ('erinome', 'Absatz drei.'),
        ('erinome', 'Absatz vier.'),
    ]
    assert [name.rsplit('.', 1)[1] for name in block_gespielt] == ['mp3', 'mp3', 'wav', 'wav']
    # Nach Sitzungsende müssen sowohl .mp3 als auch .wav aufgeräumt sein.
    assert list(tmp_path.glob(f'{sitzung._kennung}_*.*')) == []


def test_stimmenwechsel_trennt_keinen_laufenden_mehrblock_absatz(tmp_path):
    import threading
    import kern

    erzeugt = []
    block0_fertig = threading.Event()
    freigabe_block1 = threading.Event()

    class WahlBauer:
        def __call__(self, name):
            endung = 'mp3' if name == 'klaus' else 'wav'

            def erzeuge(block):
                erzeugt.append((name, block))
                if block == 'Absatz eins Teil eins.':
                    block0_fertig.set()
                    freigabe_block1.wait(2.0)
                return b'audio'

            return types.SimpleNamespace(name=name, erzeuge=erzeuge, dateiendung=endung)

    wahl = mv.TtsWahl(WahlBauer())

    class SofortSpieler:
        def oeffnen(self, pfad):
            pass

        def spielen(self):
            pass

        def laeuft(self):
            return False

        def stoppen(self):
            pass

        def schliessen(self):
            pass

    def tts_fuer_absatz():
        aktuell = wahl.holen()
        return aktuell.erzeuge, aktuell.dateiendung

    sitzung = kern.Sitzung(
        ['Absatz eins Teil eins.', 'Absatz eins Teil zwei.', 'Absatz zwei.'],
        wahl.holen().erzeuge,
        SofortSpieler,
        tmp_path,
        vorlauf=2,
        takt=0.01,
        endung=wahl.holen().dateiendung,
        absaetze=[0, 0, 1],
        tts_quelle=tts_fuer_absatz,
    )
    sitzung.starten()
    assert block0_fertig.wait(2.0)
    wahl.waehlen('sadaltager')
    freigabe_block1.set()
    assert sitzung.warten(5.0)

    # Absatz 0 bleibt durchgehend bei Klaus, erst Absatz 1 wechselt zu Sadaltager.
    assert erzeugt == [
        ('klaus', 'Absatz eins Teil eins.'),
        ('klaus', 'Absatz eins Teil zwei.'),
        ('sadaltager', 'Absatz zwei.'),
    ]


def test_anzeige_stimmen_dropdown_ersetzt_liest_text_und_synchronisiert():
    import fenster

    gewaehlt = []
    optionen = [(name, s.anzeige, mv.menue_text(name)) for name, s in ausgabe.STIMMEN.items()]
    anzeige = fenster.Anzeige(
        lambda: None,
        lambda: None,
        stimmen=optionen,
        bei_stimme=gewaehlt.append,
    )

    class FakeWidget:
        def __init__(self):
            self.cfg = {}

        def configure(self, **kw):
            self.cfg.update(kw)

    anzeige._knopf_stimme = FakeWidget()
    anzeige._status = FakeWidget()
    anzeige._knopf_pause = FakeWidget()
    anzeige._knoepfe_alle = ()
    anzeige._knoepfe = lambda _s: None
    anzeige._textfeld = lambda _s: None
    anzeige._hinweis_abbrechen = lambda: None
    anzeige._zeigen = lambda _r: None

    anzeige._start(None)
    assert anzeige._status_text == 'Setzt an …'
    assert 'liest' not in anzeige._status_text

    anzeige._text_setzen(['Eins.', 'Zwei.'], [0, 1])
    anzeige._fortschritt(1, 2)
    assert anzeige._status_text == 'Absatz 1 von 2'
    assert 'Klaus liest' not in anzeige._status_text

    anzeige._pause(True)
    assert anzeige._status_text == 'Pausiert · Absatz 1 von 2'
    anzeige._pause(False)
    assert anzeige._status_text == 'Absatz 1 von 2'

    anzeige._stimme_waehlen('erinome', 'Erinome')
    assert gewaehlt == ['erinome']
    assert anzeige.sprecher == 'Erinome'
    assert anzeige._stimme_kennung == 'erinome'
    assert anzeige._knopf_stimme.cfg['text'] == 'Erinome ▾'

    # Synchronisation bei Wechsel über das Tray-Menü
    anzeige._stimme_setzen('Sadaltager', 'sadaltager')
    assert anzeige.sprecher == 'Sadaltager'
    assert anzeige._stimme_kennung == 'sadaltager'
    assert anzeige._knopf_stimme.cfg['text'] == 'Sadaltager ▾'
