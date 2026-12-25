"""Nie zwei Mikrofon-Verbindungen, nie eine freigeben, die noch läuft (#442).

Befund im Log vom 24.12.2026: 59 von 648 Diktaten enthielten genau doppelt so
viel Audio, wie die Aufnahme gedauert hatte. Der Wächter hatte neu verbunden,
während die Taste losgelassen wurde; die neue Verbindung blieb offen und wurde
bei der nächsten Aufnahme überschrieben. Ab da lieferten zwei Verbindungen in
denselben Puffer. Räumt Python die verwaiste weg, ruft PortAudio in
freigegebenen Speicher: Absturz mit c0000005.
"""
import numpy as np
import pytest
import typefree


class FakeStrom:
    """Ersetzt `sd.InputStream` — kein echtes Mikrofon."""

    alle = []
    beim_stoppen = None         # einmalige Aktion, spielt den zweiten Thread
    stopp_scheitert = False

    def __init__(self, callback=None, **_):
        self.callback = callback
        self.offen = False
        self.geschlossen = False
        FakeStrom.alle.append(self)

    def start(self):
        self.offen = True

    def _anhalten(self, ignore_errors):
        aktion, FakeStrom.beim_stoppen = FakeStrom.beim_stoppen, None
        if aktion:
            aktion()
        if FakeStrom.stopp_scheitert:
            if not ignore_errors:
                raise RuntimeError('paTimedOut')
            return
        self.offen = False

    def stop(self, ignore_errors=True):
        self._anhalten(ignore_errors)

    def abort(self, ignore_errors=True):
        self._anhalten(ignore_errors)

    def close(self, ignore_errors=True):
        self.geschlossen = True

    def liefern(self, wert=0.5):
        self.callback(np.full((4, 1), wert, dtype=np.float32), 4, None, None)


@pytest.fixture
def mikro(monkeypatch):
    monkeypatch.setattr(FakeStrom, 'alle', [])
    monkeypatch.setattr(FakeStrom, 'beim_stoppen', None)
    monkeypatch.setattr(FakeStrom, 'stopp_scheitert', False)
    monkeypatch.setattr(typefree.sd, 'InputStream', FakeStrom)
    monkeypatch.setattr(typefree, '_stream', None)
    monkeypatch.setattr(typefree, 'is_recording', True)
    monkeypatch.setattr(typefree, '_session', 1)
    monkeypatch.setattr(typefree, 'audio_frames', [])
    return FakeStrom


def offene():
    return [s for s in FakeStrom.alle if s.offen]


def test_loslassen_waehrend_neu_verbinden_laesst_kein_mikrofon_offen(mikro):
    """Der belegte Auslöser: Taste losgelassen, während der Wächter schließt."""
    typefree._open_stream()

    def taste_losgelassen():
        typefree.is_recording = False
        typefree._close_stream()

    mikro.beim_stoppen = taste_losgelassen
    assert typefree._reconnect_microphone() is False
    assert offene() == []
    assert typefree._stream is None


def test_neu_verbinden_klappt_bei_laufender_aufnahme(mikro):
    typefree._open_stream()
    assert typefree._reconnect_microphone() is True
    assert len(offene()) == 1
    assert offene()[0] is typefree._stream


def test_erneutes_oeffnen_schliesst_die_alte_verbindung(mikro):
    typefree._open_stream()
    typefree._open_stream()
    assert len(offene()) == 1
    assert mikro.alle[0].geschlossen


def test_spaetes_schliessen_trifft_nicht_die_naechste_aufnahme(mikro, monkeypatch):
    """Aufnahme 1 endet, Aufnahme 2 läuft schon, dann erst schließt Aufnahme 1."""
    typefree._open_stream()
    monkeypatch.setattr(typefree, '_session', 2)
    typefree._open_stream()
    typefree._close_stream(1)
    assert len(offene()) == 1
    typefree._close_stream(2)
    assert offene() == []


def test_nur_die_aktuelle_verbindung_fuellt_die_aufnahme(mikro):
    typefree._open_stream()
    alt = typefree._stream
    typefree._open_stream()
    alt.liefern()
    assert typefree.audio_frames == []
    typefree._stream.liefern()
    assert len(typefree.audio_frames) == 1


def test_verbindung_die_nicht_anhaelt_wird_nicht_freigegeben(mikro, monkeypatch):
    """Läuft der Audio-Faden noch, wäre close() ein Zugriff auf freien Speicher."""
    monkeypatch.setattr(typefree, '_haengende_streams', [])
    typefree._open_stream()
    haengt = typefree._stream
    mikro.stopp_scheitert = True
    typefree._close_stream()
    assert haengt.geschlossen is False
    assert typefree._haengende_streams == [haengt]
    haengt.liefern()
    assert typefree.audio_frames == []


def test_gescheiterter_start_hinterlaesst_nichts(mikro, monkeypatch):
    def kaputt(self):
        raise OSError('Gerät weg')

    monkeypatch.setattr(FakeStrom, 'start', kaputt)
    with pytest.raises(OSError):
        typefree._open_stream()
    assert typefree._stream is None
    assert mikro.alle[0].geschlossen


def test_waechter_beendet_keine_neuere_aufnahme(mikro, monkeypatch):
    """Während des Neu-Verbindens begann Aufnahme 2: Der alte Wächter schweigt."""
    alarme = []
    monkeypatch.setattr(typefree, 'report_error', alarme.append)
    monkeypatch.setattr(typefree, 'is_microphone_dead', lambda *a, **k: True)
    monkeypatch.setattr(typefree.time, 'sleep', lambda s: None)

    def neue_aufnahme_beginnt():
        typefree._session = 2
        return False

    monkeypatch.setattr(typefree, '_reconnect_microphone', neue_aufnahme_beginnt)
    typefree._watch_recording(1)
    assert alarme == []
    assert typefree.is_recording is True
