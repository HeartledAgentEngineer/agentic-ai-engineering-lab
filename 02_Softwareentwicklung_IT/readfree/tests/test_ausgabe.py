"""TTS-Anbindung, MCI-Befehle und Fensterposition. Kein Netz, kein Audio."""
import io
import types
import urllib.error
import wave

import pytest

import ausgabe
import fenster


def env_datei(tmp_path, inhalt):
    pfad = tmp_path / '.env'
    pfad.write_text(inhalt, encoding='utf-8')
    return pfad


def test_nur_der_vorlese_schluessel_gilt(tmp_path):
    pfad = env_datei(tmp_path, 'OPENROUTER_API_KEY=allgemein\nOPENROUTER_TTS_KEY="vorlesen"\n')
    assert ausgabe.tts_schluessel(pfad) == 'vorlesen'


def test_kein_rueckfall_auf_den_allgemeinen_schluessel(tmp_path):
    pfad = env_datei(tmp_path, 'OPENROUTER_API_KEY=allgemein\n')
    with pytest.raises(ausgabe.TtsFehler):
        ausgabe.tts_schluessel(pfad)


def fake_mai(sprechen):
    return types.SimpleNamespace(MODELL='modell', STIMME='stimme', sprechen=sprechen, vorbereiten=str.strip)


def test_erzeuge_reicht_modell_und_stimme_durch():
    aufrufe = []

    def sprechen(text, schluessel, modell, stimme):
        aufrufe.append((text, schluessel, modell, stimme))
        return b'mp3'

    tts = ausgabe.KlausTts(fake_mai(sprechen), 'k')
    assert tts.erzeuge('Ein Satz.') == b'mp3'
    assert aufrufe == [('Ein Satz.', 'k', 'modell', 'stimme')]


def test_systemexit_des_clients_wird_zu_tts_fehler_ohne_text():
    def sprechen(text, *rest):
        raise SystemExit(f'OpenRouter lehnte ab: {text}')

    tts = ausgabe.KlausTts(fake_mai(sprechen), 'k')
    with pytest.raises(ausgabe.TtsFehler) as fehler:
        tts.erzeuge('Erfundener Inhalt ABC')
    assert 'Erfundener Inhalt ABC' not in str(fehler.value)


def test_leere_antwort_ist_ein_fehler():
    tts = ausgabe.KlausTts(fake_mai(lambda *a: b''), 'k')
    with pytest.raises(ausgabe.TtsFehler):
        tts.erzeuge('Ein Satz.')


# ── Stimmenwahl ──────────────────────────────────────────────────────────────

def test_drei_stimmen_und_klaus_ist_standard():
    assert set(ausgabe.STIMMEN) == {'klaus', 'sadaltager', 'erinome'}
    assert ausgabe.STANDARD_STIMME == 'klaus'
    assert not ausgabe.STIMMEN['klaus'].google
    assert ausgabe.STIMMEN['sadaltager'].google and ausgabe.STIMMEN['erinome'].google


def test_klaus_schreibt_mp3():
    assert ausgabe.KlausTts(fake_mai(lambda *a: b'x'), 'k').dateiendung == 'mp3'


def google(senden, stimme='Sadaltager'):
    return ausgabe.GoogleTts(stimme, 'k', str.strip, senden=senden)


def test_google_nutzlast_pcm_mit_zdr():
    aufrufe = []

    def senden(adresse, nutzlast, schluessel):
        aufrufe.append((adresse, nutzlast, schluessel))
        return b'\x01\x00' * 10

    google(senden).erzeuge('Ein Satz.')
    adresse, nutzlast, schluessel = aufrufe[0]
    assert adresse == 'https://openrouter.ai/api/v1/audio/speech'
    assert schluessel == 'k'
    assert nutzlast == {'model': 'google/gemini-3.8-flash-lite-tts', 'voice': 'Sadaltager',
                        'input': 'Ein Satz.', 'response_format': 'pcm', 'provider': {'zdr': True}}


def test_google_pcm_wird_wav_mit_24_khz_mono_16_bit():
    pcm = bytes(range(200))
    tts = google(lambda *a: pcm)
    assert tts.dateiendung == 'wav'
    daten = tts.erzeuge('Ein Satz.')
    with wave.open(io.BytesIO(daten)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2)
        assert w.readframes(w.getnframes()) == pcm


def test_ungerade_pcm_laenge_wird_auf_ganze_abtastwerte_gekuerzt():
    daten = google(lambda *a: b'\x01\x02\x03').erzeuge('Ein Satz.')
    with wave.open(io.BytesIO(daten)) as w:
        assert w.readframes(w.getnframes()) == b'\x01\x02'


def test_fertige_wav_bleibt_unveraendert():
    fertig = ausgabe.pcm_als_wav(b'\x00\x00' * 4)
    assert google(lambda *a: fertig).erzeuge('Ein Satz.') == fertig


def test_google_fehler_nennt_keinen_inhalt():
    def senden(adresse, nutzlast, schluessel):
        raise RuntimeError(f'kaputt: {nutzlast["input"]}')

    with pytest.raises(ausgabe.TtsFehler) as fehler:
        google(senden).erzeuge('Erfundener Inhalt ABC')
    assert 'Erfundener Inhalt ABC' not in str(fehler.value)
    assert 'Google' in str(fehler.value)


def test_google_leere_antwort_ist_ein_fehler():
    with pytest.raises(ausgabe.TtsFehler):
        google(lambda *a: b'').erzeuge('Ein Satz.')


def test_google_vorbereiten_nutzt_die_klaus_aufbereitung():
    assert google(lambda *a: b'').vorbereiten('  Text  ') == 'Text'


class FakeAntwort:
    def __init__(self, daten):
        self.daten = daten

    def read(self):
        return self.daten

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_fehler(code, rumpf=b'Erfundener Inhalt ABC'):
    return urllib.error.HTTPError('https://x', code, 'nein', {}, io.BytesIO(rumpf))


def test_senden_schickt_json_mit_schluessel_und_liefert_bytes():
    anfragen = []

    def oeffnen(anfrage, timeout):
        anfragen.append((anfrage, timeout))
        return FakeAntwort(b'pcm')

    daten = ausgabe.openrouter_senden('https://x', {'a': 1}, 'geheim', oeffnen=oeffnen, warten=lambda s: None)
    anfrage, frist = anfragen[0]
    assert daten == b'pcm' and frist > 0
    assert anfrage.get_header('Authorization') == 'Bearer geheim'
    assert anfrage.data == b'{"a": 1}'


def test_senden_http_fehler_nennt_nur_den_code():
    def oeffnen(anfrage, timeout):
        raise http_fehler(400)

    with pytest.raises(ausgabe.TtsFehler) as fehler:
        ausgabe.openrouter_senden('https://x', {}, 'geheim', oeffnen=oeffnen, warten=lambda s: None)
    assert '400' in str(fehler.value)
    assert 'Erfundener Inhalt ABC' not in str(fehler.value)
    assert 'geheim' not in str(fehler.value)


def test_senden_wiederholt_bei_ueberlast():
    versuche = []

    def oeffnen(anfrage, timeout):
        versuche.append(1)
        if len(versuche) < 3:
            raise http_fehler(429)
        return FakeAntwort(b'pcm')

    assert ausgabe.openrouter_senden('https://x', {}, 'k', oeffnen=oeffnen, warten=lambda s: None) == b'pcm'
    assert len(versuche) == 3


def test_senden_gibt_nach_drei_netzfehlern_auf_ohne_letzte_wartezeit():
    versuche, pausen = [], []

    def oeffnen(anfrage, timeout):
        versuche.append(1)
        raise urllib.error.URLError('weg')

    with pytest.raises(ausgabe.TtsFehler):
        ausgabe.openrouter_senden('https://x', {}, 'k', oeffnen=oeffnen, warten=pausen.append)
    assert len(versuche) == 3
    assert pausen == [2, 4]


def fake_client(tmp_path):
    client = fake_mai(lambda *a: b'mp3')
    client.ENV = env_datei(tmp_path, 'OPENROUTER_TTS_KEY=vorlesen\n')
    return client


def test_echtes_tts_waehlt_nach_name(tmp_path):
    client = fake_client(tmp_path)
    assert isinstance(ausgabe.echtes_tts(lade=lambda: client), ausgabe.KlausTts)
    erinome = ausgabe.echtes_tts('erinome', lade=lambda: client)
    assert isinstance(erinome, ausgabe.GoogleTts) and erinome.stimme == 'Erinome'


def test_unbekannte_stimme_ist_klaus(tmp_path):
    client = fake_client(tmp_path)
    assert isinstance(ausgabe.echtes_tts('quatsch', lade=lambda: client), ausgabe.KlausTts)


class FakeMci:
    def __init__(self, status='playing', fehler=0):
        self.befehle = []
        self.status = status
        self.fehler = fehler

    def __call__(self, befehl):
        self.befehle.append(befehl)
        if ' mode' in befehl:
            return 0, self.status
        return self.fehler, ''


def test_mci_befehlsfolge(tmp_path):
    mci = FakeMci()
    spieler = ausgabe.MciSpieler(mci)
    pfad = tmp_path / 'mit leerzeichen.mp3'
    spieler.oeffnen(pfad)
    spieler.spielen()
    assert spieler.laeuft()
    spieler.pausieren()
    spieler.fortsetzen()
    spieler.stoppen()
    spieler.schliessen()
    alias = spieler.alias
    assert mci.befehle[0] == f'open "{pfad}" type mpegvideo alias {alias}'
    assert mci.befehle[1:] == [f'play {alias}', f'status {alias} mode', f'pause {alias}',
                               f'resume {alias}', f'stop {alias}', f'close {alias}']


def test_mci_gestoppt_heisst_fertig(tmp_path):
    spieler = ausgabe.MciSpieler(FakeMci(status='stopped'))
    spieler.oeffnen(tmp_path / 'a.mp3')
    assert not spieler.laeuft()


def test_mci_pausiert_zaehlt_als_laufend(tmp_path):
    spieler = ausgabe.MciSpieler(FakeMci(status='paused'))
    spieler.oeffnen(tmp_path / 'a.mp3')
    assert spieler.laeuft()


def test_mci_fehler_beim_oeffnen_wirft(tmp_path):
    spieler = ausgabe.MciSpieler(FakeMci(fehler=263))
    with pytest.raises(ausgabe.TtsFehler):
        spieler.oeffnen(tmp_path / 'a.mp3')


def test_zwei_spieler_haben_verschiedene_alias():
    assert ausgabe.MciSpieler(FakeMci()).alias != ausgabe.MciSpieler(FakeMci()).alias


# ── Fensterposition ──────────────────────────────────────────────────────────

BEREICH = (0, 0, 1920, 1040)


def test_fenster_liegt_unter_der_markierung():
    assert fenster.position((100, 200, 300, 40), (5, 5), 260, 50, BEREICH) == (100, 248)


def test_fenster_weicht_nach_oben_aus():
    x, y = fenster.position((100, 1000, 300, 30), (5, 5), 260, 50, BEREICH)
    assert y == 942 and x == 100


def test_ohne_rechteck_gilt_der_mauszeiger():
    assert fenster.position(None, (500, 400), 260, 50, BEREICH) == (500, 424)


def test_fenster_bleibt_im_arbeitsbereich():
    x, y = fenster.position(None, (1900, 1030), 260, 50, BEREICH)
    assert 0 <= x <= 1920 - 260 and 0 <= y <= 1040 - 50


def test_fenster_auf_linkem_monitor_mit_negativen_koordinaten():
    x, y = fenster.position((-1500, 100, 200, 20), (0, 0), 260, 50, (-1920, 0, 0, 1040))
    assert (x, y) == (-1500, 128)


def test_mci_anteil_aus_laenge_und_position(tmp_path):
    antworten = {'length': '2000', 'position': '500'}

    def mci(befehl):
        for schluessel, wert in antworten.items():
            if befehl.endswith(schluessel):
                return 0, wert
        return 0, ''

    spieler = ausgabe.MciSpieler(mci)
    assert spieler.anteil() == 0.25
    antworten['position'] = '9999'
    assert spieler.anteil() == 1.0   # nie über 1


def test_mci_anteil_ohne_laenge_oder_bei_fehler_ist_none():
    assert ausgabe.MciSpieler(lambda befehl: (0, '0')).anteil() is None
    assert ausgabe.MciSpieler(lambda befehl: (263, '')).anteil() is None


def test_fenster_verschieben_folgt_der_maus_und_bleibt_im_bereich():
    bereich = (0, 0, 1920, 1040)
    assert fenster.verschoben((100, 100), (500, 500), (530, 470), 300, 80, bereich) == (130, 70)
    assert fenster.verschoben((100, 100), (0, 0), (-999, -999), 300, 80, bereich) == (0, 0)
    assert fenster.verschoben((100, 100), (0, 0), (9999, 9999), 300, 80, bereich) == (1620, 960)


def test_absatztexte_und_versaetze():
    import kern
    texte, stelle, versaetze = kern.baue_absatztexte(['a b', 'c d', 'e'], [0, 0, 1])
    assert texte == ['a b c d', 'e'] and stelle == {0: 0, 1: 1} and versaetze == [0, 4, 0]
    assert texte[0][versaetze[1]:] == 'c d'



def test_mci_fortschritt_bezieht_sich_auf_die_aktuell_geoeffnete_datei():
    antworten = {'length': '2000', 'position': '1000'}

    def mci(befehl):
        return 0, antworten.get(befehl.rsplit(' ', 1)[-1], '')

    spieler = ausgabe.MciSpieler(mci)
    spieler.oeffnen('eins.mp3')
    assert spieler.anteil() == 0.5
    spieler.schliessen()
    antworten.update(length='8000', position='2000')
    spieler.oeffnen('zwei.mp3')
    assert spieler.anteil() == 0.25


def test_probe_mci_anteil_setzt_laenge_bei_neuem_block_zurueck():
    antworten = {'length': '2000', 'position': '1000'}

    def mci(befehl):
        for schluessel, wert in antworten.items():
            if befehl.endswith(schluessel):
                return 0, wert
        return 0, ''

    spieler = ausgabe.MciSpieler(mci)
    spieler.oeffnen('block1.mp3')
    assert spieler.anteil() == 0.5
    spieler.schliessen()
    antworten['length'] = '8000'
    antworten['position'] = '2000'
    spieler.oeffnen('block2.mp3')
    assert spieler.anteil() == 0.25


def test_probe_ziehen_ende_setzt_zustand_zurueck():
    anzeige = fenster.Anzeige(lambda: None, lambda: None)
    anzeige._ziehen = ((100, 100), (200, 200))
    assert anzeige._ziehen_ende(None) == 'break'
    assert anzeige._ziehen is None
    assert anzeige._ziehen_weiter(None) == 'break'
    assert anzeige._verschoben is None


def test_mci_schliessen_setzt_laenge_zurueck():
    antworten = {'length': '2000', 'position': '1000'}

    def mci(befehl):
        return 0, antworten.get(befehl.rsplit(' ', 1)[-1], '')

    spieler = ausgabe.MciSpieler(mci)
    spieler.oeffnen('block1.mp3')
    assert spieler.anteil() == 0.5
    spieler.schliessen()
    antworten['length'] = ''
    assert spieler.anteil() is None
