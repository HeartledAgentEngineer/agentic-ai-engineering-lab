"""#796: Wie lange Umwandeln, Denken und Stimme dauern, steht ohne Wortlaut im Orbi-Log."""
from __future__ import annotations

import io
import wave

from orbitdesk import orbi_diktat, orbi_log, orbi_stimme


def test_dauer_steht_ohne_wortlaut_im_log(monkeypatch, tmp_path):
    zeilen = []
    monkeypatch.setattr(orbi_log, "ereignis", lambda name, **f: zeilen.append((name, f)))
    monkeypatch.setattr("orbitdesk.sprach_agent.stt_blockiert_grund", lambda **k: "")
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(b"\0" * 32000)
    ton = tmp_path / "t.pcm"
    ton.write_bytes(b"xx")
    assert orbi_diktat.umwandeln(puffer.getvalue(), lambda _: "Geheimer Satz") == "Geheimer Satz"
    assert orbi_stimme.ton("Kurz.", "klaus", lambda *_: ton) == b"xx"
    assert [(n, f["teil"]) for n, f in zeilen] == [("dauer", "umwandeln"), ("dauer", "stimme")]
    assert all(isinstance(f["ms"], int) for _, f in zeilen) and "Geheim" not in str(zeilen)
