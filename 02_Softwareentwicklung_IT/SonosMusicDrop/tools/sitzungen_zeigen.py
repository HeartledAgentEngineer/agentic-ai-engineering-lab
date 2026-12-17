"""Zeigt alle Windows-Audio-Sessions (Name, Status, Lautstärke, Pegel) — nur lesend."""
import sys
sys.path.insert(0, ".")
from src.audio_sessions import SessionScanner, com_thread_init

com_thread_init()
sc = SessionScanner()
sessions = sc.scan()
print(f"{len(sessions)} Session(s):")
for s in sessions:
    name = getattr(s, "name", "?")
    state = getattr(s, "state", "?")
    vol = getattr(s, "volume", "?")
    peak = getattr(s, "peak", None)
    print(f"  {name:30s} Status={state!s:15s} Lautstärke={vol}  Pegel={peak}")
sc.close()
