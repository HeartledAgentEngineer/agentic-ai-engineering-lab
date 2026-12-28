"""Sprachsynthese (Klaus über den vorhandenen Client, Google-Stimmen über OpenRouter) und Abspielen per MCI."""
from __future__ import annotations

import ctypes
import importlib.util
import io
import itertools
import json
import os
import pathlib
import time
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass

from kern import Meldung

_alias_nummern = itertools.count(1)
KLAUS_BELEGT = 'Local\\Klaus.Sprachausgabe'
KLAUS_STOPP = 'Local\\Klaus.Sprachausgabe.Stopp'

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


STIMMEN = {
    'klaus': Stimme('Klaus', google=False),
    'sadaltager': Stimme('Sadaltager', google=True, kennung='Sadaltager'),
    'erinome': Stimme('Erinome', google=True, kennung='Erinome'),
}
STANDARD_STIMME = 'klaus'


class TtsFehler(Meldung):
    """Vorlesen unmöglich. Der Text nennt nie den markierten Inhalt."""


def hermes_ordner() -> pathlib.Path:
    return pathlib.Path(os.environ['LOCALAPPDATA']) / 'hermes'


def lade_client(pfad=None):
    pfad = pathlib.Path(pfad or hermes_ordner() / 'tts' / 'openrouter_mai.py')
    if not pfad.exists():
        raise TtsFehler('Der Klaus-Client openrouter_mai.py fehlt.')
    spec = importlib.util.spec_from_file_location('openrouter_mai', pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def tts_schluessel(env_datei) -> str:
    """Nur der eigene Vorlese-Schlüssel, nie der allgemeine Chat-Schlüssel."""
    try:
        zeilen = pathlib.Path(env_datei).read_text(encoding='utf-8', errors='ignore').splitlines()
    except OSError as fehler:
        raise TtsFehler('Die Schlüsseldatei ist nicht lesbar.') from fehler
    for zeile in zeilen:
        if zeile.startswith('OPENROUTER_TTS_KEY='):
            wert = zeile.split('=', 1)[1].strip().strip('"\'')
            if wert:
                return wert
    raise TtsFehler('Der Vorlese-Schlüssel OPENROUTER_TTS_KEY fehlt.')


class KlausTts:
    dateiendung = 'mp3'

    def __init__(self, client, schluessel):
        self._client = client
        self._schluessel = schluessel

    def vorbereiten(self, text: str) -> str:
        return self._client.vorbereiten(text)

    def erzeuge(self, block: str) -> bytes:
        try:
            daten = self._client.sprechen(block, self._schluessel, self._client.MODELL, self._client.STIMME)
        except SystemExit:   # So meldet der Client Fehler; die Meldung kann Inhalte enthalten.
            raise TtsFehler('OpenRouter hat die Sprachausgabe abgelehnt.') from None
        if not daten:
            raise TtsFehler('OpenRouter lieferte keine Audiodaten.')
        return daten


def openrouter_senden(adresse, nutzlast, schluessel, oeffnen=urllib.request.urlopen,
                      warten=time.sleep, frist=120) -> bytes:
    """POST an OpenRouter. Fehlertexte nennen nur den HTTP-Code, nie Antwortrumpf oder Schlüssel."""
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
                raise TtsFehler(f'OpenRouter hat die Google-Stimme abgelehnt (HTTP {fehler.code}).') from None
            letzter = f'HTTP {fehler.code}'
        except (urllib.error.URLError, OSError):
            letzter = 'keine Verbindung'
    raise TtsFehler(f'Google-Stimme nicht erreichbar ({letzter}).')


def pcm_als_wav(pcm: bytes, rate=PCM_RATE) -> bytes:
    """Verpackt rohes 16-Bit-Mono-PCM als WAV; eine schon fertige WAV bleibt, wie sie ist."""
    if pcm[:4] == b'RIFF':
        return pcm
    puffer = io.BytesIO()
    with wave.open(puffer, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm[:len(pcm) - len(pcm) % 2])
    return puffer.getvalue()


class GoogleTts:
    """Google-Stimme über OpenRouter. `provider.zdr` verlangt einen Anbieter ohne Datenspeicherung
    (laut OpenRouter Google Vertex, mit Safety Retention). Kein stiller Rückfall auf Klaus."""

    dateiendung = 'wav'

    def __init__(self, stimme, schluessel, vorbereiten, senden=openrouter_senden):
        self.stimme = stimme
        self._schluessel = schluessel
        self._vorbereiten = vorbereiten
        self._senden = senden

    def vorbereiten(self, text: str) -> str:
        return self._vorbereiten(text)

    def erzeuge(self, block: str) -> bytes:
        nutzlast = {'model': GOOGLE_MODELL, 'voice': self.stimme, 'input': block,
                    'response_format': 'pcm', 'provider': {'zdr': True}}
        try:
            pcm = self._senden(OPENROUTER_SPRACHE, nutzlast, self._schluessel)
        except TtsFehler:
            raise
        except Exception:   # Fremde Fehlertexte können Inhalte enthalten.
            raise TtsFehler('Die Google-Stimme ist fehlgeschlagen.') from None
        if not pcm:
            raise TtsFehler('OpenRouter lieferte für die Google-Stimme keine Audiodaten.')
        return pcm_als_wav(pcm)


def echtes_tts(name=STANDARD_STIMME, lade=lade_client):
    """TTS für die gewählte Stimme; Unbekanntes wird Klaus. Alle nutzen nur OPENROUTER_TTS_KEY."""
    client = lade()
    schluessel = tts_schluessel(client.ENV)
    stimme = STIMMEN.get(name, STIMMEN[STANDARD_STIMME])
    if stimme.google:
        return GoogleTts(stimme.kennung, schluessel, client.vorbereiten)
    return KlausTts(client, schluessel)


def _mci_senden(befehl: str) -> tuple[int, str]:
    puffer = ctypes.create_unicode_buffer(256)
    fehler = ctypes.windll.winmm.mciSendStringW(befehl, puffer, 255, None)
    return fehler, puffer.value


class MciSpieler:
    """Spielt eine MP3- oder WAV-Datei. Alle Aufrufe müssen aus demselben Faden kommen."""

    def __init__(self, mci=_mci_senden):
        self._mci = mci
        self.alias = f'klaus{next(_alias_nummern)}'
        self._laenge = None

    def _pflicht(self, befehl: str) -> None:
        fehler, _ = self._mci(befehl)
        if fehler:
            raise TtsFehler(f'Audio-Wiedergabe fehlgeschlagen (MCI {fehler}).')

    def oeffnen(self, pfad) -> None:
        self._laenge = None
        self._pflicht(f'open "{pfad}" type mpegvideo alias {self.alias}')

    def spielen(self) -> None:
        self._pflicht(f'play {self.alias}')

    def anteil(self):
        """Wie weit das Stück gespielt ist (0 bis 1); None, wenn MCI es nicht sagt."""
        if self._laenge is None:
            self._mci(f'set {self.alias} time format milliseconds')
            fehler, text = self._mci(f'status {self.alias} length')
            if fehler or not text.strip().isdigit() or int(text) <= 0:
                return None
            self._laenge = int(text)
        fehler, text = self._mci(f'status {self.alias} position')
        if fehler or not text.strip().isdigit():
            return None
        return min(1.0, int(text) / self._laenge)

    def laeuft(self) -> bool:
        _, zustand = self._mci(f'status {self.alias} mode')
        return zustand.lower() in ('playing', 'paused', 'seeking', 'not ready')

    def pausieren(self) -> None:
        self._mci(f'pause {self.alias}')

    def fortsetzen(self) -> None:
        self._mci(f'resume {self.alias}')

    def stoppen(self) -> None:
        self._mci(f'stop {self.alias}')

    def schliessen(self) -> None:
        self._laenge = None
        self._mci(f'close {self.alias}')


class KlausSignal:
    """Gemeinsames Signal gegen überlagerte Klaus-Ausgaben.

    Der Mutex `Local\\Klaus.Sprachausgabe` existiert, solange vorgelesen wird. Das
    Ereignis `Local\\Klaus.Sprachausgabe.Stopp` (automatisch zurückgesetzt) beendet
    die Ausgabe von außen.
    """

    def __init__(self):
        from ctypes import wintypes
        self._k = ctypes.WinDLL('kernel32', use_last_error=True)
        self._k.CreateMutexW.restype = wintypes.HANDLE
        self._k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        self._k.CreateEventW.restype = wintypes.HANDLE
        self._k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        self._k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._k.WaitForSingleObject.restype = wintypes.DWORD
        self._k.CloseHandle.argtypes = [wintypes.HANDLE]
        self._ereignis = self._k.CreateEventW(None, False, False, KLAUS_STOPP)

    def belegen(self):
        return self._k.CreateMutexW(None, False, KLAUS_BELEGT)

    def freigeben(self, handle) -> None:
        if handle:
            self._k.CloseHandle(handle)

    def stopp_gesetzt(self) -> bool:
        return bool(self._ereignis) and self._k.WaitForSingleObject(self._ereignis, 0) == 0
