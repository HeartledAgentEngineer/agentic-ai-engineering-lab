"""Optionaler PC-Audio-Broadcaster: WASAPI-Loopback -> ffmpeg (MP3) -> HTTP -> Sonos.

Ablauf
------
1. ``pyaudiowpatch`` greift das Windows-Standardausgabegerät per WASAPI-Loopback ab.
2. Ein Writer-Thread füttert ``ffmpeg`` in Echtzeit-Takt mit PCM. Spielt am PC
   nichts, liefert WASAPI-Loopback gar keine Daten – dann wird Stille
   eingefügt, damit der MP3-Stream nie abreißt (sonst trennt Sonos).
3. ``ffmpeg`` encodiert nach MP3 (``-flush_packets 1``, minimaler Buffer).
4. Ein aiohttp-Server verteilt die MP3-Bytes an alle Clients
   (``http://<lan-ip>:8765/pc_stream.mp3``). Langsame Clients verlieren alte
   Pakete statt Latenz aufzubauen.

Hinweis: Sonos puffert Radio-Streams intern einige Sekunden – der Stream hat
daher prinzipbedingt ~2–5 s Verzögerung. Für die Ducking-Steuerung spielt das
keine Rolle (die läuft über die Control-Plane, nicht über den Stream).
"""
from __future__ import annotations

import asyncio
import logging
import queue
import shutil
import subprocess
import threading
import time
from pathlib import Path

from aiohttp import web

log = logging.getLogger("stream")

STREAM_PATH = "/pc_stream.mp3"
MUTE_FLAG = Path(__file__).resolve().parent.parent / "stream_muted.flag"


class StreamServer:
    def __init__(self, port: int = 8765, bitrate: str = "192k") -> None:
        self.port = port
        self.bitrate = bitrate
        self._pa = None
        self._pa_stream = None
        self._ffmpeg: subprocess.Popen | None = None
        self._pcm_queue: "queue.Queue[bytes]" = queue.Queue(maxsize=200)
        self._threads: list[threading.Thread] = []
        self._running = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._runner: web.AppRunner | None = None
        self._clients: set[asyncio.Queue] = set()
        self.clients_total = 0
        self.last_client_seen = 0.0
        self.capture_info = ""
        self._mute_vorher: bool | None = None
        # Nach einem Absturz waehrend eines Streams kann der PC stumm zurueckbleiben
        if MUTE_FLAG.exists():
            log.warning("Stream-Merker gefunden (Absturz?) - hebe lokale Stummschaltung auf")
            self._mute_vorher = False
            self._unmute_local()

    # ------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._running.is_set()

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def url(self, lan_ip: str) -> str:
        return f"http://{lan_ip}:{self.port}{STREAM_PATH}"

    def start(self) -> None:
        if self.running:
            return
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg nicht gefunden – bitte installieren (winget install ffmpeg)")
        import pyaudiowpatch as pyaudio

        self._pa = pyaudio.PyAudio()
        dev = self._pa.get_default_wasapi_loopback()
        channels = int(dev["maxInputChannels"]) or 2
        rate = int(dev["defaultSampleRate"])
        self.capture_info = f"{dev['name']} ({rate} Hz, {channels} ch)"
        self._frame_bytes = channels * 2
        self._rate = rate
        log.info("Loopback: %s", self.capture_info)

        # Eingang = natives Mix-Format des Geräts, Ausgang = 44.1 kHz Stereo MP3
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error",
               "-f", "s16le", "-ac", str(channels), "-ar", str(rate), "-i", "pipe:0",
               "-ac", "2", "-ar", "44100",
               "-f", "mp3", "-b:a", self.bitrate, "-flush_packets", "1", "pipe:1"]
        self._ffmpeg = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            bufsize=0, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        def on_audio(in_data, frame_count, time_info, status):
            try:
                self._pcm_queue.put_nowait(in_data)
            except queue.Full:
                pass  # ffmpeg hängt hinterher -> lieber droppen als Latenz aufbauen
            return (None, pyaudio.paContinue)

        self._pa_stream = self._pa.open(
            format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
            input_device_index=dev["index"], frames_per_buffer=rate // 100,  # 10 ms
            stream_callback=on_audio)

        self._running.set()
        self._start_thread(self._pcm_writer, "stream-pcm")
        self._start_thread(self._mp3_reader, "stream-mp3")
        self._start_thread(self._http_thread, "stream-http")
        self._pa_stream.start_stream()
        self._mute_local()

    def stop(self) -> None:
        self._unmute_local()
        if not self.running:
            return
        self._running.clear()
        try:
            if self._pa_stream:
                self._pa_stream.stop_stream()
                self._pa_stream.close()
            if self._pa:
                self._pa.terminate()
        except Exception:
            pass
        self._pa_stream = self._pa = None
        if self._ffmpeg:
            try:
                self._ffmpeg.stdin.close()  # type: ignore[union-attr]
            except Exception:
                pass
            try:
                self._ffmpeg.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                self._ffmpeg.kill()
            self._ffmpeg = None
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._shutdown_http(), self._loop)
        for t in self._threads:
            t.join(timeout=2)
        self._threads.clear()
        while not self._pcm_queue.empty():
            self._pcm_queue.get_nowait()
        log.info("Stream beendet")

    # ------------------------------------------------------------------
    # Lokale Stummschaltung: der Loopback nimmt trotzdem weiter auf (gemessen
    # 11.11.2026), so hoert man den Ton nur aus den Sonos statt doppelt am PC.
    def _mute_local(self) -> None:
        try:
            from .audio_sessions import com_thread_init
            com_thread_init()
            from pycaw.pycaw import AudioUtilities
            vol = AudioUtilities.GetSpeakers().EndpointVolume
            self._mute_vorher = bool(vol.GetMute())
            MUTE_FLAG.write_text("1", encoding="ascii")
            vol.SetMute(1, None)
            log.info("PC lokal stummgeschaltet (Ton nur auf Sonos)")
        except Exception as exc:
            self._mute_vorher = None
            log.warning("Lokales Stummschalten nicht möglich: %s", exc)

    def _unmute_local(self) -> None:
        vorher, self._mute_vorher = self._mute_vorher, None
        try:
            MUTE_FLAG.unlink(missing_ok=True)
        except Exception:
            pass
        if vorher is None:
            return
        try:
            from .audio_sessions import com_thread_init
            com_thread_init()
            from pycaw.pycaw import AudioUtilities
            vol = AudioUtilities.GetSpeakers().EndpointVolume
            vol.SetMute(1 if vorher else 0, None)
            if not vorher:
                log.info("PC-Lautsprecher wieder aktiv")
        except Exception as exc:
            log.warning("Lautsprecher-Wiederherstellung fehlgeschlagen: %s", exc)

    def _start_thread(self, fn, name: str) -> None:
        t = threading.Thread(target=fn, name=name, daemon=True)
        self._threads.append(t)
        t.start()

    def _pcm_writer(self) -> None:
        """Hält ffmpeg im Echtzeit-Takt am Laufen und füllt Lücken mit Stille."""
        assert self._ffmpeg and self._ffmpeg.stdin
        stdin = self._ffmpeg.stdin
        bytes_per_sec = self._rate * self._frame_bytes
        t0 = time.monotonic()
        written = 0
        while self.running:
            try:
                chunk = self._pcm_queue.get(timeout=0.02)
            except queue.Empty:
                # Keine Loopback-Daten (PC still). Auf Echtzeit auffüllen.
                behind = (time.monotonic() - t0) * bytes_per_sec - written
                if behind <= bytes_per_sec * 0.02:
                    continue
                n = int(behind) - int(behind) % self._frame_bytes
                chunk = b"\x00" * n
            else:
                # Daten vorhanden. Waren wir weit voraus (Stille + spät eintreffende Daten),
                # Zeitbasis neu setzen statt Drift aufzubauen.
                ahead = written - (time.monotonic() - t0) * bytes_per_sec
                if ahead > bytes_per_sec * 0.25:
                    t0, written = time.monotonic(), 0
            try:
                stdin.write(chunk)
            except (BrokenPipeError, OSError, ValueError):
                break
            written += len(chunk)

    def _mp3_reader(self) -> None:
        assert self._ffmpeg and self._ffmpeg.stdout
        out = self._ffmpeg.stdout
        while self.running:
            data = out.read(4096)
            if not data:
                break
            loop = self._loop
            if loop and self._clients:
                loop.call_soon_threadsafe(self._broadcast, data)

    def _broadcast(self, data: bytes) -> None:
        for q in list(self._clients):
            if q.full():
                try:
                    q.get_nowait()  # ältestes Paket verwerfen -> Latenz bleibt klein
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(data)

    # ------------------------------------------------------------------
    def _http_thread(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        app = web.Application()
        app.router.add_get(STREAM_PATH, self._handle)
        self._runner = web.AppRunner(app, access_log=None)
        loop.run_until_complete(self._runner.setup())
        site = web.TCPSite(self._runner, "0.0.0.0", self.port)
        try:
            loop.run_until_complete(site.start())
            log.info("HTTP-Stream lauscht auf Port %d", self.port)
            loop.run_forever()
        except OSError as exc:
            log.error("Port %d nicht verfügbar: %s", self.port, exc)
            self._running.clear()
        finally:
            loop.close()
            self._loop = None

    async def _shutdown_http(self) -> None:
        for q in list(self._clients):
            q.put_nowait(None)
        if self._runner:
            await self._runner.cleanup()
        asyncio.get_running_loop().stop()

    async def _handle(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(headers={
            "Content-Type": "audio/mpeg",
            "Cache-Control": "no-cache, no-store",
            "Connection": "close",
            "icy-name": "PC Audio",
        })
        await resp.prepare(request)
        if request.method == "HEAD":
            return resp
        q: asyncio.Queue = asyncio.Queue(maxsize=64)  # ~64 x 4 KB ≈ 10 s @192k Obergrenze
        self._clients.add(q)
        self.clients_total += 1
        log.info("Client verbunden: %s", request.remote)
        try:
            while True:
                chunk = await q.get()
                if chunk is None:
                    break
                await resp.write(chunk)
                self.last_client_seen = time.monotonic()
        except (ConnectionResetError, ConnectionAbortedError, asyncio.CancelledError):
            pass
        finally:
            self._clients.discard(q)
            self.last_client_seen = time.monotonic()
            log.info("Client getrennt: %s", request.remote)
        return resp
