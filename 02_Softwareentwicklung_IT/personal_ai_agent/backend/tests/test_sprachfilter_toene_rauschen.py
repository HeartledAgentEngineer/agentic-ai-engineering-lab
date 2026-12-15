"""Sprachfilter: Töne und Rauschen sind keine Sprache (24.11.2026, Slice S1 „Sprachmodus Orbi“).

Wunsch Sebastian: Music Drop soll nur reagieren, wenn Menschen miteinander sprechen,
nicht bei Geräuschen. Befund 23.11.: Der Filter (wie in der PC-App SonosMusicDrop) verwarf
Bass und Klicks, hielt aber einen gleichmäßigen Ton (Kaffeemaschine, Pfeifen) und Rauschen
(Wasser, Staubsauger) für Sprache.

Neu, nach dem klassischen Muster leichter Sprach-Erkenner:
- **Ton-Schutz:** Ein reiner Ton hat im Sprachband einen Scheitelfaktor um 1,41.
  Eine Stimme mit Obertönen liegt deutlich darüber (gemessen ≥ 2,0).
- **Periodizität:** Stimmhafte Sprache wiederholt sich im Takt der Grundfrequenz (70–400 Hz).
  Rauschen nicht (gemessen ≤ 0,21, Stimme ≥ 0,45).

Nur künstliche Signale, keine Aufnahmen.
"""
from __future__ import annotations

import math
import random

import pytest

from app.services import sonos_drop

RATEN = (16000, 44100, 48000)


def _n(rate: int) -> int:
    return int(rate * 0.0232)          # ~23 ms, wie 1024 Proben bei 44,1 kHz


def _sinus(f, rate, amp=0.3):
    return [amp * math.sin(2 * math.pi * f * i / rate) for i in range(_n(rate))]


def _stimme(f0, rate, amp=0.25, seed=1):
    """Grundton mit Obertönen, Formanten um 500/1500/2500 Hz (stimmähnlich)."""
    zufall = random.Random(seed)
    n = _n(rate)
    s = [0.0] * n
    for k in range(1, 40):
        f = f0 * k
        if f > rate / 2 - 500:
            break
        g = (math.exp(-((f - 500) / 300) ** 2) + 0.6 * math.exp(-((f - 1500) / 400) ** 2)
             + 0.3 * math.exp(-((f - 2500) / 500) ** 2) + 0.03)
        ph = zufall.random() * 6.28
        for i in range(n):
            s[i] += g * math.sin(2 * math.pi * f * i / rate + ph)
    m = max(abs(x) for x in s)
    return [amp * x / m for x in s]


def _rauschen(rate, amp=0.2, seed=2):
    zufall = random.Random(seed)
    return [zufall.gauss(0, amp) for _ in range(_n(rate))]


def _mix(a, b):
    return [x + y for x, y in zip(a, b)]


@pytest.mark.parametrize("rate", RATEN)
@pytest.mark.parametrize("f", [250, 1000, 3000])
def test_reiner_ton_ist_keine_sprache(rate, f):
    erg = sonos_drop.sprach_block_analysieren(_sinus(f, rate), rate=rate)
    assert erg["ist_sprache"] is False


@pytest.mark.parametrize("rate", RATEN)
def test_rauschen_ist_keine_sprache(rate):
    erg = sonos_drop.sprach_block_analysieren(_rauschen(rate), rate=rate)
    assert erg["ist_sprache"] is False


@pytest.mark.parametrize("rate", RATEN)
@pytest.mark.parametrize("f0", [100, 120, 220, 320])
def test_stimme_bleibt_sprache(rate, f0):
    erg = sonos_drop.sprach_block_analysieren(_stimme(f0, rate), rate=rate)
    assert erg["ist_sprache"] is True
    assert erg["pegel"] > 0.1


@pytest.mark.parametrize("rate", RATEN)
def test_stimme_mit_rauschen_und_bass_bleibt_sprache(rate):
    mit_rauschen = _mix(_stimme(150, rate), _rauschen(rate, amp=0.25 / 1.78 / 1.7))   # ~5 dB
    mit_bass = _mix(_sinus(55, rate, amp=0.4), _stimme(130, rate, amp=0.15))
    assert sonos_drop.sprach_block_analysieren(mit_rauschen, rate=rate)["ist_sprache"] is True
    assert sonos_drop.sprach_block_analysieren(mit_bass, rate=rate)["ist_sprache"] is True


def test_ohne_rate_gilt_44100_und_16bit_bloecke_gehen():
    block = [int(x * 32767) for x in _stimme(150, 44100)]
    assert sonos_drop.sprach_block_analysieren(block)["ist_sprache"] is True
    ton = [int(x * 32767) for x in _sinus(1000, 44100)]
    assert sonos_drop.sprach_block_analysieren(ton)["ist_sprache"] is False


def test_merkmale_werden_mitgeliefert():
    erg = sonos_drop.sprach_block_analysieren(_stimme(150, 44100), rate=44100)
    assert 0.0 <= erg["periodizitaet"] <= 1.0
    assert erg["periodizitaet"] >= 0.35
