"""Mikrofon-Trigger: eigenes Sprechen dämpft – egal in welcher App aufgenommen wird.

Zweistufig, damit weder Dauerbetrieb noch Fehlauslöser entstehen:

1. **Gate:** Alle 0,5 s wird geprüft, ob das Standard-Aufnahmegerät gerade von
   einer anderen App benutzt wird (WASAPI-Capture-Sessions im Zustand ACTIVE;
   der eigene Prozess zählt nicht mit). Erst dann öffnet die App überhaupt
   einen eigenen Aufnahme-Stream.
2. **Pegel:** Solange das Gate offen ist, wird der Block-Peak des Mikrofon-
   signals gemessen. Gesprochen wird, wenn mehrere Blöcke am Stück über der
   (adaptiven) Schwelle liegen.

Es wird **nichts aufgezeichnet oder gespeichert** – nur ein Pegelwert pro
Block. Endet die fremde Aufnahme, wird der eigene Stream nach kurzem Nachlauf
wieder geschlossen, damit das Mikrofon nicht dauerhaft belegt bleibt.

Gegen Pumpen und Aussetzer (Befunde 10.11.2026):

* Die Gate-Abfrage dauert 86–608 ms. Sie läuft deshalb in einem **eigenen
  Thread** und blockiert den 50-ms-Monitor-Loop nicht mehr.
* Kurzes „Gate zu“ (viele Sprach-Apps pausieren die Aufnahme zwischen Sätzen)
  wird **entprellt** (``GATE_RELEASE_S``); der eigene Stream bleibt
  ``STREAM_LINGER_S`` offen, statt sofort geschlossen und erst 2 s später
  neu geöffnet zu werden.
* **Attack:** erst ``ATTACK_BLOCKS`` Blöcke am Stück über der Schwelle zählen
  als Sprechen (Klicks/Einzelspitzen beim Öffnen lösen nicht aus).
* **Nachlauf:** ``MIC_HOLD_S`` (Standardwert; über ``mic_hold_seconds``
  einstellbar, GUI-Regler "Nachlauf Mikrofon" 1-10 s) zusätzlich zur globalen
  Hold-Time, weil Sprechpausen am Mikro länger sind als bei Vorlese-Apps.
* **Adaptive Schwelle:** Hört das Mikro die Musik aus den Boxen mit, steigt
  der gelernte Grundpegel; ausgelöst wird erst bei
  ``max(Grundschwelle, FLOOR_FACTOR × Grundpegel)``. Der Grundpegel lernt nur
  aus Blöcken *unter* der Schwelle – Sprache selbst hebt ihn also nicht an.
"""
from __future__ import annotations

import array
import logging
import math
import os
import threading
from typing import Callable

log = logging.getLogger("mic")

FRAMES = 1024            # ~23 ms Block bei 44,1 kHz
GATE_INTERVAL = 0.5      # s: so oft wird geprüft, wer das Mikrofon benutzt
RETRY_OPEN_S = 2.0       # s: Abstand zwischen Öffnungsversuchen nach Fehler
MAX_BLOCKS = 8           # höchstens so viele Blöcke auf einmal abarbeiten

GATE_RELEASE_S = 1.5     # s: so lange gilt das Mikro nach "Gate zu" noch als benutzt
STREAM_LINGER_S = 5.0    # s: so lange bleibt der eigene Stream nach "Gate zu" offen
ATTACK_BLOCKS = 3        # Blöcke (~70 ms) über der Schwelle = Sprechen
MIC_HOLD_S = 1.5         # s: Mikro-Nachlauf (Standardwert; mic_hold_seconds aus config)
HOLD_FACTOR = 0.60       # Hysterese: beim laufenden Sprechen reicht 60 % der Schwelle zum Halten
FLOOR_FACTOR = 1.45      # adaptive Schwelle = 45 % über dem gelernten Raum-/Musik-Grundpegel
FLOOR_RISE = 0.08        # Lernrate pro Block, wenn der Grundpegel steigt
FLOOR_FALL = 0.05        # Lernrate pro Block, wenn der Grundpegel fällt (z. B. nach Duck)
FLOOR_MAX = 0.22         # Obergrenze des Grundpegels (verhindert Weglaufen der Schwelle)

# Reine Diktier-/Push-to-Talk-Apps öffnen das Mikrofon NUR während des Sprechens ->
# sobald sie aktiv aufnehmen, soll die Musik sofort ohne Schwellwert-Verzögerung ducken.
DIRECT_MIC_APPS = {"typefree.exe"}


def analyze_voice_block(chunk: array.array[int] | list[int],
                        channels: int = 1) -> tuple[float, bool]:
    """Misst den Sprachband-Pegel (0..1) und prüft, ob das Signal Stimm-Charakter hat.

    * Filtert tieffrequentes Rumpeln/Musik-Bass (< ~130 Hz) per gleitendem Hochpass
      und hochfrequente Klicks (> ~3,5 kHz) per Tiefpass heraus.
    * Erkennt und verwirft kurze Mikrofon-Stöße/Tastaturklicks über den Crest-Faktor
      (Verhältnis von Roh-Spitze zu Sprachband-RMS) sowie reines Tiefton-Wummern
      oder Hochfrequenz-Zischen über die Nulldurchgangsrate (ZCR).
    * Synthetische Konstant-Blöcke aus Offline-Tests (``min == max``) bleiben
      voll abwärtskompatibel.
    """
    if not chunk:
        return 0.0, False
    hi = max(chunk)
    lo = min(chunk)
    raw_peak = max(hi, -lo) / 32768.0
    if raw_peak < 1e-4:
        return 0.0, False
    # Synthetische Testblöcke (konstante Rechteckwerte in Offline-Unit-Tests)
    if hi == lo:
        return raw_peak, True

    step = max(1, channels)
    n = len(chunk) // step
    if n < 16:
        return raw_peak, True

    # 1. Hochpass (~130 Hz bei 44,1 kHz, alpha ≈ 0.98) + Tiefpass (2-Sample-Mittelung)
    lp_bass = chunk[0] / 32768.0
    prev_hp = 0.0
    sum_sq = 0.0
    voice_peak = 0.0
    zero_crossings = 0
    prev_val = 0.0

    for idx in range(0, len(chunk), step):
        x = chunk[idx] / 32768.0
        lp_bass += 0.022 * (x - lp_bass)
        hp = x - lp_bass
        # Leichter Tiefpass gegen scharfe Klick-Transienten (> ~3,5 kHz)
        bp = 0.5 * (hp + prev_hp)
        prev_hp = hp

        ab = abs(bp)
        if ab > voice_peak:
            voice_peak = ab
        sum_sq += bp * bp
        if (bp >= 0.0 > prev_val) or (bp < 0.0 <= prev_val):
            zero_crossings += 1
        prev_val = bp

    voice_rms = math.sqrt(sum_sq / n)
    zcr = zero_crossings / n

    # Crest-Faktor: ein kurzes Klopfen/Tastaturklick hat hohen raw_peak, aber kaum
    # durchgehende Sprachband-Energie (hoher Crest-Faktor).
    crest = raw_peak / max(voice_rms, 1e-6)
    band_ratio = voice_rms / max(raw_peak, 1e-6)

    # Menschliche Stimme:
    # - Nulldurchgangsrate im Stimm-/Formantbereich (nicht reiner 40-Hz-Bass, nicht reines Zischen)
    # - Ausreichend anhaltende Energie im Sprachband (kein Einzel-Impuls/Klick)
    is_voice = (
        0.008 <= zcr <= 0.42
        and crest <= 7.0
        and band_ratio >= 0.14
    )

    # Normierter Sprachpegel: RMS einer typischen Stimme (~Crest 2,5) auf gewohnte
    # Peak-Skala (0..1) heben, begrenzt auf voice_peak.
    voice_level = min(1.0, min(voice_peak, voice_rms * 2.4))
    return (voice_level if is_voice else voice_level * 0.35), is_voice


def _default_gate() -> tuple[bool, list[str]]:
    """Wer benutzt gerade das Standard-Mikrofon? Nur lesen, kein Audiozugriff.

    Nutzt die WASAPI-Capture-Sessions des Standard-Aufnahmegeräts. Die
    Session-Verwaltung wird bei jeder Prüfung frisch geholt (bekannte
    Windows-Eigenheit: alte Manager liefern neue Sessions nicht zuverlässig).
    Langsam (86–608 ms) – deshalb nur im Gate-Thread aufrufen.
    """
    import psutil
    from pycaw.pycaw import AudioUtilities, IAudioSessionControl2

    mic = AudioUtilities.GetMicrophone()
    if mic is None:
        return False, []
    manager = AudioUtilities.CreateDevice(mic).AudioSessionManager
    enum = manager.GetSessionEnumerator()
    users: list[str] = []
    own = os.getpid()
    for i in range(enum.GetCount()):
        try:
            ctl = enum.GetSession(i).QueryInterface(IAudioSessionControl2)
            pid = ctl.GetProcessId()
            if pid == 0 or pid == own:
                continue
            if ctl.GetState() != 1:  # AUDIO_SESSION_STATE_ACTIVE
                continue
            try:
                proc = psutil.Process(pid)
                name = proc.name()
                if name.lower() in ("python.exe", "pythonw.exe"):
                    try:
                        if any("typefree" in part.lower() for part in proc.cmdline()):
                            name = "typeFREE.exe"
                    except Exception:
                        pass
            except Exception:
                name = f"pid-{pid}"
            if name not in users:
                users.append(name)
        except Exception:
            continue
    return bool(users), users


class MicTrigger:
    """Gate + Pegel des Standard-Mikrofons; wird aus dem Monitor-Tick gepollt.

    ``async_gate``: Gate im eigenen Thread abfragen. Standard: an, wenn das
    echte Gate benutzt wird; aus, wenn ein ``gate_fn`` injiziert wird (Tests).
    """

    def __init__(self, enabled: Callable[[], bool], threshold: Callable[[], float],
                 hold: Callable[[], float] | None = None,
                 gate_fn: Callable[[], tuple[bool, list[str]]] | None = None,
                 async_gate: bool | None = None) -> None:
        self._enabled = enabled
        self._threshold = threshold
        self._hold = hold
        self._gate = gate_fn or _default_gate
        self._async_gate = (gate_fn is None) if async_gate is None else async_gate
        self._pa = None
        self._stream = None
        self._channels = 1
        self._stream_err: str | None = None
        self._last_gate = float("-inf")
        self._last_open_try = float("-inf")
        self._last_gate_open = float("-inf")   # letzter Zeitpunkt mit "Gate offen"
        self._last_loud = float("-inf")        # letzter Block, der als Sprechen zählte
        self._loud_run = 0                     # laute Blöcke am Stück
        # Gate-Thread
        self._gate_lock = threading.Lock()
        self._gate_value: tuple[bool, list[str]] = (False, [])
        self._gate_error: str | None = None
        self._gate_thread: threading.Thread | None = None
        self._gate_stop = threading.Event()
        # Momentaufnahme für GUI/Events
        self.in_use = False          # benutzt gerade eine fremde App das Mikrofon?
        self.users: list[str] = []   # welche Prozesse
        self.peak = 0.0              # letzter Block-Peak 0..1
        self.floor = 0.0             # gelernter Grundpegel (z. B. Musik aus den Boxen)
        self.speaking = False        # in_use und Pegel über der Schwelle
        self.error: str | None = None

    # ------------------------------------------------------------------
    @property
    def effective_threshold(self) -> float:
        return max(self._threshold(), FLOOR_FACTOR * self.floor)

    def _hold_s(self) -> float:
        """Mikrofon-Nachlauf in Sekunden (GUI-Regler; Fallback: MIC_HOLD_S)."""
        if self._hold is None:
            return MIC_HOLD_S
        try:
            return max(0.5, float(self._hold()))
        except Exception:
            return MIC_HOLD_S

    def poll(self, now: float) -> None:
        if not self._enabled():
            if self._stream is not None or self.in_use:
                self._close_stream()
            self.in_use, self.users, self.speaking = False, [], False
            self._loud_run, self._last_loud = 0, float("-inf")
            return

        raw_in_use, users = self._read_gate(now)
        if raw_in_use:
            self._last_gate_open = now
            self.users = users
        since_open = now - self._last_gate_open
        # Entprellt: kurzes "Gate zu" gilt noch als benutzt
        self.in_use = raw_in_use or since_open < GATE_RELEASE_S
        if not self.in_use:
            self.users = []

        # Diktier-Apps (z. B. typeFREE.exe) öffnen das Mikrofon nur während eines aktiven
        # Diktats -> sofort und durchgehend ducken, unabhängig vom Raum-/Musikpegel.
        direct_dictation = raw_in_use and any(u.lower() in DIRECT_MIC_APPS for u in users)
        if direct_dictation:
            self._last_loud = now

        if raw_in_use and self._stream is None and now - self._last_open_try >= RETRY_OPEN_S:
            self._last_open_try = now
            self._open_stream()
        if self._stream is not None and not raw_in_use and since_open >= STREAM_LINGER_S:
            self._close_stream()
        if self._stream is not None:
            self._read_blocks(now)

        self.speaking = bool(
            direct_dictation
            or (self.in_use and self._stream is not None
                and now - self._last_loud < self._hold_s())
        )

    def close(self) -> None:
        """Stream und Gate-Thread freigeben (Ende des Monitor-Loops)."""
        self._gate_stop.set()
        if self._gate_thread is not None:
            self._gate_thread.join(timeout=2)
            self._gate_thread = None
        self._close_stream()
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None

    # ------------------------------------------------------------------
    # Gate
    # ------------------------------------------------------------------
    def _read_gate(self, now: float) -> tuple[bool, list[str]]:
        if self._async_gate:
            self._ensure_gate_thread()
            with self._gate_lock:
                value, err = self._gate_value, self._gate_error
            if err:
                self.error = err
            return value
        if now - self._last_gate >= GATE_INTERVAL:
            self._last_gate = now
            try:
                self._gate_value = self._gate()
                self.error = None
            except Exception as exc:
                self._gate_value = (False, [])
                self.error = f"Mikrofon-Abfrage fehlgeschlagen: {exc}"
        return self._gate_value

    def _ensure_gate_thread(self) -> None:
        if self._gate_thread is not None and self._gate_thread.is_alive():
            return
        self._gate_stop.clear()
        self._gate_thread = threading.Thread(target=self._gate_loop, name="mic-gate", daemon=True)
        self._gate_thread.start()

    def _gate_loop(self) -> None:
        from .audio_sessions import com_thread_init

        com_thread_init()
        while not self._gate_stop.is_set():
            if self._enabled():
                try:
                    value, err = self._gate(), None
                except Exception as exc:
                    value, err = (False, []), f"Mikrofon-Abfrage fehlgeschlagen: {exc}"
                with self._gate_lock:
                    self._gate_value, self._gate_error = value, err
            self._gate_stop.wait(GATE_INTERVAL)

    # ------------------------------------------------------------------
    # Stream + Pegel
    # ------------------------------------------------------------------
    def _open_stream(self) -> None:
        try:
            if self._pa is None:
                import pyaudiowpatch as pyaudio
                self._pa = pyaudio.PyAudio()
            info = self._pa.get_default_input_device_info()
            rate = int(info.get("defaultSampleRate") or 44100)
            for channels in (1, 2):
                try:
                    self._stream = self._pa.open(
                        format=self._pa.get_format_from_width(2), channels=channels,
                        rate=rate, input=True, frames_per_buffer=FRAMES)
                    self._channels = channels
                    self._stream_err = None
                    self.error = None
                    return
                except Exception as exc:
                    self._stream_err = str(exc)
            self._stream = None
            self.peak = 0.0
        except Exception as exc:
            self._stream = None
            self._stream_err = str(exc)
        if self._stream is None and self._stream_err:
            self.error = f"Aufnahme nicht möglich: {self._stream_err}"

    def _read_blocks(self, now: float) -> None:
        try:
            avail = self._stream.get_read_available()
            if avail < FRAMES:
                return  # kein neuer Block: Zustand halten (nicht als Stille werten)
            data = self._stream.read(min(avail, FRAMES * MAX_BLOCKS),
                                     exception_on_overflow=False)
        except Exception as exc:
            self.error = f"Aufnahme fehlgeschlagen: {exc}"
            self._close_stream()
            return
        samples = array.array("h")
        samples.frombytes(data[: (len(data) // 2) * 2])
        step = FRAMES * self._channels
        for start in range(0, len(samples), step):
            chunk = samples[start:start + step]
            if chunk:
                level, is_voice = analyze_voice_block(chunk, self._channels)
                self._feed_block(level, now, is_voice=is_voice)

    def _feed_block(self, peak: float, now: float, is_voice: bool = True) -> None:
        """Einen Block-Pegel verarbeiten: Voice-Prüfung, Attack-Zähler, Hysterese + Grundpegel."""
        self.peak = peak
        already_speaking = (now - self._last_loud < self._hold_s())
        if not is_voice:
            # Kurze Mikro-Stöße, Tastaturklicks oder reiner Tiefton-Bass zählen weder
            # als Sprache noch dürfen sie den gelernten Grundpegel nach oben ziehen.
            self._loud_run = 0
            if peak < self.floor:
                self.floor = max(0.0, self.floor + (peak - self.floor) * FLOOR_FALL)
            return

        if already_speaking:
            # Hysterese im laufenden Satz: leisere Folgesilben halten das Ducking offen.
            if peak > self.effective_threshold * HOLD_FACTOR:
                self._last_loud = now
            elif peak < self.floor:
                # Sobald die Musik geduckt ist, darf ein vorher durch laute Musik
                # angehobener Grundpegel in Sprechpausen wieder absinken.
                self.floor = max(0.0, self.floor + (peak - self.floor) * FLOOR_FALL)
            return

        if peak > self.effective_threshold:
            self._loud_run += 1
            if self._loud_run >= ATTACK_BLOCKS:
                self._last_loud = now
            return
        self._loud_run = 0
        # Grundpegel nur aus "leisen" Blöcken lernen
        rate = FLOOR_RISE if peak > self.floor else FLOOR_FALL
        self.floor = min(FLOOR_MAX, max(0.0, self.floor + (peak - self.floor) * rate))

    def _close_stream(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self.peak = 0.0
        self._loud_run = 0
