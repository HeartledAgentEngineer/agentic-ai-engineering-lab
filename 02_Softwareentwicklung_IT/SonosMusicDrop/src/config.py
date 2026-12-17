"""Persistente Konfiguration (config.json im Projektverzeichnis)."""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field, fields
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"

MODE_DUCK = "duck"
MODE_PAUSE = "pause"


@dataclass
class Config:
    # Prozessnamen (klein, inkl. .exe), deren Audio-Ausgabe das Ducking auslöst
    trigger_apps: list[str] = field(default_factory=lambda: ["chrome.exe", "msedge.exe"])
    threshold: float = 0.015          # Peak-Schwelle 0..1
    hold_time_seconds: float = 2.5    # Nachlaufzeit SPEAKING -> IDLE
    mode: str = MODE_DUCK             # "duck" oder "pause"
    duck_volume_percent: int = 15     # Ziel-Lautstärke der Sonos-Gruppe beim Ducking
    spotify_duck_percent: int = 15    # Ziel in % der Original-Session-Lautstärke (lokal)
    restore_ramp_seconds: float = 0.8 # sanftes Wieder-Hochfahren
    sonos_enabled: bool = True
    spotify_local_enabled: bool = True
    master_active: bool = True
    # True = alle gefundenen Gruppen steuern (auch neu hinzukommende).
    sonos_all_groups: bool = True
    # Sonst: UIDs der Gruppen-Coordinatoren, die gesteuert werden.
    sonos_groups: list[str] = field(default_factory=list)
    # Optional feste Sonos-IPs, falls Multicast-Discovery im Netz blockiert ist
    sonos_ips: list[str] = field(default_factory=list)
    stream_port: int = 8765
    stream_bitrate: str = "192k"
    # Mikrofon-Trigger: eigenes Sprechen dämpft ebenfalls – in jeder App, die aufnimmt
    mic_enabled: bool = True
    mic_threshold: float = 0.05       # Block-Peak-Schwelle des Mikrofonpegels 0..1
    mic_hold_seconds: float = 1.5     # s: Mikro-Nachlauf - Musik bleibt nach dem Sprechen leise

    # ------------------------------------------------------------------
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "Config":
        cfg = cls()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                for key, value in data.items():
                    if hasattr(cfg, key) and not key.startswith("_"):
                        setattr(cfg, key, value)
            except Exception as exc:  # defekte Datei -> Defaults, aber nicht crashen
                print(f"[config] Konnte {path} nicht lesen: {exc}")
        cfg.trigger_apps = sorted({a.lower() for a in cfg.trigger_apps})
        return cfg

    def save(self, path: Path = CONFIG_PATH) -> None:
        with self._lock:
            data = {f.name: getattr(self, f.name) for f in fields(self) if not f.name.startswith("_")}
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
