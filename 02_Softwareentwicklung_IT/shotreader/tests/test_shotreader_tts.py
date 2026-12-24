"""shotreader_tts: Stueckelung, Klaus-Aufruf, Fehler ohne Inhaltsleck, Aufraeumen. Kein Netz."""
import io
import os
import pathlib
import subprocess
import sys
import types

import pytest

import shotreader_tts as stt

SHOTREADER = pathlib.Path(__file__).resolve().parents[1]


# ── Stückelung (stueckeln_fein) ──────────────────────────────────────────────

def test_stueckeln_erste_zeile_kurz_und_grenzen_eingehalten():
    text = ' '.join(['Satz eins ist kurz.', 'Satz zwei ist auch kurz.'] * 10)
    chunks = stt.stueckeln_fein(text)
    assert len(chunks) >= 2
    assert len(chunks[0]) <= 150
    assert all(len(c) <= 280 for c in chunks)
    assert ' '.join(chunks) == text


def test_stueckeln_haelt_abkuerzungen_zusammen_und_stellt_sie_wieder_her():
    chunks = stt.stueckeln_fein('Das ist z. B. ein Test.')
    assert chunks == ['Das ist z. B. ein Test.']
    assert '__ABBR_' not in ' '.join(chunks)


def test_stueckeln_teilt_ueberlange_saetze_an_kommas():
    text = ' '.join('Abschnitt %02d,' % i for i in range(1, 25))
    chunks = stt.stueckeln_fein(text)
    assert len(chunks) >= 2
    assert len(chunks[0]) <= 150
    assert all(len(c) <= 280 for c in chunks)
    assert ' '.join(chunks) == text


def test_stueckeln_leer_oder_nur_abstaende_ergibt_nichts():
    assert stt.stueckeln_fein('') == []
    assert stt.stueckeln_fein('   \n\n  \t ') == []


def test_stueckeln_kurzer_text_bleibt_ein_stueck():
    assert stt.stueckeln_fein('Ein Satz.') == ['Ein Satz.']


# ── Vorlese-Schlüssel ────────────────────────────────────────────────────────

def test_tts_schluessel_nimmt_nur_den_vorlese_schluessel(tmp_path):
    pfad = tmp_path / '.env'
    pfad.write_text('OPENROUTER_API_KEY=allgemein\nOPENROUTER_TTS_KEY="vorlesen"\n', encoding='utf-8')
    assert stt.tts_schluessel(pfad) == 'vorlesen'


def test_tts_schluessel_ohne_rueckfall_auf_den_chat_schluessel(tmp_path):
    pfad = tmp_path / '.env'
    pfad.write_text('OPENROUTER_API_KEY=allgemein\n', encoding='utf-8')
    with pytest.raises(SystemExit) as fehler:
        stt.tts_schluessel(pfad)
    assert 'OPENROUTER_TTS_KEY' in str(fehler.value)
    assert 'allgemein' not in str(fehler.value)


def test_tts_schluessel_leerer_eintrag_zaehlt_nicht(tmp_path):
    for inhalt in ('OPENROUTER_TTS_KEY=\n', 'OPENROUTER_TTS_KEY=""\n'):
        pfad = tmp_path / '.env'
        pfad.write_text(inhalt, encoding='utf-8')
        with pytest.raises(SystemExit):
            stt.tts_schluessel(pfad)


def test_tts_schluessel_unlesbare_datei_meldet_sauber(tmp_path):
    with pytest.raises(SystemExit):
        stt.tts_schluessel(tmp_path / 'fehlt.env')


# ── Klaus-Client laden ───────────────────────────────────────────────────────

def test_lade_client_meldet_fehlende_datei(tmp_path):
    with pytest.raises(SystemExit):
        stt.lade_client(tmp_path / 'fehlt.py')


def test_lade_client_laedt_modul(tmp_path):
    quelle = tmp_path / 'mini_mai.py'
    quelle.write_text('MODELL = "m"\nSTIMME = "s"\n', encoding='utf-8')
    modul = stt.lade_client(quelle)
    assert (modul.MODELL, modul.STIMME) == ('m', 's')


def test_lade_client_findet_standardpfad(tmp_path, monkeypatch):
    ordner = tmp_path / 'hermes' / 'tts'
    ordner.mkdir(parents=True)
    (ordner / 'openrouter_mai.py').write_text('MODELL = "m"\n', encoding='utf-8')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    assert stt.lade_client().MODELL == 'm'


def test_modul_ist_ohne_localappdata_und_klaus_client_importierbar():
    umgebung = {k: v for k, v in os.environ.items() if k.upper() != 'LOCALAPPDATA'}
    umgebung['PYTHONDONTWRITEBYTECODE'] = '1'
    ergebnis = subprocess.run(
        [sys.executable, '-c', 'import shotreader_tts; assert hasattr(shotreader_tts, "stueckeln_fein")'],
        cwd=str(SHOTREADER), env=umgebung, capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=60)
    assert ergebnis.returncode == 0, ergebnis.stderr


# ── Klaus-Aufruf und Fehler ohne Inhaltsleck ─────────────────────────────────

class FakeClient:
    MODELL = 'microsoft/mai-voice-2-flash'
    STIMME = 'de-DE-Klaus:MAI-Voice-2'

    def __init__(self, audio=b'MP3DATEN', fehler=None):
        self.aufrufe = []
        self._audio = audio
        self._fehler = fehler

    def sprechen(self, text, schluessel, modell, stimme):
        self.aufrufe.append((text, schluessel, modell, stimme))
        if self._fehler is not None:
            raise self._fehler
        return self._audio

    def vorbereiten(self, text):
        return text.strip()

    def ffmpeg_pfad(self):
        return 'ffmpeg'


def mache_client(tmp_path, audio=b'MP3DATEN', fehler=None):
    client = FakeClient(audio=audio, fehler=fehler)
    env = tmp_path / '.env'
    env.write_text('OPENROUTER_TTS_KEY=vorlesen\n', encoding='utf-8')
    client.ENV = env
    return client


def test_sprechen_reicht_modell_und_stimme_durch():
    client = FakeClient(audio=b'mp3')
    assert stt.sprechen_klaus(client, 'Ein Satz.', 'k') == b'mp3'
    assert client.aufrufe == [('Ein Satz.', 'k', FakeClient.MODELL, FakeClient.STIMME)]


def test_sprechen_systemexit_wird_zu_meldung_ohne_inhalt():
    client = FakeClient(fehler=SystemExit('OpenRouter lehnte ab: Erfundener Inhalt ABC'))
    with pytest.raises(SystemExit) as fehler:
        stt.sprechen_klaus(client, 'Erfundener Inhalt ABC', 'k')
    assert 'Erfundener Inhalt ABC' not in str(fehler.value)
    assert 'Sprachausgabe' in str(fehler.value)


def test_sprechen_fremder_fehler_wird_zu_meldung_ohne_inhalt():
    client = FakeClient(fehler=RuntimeError('kaputt: Erfundener Inhalt ABC'))
    with pytest.raises(SystemExit) as fehler:
        stt.sprechen_klaus(client, 'Erfundener Inhalt ABC', 'k')
    assert 'Erfundener Inhalt ABC' not in str(fehler.value)


def test_sprechen_leere_antwort_ist_ein_fehler():
    with pytest.raises(SystemExit):
        stt.sprechen_klaus(FakeClient(audio=b''), 'Ein Satz.', 'k')


# ── Hauptlauf: Streamen, Beschleunigen, Aufräumen ────────────────────────────

class FakeStdin:
    def __init__(self, text):
        self.buffer = io.BytesIO(text.encode('utf-8'))


def starte_main(monkeypatch, client, text, argv):
    monkeypatch.setattr(stt, 'lade_client', lambda: client)
    monkeypatch.setattr(sys, 'stdin', FakeStdin(text))
    stt.main(argv)


def test_main_reicht_modell_und_stimme_durch_und_schreibt_datei(tmp_path, monkeypatch, capsys):
    client = mache_client(tmp_path)
    ziel = tmp_path / 'out.mp3'
    starte_main(monkeypatch, client, 'Ein Satz.', [str(ziel)])
    assert client.aufrufe == [('Ein Satz.', 'vorlesen', client.MODELL, client.STIMME)]
    assert ziel.read_bytes() == b'MP3DATEN'
    assert 'OK' in capsys.readouterr().out


def test_main_streamt_mehrere_chunks_und_haengt_sie_zusammen(tmp_path, monkeypatch, capsys):
    client = mache_client(tmp_path)
    ziel = tmp_path / 'out.mp3'
    text = ' '.join('Dies ist Satz Nummer %d.' % i for i in range(1, 16))
    aufrufe = []

    def fake_run(befehl, **kwargs):
        aufrufe.append(befehl)
        pathlib.Path(befehl[-1]).write_bytes(b'KONKAT')
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    starte_main(monkeypatch, client, text, [str(ziel)])
    assert len(client.aufrufe) >= 2
    session = tmp_path / 'session_out'
    teile = sorted(session.glob('*.mp3'))
    assert len(teile) == len(client.aufrufe)
    assert ziel.read_bytes() == b'KONKAT'
    ausgabe = capsys.readouterr().out
    assert ausgabe.count('CHUNK:') == len(client.aufrufe)
    assert 'OK' in ausgabe
    assert aufrufe and '-f' in aufrufe[0] and 'concat' in aufrufe[0]
    zeilen = (session / 'list.txt').read_text(encoding='utf-8').strip().splitlines()
    assert len(zeilen) == len(client.aufrufe)
    assert all(z.startswith("file '") for z in zeilen)
    assert '0000.mp3' in zeilen[0] and '0001.mp3' in zeilen[1]


def test_main_fehler_nennt_keinen_inhalt(tmp_path, monkeypatch, capsys):
    client = mache_client(tmp_path, fehler=SystemExit('OpenRouter lehnte ab: Ein Satz.'))
    with pytest.raises(SystemExit) as fehler:
        starte_main(monkeypatch, client, 'Ein Satz.', [str(tmp_path / 'out.mp3')])
    assert 'Ein Satz' not in str(fehler.value)
    assert 'CHUNK' not in capsys.readouterr().out


def test_main_leere_antwort_bricht_ab(tmp_path, monkeypatch):
    client = mache_client(tmp_path, audio=b'')
    with pytest.raises(SystemExit) as fehler:
        starte_main(monkeypatch, client, 'Ein Satz.', [str(tmp_path / 'out.mp3')])
    assert 'Audiodaten' in str(fehler.value)


def test_main_leerer_vorbereiteter_text_bricht_ab(tmp_path, monkeypatch):
    client = mache_client(tmp_path)
    client.vorbereiten = lambda text: ''
    with pytest.raises(SystemExit):
        starte_main(monkeypatch, client, 'Ein Satz.', [str(tmp_path / 'out.mp3')])


def test_main_tempo_beschleunigt_und_raeumt_rohdateien_auf(tmp_path, monkeypatch):
    client = mache_client(tmp_path)
    ziel = tmp_path / 'out.mp3'
    aufrufe = []

    def fake_run(befehl, **kwargs):
        aufrufe.append(befehl)
        pathlib.Path(befehl[-1]).write_bytes(b'KONKAT')
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    starte_main(monkeypatch, client, 'Ein Satz.', [str(ziel), '--tempo', '1.5'])
    session = tmp_path / 'session_out'
    assert (session / '0000.mp3').exists()
    assert not (session / '0000.roh.mp3').exists()
    assert aufrufe and 'atempo=1.5' in aufrufe[0]
    assert ziel.read_bytes() == b'KONKAT'


def test_main_raeumt_rohdatei_auch_bei_ffmpeg_fehler_auf(tmp_path, monkeypatch):
    client = mache_client(tmp_path)

    def fake_run(befehl, **kwargs):
        raise subprocess.CalledProcessError(1, befehl)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    with pytest.raises(subprocess.CalledProcessError):
        starte_main(monkeypatch, client, 'Ein Satz.', [str(tmp_path / 'out.mp3'), '--tempo', '1.5'])
    session = tmp_path / 'session_out'
    assert not (session / '0000.roh.mp3').exists()


def test_main_leere_ausgabe_nach_konkatenation_bricht_ab(tmp_path, monkeypatch):
    client = mache_client(tmp_path)
    text = ' '.join('Dies ist Satz Nummer %d.' % i for i in range(1, 16))

    def fake_run(befehl, **kwargs):
        return types.SimpleNamespace(returncode=0)   # schreibt nichts

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    with pytest.raises(SystemExit) as fehler:
        starte_main(monkeypatch, client, text, [str(tmp_path / 'out.mp3')])
    assert 'leer' in str(fehler.value)


def test_beschleunigen_ruft_ffmpeg_mit_atempo(tmp_path, monkeypatch):
    aufrufe = []

    def fake_run(befehl, **kwargs):
        aufrufe.append((befehl, kwargs))
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    stt.beschleunigen('ffmpeg', tmp_path / 'a.mp3', tmp_path / 'b.mp3', 1.25)
    befehl, kwargs = aufrufe[0]
    assert befehl[0] == 'ffmpeg'
    assert 'atempo=1.25' in befehl
    assert befehl[-1] == str(tmp_path / 'b.mp3')
    assert kwargs.get('check') is True


def test_main_ohne_text_bricht_ab(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        starte_main(monkeypatch, mache_client(tmp_path), '   ', [str(tmp_path / 'out.mp3')])


def test_main_tempo_ausserhalb_bereich(tmp_path, monkeypatch):
    with pytest.raises(SystemExit) as fehler:
        starte_main(monkeypatch, mache_client(tmp_path), 'Ein Satz.',
                    [str(tmp_path / 'out.mp3'), '--tempo', '3'])
    assert '0.5' in str(fehler.value)


def test_main_nichtnumerisches_tempo_bricht_sauber_ab(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        starte_main(monkeypatch, mache_client(tmp_path), 'Ein Satz.',
                    [str(tmp_path / 'out.mp3'), '--tempo', 'abc'])


def test_main_ohne_argumente_bricht_ab():
    with pytest.raises(SystemExit):
        stt.main([])


# ── Stimmenwahl (wie readFREE: Klaus, Sadaltager, Erinome) ───────────────────

def test_stimmen_sind_klaus_sadaltager_erinome():
    assert set(stt.STIMMEN) == {'klaus', 'sadaltager', 'erinome'}
    assert stt.STIMMEN['klaus'].google is False
    assert stt.STIMMEN['sadaltager'].google and stt.STIMMEN['erinome'].google
    assert stt.STIMMEN['klaus'].endung == 'mp3'
    assert stt.STIMMEN['sadaltager'].endung == 'wav'


def test_unbekannte_stimme_bricht_ab_ohne_stillen_rueckfall():
    with pytest.raises(SystemExit) as fehler:
        stt.lese_argumente(['ziel.mp3', '--stimme', 'klaus2'])
    assert 'klaus2' in str(fehler.value)


def test_stimme_und_tempo_in_beliebiger_reihenfolge():
    ziel, tempo, stimme = stt.lese_argumente(['--stimme', 'erinome', '--tempo', '1.25', 'out.wav'])
    assert (ziel.name, tempo, stimme.kennung) == ('out.wav', 1.25, 'Erinome')


def test_stimme_ohne_wert_bricht_ab():
    with pytest.raises(SystemExit):
        stt.lese_argumente(['out.wav', '--stimme'])


def sende_attrappe(pcm=b'PCMDATEN', fehler=None, aufrufe=None):
    def senden(adresse, nutzlast, schluessel):
        if aufrufe is not None:
            aufrufe.append((adresse, nutzlast, schluessel))
        if fehler is not None:
            raise fehler
        return pcm
    return senden


def test_google_nutzlast_pcm_mit_zdr():
    aufrufe = []
    stt.sprechen_google('Ein Satz.', 'k', 'Sadaltager', senden=sende_attrappe(aufrufe=aufrufe))
    adresse, nutzlast, schluessel = aufrufe[0]
    assert adresse == stt.OPENROUTER_SPRACHE
    assert nutzlast == {'model': 'google/gemini-3.8-flash-lite-tts', 'voice': 'Sadaltager',
                        'input': 'Ein Satz.', 'response_format': 'pcm', 'provider': {'zdr': True}}
    assert schluessel == 'k'


def test_google_antwort_wird_als_wav_verpackt():
    daten = stt.sprechen_google('Ein Satz.', 'k', 'Erinome', senden=sende_attrappe(b'PCMDATEN'))
    assert daten[:4] == b'RIFF'
    assert daten[8:12] == b'WAVE'


def test_google_leere_antwort_ist_ein_fehler():
    with pytest.raises(SystemExit) as fehler:
        stt.sprechen_google('Ein Satz.', 'k', 'Erinome', senden=sende_attrappe(b''))
    assert 'Audiodaten' in str(fehler.value)


def test_google_fremder_fehler_nennt_keinen_inhalt():
    with pytest.raises(SystemExit) as fehler:
        stt.sprechen_google('Erfundener Inhalt ABC', 'k', 'Erinome',
                            senden=sende_attrappe(fehler=RuntimeError('kaputt: Erfundener Inhalt ABC')))
    assert 'Erfundener Inhalt ABC' not in str(fehler.value)


def test_pcm_als_wav_laesst_fertige_wav_unveraendert():
    fertig = stt.pcm_als_wav(b'\x00\x01')
    assert stt.pcm_als_wav(fertig) == fertig


def test_pcm_als_wav_schneidet_ungerades_byte_ab():
    daten = stt.pcm_als_wav(b'\x00\x01\x02')
    assert daten[4:8] != b'' and len(daten) % 2 == 0   # 44-Byte-Kopf plus gerader PCM-Teil


def test_main_google_schreibt_wav_chunks(tmp_path, monkeypatch, capsys):
    client = mache_client(tmp_path)
    monkeypatch.setattr(stt, 'sprechen_google', lambda block, schluessel, kennung: b'RIFF....WAVE')
    ziel = tmp_path / 'out.wav'
    starte_main(monkeypatch, client, 'Ein Satz.', [str(ziel), '--stimme', 'sadaltager'])
    session = tmp_path / 'session_out'
    assert (session / '0000.wav').read_bytes() == b'RIFF....WAVE'
    assert ziel.read_bytes() == b'RIFF....WAVE'
    assert client.aufrufe == []
    assert 'OK' in capsys.readouterr().out


def test_main_google_tempo_nutzt_pcm_codec(tmp_path, monkeypatch):
    client = mache_client(tmp_path)
    monkeypatch.setattr(stt, 'sprechen_google', lambda block, schluessel, kennung: b'RIFF....WAVE')
    aufrufe = []

    def fake_run(befehl, **kwargs):
        aufrufe.append(befehl)
        pathlib.Path(befehl[-1]).write_bytes(b'KONKAT')
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    starte_main(monkeypatch, client, 'Ein Satz.', [str(tmp_path / 'out.wav'), '--stimme', 'erinome', '--tempo', '1.25'])
    session = tmp_path / 'session_out'
    assert not (session / '0000.roh.wav').exists()
    assert 'atempo=1.25' in aufrufe[0] and 'pcm_s16le' in aufrufe[0]


def test_zusammenfuegen_kopiert_mp3_und_schreibt_wav_neu(tmp_path, monkeypatch):
    aufrufe = []

    def fake_run(befehl, **kwargs):
        aufrufe.append(befehl)
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    listing = tmp_path / 'list.txt'
    stt.zusammenfuegen('ffmpeg', listing, tmp_path / 'a.mp3', 'mp3')
    stt.zusammenfuegen('ffmpeg', listing, tmp_path / 'b.wav', 'wav')
    assert '-c' in aufrufe[0] and 'copy' in aufrufe[0]
    assert '-c:a' in aufrufe[1] and 'pcm_s16le' in aufrufe[1]


# ── Markierung im Screenshot: gesprochener Text und Abschnittsversatz ────────

def test_main_legt_vorbereitet_und_abschnittsversatz_ab(tmp_path, monkeypatch, capsys):
    client = mache_client(tmp_path)
    text = ' '.join('Dies ist Satz Nummer %d.' % i for i in range(1, 16))

    def fake_run(befehl, **kwargs):
        pathlib.Path(befehl[-1]).write_bytes(b'KONKAT')
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(stt.subprocess, 'run', fake_run)
    starte_main(monkeypatch, client, text, [str(tmp_path / 'out.mp3')])
    session = tmp_path / 'session_out'
    vorbereitet = (session / 'vorbereitet.txt').read_text(encoding='utf-8')
    assert vorbereitet == text
    zeilen = [z for z in capsys.readouterr().out.splitlines() if z.startswith('CHUNK:')]
    assert len(zeilen) == len(client.aufrufe) >= 2
    for zeile, aufruf in zip(zeilen, client.aufrufe):
        pfad, anfang, laenge = zeile[6:].rsplit('|', 2)
        assert pfad.endswith('.mp3')
        assert vorbereitet[int(anfang):int(anfang) + int(laenge)] == aufruf[0]
