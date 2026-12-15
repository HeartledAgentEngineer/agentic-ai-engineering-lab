"""Convert stdin text to Klaus speech using the existing OpenRouter TTS client with fast chunk streaming.

Der Klaus-Client (%LOCALAPPDATA%\\hermes\\tts\\openrouter_mai.py) wird erst zur Laufzeit
geladen - so ist dieses Modul auch ohne Installation importierbar (Tests, CI).
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys

ABKUERZUNGEN = [
    'z. B.', 'z.B.', 'd. h.', 'd.h.', 'bzw.', 'usw.', 'ca.', 'Dr.', 'Prof.',
    'Nr.', 'vs.', 'vgl.', 'inkl.', 'evtl.', 'e.g.', 'i.e.', 'etc.', 'Abb.', 'Tab.',
]


def hermes_ordner() -> Path:
    basis = os.environ.get('LOCALAPPDATA')
    if not basis:
        raise SystemExit('LOCALAPPDATA fehlt (Windows erwartet)')
    return Path(basis) / 'hermes'


def lade_client(pfad=None):
    """Laedt den Klaus-Client openrouter_mai.py - erst zur Laufzeit, nie beim Import."""
    if pfad is None:
        pfad = hermes_ordner() / 'tts' / 'openrouter_mai.py'
    pfad = Path(pfad)
    if not pfad.is_file():
        raise SystemExit('Der Klaus-Client openrouter_mai.py fehlt')
    spec = importlib.util.spec_from_file_location('mai', pfad)
    if spec is None or spec.loader is None:
        raise SystemExit('Der Klaus-Client openrouter_mai.py ist nicht ladbar')
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def tts_schluessel(env_datei) -> str:
    """Nur der eigene Vorlese-Schluessel, nie der allgemeine Chat-Schluessel."""
    try:
        zeilen = Path(env_datei).read_text(encoding='utf-8', errors='ignore').splitlines()
    except OSError:
        raise SystemExit('Die Schluesseldatei ist nicht lesbar') from None
    for zeile in zeilen:
        if zeile.startswith('OPENROUTER_TTS_KEY='):
            wert = zeile.split('=', 1)[1].strip().strip('"\'')
            if wert:
                return wert
    raise SystemExit('Der Vorlese-Schluessel OPENROUTER_TTS_KEY fehlt')


def stueckeln_fein(text: str, erst_max: int = 150, folge_max: int = 280) -> list[str]:
    """Feines Chunking an Satzgrenzen: Erstes Stueck extra kurz fuer minimale Latenz (< 1.5s)."""
    temp = text
    for i, a in enumerate(ABKUERZUNGEN):
        temp = temp.replace(a, f'__ABBR_{i}__')

    raw_paras = [p.strip() for p in temp.splitlines() if p.strip()]
    units = []
    for p in raw_paras:
        parts = re.split(r'(?<=[.!?])\s+', p)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if len(part) > folge_max:
                subparts = re.split(r'(?<=[,;:])\s+', part)
                for sp in subparts:
                    sp = sp.strip()
                    if sp:
                        units.append(sp)
            else:
                units.append(part)

    restored_units = []
    for u in units:
        for i, a in enumerate(ABKUERZUNGEN):
            u = u.replace(f'__ABBR_{i}__', a)
        restored_units.append(u)

    chunks = []
    current = ''
    limit = erst_max
    for u in restored_units:
        if current and (len(current) + len(u) + 1 > limit):
            chunks.append(current)
            current = u
            limit = folge_max
        else:
            current = f'{current} {u}'.strip() if current else u
            if len(current) >= limit:
                chunks.append(current)
                current = ''
                limit = folge_max
    if current:
        chunks.append(current)
    return chunks


def beschleunigen(ffmpeg: str, quelle: Path, ziel: Path, tempo: float) -> None:
    """Aendert das Tempo einer MP3 mit ffmpeg, die Tonhoehe bleibt gleich."""
    subprocess.run(
        [ffmpeg, '-v', 'error', '-y', '-i', str(quelle), '-filter:a', f'atempo={tempo}',
         '-c:a', 'libmp3lame', '-q:a', '3', str(ziel)],
        check=True, capture_output=True,
    )


def sprechen_klaus(client, block: str, schluessel: str) -> bytes:
    """Spricht einen Block mit dem Klaus-Client; Fehler nennen nie den Inhalt."""
    try:
        daten = client.sprechen(block, schluessel, client.MODELL, client.STIMME)
    except SystemExit:   # So meldet der Klaus-Client Fehler; die Meldung kann Inhalte enthalten.
        raise SystemExit('OpenRouter hat die Sprachausgabe abgelehnt') from None
    except Exception:    # Auch fremde Fehlertexte koennen Inhalte enthalten.
        raise SystemExit('OpenRouter hat die Sprachausgabe abgelehnt') from None
    if not daten:
        raise SystemExit('OpenRouter lieferte keine Audiodaten')
    return daten


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else list(argv)
    tempo = 1.0
    if len(args) == 3 and args[1] == '--tempo':
        try:
            tempo = float(args[2])
        except ValueError:
            raise SystemExit('Tempo muss eine Zahl sein') from None
        args = args[:1]
    if len(args) != 1:
        raise SystemExit('Output path required')
    if not 0.5 <= tempo <= 2.0:
        raise SystemExit('Tempo muss zwischen 0.5 und 2.0 liegen')
    text = sys.stdin.buffer.read().decode('utf-8-sig').strip()
    if not text:
        raise SystemExit('Kein Text zum Vorlesen')
    client = lade_client()
    schluessel = tts_schluessel(client.ENV)   # Never silently fall back to the general chat key.
    output = Path(args[0])
    chunks = stueckeln_fein(client.vorbereiten(text))
    if not chunks:
        raise SystemExit('Kein Text zum Vorlesen')

    # Session directory for streaming audio parts
    session_dir = output.parent / f'session_{output.stem}'
    session_dir.mkdir(parents=True, exist_ok=True)

    pieces = []
    for index, chunk in enumerate(chunks):
        part = session_dir / f'{index:04d}.mp3'
        audio = sprechen_klaus(client, chunk, schluessel)
        if tempo == 1.0:
            part.write_bytes(audio)
        else:
            roh = session_dir / f'{index:04d}.roh.mp3'
            roh.write_bytes(audio)
            try:
                beschleunigen(client.ffmpeg_pfad(), roh, part, tempo)
            finally:
                roh.unlink(missing_ok=True)
        pieces.append(part)
        # Flush immediately so the player can start playing Chunk 0 in < 1.5s
        print(f'CHUNK:{part.resolve()}', flush=True)

    # Produce the concatenated single audio file as well
    if len(pieces) == 1:
        output.write_bytes(pieces[0].read_bytes())
    else:
        listing = session_dir / 'list.txt'
        listing.write_text('\n'.join("file '" + p.as_posix() + "'" for p in pieces), encoding='utf-8')
        subprocess.run([client.ffmpeg_pfad(), '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing), '-c', 'copy', str(output)], check=True, capture_output=True)

    if not output.exists() or output.stat().st_size == 0:
        raise SystemExit('Audiodatei ist leer')
    print('OK', flush=True)


if __name__ == '__main__':
    main()
