"""Convert stdin text to speech using the existing OpenRouter TTS client with fast chunk streaming.

Stimmen wie in readFREE: Klaus (Microsoft MAI-Voice, MP3) bleibt Standard; Sadaltager und
Erinome kommen aus Googles gemini-3.8-flash-lite-tts und liefern rohes PCM, das hier als WAV
verpackt wird. Kein stiller Rueckfall: eine unbekannte Stimme bricht mit Meldung ab.

Der Klaus-Client (%LOCALAPPDATA%\\hermes\\tts\\openrouter_mai.py) wird erst zur Laufzeit
geladen - so ist dieses Modul auch ohne Installation importierbar (Tests, CI).
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass

ABKUERZUNGEN = [
    'z. B.', 'z.B.', 'd. h.', 'd.h.', 'bzw.', 'usw.', 'ca.', 'Dr.', 'Prof.',
    'Nr.', 'vs.', 'vgl.', 'inkl.', 'evtl.', 'e.g.', 'i.e.', 'etc.', 'Abb.', 'Tab.',
]

OPENROUTER_SPRACHE = 'https://openrouter.ai/api/v1/audio/speech'
GOOGLE_MODELL = 'google/gemini-3.8-flash-lite-tts'
PCM_RATE = 24000          # Google liefert rohes PCM: 16 Bit, mono, 24 kHz
WIEDERHOLEN_BEI = (429, 500, 502, 503, 504)
VERSUCHE = 3              # ein Aufruf und zwei Wiederholungen, gewartet wird 2 s, dann 4 s


@dataclass(frozen=True)
class Stimme:
    anzeige: str
    google: bool
    kennung: str = ''     # Stimmenname bei OpenRouter; Klaus nimmt Modell und Stimme aus seinem Client

    @property
    def endung(self) -> str:
        return 'wav' if self.google else 'mp3'


STIMMEN = {
    'klaus': Stimme('Klaus', google=False),
    'sadaltager': Stimme('Sadaltager', google=True, kennung='Sadaltager'),
    'erinome': Stimme('Erinome', google=True, kennung='Erinome'),
}
STANDARD_STIMME = 'klaus'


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


def beschleunigen(ffmpeg: str, quelle: Path, ziel: Path, tempo: float, endung: str = 'mp3') -> None:
    """Aendert das Tempo einer Audiodatei mit ffmpeg, die Tonhoehe bleibt gleich."""
    kodec = ['-c:a', 'libmp3lame', '-q:a', '3'] if endung == 'mp3' else ['-c:a', 'pcm_s16le', '-ar', str(PCM_RATE)]
    subprocess.run(
        [ffmpeg, '-v', 'error', '-y', '-i', str(quelle), '-filter:a', f'atempo={tempo}', *kodec, str(ziel)],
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


def openrouter_senden(adresse, nutzlast, schluessel, oeffnen=urllib.request.urlopen,
                      warten=time.sleep, frist=120) -> bytes:
    """POST an OpenRouter. Fehlertexte nennen nur den HTTP-Code, nie Antwortrumpf oder Schluessel."""
    anfrage = urllib.request.Request(
        adresse, data=json.dumps(nutzlast).encode('utf-8'), method='POST',
        headers={'Authorization': f'Bearer {schluessel}', 'Content-Type': 'application/json'})
    letzter = 'keine Verbindung'
    for versuch in range(VERSUCHE):
        if versuch:
            warten(2 * versuch)
        try:
            with oeffnen(anfrage, timeout=frist) as antwort:
                return antwort.read()
        except urllib.error.HTTPError as fehler:
            if fehler.code not in WIEDERHOLEN_BEI:
                raise SystemExit(f'OpenRouter hat die Google-Stimme abgelehnt (HTTP {fehler.code})') from None
            letzter = f'HTTP {fehler.code}'
        except (urllib.error.URLError, OSError):
            letzter = 'keine Verbindung'
    raise SystemExit(f'Die Google-Stimme ist nicht erreichbar ({letzter})')


def pcm_als_wav(pcm: bytes, rate=PCM_RATE) -> bytes:
    """Verpackt rohes 16-Bit-Mono-PCM als WAV; eine schon fertige WAV bleibt, wie sie ist.

    Die Rate ist eine Annahme (readFREE misst 24 kHz als noch nicht live bestaetigt): Ist sie
    falsch, klingt die Stimme zu hoch oder zu tief - das ist hoerbar, aber kein Datenfehler.
    """
    if pcm[:4] == b'RIFF':
        return pcm
    puffer = io.BytesIO()
    with wave.open(puffer, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm[:len(pcm) - len(pcm) % 2])
    return puffer.getvalue()


def sprechen_google(block: str, schluessel: str, kennung: str, senden=openrouter_senden) -> bytes:
    """Spricht einen Block mit einer Google-Stimme und liefert WAV; Fehler nennen nie den Inhalt."""
    nutzlast = {'model': GOOGLE_MODELL, 'voice': kennung, 'input': block,
                'response_format': 'pcm', 'provider': {'zdr': True}}
    try:
        pcm = senden(OPENROUTER_SPRACHE, nutzlast, schluessel)
    except SystemExit:
        raise
    except Exception:   # Fremde Fehlertexte koennen Inhalte enthalten.
        raise SystemExit('Die Google-Stimme ist fehlgeschlagen') from None
    if not pcm:
        raise SystemExit('OpenRouter lieferte fuer die Google-Stimme keine Audiodaten')
    return pcm_als_wav(pcm)


def zusammenfuegen(ffmpeg: str, listing: Path, ziel: Path, endung: str = 'mp3') -> None:
    """Haengt die Teile per ffmpeg aneinander; MP3 wird kopiert, WAV neu als PCM geschrieben."""
    kodec = ['-c', 'copy'] if endung == 'mp3' else ['-c:a', 'pcm_s16le', '-ar', str(PCM_RATE)]
    subprocess.run(
        [ffmpeg, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing), *kodec, str(ziel)],
        check=True, capture_output=True,
    )


def lese_argumente(args):
    """Zielpfad, --tempo und --stimme in beliebiger Reihenfolge; unbekannte Stimme bricht ab."""
    ziel = None
    tempo = 1.0
    stimme = STANDARD_STIMME
    rest = list(args)
    while rest:
        arg = rest.pop(0)
        if arg == '--tempo':
            if not rest:
                raise SystemExit('Tempo muss eine Zahl sein')
            try:
                tempo = float(rest.pop(0))
            except ValueError:
                raise SystemExit('Tempo muss eine Zahl sein') from None
        elif arg == '--stimme':
            if not rest:
                raise SystemExit('Stimme fehlt (klaus, sadaltager, erinome)')
            stimme = rest.pop(0).strip().lower()
            if stimme not in STIMMEN:
                raise SystemExit(f'Unbekannte Stimme: {stimme} (erlaubt: {", ".join(STIMMEN)})')
        elif ziel is None:
            ziel = arg
        else:
            raise SystemExit('Output path required')
    if ziel is None:
        raise SystemExit('Output path required')
    if not 0.5 <= tempo <= 2.0:
        raise SystemExit('Tempo muss zwischen 0.5 und 2.0 liegen')
    return Path(ziel), tempo, STIMMEN[stimme]


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else list(argv)
    output, tempo, stimme = lese_argumente(args)
    text = sys.stdin.buffer.read().decode('utf-8-sig').strip()
    if not text:
        raise SystemExit('Kein Text zum Vorlesen')
    client = lade_client()
    schluessel = tts_schluessel(client.ENV)   # Never silently fall back to the general chat key.
    vorbereitet = client.vorbereiten(text)
    chunks = stueckeln_fein(vorbereitet)
    if not chunks:
        raise SystemExit('Kein Text zum Vorlesen')

    # Session directory for streaming audio parts
    session_dir = output.parent / f'session_{output.stem}'
    session_dir.mkdir(parents=True, exist_ok=True)
    # Der gesprochene Text bleibt lesbar: das Fenster schneidet daraus je Abschnitt den
    # Charakterbereich heraus und markiert die passenden Woerter im Screenshot.
    (session_dir / 'vorbereitet.txt').write_text(vorbereitet, encoding='utf-8')

    pieces = []
    suchpos = 0
    for index, chunk in enumerate(chunks):
        anfang = vorbereitet.find(chunk, suchpos)
        if anfang < 0:
            anfang = suchpos
        suchpos = anfang + len(chunk)
        part = session_dir / f'{index:04d}.{stimme.endung}'
        if stimme.google:
            audio = sprechen_google(chunk, schluessel, stimme.kennung)
        else:
            audio = sprechen_klaus(client, chunk, schluessel)
        if tempo == 1.0:
            part.write_bytes(audio)
        else:
            roh = session_dir / f'{index:04d}.roh.{stimme.endung}'
            roh.write_bytes(audio)
            try:
                beschleunigen(client.ffmpeg_pfad(), roh, part, tempo, stimme.endung)
            finally:
                roh.unlink(missing_ok=True)
        pieces.append(part)
        # Flush immediately so the player can start playing Chunk 0 in < 1.5s
        print(f'CHUNK:{part.resolve()}|{anfang}|{len(chunk)}', flush=True)

    # Produce the concatenated single audio file as well
    if len(pieces) == 1:
        output.write_bytes(pieces[0].read_bytes())
    else:
        listing = session_dir / 'list.txt'
        listing.write_text('\n'.join("file '" + p.as_posix() + "'" for p in pieces), encoding='utf-8')
        zusammenfuegen(client.ffmpeg_pfad(), listing, output, stimme.endung)

    if not output.exists() or output.stat().st_size == 0:
        raise SystemExit('Audiodatei ist leer')
    print('OK', flush=True)


if __name__ == '__main__':
    main()
