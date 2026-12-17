"""Testsignal-Generator: spielt einen Ton, dessen eigene Windows-Audio-Session
stummgeschaltet ist. So lässt sich der Peak-Detektor testen, ohne dass etwas
zu hören ist.

    python tools/silent_tone.py --seconds 3 --pattern 1,0.5,1
      pattern = abwechselnd Ton/Pause in Sekunden
"""
import argparse
import math
import os
import struct
import sys
import time

import pyaudiowpatch as pyaudio

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from audio_sessions import SessionScanner, com_thread_init  # noqa: E402

RATE = 48000
CHUNK = 960  # 20 ms


def mute_own_session() -> bool:
    com_thread_init()
    for s in SessionScanner().scan():
        if s.pid == os.getpid():
            s.simple_volume().SetMute(1, None)
            return True
    return False


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--pattern", default="2", help="Ton/Pause-Folge in Sekunden, z. B. 1,0.5,1")
    p.add_argument("--amp", type=float, default=0.3)
    p.add_argument("--audible", action="store_true", help="NICHT stummschalten")
    args = p.parse_args()
    pattern = [float(x) for x in args.pattern.split(",")]

    pa = pyaudio.PyAudio()
    stream = pa.open(format=pyaudio.paInt16, channels=2, rate=RATE, output=True,
                     frames_per_buffer=CHUNK)
    silence = b"\x00" * CHUNK * 4
    # Session entsteht erst beim Abspielen -> zuerst Stille schreiben, dann muten
    for _ in range(10):
        stream.write(silence)
    if not args.audible:
        for _ in range(20):
            if mute_own_session():
                break
            stream.write(silence)
        else:
            print("Konnte eigene Session nicht finden – Abbruch (nichts hörbar abgespielt).")
            return
    print(f"pid={os.getpid()} muted={not args.audible}", flush=True)
    phase = 0
    for i, dur in enumerate(pattern):
        tone = i % 2 == 0
        n_chunks = int(dur * RATE / CHUNK)
        for _ in range(n_chunks):
            if tone:
                frames = bytearray()
                for k in range(CHUNK):
                    v = int(args.amp * 32767 * math.sin(2 * math.pi * 440 * (phase + k) / RATE))
                    frames += struct.pack("<hh", v, v)
                phase += CHUNK
                stream.write(bytes(frames))
            else:
                stream.write(silence)
        print(f"{time.strftime('%H:%M:%S')} {'Ton' if tone else 'Pause'} {dur}s fertig", flush=True)
    stream.stop_stream()
    stream.close()
    pa.terminate()


if __name__ == "__main__":
    main()
