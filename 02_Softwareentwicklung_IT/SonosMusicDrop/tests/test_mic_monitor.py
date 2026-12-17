"""Offline-Tests für den Mikrofon-Trigger (Gate + Pegel), ohne echte Geräte.

Der echte pyaudio-Stream und die COM-Abfrage werden durch Attrappen ersetzt;
getestet wird die Logik: Gate-Auf/Zu (entprellt), Stream-Lebenszyklus mit
Nachlauf, Attack, Mikro-Nachlauf und adaptive Schwelle gegen Übersprechen.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.mic_monitor import (  # noqa: E402
    ATTACK_BLOCKS, FRAMES, GATE_INTERVAL, GATE_RELEASE_S, MIC_HOLD_S, STREAM_LINGER_S,
    MicTrigger,
)


class FakeStream:
    """Ersetzt den pyaudio-Stream: liefert vorbereitete Blöcke aus."""

    def __init__(self, blocks=()):
        self._blocks = list(blocks)
        self.stopped = False
        self.closed = False

    def push(self, *blocks):
        self._blocks.extend(blocks)

    def get_read_available(self):
        return sum(len(b) // 2 for b in self._blocks)

    def read(self, n, exception_on_overflow=False):
        out = b""
        while self._blocks and (len(out) // 2) + len(self._blocks[0]) // 2 <= n:
            out += self._blocks.pop(0)
        return out

    def stop_stream(self):
        self.stopped = True

    def close(self):
        self.closed = True


def block(amplitude: int) -> bytes:
    """Ein Block voller Rechteckwerte (mono int16)."""
    return int(amplitude).to_bytes(2, "little", signed=True) * FRAMES


def loud(n=ATTACK_BLOCKS, amp=20000):
    return [block(amp)] * n


class Gate:
    def __init__(self, open_=True):
        self.open = open_

    def __call__(self):
        return (True, ["test.exe"]) if self.open else (False, [])


def make(threshold=0.1, gate=None, blocks=()):
    gate = gate or Gate(True)
    mic = MicTrigger(enabled=lambda: True, threshold=lambda: threshold, gate_fn=gate)
    fake = FakeStream(blocks)
    mic._open_stream = lambda: setattr(mic, "_stream", fake)  # kein echtes Gerät
    return mic, fake, gate


def test_injected_gate_is_synchronous():
    mic, _, _ = make()
    assert mic._async_gate is False


def test_speaking_when_gate_open_and_loud():
    mic, _, _ = make(blocks=loud())
    mic.poll(100.0)
    assert mic.in_use
    assert mic.speaking
    mic.close()


def test_single_spike_does_not_trigger():
    mic, fake, _ = make(blocks=[block(20000)] + [block(100)] * 3)  # Klick beim Öffnen
    mic.poll(100.0)
    assert not mic.speaking


def test_quiet_blocks_do_not_speak():
    mic, _, _ = make(blocks=[block(100)] * 4)  # Peak ≈ 0,003 < Schwelle
    mic.poll(100.0)
    assert mic.in_use
    assert not mic.speaking
    mic.close()


def test_mic_hold_bridges_short_pause():
    mic, fake, _ = make(blocks=loud())
    mic.poll(100.0)
    assert mic.speaking
    fake.push(block(100))                     # kurze Sprechpause
    mic.poll(100.0 + MIC_HOLD_S - 0.2)
    assert mic.speaking
    fake.push(block(100))
    mic.poll(100.0 + MIC_HOLD_S + 0.1)
    assert not mic.speaking


def test_no_new_block_keeps_state():
    mic, fake, _ = make(blocks=loud())
    mic.poll(100.0)
    mic.poll(100.05)                           # Tick ohne neuen Block
    assert mic.speaking


def test_short_gate_dropout_keeps_stream_and_in_use():
    mic, fake, gate = make(blocks=loud())
    mic.poll(100.0)
    gate.open = False                          # App pausiert Aufnahme kurz
    fake.push(*loud())
    mic.poll(100.0 + GATE_INTERVAL + 0.01)
    assert mic.in_use and mic.speaking
    assert mic._stream is fake and not fake.closed


def test_gate_close_releases_stream_after_linger():
    mic, fake, gate = make(blocks=loud())
    mic.poll(100.0)
    gate.open = False
    mic.poll(100.0 + GATE_INTERVAL + 0.01)
    t = 100.0 + max(GATE_RELEASE_S, STREAM_LINGER_S) + GATE_INTERVAL + 0.1
    mic.poll(t)
    assert not mic.in_use
    assert not mic.speaking
    assert fake.closed and mic._stream is None


def test_speaker_bleed_raises_threshold():
    # Musik aus den Boxen: konstant 0,15 > Grundschwelle 0,1 – darf nicht dauerhaft triggern
    mic, fake, _ = make(threshold=0.1)
    now = 100.0
    triggered_late = False
    for i in range(400):                       # ~9 s Übersprechen, ansteigend
        amp = int(32768 * min(0.15, 0.02 + i * 0.001))
        fake.push(block(amp))
        mic.poll(now)
        if i > 200 and mic.speaking:
            triggered_late = True
        now += 0.025
    assert not triggered_late
    assert mic.effective_threshold > 0.15
    # Echte Sprache deutlich über dem Übersprechen löst trotzdem aus
    fake.push(*loud(amp=int(32768 * 0.6)))
    mic.poll(now)
    assert mic.speaking


def test_disabled_closes_stream():
    on = {"v": True}
    mic = MicTrigger(enabled=lambda: on["v"], threshold=lambda: 0.1,
                     gate_fn=lambda: (True, ["test.exe"]))
    fake = FakeStream(loud())
    mic._open_stream = lambda: setattr(mic, "_stream", fake)
    mic.poll(100.0)
    assert mic.speaking
    on["v"] = False
    mic.poll(100.1)
    assert fake.closed
    assert not mic.speaking and not mic.in_use


def test_no_gate_no_stream():
    mic, _, _ = make(gate=Gate(False))
    mic.poll(100.0)
    assert not mic.in_use and mic._stream is None and not mic.speaking
    mic.close()


def test_mic_hold_konfigurierbar_laenger():
    """Eigener Nachlauf (GUI 1-10 s): 5 s Pause bleibt überbrückt, danach still."""
    mic = MicTrigger(enabled=lambda: True, threshold=lambda: 0.1,
                     hold=lambda: 5.0, gate_fn=Gate(True))
    fake = FakeStream(loud())
    mic._open_stream = lambda: setattr(mic, "_stream", fake)
    mic.poll(100.0)
    assert mic.speaking
    fake.push(block(100))
    mic.poll(100.0 + 4.5)
    assert mic.speaking                        # noch im 5-s-Nachlauf
    fake.push(block(100))
    mic.poll(100.0 + 5.1)
    assert not mic.speaking


def _wave_block(fn) -> bytes:
    """Erzeugt einen 1024-Sample-Block (44,1 kHz mono int16) aus fn(i) in -1..1."""
    import array
    arr = array.array("h", (max(-32767, min(32767, int(32767 * fn(i)))) for i in range(FRAMES)))
    return arr.tobytes()


def test_voice_detection_accepts_speech_and_rejects_clicks_and_rumble():
    """Echte Stimme (Grundton + Formanten) löst aus; Mikro-Klopfen und Tiefton-Wummern nicht."""
    import math
    from src.mic_monitor import analyze_voice_block
    import array

    # 1. Kurzer Mikrofon-Klopfer / Tastatur-Klick: hoher Roh-Peak (0.7), aber nur wenige Samples Puls
    click_bytes = _wave_block(lambda i: 0.70 if i in (10, 11, 12) else 0.002 * math.sin(i * 0.3))
    click_arr = array.array("h")
    click_arr.frombytes(click_bytes)
    _, is_voice_click = analyze_voice_block(click_arr)
    assert not is_voice_click

    mic_click, _, _ = make(threshold=0.05, blocks=[click_bytes] * 5)
    mic_click.poll(100.0)
    assert not mic_click.speaking

    # 2. Tieffrequentes Wummern (25 Hz Tisch-/Subwoofer-Bass)
    rumble_bytes = _wave_block(lambda i: 0.25 * math.sin(2 * math.pi * 25 * i / 44100))
    rumble_arr = array.array("h")
    rumble_arr.frombytes(rumble_bytes)
    _, is_voice_rumble = analyze_voice_block(rumble_arr)
    assert not is_voice_rumble

    # 3. Stimmhaftes Sprachsignal (200 Hz Grundfrequenz + 600 Hz & 1200 Hz Formanten)
    voice_bytes = _wave_block(
        lambda i: (
            0.12 * math.sin(2 * math.pi * 200 * i / 44100)
            + 0.08 * math.sin(2 * math.pi * 600 * i / 44100)
            + 0.05 * math.sin(2 * math.pi * 1200 * i / 44100)
        )
    )
    voice_arr = array.array("h")
    voice_arr.frombytes(voice_bytes)
    level_voice, is_voice_speech = analyze_voice_block(voice_arr)
    assert is_voice_speech
    assert level_voice > 0.08

    mic_voice, _, _ = make(threshold=0.05, blocks=[voice_bytes] * ATTACK_BLOCKS)
    mic_voice.poll(100.0)
    assert mic_voice.speaking


def test_hysteresis_holds_quieter_syllables_and_decays_floor():
    """Beim laufenden Sprechen halten leisere Silben (65 % der Schwelle) das Ducking offen."""
    mic, fake, _ = make(threshold=0.10, blocks=loud())
    mic.poll(100.0)
    assert mic.speaking

    # Nach 1,2 s kommt eine leisere Silbe (Peak ~0.07 < 0.10, aber > 0.60 * 0.10)
    fake.push(block(int(32768 * 0.07)))
    mic.poll(101.2)
    assert mic.speaking

    # Dadurch wurde _last_loud auf 101.2 verlängert -> bei 102.3 (1,1 s später) noch aktiv!
    fake.push(block(100))
    mic.poll(102.3)
    assert mic.speaking


def test_direct_dictation_app_typefree_ducks_immediately():
    """Sobald typeFREE.exe aufnimmt, wird sofort geduckt – auch ohne lauten Pegel."""
    gate = lambda: (True, ["zoom.exe", "typeFREE.exe"])
    mic = MicTrigger(enabled=lambda: True, threshold=lambda: 0.15, gate_fn=gate)
    fake = FakeStream([block(50)])  # fast Stille
    mic._open_stream = lambda: setattr(mic, "_stream", fake)
    mic.poll(100.0)
    assert mic.in_use
    assert mic.speaking
    mic.close()
