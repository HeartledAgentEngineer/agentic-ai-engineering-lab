"""Orbis Barge-In nutzt den Sprachfilter (24.11.2026, Slice S1b „Sprachmodus Orbi“).

Bisher unterbrach Orbi, sobald es 200 ms lang laut war (RMS >= 0,025), egal ob Stimme,
Teller-Klirren, Wasserhahn oder Pfeifton. Jetzt braucht es weiterhin 200 ms durchgehend laut,
und mindestens 6 der letzten 10 Blöcke müssen nach Sprache klingen. Kurze Konsonanten (s, f, t)
brechen eine echte Unterbrechung so nicht ab.

Die normale Spracherfassung (LISTENING) bleibt beim reinen Pegel, damit Zischlaute beim
Diktieren nicht verloren gehen.

Außerdem: Der Filter muss in Echtzeit laufen (Block alle 20 ms). Die reine Python-Autokorrelation
brauchte 58–143 ms je Block, deshalb rechnet `_periodizitaet` mit numpy.

Nur künstliche Signale, keine Aufnahmen.
"""
from __future__ import annotations

import math
import random
import struct
import time

from app.services import sonos_drop
from app.services.voice_session import VoiceSession, VoiceSessionState

RATE = 16000
BLOCK = 320          # 20 ms bei 16 kHz, wie der Sprachkanal sie schickt


def _stimme_lang(f0: float, bloecke: int, amp: float = 0.3, seed: int = 1):
    """Stimmähnliches Dauersignal (Grundton + Obertöne mit Formanten), phasenstetig."""
    zufall = random.Random(seed)
    n = bloecke * BLOCK
    s = [0.0] * n
    for k in range(1, 40):
        f = f0 * k
        if f > RATE / 2 - 500:
            break
        g = (math.exp(-((f - 500) / 300) ** 2) + 0.6 * math.exp(-((f - 1500) / 400) ** 2)
             + 0.3 * math.exp(-((f - 2500) / 500) ** 2) + 0.03)
        ph = zufall.random() * 6.28
        for i in range(n):
            s[i] += g * math.sin(2 * math.pi * f * i / RATE + ph)
    m = max(abs(x) for x in s)
    return [amp * x / m for x in s]


def _rauschen_lang(bloecke: int, amp: float = 0.2, seed: int = 2):
    zufall = random.Random(seed)
    return [max(-0.99, min(0.99, zufall.gauss(0, amp))) for _ in range(bloecke * BLOCK)]


def _ton_lang(f: float, bloecke: int, amp: float = 0.3):
    return [amp * math.sin(2 * math.pi * f * i / RATE) for i in range(bloecke * BLOCK)]


def _bloecke(signal):
    werte = [int(max(-1.0, min(1.0, x)) * 32767) for x in signal]
    return [struct.pack(f"<{BLOCK}h", *werte[i:i + BLOCK]) for i in range(0, len(werte), BLOCK)]


def _sprechende_pipeline(name: str):
    sess = VoiceSession(session_id=name, mode="voice_chat")
    sess.transition(VoiceSessionState.SPEAKING, "test")
    return sess, sess.pipeline


def _erster_barge_in(pipeline, bloecke):
    for idx, ch in enumerate(bloecke, start=1):
        if pipeline.ingest_pcm_chunk(ch)["barge_in"]:
            return idx
    return None


# ---------------------------------------------------------------- Barge-In

def test_rauschen_unterbricht_orbi_nicht():
    sess, pipeline = _sprechende_pipeline("bi_rauschen")
    assert _erster_barge_in(pipeline, _bloecke(_rauschen_lang(25))) is None
    assert sess.state == VoiceSessionState.SPEAKING


def test_pfeifton_unterbricht_orbi_nicht():
    sess, pipeline = _sprechende_pipeline("bi_ton")
    assert _erster_barge_in(pipeline, _bloecke(_ton_lang(1000, 25))) is None
    assert sess.state == VoiceSessionState.SPEAKING


def test_stimme_unterbricht_nach_200_ms():
    for f0 in (95, 140, 230):
        sess, pipeline = _sprechende_pipeline(f"bi_stimme_{f0}")
        assert _erster_barge_in(pipeline, _bloecke(_stimme_lang(f0, 12))) == 10, f0
        assert sess.state == VoiceSessionState.LISTENING


def test_konsonanten_brechen_unterbrechung_nicht_ab():
    """Stimme mit 3 Zischlaut-Blöcken (Rauschen) in den ersten 10 Blöcken unterbricht trotzdem."""
    stimme = _bloecke(_stimme_lang(140, 10))
    zisch = _bloecke(_rauschen_lang(10, amp=0.15, seed=7))
    folge = [zisch[i] if i in (2, 5, 8) else stimme[i] for i in range(10)]
    sess, pipeline = _sprechende_pipeline("bi_konsonanten")
    assert _erster_barge_in(pipeline, folge) == 10
    assert sess.state == VoiceSessionState.LISTENING


def test_stimme_nach_geraeusch_unterbricht_gleitend():
    """Erst 10 Blöcke Rauschen, dann Stimme: unterbricht, sobald 6 der letzten 10 Sprache sind.

    Block 11 (erste Stimme) wird mit Block 10 (Rauschen) zusammen im 40-ms-Fenster geprüft und
    zählt noch nicht. Ab Block 12 zählt Stimme, der 6. Stimm-Block ist Block 17.
    """
    folge = _bloecke(_rauschen_lang(10)) + _bloecke(_stimme_lang(140, 10))
    _, pipeline = _sprechende_pipeline("bi_gleitend")
    assert _erster_barge_in(pipeline, folge) == 17


def test_ohne_sprachfilter_wie_bisher():
    _, pipeline = _sprechende_pipeline("bi_aus")
    pipeline.barge_in_sprachfilter = False
    assert _erster_barge_in(pipeline, _bloecke(_rauschen_lang(12))) == 10


def test_zuhoeren_bleibt_beim_pegel():
    """LISTENING sammelt weiterhin alles Laute (Zischlaute beim Diktieren gehen nicht verloren)."""
    sess = VoiceSession(session_id="bi_listen", mode="voice_chat")
    pipeline = sess.pipeline
    for ch in _bloecke(_rauschen_lang(3)):
        res = pipeline.ingest_pcm_chunk(ch)
    assert res["speech_active"] is True
    assert sess.state == VoiceSessionState.LISTENING


# ---------------------------------------------------------------- Echtzeit

def test_periodizitaet_numpy_gleich_reinem_python():
    band_faelle = [
        _stimme_lang(120, 2), _stimme_lang(300, 2, seed=3), _rauschen_lang(2), _ton_lang(1000, 2),
        _stimme_lang(140, 3)[:700],
    ]
    for band in band_faelle:
        for rate in (16000, 44100, 48000):
            schnell = sonos_drop._periodizitaet(band, rate)
            rein = sonos_drop._periodizitaet_rein(band, rate)
            assert abs(schnell - rein) < 1e-9, (rate, schnell, rein)


def test_periodizitaet_deutlich_schneller_als_reines_python():
    """Relativ gemessen, damit Last (z. B. Volltest mit -n 4) beide Fassungen gleich trifft.

    Ohne Last (24.11.2026): ganze Analyse 2,4 ms je 40-ms-Fenster, davon numpy-Autokorrelation 0,6 ms;
    reines Python 58–143 ms.
    """
    band = _stimme_lang(120, 2)
    sonos_drop._periodizitaet(band, RATE)                        # Aufwärmen (numpy-Import)

    def _dauer(fn):
        t0 = time.perf_counter()
        for _ in range(5):
            fn(band, RATE)
        return time.perf_counter() - t0

    schnell = _dauer(sonos_drop._periodizitaet)
    rein = _dauer(sonos_drop._periodizitaet_rein)
    assert schnell * 5 < rein, (schnell, rein)


def test_mehrere_startwerte_stabil():
    """Hinweis Hermes-Prüfung S1: Belastbarkeit nicht an einem einzigen Startwert festmachen."""
    for seed in range(12):
        for f0 in (95, 140, 230, 320):
            erg = sonos_drop.sprach_block_analysieren(_stimme_lang(f0, 2, seed=seed), rate=RATE)
            assert erg["ist_sprache"] is True, (seed, f0, erg)
        rausch = sonos_drop.sprach_block_analysieren(_rauschen_lang(2, seed=seed), rate=RATE)
        assert rausch["ist_sprache"] is False, (seed, rausch)
