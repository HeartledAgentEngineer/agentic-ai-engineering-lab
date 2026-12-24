"""Windows-Komfortfunktionen für die Mediensteuerung:

1. **Taskleisten-Hover-Buttons (ITaskbarList3 Thumbnail Toolbar):**
   Zeigt beim Hovern über das Taskleisten-Icon von SonosMusicDrop direkt unter
   der Fenster-Vorschau vier klickbare Buttons:
   ``⏮ Zurück`` · ``⏯ Start/Pause`` · ``⏹ Stopp`` · ``⏭ Skip``
2. **Globaler Hotkey auf der Funktionstaste ``Pause`` (VK_PAUSE = 0x13):**
   Pausiert bzw. startet die Sonos-Wiedergabe systemweit auf Tastendruck, ohne
   dass das Dashboard im Vordergrund sein muss (nutzt Win32 ``RegisterHotKey``,
   keine Admin-Rechte nötig).
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import threading
from typing import Callable

log = logging.getLogger("win_media")

WM_COMMAND = 0x0111
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
THBN_CLICKED = 0x1800

THB_ICON = 0x0002
THB_TOOLTIP = 0x0004
THB_FLAGS = 0x0008
THBF_ENABLED = 0x0000

GWLP_WNDPROC = -4
VK_PAUSE = 0x13
MOD_NOREPEAT = 0x4000

BTN_PREV = 1
BTN_PLAY_PAUSE = 2
BTN_STOP = 3
BTN_NEXT = 4


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, s: str) -> "GUID":
        import uuid
        u = uuid.UUID(s)
        d4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
        return cls(u.time_low, u.time_mid, u.time_hi_version, d4)


class THUMBBUTTON(ctypes.Structure):
    _fields_ = [
        ("dwMask", wintypes.DWORD),
        ("iId", wintypes.UINT),
        ("iBitmap", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 260),
        ("dwFlags", wintypes.DWORD),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def _pil_to_hicon(img) -> int:
    """Konvertiert ein RGBA-PIL-Image (z. B. 32x32) in ein Win32-HICON."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    # BGRA für Win32 DIBSection (Top-Down: biHeight = -h)
    r, g, b, a = rgba.split()
    from PIL import Image
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()

    gdi32 = ctypes.windll.gdi32
    user32 = ctypes.windll.user32
    # 64-Bit-Handles: ohne restype schneidet ctypes sie auf int ab
    user32.GetDC.restype = ctypes.c_void_p
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, ctypes.c_void_p]
    gdi32.CreateDIBSection.restype = ctypes.c_void_p
    gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                       wintypes.DWORD]
    gdi32.CreateBitmap.restype = ctypes.c_void_p
    gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT,
                                   ctypes.c_void_p]
    gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    user32.CreateIconIndirect.restype = ctypes.c_void_p
    user32.CreateIconIndirect.argtypes = [ctypes.c_void_p]

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    bits = ctypes.c_void_p()
    hdc = user32.GetDC(0)
    hbm_color = gdi32.CreateDIBSection(hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    user32.ReleaseDC(0, hdc)
    if not hbm_color or not bits.value:
        return 0
    ctypes.memmove(bits.value, bgra, len(bgra))
    hbm_mask = gdi32.CreateBitmap(w, h, 1, 1, None)

    ii = ICONINFO(True, 0, 0, hbm_mask, hbm_color)
    hicon = user32.CreateIconIndirect(ctypes.byref(ii))
    gdi32.DeleteObject(hbm_color)
    gdi32.DeleteObject(hbm_mask)
    return int(hicon or 0)


def _make_media_hicons() -> dict[int, int]:
    """Erzeugt 32x32-HICONs für Zurück, Play/Pause, Stopp und Skip."""
    from PIL import Image, ImageDraw

    icons: dict[int, int] = {}

    def base(bg: tuple[int, int, int, int]):
        im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((1, 1, 30, 30), fill=bg)
        return im, d

    # 1. Vorheriger Song (⏮)
    im, d = base((58, 63, 71, 255))
    d.rectangle((8, 9, 11, 23), fill="white")
    d.polygon([(23, 9), (23, 23), (12, 16)], fill="white")
    icons[BTN_PREV] = _pil_to_hicon(im)

    # 2. Start / Pause (⏯)
    im, d = base((46, 139, 87, 255))
    d.polygon([(8, 8), (8, 24), (18, 16)], fill="white")
    d.rectangle((20, 8, 22, 24), fill="white")
    d.rectangle((24, 8, 26, 24), fill="white")
    icons[BTN_PLAY_PAUSE] = _pil_to_hicon(im)

    # 3. Stopp (⏹)
    im, d = base((192, 57, 43, 255))
    d.rectangle((10, 10, 22, 22), fill="white")
    icons[BTN_STOP] = _pil_to_hicon(im)

    # 4. Skip / Nächster Song (⏭)
    im, d = base((58, 126, 191, 255))
    d.polygon([(9, 9), (9, 23), (20, 16)], fill="white")
    d.rectangle((21, 9, 24, 23), fill="white")
    icons[BTN_NEXT] = _pil_to_hicon(im)

    return icons


WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class TaskbarThumbBar:
    """Bindet Zurück / Start-Pause / Stopp / Skip in die Windows-Taskleisten-Vorschau ein."""

    def __init__(
        self,
        tk_root,
        on_prev: Callable[[], None],
        on_play_pause: Callable[[], None],
        on_stop: Callable[[], None],
        on_next: Callable[[], None],
    ) -> None:
        self._root = tk_root
        self._callbacks = {
            BTN_PREV: on_prev,
            BTN_PLAY_PAUSE: on_play_pause,
            BTN_STOP: on_stop,
            BTN_NEXT: on_next,
        }
        self._old_wndproc = 0
        self._new_wndproc = None
        self._hwnd = 0
        self._icons: dict[int, int] = {}
        self._taskbar_ptr = ctypes.c_void_p()

    def attach(self) -> bool:
        try:
            user32 = ctypes.windll.user32
            ole32 = ctypes.windll.ole32
            ole32.CoInitialize(None)

            raw_id = self._root.winfo_id()
            hwnd = user32.GetParent(raw_id) or raw_id
            self._hwnd = hwnd

            # Top-Level-WndProc subclassen, um THBN_CLICKED (WM_COMMAND) abzufangen
            SetWindowLongPtrW = user32.SetWindowLongPtrW
            SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            SetWindowLongPtrW.restype = ctypes.c_ssize_t

            CallWindowProcW = user32.CallWindowProcW
            CallWindowProcW.argtypes = [
                ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            ]
            CallWindowProcW.restype = ctypes.c_ssize_t

            def _wndproc(h, msg, wp, lp):
                if msg == WM_COMMAND and ((wp >> 16) & 0xFFFF) == THBN_CLICKED:
                    btn_id = wp & 0xFFFF
                    cb = self._callbacks.get(btn_id)
                    if cb is not None:
                        try:
                            cb()
                        except Exception:
                            log.exception("Taskbar-Button %s fehlgeschlagen", btn_id)
                    return 0
                return CallWindowProcW(self._old_wndproc, h, msg, wp, lp)

            self._new_wndproc = WNDPROC(_wndproc)
            self._old_wndproc = SetWindowLongPtrW(
                hwnd, GWLP_WNDPROC, ctypes.cast(self._new_wndproc, ctypes.c_void_p)
            )

            # ITaskbarList3 per CoCreateInstance holen
            clsid = GUID.from_str("{56FDF344-FD6D-11d0-958A-006097C9A090}")
            iid = GUID.from_str("{EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF}")
            hr = ole32.CoCreateInstance(
                ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(self._taskbar_ptr)
            )
            if hr != 0 or not self._taskbar_ptr.value:
                log.debug("ITaskbarList3 nicht verfügbar (hr=%s)", hr)
                return False

            vtable = ctypes.cast(
                ctypes.cast(self._taskbar_ptr, ctypes.POINTER(ctypes.c_void_p))[0],
                ctypes.POINTER(ctypes.c_void_p),
            )
            HrInit = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtable[3])
            ThumbBarAddButtons = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
                ctypes.POINTER(THUMBBUTTON)
            )(vtable[15])

            HrInit(self._taskbar_ptr)
            self._icons = _make_media_hicons()
            specs = [
                (BTN_PREV, "Vorheriger Song"),
                (BTN_PLAY_PAUSE, "Start / Pause (Pause-Taste)"),
                (BTN_STOP, "Sonos Sofort-Stopp"),
                (BTN_NEXT, "Nächster Song (Skip)"),
            ]
            arr = (THUMBBUTTON * len(specs))()
            for i, (bid, tip) in enumerate(specs):
                arr[i].dwMask = THB_ICON | THB_TOOLTIP | THB_FLAGS
                arr[i].iId = bid
                arr[i].hIcon = self._icons.get(bid, 0)
                arr[i].szTip = tip
                arr[i].dwFlags = THBF_ENABLED

            hr = ThumbBarAddButtons(self._taskbar_ptr, hwnd, len(specs), arr)
            log.info("Taskleisten-Hover-Buttons registriert (hr=0x%08x)", hr & 0xFFFFFFFF)
            return hr == 0
        except Exception as exc:
            log.debug("Taskbar-Hover-Buttons konnten nicht aktiviert werden: %s", exc)
            return False


class GlobalPauseHotkey:
    """Systemweiter Hotkey auf der Funktionstaste ``Pause`` (VK_PAUSE = 0x13)."""

    def __init__(self, on_trigger: Callable[[], None], vk: int = VK_PAUSE) -> None:
        self._on_trigger = on_trigger
        self._vk = vk
        self._tid: int = 0
        self._thread: threading.Thread | None = None
        self.registered = False

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        ready = threading.Event()

        def loop() -> None:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._tid = kernel32.GetCurrentThreadId()
            ok = bool(user32.RegisterHotKey(None, 1, MOD_NOREPEAT, self._vk))
            self.registered = ok
            ready.set()
            if not ok:
                log.info("Pause-Taste (VK=0x%02x) ist bereits von einer anderen App belegt", self._vk)
                return
            log.info("Globaler Hotkey aktiv: Funktionstaste 'Pause' schaltet Sonos Start/Pause")
            msg = wintypes.MSG()
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == WM_HOTKEY and msg.wParam == 1:
                        try:
                            self._on_trigger()
                        except Exception:
                            log.exception("Pause-Hotkey Callback fehlgeschlagen")
            finally:
                user32.UnregisterHotKey(None, 1)
                self.registered = False

        self._thread = threading.Thread(target=loop, name="hotkey-pause", daemon=True)
        self._thread.start()
        ready.wait(timeout=1.0)

    def stop(self) -> None:
        if self._tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            except Exception:
                pass
            self._tid = 0
