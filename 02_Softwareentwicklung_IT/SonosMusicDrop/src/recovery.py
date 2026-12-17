"""Absturzsicherung: Merkt sich Original-Lautstärken, solange gedimmt ist.

Stürzt die App mitten im Ducking ab (oder wird per Task-Manager beendet),
würden Sonos und Spotify sonst dauerhaft leise bleiben – Windows speichert die
Session-Lautstärke pro App sogar über Neustarts hinweg. Beim nächsten Start
werden die hier gespeicherten Werte wiederhergestellt.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

RECOVERY_PATH = Path(__file__).resolve().parent.parent / "duck_state.json"


class RecoveryStore:
    def __init__(self, path: Path = RECOVERY_PATH) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._data: dict[str, dict] = {"sonos": {}, "local": {}}
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                for section in self._data:
                    self._data[section] = dict(loaded.get(section, {}))
            except Exception:
                pass

    def pending(self, section: str) -> dict:
        with self._lock:
            return dict(self._data[section])

    def put(self, section: str, key: str, value) -> None:
        with self._lock:
            if self._data[section].get(key) == value:
                return
            self._data[section][key] = value
            self._write()

    def remove(self, section: str, key: str) -> None:
        with self._lock:
            if self._data[section].pop(key, None) is not None:
                self._write()

    def _write(self) -> None:
        if not any(self._data.values()):
            self.path.unlink(missing_ok=True)
            return
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        tmp.replace(self.path)
