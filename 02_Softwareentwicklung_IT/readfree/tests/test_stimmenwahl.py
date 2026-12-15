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
