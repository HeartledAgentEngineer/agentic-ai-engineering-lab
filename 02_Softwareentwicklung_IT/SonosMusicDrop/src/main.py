"""Einstiegspunkt.

    python -m src.main              # Dashboard (GUI + Tray)
    python -m src.main --minimized  # direkt in den Tray
    python -m src.main --headless   # ohne GUI, Strg+C beendet
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import CONFIG_PATH, Config
from .engine import Engine

LOG_PATH = Path(__file__).resolve().parent.parent / "sonosmusicdrop.log"


def setup_logging(verbose: bool) -> None:
    fmt = logging.Formatter("%(asctime)s.%(msecs)03d %(levelname)-7s %(name)-8s %(message)s",
                            datefmt="%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fh = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stderr:  # unter pythonw.exe gibt es keine Konsole
        try:
            sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    for noisy in ("soco", "urllib3", "aiohttp", "PIL", "comtypes"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main() -> None:
    p = argparse.ArgumentParser(description="SonosMusicDrop")
    p.add_argument("--headless", action="store_true", help="ohne GUI laufen")
    p.add_argument("--minimized", action="store_true", help="GUI im Tray starten")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--screenshot", metavar="PNG", help=argparse.SUPPRESS)  # Selbsttest
    args = p.parse_args()
    setup_logging(args.verbose)

    cfg = Config.load()
    if not CONFIG_PATH.exists():  # erste Ausführung -> Datei mit Defaults anlegen
        cfg.save()
    engine = Engine(cfg)
    engine.start()

    if args.headless:
        stop = threading.Event()
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        logging.getLogger("main").info("Headless aktiv – Trigger: %s", ", ".join(cfg.trigger_apps))
        try:
            while not stop.wait(0.5):
                pass
        finally:
            engine.shutdown()
        return

    from .gui import App

    app = App(engine, start_minimized=args.minimized)
    if args.screenshot:
        def grab():
            # Erst nach vorn holen – sonst fotografiert ImageGrab, was zufällig
            # über dem Dashboard liegt (nur Bildschirmfläche, kein Fensterinhalt).
            app.lift()
            try:
                app.attributes("-topmost", True)
            except Exception:
                pass
            app.update()
            app.after(400, capture)

        def capture():
            from PIL import ImageGrab
            app.update()
            x, y = app.winfo_rootx(), app.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x + app.winfo_width(), y + app.winfo_height()),
                           all_screens=True).save(args.screenshot)
            app._quit()
        app.after(5000, grab)
    try:
        app.mainloop()
    finally:
        engine.shutdown()


if __name__ == "__main__":
    main()
