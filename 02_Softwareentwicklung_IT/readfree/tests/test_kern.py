"""Stückeln, Umschalten und Vorlauf. Alle Texte sind erfunden."""
import logging
import threading
import time

import pytest

import kern
from kern import Aktion, entscheide, stueckeln, stueckeln_absaetze, wort_bereich


# ── Stückeln ─────────────────────────────────────────────────────────────────

def test_erster_block_ist_kurz_und_folgende_bleiben_unter_der_grenze():
    text = ' '.join(f'Das ist der erfundene Satz Nummer {i} für den Test.' for i in range(40))
    bloecke = stueckeln(text)
    assert len(bloecke[0]) <= 150
    assert all(len(b) <= 280 for b in bloecke)
    assert ' '.join(bloecke) == text


def test_abkuerzungen_teilen_keinen_satz():
    text = 'Wir nehmen z. B. einen Apfel. Dann folgt der zweite Satz.'
    assert stueckeln(text, erst_max=30, folge_max=40)[0].startswith('Wir nehmen z. B. einen Apfel.')


def test_langer_satz_ohne_satzzeichen_wird_an_wortgrenzen_geteilt():
    text = ' '.join(['Wort'] * 300)
    bloecke = stueckeln(text)
    assert all(len(b) <= 280 for b in bloecke)
    assert ' '.join(bloecke) == text


def test_ueberlanges_einzelwort_wird_hart_geteilt():
    bloecke = stueckeln('x' * 700)
    assert all(len(b) <= 280 for b in bloecke)
    assert ''.join(bloecke) == 'x' * 700


@pytest.mark.parametrize('leer', ['', '   ', '\n\n'])
def test_leerer_text_ergibt_keine_bloecke(leer):
    assert stueckeln(leer) == []


# ── Entscheidung beim Tastendruck ────────────────────────────────────────────

@pytest.mark.parametrize('laeuft, aktuell, auswahl, erwartet', [
    (False, '', 'Neuer Text', Aktion.STARTEN),
    (False, '', '', Aktion.HINWEIS),
    (False, '', '   ', Aktion.HINWEIS),
    (True, 'Alter Text', '', Aktion.STOPPEN),
    (True, 'Alter Text', 'Alter Text', Aktion.STOPPEN),
    (True, 'Alter  Text\n', 'Alter Text', Aktion.STOPPEN),
    (True, 'Alter Text', 'Anderer Text', Aktion.ERSETZEN),
])
def test_entscheide(laeuft, aktuell, auswahl, erwartet):
    assert entscheide(laeuft, aktuell, auswahl) is erwartet


# ── Sitzung ──────────────────────────────────────────────────────────────────

class FakeSpieler:
    """Spielt, bis `freigabe` gesetzt ist, oder sofort durch."""

    def __init__(self, protokoll, freigabe=None):
        self.protokoll = protokoll
        self.freigabe = freigabe
        self.aktuell = None

    def oeffnen(self, pfad):
        self.aktuell = pfad

    def spielen(self):
        self.protokoll.append(('spielen', self.aktuell.read_bytes()))

    def laeuft(self):
        return bool(self.freigabe) and not self.freigabe.is_set()

    def pausieren(self):
        self.protokoll.append(('pause', None))

    def fortsetzen(self):
        self.protokoll.append(('weiter', None))

    def stoppen(self):
        self.protokoll.append(('stopp', None))

    def schliessen(self):
        self.protokoll.append(('zu', None))


def baue(tmp_path, bloecke, erzeuge=None, freigabe=None, **weiter):
    protokoll, meldungen, erzeugt = [], [], []

    def standard(block):
        erzeugt.append(block)
        return block.encode()

    sitzung = kern.Sitzung(
        bloecke, erzeuge or standard, lambda: FakeSpieler(protokoll, freigabe), tmp_path,
        lambda art, nr, gesamt: meldungen.append((art, nr, gesamt)), takt=0.005, **weiter)
    return sitzung, protokoll, meldungen, erzeugt


def warte_bis(bedingung, frist=3.0):
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.005)
    return False


def test_bloecke_laufen_in_reihenfolge_und_dateien_verschwinden(tmp_path):
    sitzung, protokoll, meldungen, _ = baue(tmp_path, ['eins', 'zwei', 'drei'])
    sitzung.starten()
    assert sitzung.warten(3)
    assert [d for a, d in protokoll if a == 'spielen'] == [b'eins', b'zwei', b'drei']
    assert meldungen[-1] == ('ende', 0, 3)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('weiter, erwartet', [({}, '.mp3'), ({'endung': 'wav'}, '.wav')])
def test_endung_bestimmt_den_dateinamen(tmp_path, weiter, erwartet):
    endungen = []

    class Merker(FakeSpieler):
        def oeffnen(self, pfad):
            endungen.append(pfad.suffix)
            super().oeffnen(pfad)

    sitzung = kern.Sitzung(['eins', 'zwei'], str.encode, lambda: Merker([]), tmp_path, takt=0.005, **weiter)
    sitzung.starten()
    assert sitzung.warten(3)
    assert endungen == [erwartet, erwartet]
    assert sitzung.endung == erwartet[1:]


def test_vorlauf_holt_hoechstens_zwei_bloecke_voraus(tmp_path):
    freigabe = threading.Event()
    sitzung, _, _, erzeugt = baue(tmp_path, [f'b{i}' for i in range(10)], freigabe=freigabe)
    sitzung.starten()
    assert warte_bis(lambda: len(erzeugt) == 3)
    time.sleep(0.05)
    assert len(erzeugt) == 3   # einer spielt, zwei warten
    sitzung.stoppen()
    assert sitzung.warten(3)


def test_stopp_fordert_nichts_mehr_an_und_raeumt_auf(tmp_path):
    freigabe = threading.Event()
    sitzung, protokoll, meldungen, erzeugt = baue(tmp_path, [f'b{i}' for i in range(10)], freigabe=freigabe)
    sitzung.starten()
    assert warte_bis(lambda: len(erzeugt) == 3)
    sitzung.stoppen()
    assert sitzung.warten(3)
    assert len(erzeugt) == 3
    assert ('stopp', None) in protokoll and ('zu', None) in protokoll
    assert meldungen[-1][0] == 'gestoppt'
    assert warte_bis(lambda: list(tmp_path.iterdir()) == [])


def test_pause_und_weiter_erreichen_den_spieler(tmp_path):
    freigabe = threading.Event()
    sitzung, protokoll, _, _ = baue(tmp_path, ['eins'], freigabe=freigabe)
    sitzung.starten()
    assert warte_bis(lambda: any(a == 'spielen' for a, _ in protokoll))
    sitzung.pause_umschalten()
    assert warte_bis(lambda: ('pause', None) in protokoll)
    assert sitzung.pausiert
    sitzung.pause_umschalten()
    assert warte_bis(lambda: ('weiter', None) in protokoll)
    freigabe.set()
    assert sitzung.warten(3)


def test_fehler_beim_erzeugen_beendet_mit_fehlermeldung(tmp_path):
    def kaputt(block):
        raise RuntimeError('netz')

    sitzung, _, meldungen, _ = baue(tmp_path, ['eins'], erzeuge=kaputt)
    sitzung.starten()
    assert sitzung.warten(3)
    assert meldungen[-1][0] == 'fehler'


def test_stopp_von_aussen_beendet_die_ausgabe(tmp_path):
    freigabe = threading.Event()
    signal = threading.Event()
    sitzung, _, meldungen, _ = baue(tmp_path, ['eins'], freigabe=freigabe, von_aussen_gestoppt=signal.is_set)
    sitzung.starten()
    signal.set()
    assert sitzung.warten(3)
    assert meldungen[-1][0] == 'gestoppt'


# ── Vorleser: Umschalten über den Tastendruck ────────────────────────────────

class FakeAnzeige:
    def __init__(self):
        self.ereignisse = []

    def start(self, rechteck):
        self.ereignisse.append(('start', rechteck))

    def text_setzen(self, bloecke, absaetze):
        self.start_daten = (bloecke, absaetze)

    def position(self, nr, anteil):
        self.ereignisse.append(('position', nr, anteil))

    def textfeld_zeigen(self):
        self.ereignisse.append(('textfeld',))

    def fortschritt(self, nr, gesamt):
        self.ereignisse.append(('block', nr, gesamt))

    def pause(self, pausiert):
        self.ereignisse.append(('pause', pausiert))

    def verbergen(self):
        self.ereignisse.append(('weg',))

    def hinweis(self, text, rechteck=None):
        self.ereignisse.append(('hinweis', text))


class FakeSitzung:
    def __init__(self, bloecke):
        self.bloecke = bloecke
        self.absaetze = None
        self.spruenge = []
        self.laeuft = False
        self.gestoppt = False
        self.pausen = 0
        self.pausiert = False

    def starten(self):
        self.laeuft = True

    def stoppen(self):
        self.gestoppt = True
        self.laeuft = False

    def pause_umschalten(self):
        self.pausen += 1
        self.pausiert = not self.pausiert

    def springen(self, richtung):
        self.spruenge.append(richtung)
        return True

    def warten(self, frist=None):
        return True


def vorleser(auswahlen):
    sitzungen = []
    anzeige = FakeAnzeige()
    folge = iter(auswahlen)

    def fabrik(bloecke, melde):
        sitzung = FakeSitzung(bloecke)
        sitzung.melde = melde
        sitzungen.append(sitzung)
        return sitzung

    v = kern.Vorleser(lambda: next(folge), lambda t: t, fabrik, anzeige)
    return v, sitzungen, anzeige


def test_erster_druck_startet():
    v, sitzungen, anzeige = vorleser([kern.Auswahl('Ein erfundener Satz.', rechteck=(1, 2, 3, 4))])
    v.tastendruck()
    assert sitzungen[0].laeuft and sitzungen[0].bloecke == ['Ein erfundener Satz.']
    assert ('start', (1, 2, 3, 4)) in anzeige.ereignisse


def test_zweiter_druck_mit_gleicher_markierung_stoppt():
    v, sitzungen, anzeige = vorleser([kern.Auswahl('Gleicher Satz.'), kern.Auswahl('Gleicher Satz.')])
    v.tastendruck()
    v.tastendruck()
    assert sitzungen[0].gestoppt and len(sitzungen) == 1
    assert ('weg',) in anzeige.ereignisse


def test_zweiter_druck_ohne_markierung_stoppt():
    v, sitzungen, _ = vorleser([kern.Auswahl('Ein Satz.'), kern.Auswahl('', grund='keine')])
    v.tastendruck()
    v.tastendruck()
    assert sitzungen[0].gestoppt and len(sitzungen) == 1


def test_andere_markierung_ersetzt():
    v, sitzungen, _ = vorleser([kern.Auswahl('Erster Satz.'), kern.Auswahl('Zweiter Satz.')])
    v.tastendruck()
    v.tastendruck()
    assert sitzungen[0].gestoppt and sitzungen[1].laeuft
    assert sitzungen[1].bloecke == ['Zweiter Satz.']


def test_ausgabe_verstummt_schon_waehrend_der_erfassung():
    beim_erfassen = []
    v, sitzungen, _ = vorleser([])

    def erfasse():
        if sitzungen:
            beim_erfassen.append(sitzungen[0].pausiert)
            return kern.Auswahl('')
        return kern.Auswahl('Ein Satz.')

    v._erfasse = erfasse
    v.tastendruck()
    v.tastendruck()
    assert beim_erfassen == [True]


@pytest.mark.parametrize('grund, teil', [('passwort', 'Passwort'), ('keine', 'Markierung'), ('sicherung', 'Zwischenablage')])
def test_ohne_text_kommt_ein_hinweis_und_nichts_wird_gesendet(grund, teil):
    v, sitzungen, anzeige = vorleser([kern.Auswahl('', grund=grund)])
    v.tastendruck()
    assert sitzungen == []
    hinweise = [e[1] for e in anzeige.ereignisse if e[0] == 'hinweis']
    assert hinweise and teil in hinweise[0]


def test_fehler_beim_erfassen_laesst_keine_stumme_ausgabe_zurueck():
    v, sitzungen, anzeige = vorleser([])

    def erfasse():
        if sitzungen:
            raise OSError('kaputt')
        return kern.Auswahl('Ein Satz.')

    v._erfasse = erfasse
    v.tastendruck()
    v.tastendruck()
    assert sitzungen[0].gestoppt
    assert anzeige.ereignisse[-1][0] == 'hinweis'


def test_veraltete_sitzung_verbirgt_die_anzeige_nicht():
    v, sitzungen, anzeige = vorleser([kern.Auswahl('Erster Satz.'), kern.Auswahl('Zweiter Satz.')])
    v.tastendruck()
    v.tastendruck()
    anzeige.ereignisse.clear()
    sitzungen[0].melde('gestoppt', 0, 1)
    assert anzeige.ereignisse == []


def test_ende_verbirgt_die_anzeige():
    v, sitzungen, anzeige = vorleser([kern.Auswahl('Ein Satz.')])
    v.tastendruck()
    sitzungen[0].melde('ende', 0, 1)
    assert anzeige.ereignisse[-1] == ('weg',)


def test_logs_enthalten_keinen_markierten_text(caplog):
    geheim = 'Streng erfundener Inhalt XYZ'
    v, _, _ = vorleser([kern.Auswahl(geheim)])
    with caplog.at_level(logging.DEBUG):
        v.tastendruck()
    assert caplog.records
    assert geheim not in caplog.text


# ── Absätze: Blockbildung ────────────────────────────────────────────────────

def test_bloecke_tragen_absatznummern_und_reichen_nie_ueber_eine_grenze():
    text = 'Eins. Zwei.\nDrei.\n\nVier. Fünf.'
    bloecke = stueckeln_absaetze(text)
    assert [(b.text, b.absatz) for b in bloecke] == [('Eins. Zwei.', 0), ('Drei.', 1), ('Vier. Fünf.', 2)]


def test_langer_absatz_wird_geteilt_und_behaelt_seine_nummer():
    satz = 'Dies ist ein Satz mit einigen Wörtern. '
    bloecke = stueckeln_absaetze(satz * 20 + '\nKurz.')
    assert len(bloecke) > 2
    assert {b.absatz for b in bloecke[:-1]} == {0}
    assert bloecke[-1] == ('Kurz.', 1)
    assert len(bloecke[0].text) <= kern.ERST_MAX
    assert all(len(b.text) <= kern.FOLGE_MAX for b in bloecke)


@pytest.mark.parametrize('text', ['Ein Satz. Noch einer.', 'x' * 700, 'Abs. z. B. so. Dann mehr, ' * 30])
def test_ein_absatz_ergibt_dieselben_bloecke_wie_stueckeln(text):
    assert [b.text for b in stueckeln_absaetze(text)] == stueckeln(text)


@pytest.mark.parametrize('leer', ['', '  \n \n'])
def test_leerer_text_ergibt_keine_absatzbloecke(leer):
    assert stueckeln_absaetze(leer) == []


# ── Wortposition ─────────────────────────────────────────────────────────────

def test_wort_bereich_wandert_von_vorn_nach_hinten():
    text = 'Eins zwei drei vier.'
    anfaenge = [wort_bereich(text, i / 20)[0] for i in range(21)]
    assert anfaenge == sorted(anfaenge)
    assert wort_bereich(text, 0) == (0, 4)
    assert text[slice(*wort_bereich(text, 1.0))] == 'vier.'
    assert text[slice(*wort_bereich(text, 9))] == 'vier.'    # über 1 wird begrenzt
    assert text[slice(*wort_bereich(text, -1))] == 'Eins'   # unter 0 auch


def test_wort_bereich_ohne_woerter():
    assert wort_bereich('', 0.5) == (0, 0)


def test_wort_bereich_gewichtet_nach_laenge():
    text = 'a Donaudampfschifffahrt b'
    assert text[slice(*wort_bereich(text, 0.5))] == 'Donaudampfschifffahrt'


# ── Sitzung: Springen, Cache, Position ───────────────────────────────────────

def starte_absaetze(tmp_path, uhr=None, **weiter):
    """Vier Blöcke in drei Absätzen; jeder Block spielt, bis er übersprungen wird."""
    freigabe = threading.Event()
    sitzung, protokoll, meldungen, erzeugt = baue(
        tmp_path, ['a1', 'a2', 'b1', 'c1'], freigabe=freigabe, absaetze=[0, 0, 1, 2],
        **({'uhr': uhr} if uhr else {}), **weiter)
    sitzung.starten()
    assert warte_bis(lambda: ('block', 1, 4) in meldungen)
    return sitzung, protokoll, meldungen, erzeugt, freigabe


def beende(sitzung):
    sitzung.stoppen()
    assert sitzung.warten(3)


def test_vorwaerts_springt_zum_naechsten_absatz_und_nicht_ueber_das_ende(tmp_path):
    sitzung, _, meldungen, _, _ = starte_absaetze(tmp_path)
    assert sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 3, 4) in meldungen)
    assert sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 4, 4) in meldungen)
    assert sitzung.springen(+1) is False   # letzter Absatz: kein Weiter
    beende(sitzung)


def test_zurueck_springt_zum_absatzanfang_dann_zum_vorigen_absatz(tmp_path):
    sitzung, _, meldungen, _, _ = starte_absaetze(tmp_path)
    sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 3, 4) in meldungen)
    meldungen.clear()
    assert sitzung.springen(-1)   # gleich nach dem Start des Absatzes: vorheriger Absatz
    assert warte_bis(lambda: ('block', 1, 4) in meldungen)
    assert sitzung.springen(-1)   # ganz vorn: nur von vorn beginnen
    assert warte_bis(lambda: meldungen.count(('block', 1, 4)) == 2)
    beende(sitzung)


def test_zurueck_nach_der_frist_beginnt_den_laufenden_absatz_neu(tmp_path):
    uhr = [0.0]
    sitzung, _, meldungen, _, _ = starte_absaetze(tmp_path, uhr=lambda: uhr[0])
    sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 3, 4) in meldungen)
    uhr[0] += 5.0
    time.sleep(0.05)   # der Wiedergabe-Faden zählt die gespielte Zeit mit
    meldungen.clear()
    assert sitzung.springen(-1)
    assert warte_bis(lambda: ('block', 3, 4) in meldungen)
    beende(sitzung)


def test_zurueck_im_spaeteren_block_eines_absatzes_geht_zu_dessen_anfang(tmp_path):
    class ErsterEndetSofort(FakeSpieler):
        def laeuft(self):
            return self.aktuell.read_bytes() != b'a1'   # a1 endet gleich, alle anderen laufen weiter

    meldungen = []
    sitzung = kern.Sitzung(['a1', 'a2', 'b1'], str.encode, lambda: ErsterEndetSofort([]), tmp_path,
                           lambda art, nr, gesamt: meldungen.append((art, nr, gesamt)), takt=0.005,
                           absaetze=[0, 0, 1])
    sitzung.starten()
    assert warte_bis(lambda: ('block', 2, 3) in meldungen)
    meldungen.clear()
    assert sitzung.springen(-1)   # Block 2 gehört zu Absatz 0, dessen Anfang ist Block 1
    assert warte_bis(lambda: ('block', 1, 3) in meldungen)
    beende(sitzung)


def test_zurueckgesprungenes_audio_kommt_aus_dem_cache(tmp_path):
    sitzung, _, meldungen, erzeugt, _ = starte_absaetze(tmp_path)
    sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 3, 4) in meldungen)
    sitzung.springen(-1)
    assert warte_bis(lambda: meldungen.count(('block', 1, 4)) == 2)
    assert erzeugt.count('a1') == 1 and erzeugt.count('a2') == 1
    beende(sitzung)


def test_sprung_holt_ab_dem_ziel_voraus_und_ueberspringt_den_rest(tmp_path):
    sitzung, _, meldungen, erzeugt, _ = starte_absaetze(tmp_path)
    sitzung.springen(+1)
    sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 4, 4) in meldungen)
    assert 'c1' in erzeugt   # ab dem Ziel wird geholt; b1 darf übersprungen werden
    beende(sitzung)


def test_springen_waehrend_pause_bleibt_pausiert(tmp_path):
    sitzung, _, meldungen, _, _ = starte_absaetze(tmp_path)
    sitzung.pause_umschalten()
    assert warte_bis(lambda: ('pause', 1, 4) in meldungen)
    assert sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 3, 4) in meldungen)
    assert sitzung.pausiert
    assert warte_bis(lambda: meldungen.count(('pause', 3, 4)) == 1)
    beende(sitzung)


def test_springen_nach_dem_ende_tut_nichts(tmp_path):
    sitzung, _, _, _ = baue(tmp_path, ['eins'])
    sitzung.starten()
    assert sitzung.warten(3)
    assert sitzung.springen(+1) is False and sitzung.springen(-1) is False


def test_audio_bleibt_bis_zum_stopp_und_wird_dann_geloescht(tmp_path):
    sitzung, _, _, _, _ = starte_absaetze(tmp_path)
    assert any(tmp_path.iterdir())
    beende(sitzung)
    assert warte_bis(lambda: list(tmp_path.iterdir()) == [])


def test_ohne_absaetze_ist_jeder_block_ein_absatz(tmp_path):
    freigabe = threading.Event()
    sitzung, _, meldungen, _ = baue(tmp_path, ['a', 'b', 'c'], freigabe=freigabe)
    sitzung.starten()
    assert warte_bis(lambda: ('block', 1, 3) in meldungen)
    assert sitzung.springen(+1)
    assert warte_bis(lambda: ('block', 2, 3) in meldungen)
    beende(sitzung)


def test_absaetze_und_bloecke_muessen_gleich_lang_sein(tmp_path):
    with pytest.raises(ValueError):
        kern.Sitzung(['a', 'b'], str.encode, lambda: None, tmp_path, absaetze=[0])


def test_position_wird_gemeldet_wenn_der_spieler_sie_kennt(tmp_path):
    freigabe = threading.Event()

    class MitAnteil(FakeSpieler):
        def anteil(self):
            return 0.5

    meldungen = []
    sitzung = kern.Sitzung(['eins'], str.encode, lambda: MitAnteil([], freigabe), tmp_path,
                           lambda art, nr, gesamt: meldungen.append((art, nr, gesamt)), takt=0.005)
    sitzung.starten()
    assert warte_bis(lambda: ('position', 1, 0.5) in meldungen)
    beende(sitzung)


# ── Vorleser: Absätze und Springen ───────────────────────────────────────────

def test_vorleser_gibt_absatznummern_an_sitzung_und_anzeige():
    v, sitzungen, anzeige = vorleser([kern.Auswahl('Eins.\nZwei.')])
    v.tastendruck()
    assert sitzungen[0].bloecke == ['Eins.', 'Zwei.'] and sitzungen[0].absaetze == [0, 1]
    assert anzeige.start_daten == (['Eins.', 'Zwei.'], [0, 1])


def test_vorleser_leitet_springen_und_position_weiter():
    v, sitzungen, anzeige = vorleser([kern.Auswahl('Eins.\nZwei.')])
    v.tastendruck()
    v.springen(+1)
    v.springen(-1)
    assert sitzungen[0].spruenge == [1, -1]
    sitzungen[0].melde('position', 1, 0.25)
    assert ('position', 1, 0.25) in anzeige.ereignisse


def test_vorleser_springen_ohne_sitzung_tut_nichts():
    v, sitzungen, _ = vorleser([])
    v.springen(+1)
    assert sitzungen == []



def test_vorleser_stoppt_bei_seiner_eigenen_wortauswahl():
    from unittest.mock import Mock

    markierung = Mock()
    wortauswahl = object()
    markierung.ist_eigene_auswahl.side_effect = lambda andere: andere is wortauswahl
    v, sitzungen, anzeige = vorleser([
        kern.Auswahl('Eins zwei.\nDrei vier.', originalauswahl=markierung),
        kern.Auswahl('zwei.', originalauswahl=wortauswahl),
    ])
    v.tastendruck()
    markierung.starten.assert_called_once_with(['Eins zwei.', 'Drei vier.'])
    sitzungen[0].melde('block', 1, 2)
    sitzungen[0].melde('position', 1, 0.4)
    sitzungen[0].melde('pause', 1, 2)
    sitzungen[0].melde('block', 2, 2)
    assert [aufruf.args for aufruf in markierung.markiere.call_args_list] == [(1, 0.0), (1, 0.4), (2, 0.0)]
    assert ('pause', True) in anzeige.ereignisse

    v.tastendruck()
    assert len(sitzungen) == 1 and sitzungen[0].gestoppt
    markierung.schliessen.assert_called_once_with(warten=False)


def test_ohne_originalmarkierung_steht_der_text_im_fenster():
    v, _, anzeige = vorleser([kern.Auswahl('Ein Satz.')])
    v.tastendruck()
    assert ('textfeld',) in anzeige.ereignisse


def test_verlorene_originalmarkierung_holt_den_text_ins_fenster():
    from unittest.mock import Mock

    markierung = Mock()
    v, _, anzeige = vorleser([kern.Auswahl('Ein Satz.', originalauswahl=markierung)])
    v.tastendruck()
    assert ('textfeld',) not in anzeige.ereignisse
    markierung.bei_verlust()
    assert ('textfeld',) in anzeige.ereignisse


def test_verlust_einer_alten_sitzung_oeffnet_kein_textfeld():
    from unittest.mock import Mock

    markierung = Mock()
    v, _, anzeige = vorleser([kern.Auswahl('Ein Satz.', originalauswahl=markierung)])
    v.tastendruck()
    v.stoppen()
    markierung.bei_verlust()
    assert ('textfeld',) not in anzeige.ereignisse


def test_probe_springen_waehrend_pause_spielt_erst_nach_fortsetzen(tmp_path):
    gestartet = []
    freigabe = threading.Event()

    class ProtokollSpieler(FakeSpieler):
        def spielen(self):
            gestartet.append(self.aktuell.read_bytes())
            super().spielen()

    meldungen = []
    sitzung = kern.Sitzung(['a1', 'a2', 'b1'], str.encode, lambda: ProtokollSpieler([], freigabe),
                           tmp_path, lambda art, nr, gesamt: meldungen.append((art, nr, gesamt)),
                           takt=0.005, absaetze=[0, 0, 1])
    sitzung.starten()
    assert warte_bis(lambda: ('block', 1, 3) in meldungen)
    sitzung.pause_umschalten()
    assert warte_bis(lambda: ('pause', 1, 3) in meldungen)
    assert sitzung.springen(+1)
    assert warte_bis(lambda: ('pause', 3, 3) in meldungen)
    assert gestartet == [b'a1']   # b1 darf in der Pause nicht angespielt werden
    sitzung.pause_umschalten()
    assert warte_bis(lambda: ('weiter', 3, 3) in meldungen)
    assert gestartet == [b'a1', b'b1']
    beende(sitzung)
