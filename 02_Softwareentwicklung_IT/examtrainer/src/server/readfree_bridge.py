"""Ein Abschnitt, eine Stimme. Nur Audio verlässt den Prozess über stdout."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "readfree"))
from ausgabe import STIMMEN, echtes_tts
from kern import bereinige_vorlesetext


def synthesize(voice, text, factory=echtes_tts):
    if voice not in STIMMEN or len(text) > 1600:
        raise ValueError()
    engine = factory(voice)
    block = engine.vorbereiten(bereinige_vorlesetext(text))
    if not block.strip():
        raise ValueError()
    return engine.erzeuge(block)


if __name__ == "__main__":
    try:
        sys.stdout.buffer.write(synthesize(sys.argv[1], sys.stdin.buffer.read().decode("utf-8")))
    except Exception:
        sys.exit(1)
