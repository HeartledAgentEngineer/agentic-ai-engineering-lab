"""Verdrahtung: AudioMonitor (State-Machine) -> Sonos + lokales Spotify-Ducking.

Die Engine ist GUI-unabhängig und kann auch headless laufen:
    python -m src.main --headless
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

import requests

from .audio_monitor import AudioMonitor, State
from .audio_sessions import SessionScanner, com_thread_init
from .config import MODE_PAUSE, Config
from .local_ducker import LocalAppDucker
from .mic_monitor import MicTrigger
from .recovery import RecoveryStore
from .sonos_controller import PLAYING_STATES, SonosController, local_ip_towards
from .stream_server import StreamServer

log = logging.getLogger("engine")

LOCAL_MUSIC_APPS = {"spotify.exe"}


class StreamError(RuntimeError):
    """Verständliche Fehlermeldung für die GUI (statt roher HTTP-Ausnahme)."""


def _unreachable(exc: BaseException) -> bool:
    """Box nimmt keine Verbindung an / antwortet nicht (Schlaf, aus, WLAN weg)."""
    return isinstance(exc, (requests.exceptions.ConnectionError, requests.exceptions.Timeout,
                            TimeoutError, ConnectionError))


class Engine:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.recovery = RecoveryStore()
        self.sonos = SonosController(cfg.duck_volume_percent, cfg.restore_ramp_seconds,
                                     static_ips=cfg.sonos_ips, recovery=self.recovery)
        # Antwortet eine Gruppe wiederholt nicht, liest der Controller die Topologie neu ein
        self.sonos.request_rediscover = self.refresh_sonos_async
        self.local = LocalAppDucker(
            process_names=lambda: LOCAL_MUSIC_APPS,
            level=lambda: self.cfg.spotify_duck_percent / 100.0,
            ramp_seconds=lambda: self.cfg.restore_ramp_seconds,
            enabled=lambda: self.cfg.spotify_local_enabled,
            recovery=self.recovery,
        )
        self.mic = MicTrigger(
            enabled=lambda: self.cfg.mic_enabled,
            threshold=lambda: self.cfg.mic_threshold,
            hold=lambda: self.cfg.mic_hold_seconds,
        )
        self.monitor = AudioMonitor(
            triggers=lambda: self.cfg.trigger_apps,
            threshold=lambda: self.cfg.threshold,
            hold_time=lambda: self.cfg.hold_time_seconds,
            on_speech_start=self._on_speech_start,
            on_speech_end=self._on_speech_end,
            mic=self.mic,
        )
        self.monitor.tick_hooks.append(self.local.tick)
        self.stream = StreamServer(cfg.stream_port, cfg.stream_bitrate)
        self.stream_uid: str | None = None
        self._stream_started_at = 0.0
        self.events: deque[str] = deque(maxlen=200)
        self._discover_lock = threading.Lock()
        self.discovering = False
        self._watchdog_stop = threading.Event()
        self._sync_params()

    # ------------------------------------------------------------------
    def start(self) -> None:
        self._recover_after_crash()
        self.monitor.start()
        self.sonos.start_poller()
        self.refresh_sonos_async()
        threading.Thread(target=self._watchdog, name="engine-watchdog", daemon=True).start()
        self._event("Engine gestartet")

    def shutdown(self) -> None:
        t0 = time.perf_counter()

        def phase(name: str) -> None:
            log.debug("Shutdown %-14s %6.0f ms", name, (time.perf_counter() - t0) * 1000)

        self._watchdog_stop.set()
        if self.stream.running:
            self.stop_stream()
        phase("stream")
        self.monitor.stop()
        phase("monitor")
        # Lokale Sessions sofort zurücksetzen (eigener COM-Kontext in diesem Thread)
        com_thread_init()
        try:
            scanner = SessionScanner()
            self.local.restore_now(scanner.scan())
            scanner.close()
        except Exception:
            log.exception("Lokales Restore beim Beenden fehlgeschlagen")
        phase("lokal")
        self.sonos.stop()
        phase("sonos")
        self.cfg.save()
        log.info("Beendet nach %.0f ms", (time.perf_counter() - t0) * 1000)

    def _recover_after_crash(self) -> None:
        if self.recovery.pending("sonos") or self.recovery.pending("local"):
            self._event("Wiederherstellung nach unsauberem Beenden …")
            self.sonos.recover()
            com_thread_init()
            self.local.recover(SessionScanner().scan())

    # ------------------------------------------------------------------
    # Sonos-Topologie
    # ------------------------------------------------------------------
    def refresh_sonos_async(self, done=None) -> None:
        def run():
            if self._discover_lock.acquire(blocking=False):
                self.discovering = True
                try:
                    groups = self.sonos.discover()
                    self._event(f"Sonos: {len(groups)} Gruppe(n) gefunden")
                except Exception as exc:
                    self._event(f"Sonos-Suche fehlgeschlagen: {exc}")
                finally:
                    self.discovering = False
                    self._discover_lock.release()
            if done:
                done()

        threading.Thread(target=run, name="sonos-discover", daemon=True).start()

    # ------------------------------------------------------------------
    # Zustandswechsel aus dem Monitor-Thread (müssen schnell sein)
    # ------------------------------------------------------------------
    def _on_speech_start(self, app: str) -> None:
        if not self.cfg.master_active:
            return
        self._sync_params()
        if self.cfg.sonos_enabled:
            if self.cfg.mode == MODE_PAUSE:
                self.sonos.pause()
            else:
                self.sonos.duck()
        if self.cfg.spotify_local_enabled:
            self.local.duck()
        art = "Sprache" if app == "Mikrofon" else "Sound"
        self._event(f"▼ {art} erkannt ({app})")

    def _on_speech_end(self) -> None:
        # release_all statt restore/resume: macht genau das rückgängig, was passiert ist –
        # auch wenn der Modus während des Sprechens umgestellt wurde.
        self.sonos.release_all()
        self.local.restore()
        self._event("▲ Stille – Musik zurück")

    def _sync_params(self) -> None:
        self.sonos.duck_volume_percent = int(self.cfg.duck_volume_percent)
        self.sonos.restore_ramp_seconds = float(self.cfg.restore_ramp_seconds)
        if self.cfg.sonos_all_groups:
            self.sonos.selected_uids = set()
        else:
            # Leere explizite Auswahl = keine Gruppe (Platzhalter, der nie matcht)
            self.sonos.selected_uids = set(self.cfg.sonos_groups) or {"<keine>"}

    # ------------------------------------------------------------------
    # Bedienung (GUI)
    # ------------------------------------------------------------------
    def set_master_active(self, active: bool) -> None:
        self.cfg.master_active = active
        if not active:
            self.monitor.force_idle()
            self.sonos.release_all()
            self.local.restore()
        self._event("Master AKTIV" if active else "Bypass – keine Eingriffe")
        self.cfg.save()

    def apply_config(self) -> None:
        self._sync_params()
        self.cfg.save()

    def emergency_stop(self) -> None:
        """Sonos Sofort-Stopp: alle Ziel-Gruppen (bzw. die Stream-Gruppe) sofort stumm."""
        t0 = time.perf_counter()
        uids = None
        if self.stream_uid:
            uids = list({*self._target_uids(), self.stream_uid})
        self.sonos.stop_now(uids)
        if self.stream.running:
            self.stream.stop()
            self._end_stream_state()
        self._event(f"■ Sofort-Stopp ({(time.perf_counter() - t0) * 1000:.0f} ms)")

    def _pc_media_active(self) -> str | None:
        """Gibt gerade eine Trigger-App (z. B. Browser mit YouTube) hörbar Ton aus?"""
        from .audio_monitor import NEVER_TRIGGER
        triggers = {t.lower() for t in self.cfg.trigger_apps} - NEVER_TRIGGER
        thr = float(self.cfg.threshold)
        for name, peak in dict(self.monitor.process_peaks).items():
            if name in triggers and peak > thr:
                return name
        return None

    def media_key_pause(self) -> str:
        """Funktionstaste 'Pause' / Taskleisten-Button: steuert NUR Sonos.

        * Spielt Sonos (oder hat die Auto-Pause pausiert) -> dauerhaft pausieren
          (die Auto-Pause setzt danach nicht wieder fort).
        * Spielt nichts und ein PC-Medium (YouTube o. ä.) ist hörbar -> Sonos
          bleibt aus (kein versehentlicher Start mitten ins Video).
        * Sonst -> Sonos starten.
        Rückgabe: "pause" | "blocked" | "play" | "none".
        """
        targets = set(self._target_uids())
        groups = [g for g in self.sonos.groups() if g.uid in targets] or self.sonos.groups()
        if not groups:
            return "none"
        playing = [g for g in groups if g.transport_state in PLAYING_STATES]
        auto_paused = [g for g in groups if g.paused_by_us]
        if playing or auto_paused:
            for g in playing:
                self.sonos.toggle_play_pause(g.uid)
            for g in auto_paused:
                rt = self.sonos.get_runtime(g.uid)
                if rt is not None:
                    rt.paused_by_us = False   # bleibt pausiert, kein Auto-Fortsetzen
            self._event("⏸ Pause-Taste: Sonos pausiert")
            return "pause"
        app = self._pc_media_active()
        if app:
            self._event(f"⏸ Pause-Taste: {app} spielt gerade – Sonos bleibt aus")
            return "blocked"
        for g in groups:
            self.sonos.toggle_play_pause(g.uid)
        self._event("▶ Pause-Taste: Sonos gestartet")
        return "play"

    def _target_uids(self) -> list[str]:
        return [g.uid for g in self.sonos.groups()
                if not self.sonos.selected_uids or g.uid in self.sonos.selected_uids]

    # ------------------------------------------------------------------
    # PC -> Sonos Stream
    # ------------------------------------------------------------------
    def start_stream(self, uid: str) -> str:
        """Stream starten. Antwortet der Coordinator nicht (Akku-Box schläft, Gruppe
        umgebaut), wird die Topologie einmal neu eingelesen und erneut versucht."""
        rt = self.sonos.get_runtime(uid)
        if rt is None:
            raise KeyError("Gruppe nicht gefunden")
        boxen = {rt.info.uid, *(m.uid for m in rt.info.members)}
        try:
            return self._start_stream_once(uid)
        except Exception as exc:
            if not _unreachable(exc):
                raise
            log.info("Stream: %s (%s) antwortet nicht – lese Sonos neu ein",
                     rt.info.name, rt.info.coordinator_ip)
        self._event("Box antwortet nicht – lese Sonos-Gruppen neu ein …")
        self._rediscover_blocking()
        neu = self._find_group(uid, boxen)
        if neu is None:
            raise StreamError(f"Die Gruppe „{rt.info.name}“ ist gerade nicht erreichbar – "
                              "schläft eine Box (Akku)? Kurz die Taste drücken oder auf die "
                              "Ladeschale stellen, dann erneut starten.")
        try:
            return self._start_stream_once(neu.uid)
        except Exception as exc:
            if not _unreachable(exc):
                raise
            raise StreamError(f"{neu.name} ({neu.coordinator_ip}) antwortet nicht – schläft "
                              "die Box (Akku)? Kurz die Taste drücken oder auf die Ladeschale "
                              "stellen, dann erneut starten.") from exc

    def _start_stream_once(self, uid: str) -> str:
        rt = self.sonos.get_runtime(uid)
        if rt is None:
            raise KeyError("Gruppe nicht gefunden")
        lan_ip = local_ip_towards(rt.info.coordinator_ip)
        self.stream.start()
        url = self.stream.url(lan_ip)
        # Gruppe vom Ducking ausnehmen – sonst würde der Stream sich selbst leiser drehen
        self.sonos.excluded_uids.add(uid)
        self.stream_uid = uid
        self._stream_started_at = time.monotonic()
        try:
            self.sonos.play_uri(uid, url, title="PC Audio")
        except Exception as exc:
            if _unreachable(exc):
                # Box nimmt nichts an -> kein Stopp-Befehl hinterher (kostet nur weitere 3 s)
                self.stream.stop()
                self._end_stream_state()
            else:
                self.stop_stream()
            raise
        self._event(f"♫ Stream → {rt.info.name}: {url}")
        return url

    def _rediscover_blocking(self, timeout: float = 20.0) -> None:
        """Topologie neu einlesen und darauf warten (läuft schon eine Suche: abwarten)."""
        if not self._discover_lock.acquire(timeout=timeout):
            return
        self.discovering = True
        try:
            groups = self.sonos.discover()
            self._event(f"Sonos: {len(groups)} Gruppe(n) gefunden")
        except Exception as exc:
            self._event(f"Sonos-Suche fehlgeschlagen: {exc}")
        finally:
            self.discovering = False
            self._discover_lock.release()

    def _find_group(self, uid: str, boxen: set[str]):
        """Gruppe nach dem Neu-Einlesen wiederfinden – gleiche uid oder (bei neuem
        Coordinator) eine Gruppe mit denselben Boxen."""
        gruppen = self.sonos.groups()
        for g in gruppen:
            if g.uid == uid:
                return g
        for g in gruppen:
            if boxen & {g.uid, *(m.uid for m in g.members)}:
                return g
        return None

    def stop_stream(self) -> None:
        # Reihenfolge: ERST Sonos stoppen (sofortige Stille, kein Buffer-Nachlauf), dann Prozess.
        if self.stream_uid:
            self.sonos.stop_now([self.stream_uid])
        self.stream.stop()
        self._end_stream_state()
        self._event("Stream beendet")

    def _end_stream_state(self) -> None:
        if self.stream_uid:
            self.sonos.excluded_uids.discard(self.stream_uid)
        self.stream_uid = None

    def _watchdog(self) -> None:
        """Beendet den Stream, wenn er in der Sonos-App gestoppt/umgeschaltet wurde."""
        while not self._watchdog_stop.wait(1.0):
            if not self.stream.running or not self.stream_uid:
                continue
            age = time.monotonic() - self._stream_started_at
            if age < 8:
                continue
            idle_for = time.monotonic() - self.stream.last_client_seen
            if self.stream.client_count == 0 and idle_for > 4:
                self._event("Sonos hat den Stream verlassen – räume auf")
                self.stream.stop()
                self._end_stream_state()

    # ------------------------------------------------------------------
    def _event(self, text: str) -> None:
        line = f"{time.strftime('%H:%M:%S')}  {text}"
        self.events.append(line)
        log.info(text)

    @property
    def state(self) -> State:
        return self.monitor.state
