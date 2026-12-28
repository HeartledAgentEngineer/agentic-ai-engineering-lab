import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:4173/'


def heartbeat():
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(URL + 'api/heartbeat', timeout=1) as response:
            return json.load(response)
    except (OSError, ValueError):
        return {}


def wait_ready(process, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('Der Server wurde vorzeitig beendet.')
        data = heartbeat()
        if data.get('app') == 'ExamTrainer' and data.get('pid') == process.pid:
            return
        time.sleep(0.2)
    raise RuntimeError('Keine passende Server-Bereitschaft erhalten.')


def start_server(command=None, cwd=ROOT):
    return subprocess.Popen(command or ['node', 'server.mjs'], cwd=cwd,
                            stdin=subprocess.PIPE, text=True, env={**os.environ, 'HOST':'127.0.0.1', 'PORT':'4173', 'EXAMTRAINER_TRAY':'1'},
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def stop_server(process, timeout=5):
    if process.poll() is not None:
        return
    try:
        process.stdin.write('stop\n')
        process.stdin.close()  # EOF lässt Node den Eingabekanal freigeben.
        process.wait(timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=timeout)
    finally:
        if process.stdin:
            process.stdin.close()


def open_browser():
    candidates = []
    for base in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        if os.environ.get(base):
            root = Path(os.environ[base])
            candidates.extend([root / 'Google/Chrome/Application/chrome.exe',
                               root / 'Microsoft/Edge/Application/msedge.exe'])
    candidates.extend(Path(p) for name in ('chrome', 'msedge') if (p := shutil.which(name)))
    for browser in candidates:
        if browser.is_file():
            subprocess.Popen([str(browser), '--app=' + URL],
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            return
    raise RuntimeError('Chrome oder Edge wurde nicht gefunden.')


def show_error(message):
    ctypes.windll.user32.MessageBoxW(None, str(message), 'ExamTrainer', 0x10)


def main():
    from ctypes import wintypes
    import pystray
    from PIL import Image

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, 'Local\\ExamTrainerLauncher')
    error = ctypes.get_last_error()
    if not mutex:
        raise ctypes.WinError(error)
    process = None
    try:
        if error == 183:
            data = heartbeat()
            if data.get('app') != 'ExamTrainer':
                raise RuntimeError('ExamTrainer ist noch nicht bereit.')
            open_browser()
            return
        process = start_server()
        wait_ready(process)
        with Image.open(ROOT / 'assets/icon-192.png') as source:
            image = source.copy()

        def open_menu(icon, item):
            try:
                open_browser()
            except Exception as exc:
                show_error(exc)

        def quit_menu(icon, item):
            try:
                stop_server(process)
            except Exception as exc:
                show_error(exc)
            finally:
                icon.stop()

        icon = pystray.Icon('ExamTrainer', image, 'ExamTrainer', pystray.Menu(
            pystray.MenuItem('Öffnen', open_menu, default=True),
            pystray.MenuItem('Beenden', quit_menu)))

        def monitor():
            process.wait()
            icon.stop()

        def setup(tray):
            tray.visible = True
            threading.Thread(target=monitor, daemon=True).start()
            try:
                open_browser()
            except Exception as exc:
                show_error(exc)

        icon.run(setup=setup)
    finally:
        try:
            if process is not None and process.poll() is None:
                stop_server(process)
        finally:
            kernel.CloseHandle(mutex)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if sys.platform == 'win32':
            show_error(exc)
        else:
            raise
