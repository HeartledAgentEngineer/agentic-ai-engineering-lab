"""Kompaktes Desktop-Dashboard (customtkinter) mit System-Tray (pystray).

Die GUI liest nur Momentaufnahmen aus der Engine (alle 100 ms) und ruft
nicht-blockierende Engine-Methoden auf. Alles, was Netzwerk braucht, läuft in
Hintergrund-Threads; Ergebnisse kommen über ``self._ui_queue`` zurück in den
Tk-Thread (Tk ist nicht thread-sicher).
"""
from __future__ import annotations

import ctypes
import logging
import queue
import threading
import time
import tkinter as tk
from typing import Callable

import customtkinter as ctk

from .audio_monitor import NEVER_TRIGGER, State
from .config import MODE_DUCK, MODE_PAUSE
from .engine import LOCAL_MUSIC_APPS, Engine

log = logging.getLogger("gui")

COLOR_IDLE = "#3a3f47"
COLOR_SPEAKING = "#e8833a"
COLOR_BYPASS = "#6b6f76"
COLOR_STOP = "#c0392b"
COLOR_STOP_HOVER = "#962d22"
COLOR_OK = "#2e8b57"

MODE_LABELS = {MODE_DUCK: "Ducking (Leiser machen)", MODE_PAUSE: "Auto-Pause (Pausieren)"}
STATE_LABELS = {
    "PLAYING": "spielt", "TRANSITIONING": "lädt", "PAUSED_PLAYBACK": "pausiert",
    "STOPPED": "gestoppt", "OFFLINE": "offline", "UNKNOWN": "…",
    "NO_RESPONSE": "antwortet nicht (schläft?)",
}


def balance_to_channels(position: float, links: int, rechts: int) -> tuple[int, int]:
    """Balance-Regler (0..100, 50 = Mitte) -> neue Kanal-Lautstärken (LF, RF)."""
    diff = int(round((position - 50) * 2))
    mitte = (links + rechts) / 2.0
    return (max(0, min(100, int(round(mitte - diff / 2)))),
            max(0, min(100, int(round(mitte + diff / 2)))))


class App(ctk.CTk):
    def __init__(self, engine: Engine, start_minimized: bool = False) -> None:
        super().__init__()
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")
        self.engine = engine
        self.cfg = engine.cfg
        self._ui_queue: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._app_rows: dict[str, dict] = {}
        self._group_rows: dict[str, dict] = {}
        self._group_signature: tuple = ()
        self._event_count = 0
        self._tray = None
        self._quitting = False

        self.title("SonosMusicDrop")
        # Fenster groß, aber sicher INNERHALB des Arbeitsbereichs (Taskleiste frei).
        # Wichtig: ctk multipliziert die Geometrie mit der Fensterskalierung (hier 1.25),
        # daher in ctk-Einheiten rechnen: Arbeitsbereich / Skalierung - 48 (Titelleiste+Ränder).
        # Windows liefert den Arbeitsbereich exakt (SPI_GETWORKAREA); sonst Schätzung.
        try:
            scale = ctk.ScalingTracker.get_window_scaling(self)
        except Exception:
            scale = 1.0
        work_h = 0
        try:
            class _RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
            _wa = _RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(_wa), 0):
                work_h = _wa.bottom - _wa.top
        except Exception:
            pass
        if work_h <= 400:  # Fallback: Bildschirmhöhe minus Taskleiste (Schätzung)
            work_h = int(self.winfo_screenheight())
        height = max(620, min(1000, int(work_h / scale) - 48))
        x = max(0, int((self.winfo_screenwidth() / scale - 1040) / 2))
        self.geometry(f"1040x{height}+{x}+0")
        self.minsize(900, 620)
        log.info("Fenster: Arbeitsbereich %s px, Skalierung %s -> 1040x%s @%s",
                 work_h, scale, height, x)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Reihenfolge: Kopf oben, Log + Parameter unten verankert, Listen füllen den Rest.
        self._build_header()
        self._build_log()
        self._build_body()

        self._setup_tray()
        self._pause_hotkey = None
        self.after(1200, self._setup_win_media)
        if start_minimized and self._tray:
            self.withdraw()
        self.after(100, self._tick)
        self.after(1000, self._slow_tick)

    # ==================================================================
    # Aufbau
    # ==================================================================
    def _build_header(self) -> None:
        bar = ctk.CTkFrame(self, corner_radius=0)
        bar.pack(fill="x")
        ctk.CTkLabel(bar, text="SonosMusicDrop", font=ctk.CTkFont(size=18, weight="bold")
                     ).pack(side="left", padx=(16, 12), pady=12)

        self.state_pill = ctk.CTkLabel(bar, text="IDLE", width=110, height=28, corner_radius=14,
                                       fg_color=COLOR_IDLE, text_color="white",
                                       font=ctk.CTkFont(weight="bold"))
        self.state_pill.pack(side="left", padx=4)

        meter_box = ctk.CTkFrame(bar, fg_color="transparent")
        meter_box.pack(side="left", padx=12)
        self.meter = ctk.CTkProgressBar(meter_box, width=160, height=10)
        self.meter.set(0)
        self.meter.pack(anchor="w")
        self.meter_label = ctk.CTkLabel(meter_box, text="Trigger-Peak 0.000", font=ctk.CTkFont(size=11))
        self.meter_label.pack(anchor="w")

        self.stop_btn = ctk.CTkButton(bar, text="■  Sonos Sofort-Stopp", fg_color=COLOR_STOP,
                                      hover_color=COLOR_STOP_HOVER, width=170,
                                      command=self._emergency_stop)
        self.stop_btn.pack(side="right", padx=(8, 16))

        self.master_var = tk.BooleanVar(value=self.cfg.master_active)
        self.master_switch = ctk.CTkSwitch(bar, text="Master aktiv", variable=self.master_var,
                                           command=self._toggle_master,
                                           font=ctk.CTkFont(weight="bold"))
        self.master_switch.pack(side="right", padx=8)

    def _build_body(self) -> None:
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=12, pady=(10, 4))
        main.grid_columnconfigure(0, weight=3)
        main.grid_columnconfigure(1, weight=2)
        main.grid_rowconfigure(0, weight=1)

        # ---- links oben: Sonos-Gruppen --------------------------------
        left = ctk.CTkFrame(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        head = ctk.CTkFrame(left, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(10, 0))
        ctk.CTkLabel(head, text="Sonos-Gruppen", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        self.refresh_btn = ctk.CTkButton(head, text="⟳ Topologie", width=110, command=self._refresh_groups)
        self.refresh_btn.pack(side="right")

        opts = ctk.CTkFrame(left, fg_color="transparent")
        opts.pack(fill="x", padx=10, pady=(6, 0))
        self.sonos_var = tk.BooleanVar(value=self.cfg.sonos_enabled)
        ctk.CTkCheckBox(opts, text="Sonos steuern", variable=self.sonos_var,
                        command=self._params_changed).pack(side="left")
        self.all_groups_var = tk.BooleanVar(value=self.cfg.sonos_all_groups)
        ctk.CTkCheckBox(opts, text="Alle Gruppen", variable=self.all_groups_var,
                        command=self._all_groups_toggled).pack(side="left", padx=12)

        # Gesamtlautstärke aller verbundenen Boxen + Aktueller Song & Skip
        player_box = ctk.CTkFrame(left, fg_color=("gray90", "gray20"), corner_radius=8)
        player_box.pack(fill="x", padx=10, pady=(8, 2))
        vol_row = ctk.CTkFrame(player_box, fg_color="transparent")
        vol_row.pack(fill="x", padx=10, pady=(6, 2))
        ctk.CTkLabel(vol_row, text="Gesamtlautstärke",
                     font=ctk.CTkFont(size=12, weight="bold")).pack(side="left")
        self._total_vol_drag = False
        self._total_vol_live_ts = 0.0
        self.total_vol_slider = ctk.CTkSlider(
            vol_row, from_=0, to=100, number_of_steps=100,
            command=self._total_volume_live)
        self.total_vol_slider.set(0)
        self.total_vol_slider.pack(side="left", fill="x", expand=True, padx=10)
        self.total_vol_lbl = ctk.CTkLabel(vol_row, text="– %", width=48,
                                          font=ctk.CTkFont(size=12, weight="bold"))
        self.total_vol_lbl.pack(side="right")
        self.total_vol_slider.bind("<ButtonPress-1>",
                                   lambda _e: setattr(self, "_total_vol_drag", True))
        self.total_vol_slider.bind("<ButtonRelease-1>",
                                   lambda _e: self._total_volume_changed())

        track_row = ctk.CTkFrame(player_box, fg_color="transparent")
        track_row.pack(fill="x", padx=10, pady=(2, 6))
        self._last_art_url = ""
        self._art_loading_url = ""
        self._default_cover_img = self._make_placeholder_cover()
        self._current_cover_img = self._default_cover_img
        self.cover_lbl = ctk.CTkLabel(track_row, text="", image=self._default_cover_img,
                                      width=44, height=44)
        self.cover_lbl.pack(side="left", padx=(0, 8))

        self.now_playing_lbl = ctk.CTkLabel(
            track_row, text="♫  Kein Song aktiv", anchor="w",
            font=ctk.CTkFont(size=12), text_color=("gray20", "gray85"))
        self.now_playing_lbl.pack(side="left", fill="x", expand=True)
        self.skip_btn = ctk.CTkButton(
            track_row, text="⏭ Skip", width=68, height=26,
            font=ctk.CTkFont(size=11, weight="bold"), command=self._next_track)
        self.skip_btn.pack(side="right", padx=(4, 0))
        self.stop_track_btn = ctk.CTkButton(
            track_row, text="⏹", width=32, height=26,
            fg_color=("#6b6f76", "#4a4e54"), hover_color=(COLOR_STOP, COLOR_STOP_HOVER),
            font=ctk.CTkFont(size=11), command=self._emergency_stop)
        self.stop_track_btn.pack(side="right", padx=(4, 0))
        self.play_pause_btn = ctk.CTkButton(
            track_row, text="▶ Start", width=72, height=26,
            font=ctk.CTkFont(size=11, weight="bold"), command=self._toggle_play_pause)
        self.play_pause_btn.pack(side="right", padx=(4, 0))
        self.prev_btn = ctk.CTkButton(
            track_row, text="⏮", width=32, height=26,
            font=ctk.CTkFont(size=11), command=self._prev_track)
        self.prev_btn.pack(side="right")

        self.groups_frame = ctk.CTkScrollableFrame(left, height=90)
        self.groups_empty = ctk.CTkLabel(self.groups_frame, text="Suche Sonos-Geräte …",
                                         text_color="gray")
        self.groups_empty.pack(pady=20)
        self.groups_frame.pack(fill="both", expand=True, padx=10, pady=8)

        # Modus + Ziele + Stream-Panel: gehört zur linken Sektion dazu (ein Panel)
        ctk.CTkFrame(left, height=1, fg_color=("gray78", "gray28")).pack(
            fill="x", padx=12, pady=(6, 0))
        box = ctk.CTkFrame(left, fg_color="transparent")
        box.pack(fill="x", pady=(4, 0))
        self._build_params(box)

        # ---- rechts: Mikrofon + Schwellen + Trigger-Apps ----------------
        right = ctk.CTkFrame(main)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        head = ctk.CTkFrame(right, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(10, 0))
        ctk.CTkLabel(head, text="Trigger-Apps", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        ctk.CTkLabel(head, text="✓ = löst Ducking aus", text_color="gray",
                     font=ctk.CTkFont(size=11)).pack(side="right")

        self.mic_var = tk.BooleanVar(value=self.cfg.mic_enabled)
        ctk.CTkCheckBox(right, text="Mikrofon mitducken (eigenes Sprechen/Aufnehmen)",
                        variable=self.mic_var, command=self._params_changed
                        ).pack(anchor="w", padx=10, pady=(6, 0))
        mic_row = ctk.CTkFrame(right, fg_color="transparent")
        mic_row.pack(fill="x", padx=10, pady=(2, 2))
        self.mic_bar = ctk.CTkProgressBar(mic_row, height=8)
        self.mic_bar.set(0)
        self.mic_bar.pack(side="left", fill="x", expand=True)
        self.mic_info = ctk.CTkLabel(mic_row, text="frei", text_color="gray",
                                     font=ctk.CTkFont(size=11))
        self.mic_info.pack(side="left", padx=(8, 0))

        # Schwellen direkt am Mikrofon: Peak-Schwelle oben, Mikrofon-Schwelle darunter
        schwellen = ctk.CTkFrame(right, fg_color="transparent")
        schwellen.pack(fill="x", padx=10, pady=(2, 0))
        schwellen.grid_columnconfigure(1, weight=1)
        self.thr_slider, self.thr_lbl = self._slider(
            schwellen, 0, 0, "Peak-Schwelle", 0.002, 0.10, 98, self.cfg.threshold,
            lambda v: f"{v:.3f}")
        self.mic_thr_slider, self.mic_thr_lbl = self._slider(
            schwellen, 1, 0, "Mikrofon-Schwelle", 0.01, 0.20, 190, self.cfg.mic_threshold,
            lambda v: f"{v:.3f}")
        self.mic_hold_slider, self.mic_hold_lbl = self._slider(
            schwellen, 2, 0, "Nachlauf Mikrofon", 1.0, 10.0, 90, self.cfg.mic_hold_seconds,
            lambda v: f"{v:.1f} s")

        add_row = ctk.CTkFrame(right, fg_color="transparent")
        add_row.pack(fill="x", padx=10, pady=(8, 0))
        self.app_entry = ctk.CTkEntry(add_row,
                                      placeholder_text="Programm hinzufügen, z. B. comet.exe")
        self.app_entry.pack(side="left", fill="x", expand=True)
        self.app_entry.bind("<Return>", lambda _e: self._add_app())
        ctk.CTkButton(add_row, text="+ Hinzufügen", width=100, command=self._add_app
                      ).pack(side="left", padx=(6, 0))

        self.apps_frame = ctk.CTkScrollableFrame(right, height=90)
        self.apps_frame.pack(fill="both", expand=True, padx=10, pady=8)
        self.apps_frame.grid_columnconfigure(1, weight=1)

    def _build_params(self, box) -> None:
        for c in range(4):
            box.grid_columnconfigure(c, weight=1 if c % 2 else 0)

        ctk.CTkLabel(box, text="Modus", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w", padx=(12, 8), pady=(10, 4))
        self.mode_btn = ctk.CTkSegmentedButton(
            box, values=list(MODE_LABELS.values()), command=lambda _v: self._params_changed())
        self.mode_btn.set(MODE_LABELS.get(self.cfg.mode, MODE_LABELS[MODE_DUCK]))
        self.mode_btn.grid(row=0, column=1, sticky="w", pady=(10, 4))

        self.duck_slider, self.duck_lbl = self._slider(
            box, 1, 0, "Ducking-Ziel Sonos", 0, 50, 50, self.cfg.duck_volume_percent, lambda v: f"{v:.0f} %")
        self.hold_slider, self.hold_lbl = self._slider(
            box, 2, 0, "Hold-Time / Nachlauf", 0.5, 5.0, 45, self.cfg.hold_time_seconds, lambda v: f"{v:.1f} s")

        # PC → Sonos Live-Stream: liegt zusammengeklappt bei den Einstellungen.
        self._stream_open = False
        self.stream_toggle = ctk.CTkButton(
            box, text=self._stream_toggle_text(), anchor="w", fg_color="transparent",
            hover_color=("#e5e5e5", "#2a2d2e"), text_color=("gray10", "gray90"),
            font=ctk.CTkFont(weight="bold"), command=self._toggle_stream_panel)
        self.stream_toggle.grid(row=4, column=0, columnspan=4, sticky="w", padx=12, pady=(2, 6))
        self.stream_body = ctk.CTkFrame(box, fg_color="transparent")
        row = ctk.CTkFrame(self.stream_body, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(0, 2))
        self.stream_group_var = tk.StringVar(value="")
        self.stream_menu = ctk.CTkOptionMenu(row, variable=self.stream_group_var, values=["–"],
                                             width=220, dynamic_resizing=False)
        self.stream_menu.pack(side="left")
        self.stream_btn = ctk.CTkButton(row, text="▶ Stream starten", width=130, command=self._toggle_stream)
        self.stream_btn.pack(side="left", padx=8)
        ctk.CTkLabel(self.stream_body,
                     text="Tipp: Während des Streams schaltet der PC seinen Ton lokal stumm – "
                          "die Musik läuft nur auf den Sonos-Boxen.",
                     text_color="gray", font=ctk.CTkFont(size=11),
                     justify="left", wraplength=520).pack(anchor="w", padx=12, pady=(0, 2))
        self.stream_label = ctk.CTkLabel(self.stream_body, text="Aus", text_color="gray",
                                         font=ctk.CTkFont(size=11), wraplength=520, justify="left")
        self.stream_label.pack(anchor="w", padx=12, pady=(0, 4))

        # Nur für den lokalen Spotify-Player (z. B. als Stream-Quelle) relevant:
        # Haken "lokal mitdimmen" + Ziel-Regler liegen zusammen hier.
        self.spotify_var = tk.BooleanVar(value=self.cfg.spotify_local_enabled)
        ctk.CTkCheckBox(self.stream_body, text="Spotify.exe lokal mitdimmen (Windows-Mixer)",
                        variable=self.spotify_var, command=self._params_changed
                        ).pack(anchor="w", padx=12, pady=(0, 2))
        spot_row = ctk.CTkFrame(self.stream_body, fg_color="transparent")
        spot_row.pack(fill="x")
        spot_row.grid_columnconfigure(1, weight=1)
        self.spot_slider, self.spot_lbl = self._slider(
            spot_row, 0, 0, "Ducking-Ziel Spotify", 0, 60, 60, self.cfg.spotify_duck_percent,
            lambda v: f"{v:.0f} %")

    def _slider(self, parent, row, col, label, lo, hi, steps, value, fmt):
        ctk.CTkLabel(parent, text=label).grid(row=row, column=col, sticky="w", padx=(12, 8), pady=6)
        cell = ctk.CTkFrame(parent, fg_color="transparent")
        cell.grid(row=row, column=col + 1, sticky="ew", padx=(0, 12), pady=6)
        lbl = ctk.CTkLabel(cell, text=fmt(value), width=56)
        lbl.pack(side="right")

        def on_move(v):
            lbl.configure(text=fmt(v))
            self._params_changed(save=False)

        s = ctk.CTkSlider(cell, from_=lo, to=hi, number_of_steps=steps, command=on_move)
        s.set(value)
        s.pack(side="left", fill="x", expand=True)
        s.bind("<ButtonRelease-1>", lambda _e: self._params_changed(save=True))
        return s, lbl

    def _build_log(self) -> None:
        self.log_box = ctk.CTkTextbox(self, height=70, font=ctk.CTkFont(family="Consolas", size=11))
        self.log_box.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        self.log_box.configure(state="disabled")

    # ==================================================================
    # Aktionen
    # ==================================================================
    def _params_changed(self, save: bool = True) -> None:
        c = self.cfg
        c.sonos_enabled = bool(self.sonos_var.get())
        c.spotify_local_enabled = bool(self.spotify_var.get())
        c.mode = MODE_PAUSE if self.mode_btn.get() == MODE_LABELS[MODE_PAUSE] else MODE_DUCK
        c.duck_volume_percent = int(round(self.duck_slider.get()))
        c.spotify_duck_percent = int(round(self.spot_slider.get()))
        c.hold_time_seconds = round(float(self.hold_slider.get()), 1)
        c.threshold = round(float(self.thr_slider.get()), 3)
        c.mic_enabled = bool(self.mic_var.get())
        c.mic_threshold = round(float(self.mic_thr_slider.get()), 3)
        c.mic_hold_seconds = round(float(self.mic_hold_slider.get()), 1)
        if save:
            self.engine.apply_config()
        else:
            self.engine._sync_params()

    def _toggle_master(self) -> None:
        self.engine.set_master_active(bool(self.master_var.get()))
        self._update_tray_menu()

    def _emergency_stop(self) -> None:
        self.stop_btn.configure(state="disabled")

        def run():
            self.engine.emergency_stop()
            self._ui_queue.put(lambda: self.stop_btn.configure(state="normal"))

        threading.Thread(target=run, daemon=True).start()

    def _refresh_groups(self) -> None:
        self.refresh_btn.configure(state="disabled", text="Suche …")
        self.engine.refresh_sonos_async(
            done=lambda: self._ui_queue.put(
                lambda: self.refresh_btn.configure(state="normal", text="⟳ Topologie")))

    def _all_groups_toggled(self) -> None:
        self.cfg.sonos_all_groups = bool(self.all_groups_var.get())
        if not self.cfg.sonos_all_groups and not self.cfg.sonos_groups:
            self.cfg.sonos_groups = [g.uid for g in self.engine.sonos.groups()]
        self.engine.apply_config()
        self._group_signature = ()  # Checkboxen neu zeichnen

    def _group_toggled(self, uid: str, var: tk.BooleanVar) -> None:
        sel = set(self.cfg.sonos_groups)
        if self.cfg.sonos_all_groups:
            sel = {g.uid for g in self.engine.sonos.groups()}
            self.cfg.sonos_all_groups = False
            self.all_groups_var.set(False)
        (sel.add if var.get() else sel.discard)(uid)
        self.cfg.sonos_groups = sorted(sel)
        self.engine.apply_config()

    @staticmethod
    def _member_hint(m, andere) -> str:
        """Kurzname einer Box: Modellname (z. B. "Sonos Roam SL"), sonst Mikrofon-
        Unterschied oder IP-Endung, dazu der Akkustand."""
        if getattr(m, "model", None):
            basis = m.model
        elif m.mic is not None and any(o.mic is not None and o.mic != m.mic for o in andere):
            basis = "mit Mikrofon" if m.mic else "ohne Mikrofon"
        else:
            basis = "IP …" + str(m.ip).rsplit(".", 1)[-1]
        if getattr(m, "battery", None) is not None:
            basis += f" · Akku {m.battery} %" + (" ⚡" if getattr(m, "charging", False) else "")
        return basis

    def _pair_line(self, pair) -> str:
        nach_seite = {m.side: m for m in pair.members}
        teile = []
        for side, wort in (("L", "Links"), ("R", "Rechts")):
            m = nach_seite.get(side)
            if m is not None:
                teile.append(f"{wort}: {self._member_hint(m, pair.members)}")
        return " · ".join(teile)

    def _balance_changed(self, uid: str, pair_key: str) -> None:
        row = self._group_rows.get(uid)
        w = row.get(pair_key) if row else None
        if w is None:
            return
        w["dragging"] = False
        base = w.pop("base", None)
        wert = w["slider"].get()
        if base is not None:
            # Basiswerte vom Druck-Zeitpunkt: kein Driften während des Ziehens
            links, rechts = balance_to_channels(wert, base[0], base[1])
            self.engine.sonos.set_balance(uid, pair_key, links, rechts)
            return
        g = next((x for x in self.engine.sonos.groups() if x.uid == uid), None)
        pair = next((p for p in (g.pairs if g else []) if p.key == pair_key), None)
        if pair is None:
            return
        vols = {m.side: m.volume for m in pair.members if m.volume is not None}
        if vols.get("L") is None or vols.get("R") is None:
            return
        links, rechts = balance_to_channels(wert, vols["L"], vols["R"])
        self.engine.sonos.set_balance(uid, pair_key, links, rechts)

    def _balance_live(self, uid: str, pair_key: str, value: float) -> None:
        """Balance während des Ziehens live anwenden (gedrosselt, Basis = Druck-Zeitpunkt)."""
        row = self._group_rows.get(uid)
        w = row.get(pair_key) if row else None
        if w is None or not w.get("dragging"):
            return
        base = w.get("base")
        if base is None:
            return
        jetzt = time.monotonic()
        if jetzt - w.get("live_ts", 0.0) < 0.25:
            return
        w["live_ts"] = jetzt
        links, rechts = balance_to_channels(value, base[0], base[1])
        try:
            self.engine.sonos.set_balance(uid, pair_key, links, rechts)
        except Exception:
            pass

    def _balance_center(self, uid: str, pair_key: str) -> None:
        """Balance auf Mitte (L = R, Mittelwert bleibt erhalten)."""
        row = self._group_rows.get(uid)
        w = row.get(pair_key) if row else None
        if w is None:
            return
        w["slider"].set(50)
        g = next((x for x in self.engine.sonos.groups() if x.uid == uid), None)
        pair = next((p for p in (g.pairs if g else []) if p.key == pair_key), None)
        if pair is None:
            return
        vols = {m.side: m.volume for m in pair.members if m.volume is not None}
        if vols.get("L") is None or vols.get("R") is None:
            return
        links, rechts = balance_to_channels(50, vols["L"], vols["R"])
        self.engine.sonos.set_balance(uid, pair_key, links, rechts)

    def _test_side(self, uid: str, pair_key: str, side: str) -> None:
        self.engine.sonos.test_side(uid, pair_key, side)

    def _blink_side(self, uid: str, pair_key: str, side: str) -> None:
        """Status-LED der Box auf dieser Seite blinken lassen."""
        try:
            self.engine.sonos.blink(uid, pair_key, side)
        except Exception:
            pass

    def _pair_volume_changed(self, uid: str, pair_key: str) -> None:
        """Echte Lautstärke: beide Seiten des Stereopaars auf denselben Master-Wert setzen."""
        row = self._group_rows.get(uid)
        w = row.get(pair_key) if row else None
        if w is None:
            return
        w["vol_drag"] = False
        wert = int(round(w["vol_slider"].get()))
        self.engine.sonos.set_pair_volume(uid, pair_key, wert)

    def _total_volume_live(self, value: float) -> None:
        """Gesamtlautstärke während des Ziehens live anzeigen und gedrosselt senden."""
        wert = int(round(value))
        self.total_vol_lbl.configure(text=f"{wert} %")
        if not self._total_vol_drag:
            return
        jetzt = time.monotonic()
        if jetzt - self._total_vol_live_ts < 0.25:
            return
        self._total_vol_live_ts = jetzt
        try:
            self.engine.sonos.set_all_volume(wert)
        except Exception:
            pass

    def _total_volume_changed(self) -> None:
        """Gesamtlautstärke aller verbundenen Sonos-Boxen beim Loslassen setzen."""
        self._total_vol_drag = False
        wert = int(round(self.total_vol_slider.get()))
        self.total_vol_lbl.configure(text=f"{wert} %")
        try:
            self.engine.sonos.set_all_volume(wert)
        except Exception:
            pass

    def _next_track(self) -> None:
        """Zum nächsten Song springen."""
        try:
            self.engine.sonos.next_track()
        except Exception:
            pass

    def _prev_track(self) -> None:
        """Zum vorherigen Song springen."""
        try:
            self.engine.sonos.previous_track()
        except Exception:
            pass

    def _toggle_play_pause(self) -> None:
        """Wiedergabe starten oder pausieren."""
        try:
            self.engine.sonos.toggle_play_pause()
        except Exception:
            pass

    @staticmethod
    def _make_placeholder_cover():
        """Dezentes 44x44 Platzhalter-Cover, solange kein Album-Art geladen ist."""
        try:
            from PIL import Image, ImageDraw
            img = Image.new("RGBA", (88, 88), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((2, 2, 85, 85), radius=14, fill=(58, 63, 71, 255))
            d.ellipse((24, 48, 42, 64), fill=(232, 131, 58, 255))
            d.ellipse((50, 42, 68, 58), fill=(232, 131, 58, 255))
            d.rectangle((38, 24, 42, 56), fill=(232, 131, 58, 255))
            d.rectangle((64, 18, 68, 50), fill=(232, 131, 58, 255))
            d.polygon([(38, 24), (68, 18), (68, 26), (38, 32)], fill=(232, 131, 58, 255))
            return ctk.CTkImage(light_image=img, dark_image=img, size=(44, 44))
        except Exception:
            return None

    def _update_album_art(self, url: str) -> None:
        """Lädt das Spotify-/Sonos-Albumcover asynchron im Hintergrund, sobald der Song wechselt."""
        if not url:
            if self._last_art_url != "":
                self._last_art_url = ""
                self._current_cover_img = self._default_cover_img
                if self._default_cover_img is not None:
                    self.cover_lbl.configure(image=self._default_cover_img)
            return
        if url == self._last_art_url or url == self._art_loading_url:
            return
        self._art_loading_url = url

        def fetch(target_url: str) -> None:
            try:
                import io
                import requests
                from PIL import Image, ImageDraw

                resp = requests.get(target_url, timeout=2.5)
                resp.raise_for_status()
                raw = Image.open(io.BytesIO(resp.content)).convert("RGBA").resize((88, 88))
                mask = Image.new("L", (88, 88), 0)
                ImageDraw.Draw(mask).rounded_rectangle((0, 0, 87, 87), radius=12, fill=255)
                out = Image.new("RGBA", (88, 88), (0, 0, 0, 0))
                out.paste(raw, (0, 0), mask)
                ctk_img = ctk.CTkImage(light_image=out, dark_image=out, size=(44, 44))

                def apply_img() -> None:
                    self._last_art_url = target_url
                    self._art_loading_url = ""
                    self._current_cover_img = ctk_img
                    self.cover_lbl.configure(image=ctk_img)

                self._ui_queue.put(apply_img)
            except Exception as exc:
                log.debug("Album-Cover nicht ladbar (%s): %s", target_url, exc)
                self._art_loading_url = ""

        threading.Thread(target=fetch, args=(url,), name="album-art", daemon=True).start()

    def _stream_toggle_text(self) -> str:
        pfeil = "▾ " if self._stream_open else "▸ "
        laeuft = "  · läuft" if self.engine.stream.running else ""
        return pfeil + "PC → Sonos Live-Stream (optional)" + laeuft

    def _toggle_stream_panel(self) -> None:
        self._stream_open = not self._stream_open
        if self._stream_open:
            self.stream_body.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(0, 3))
        else:
            self.stream_body.grid_forget()
        self.stream_toggle.configure(text=self._stream_toggle_text())

    def _app_toggled(self, name: str, var: tk.BooleanVar) -> None:
        apps = set(self.cfg.trigger_apps)
        (apps.add if var.get() else apps.discard)(name)
        self.cfg.trigger_apps = sorted(apps)
        self.engine.apply_config()

    def _add_app(self) -> None:
        """Programm per Eingabefeld zur Trigger-Liste hinzufügen."""
        name = (self.app_entry.get() or "").strip().lower()
        if not name:
            return
        if not name.endswith(".exe"):
            name += ".exe"
        apps = set(self.cfg.trigger_apps)
        apps.add(name)
        self.cfg.trigger_apps = sorted(apps)
        self.engine.apply_config()
        self.app_entry.delete(0, "end")

    def _remove_app(self, name: str) -> None:
        """Programm aus der Trigger-Liste entfernen."""
        apps = set(self.cfg.trigger_apps)
        apps.discard(name)
        self.cfg.trigger_apps = sorted(apps)
        self.engine.apply_config()

    def _toggle_stream(self) -> None:
        eng = self.engine
        self.stream_btn.configure(state="disabled")
        if eng.stream.running:
            def stop():
                eng.stop_stream()
                self._ui_queue.put(lambda: self.stream_btn.configure(state="normal"))
            threading.Thread(target=stop, daemon=True).start()
            return
        label = self.stream_group_var.get()
        uid = next((g.uid for g in eng.sonos.groups() if g.label == label), None)
        if uid is None:
            self.stream_btn.configure(state="normal")
            self.stream_label.configure(text="Bitte zuerst eine Sonos-Gruppe wählen.", text_color=COLOR_STOP)
            return

        def start():
            try:
                url = eng.start_stream(uid)
                msg, color = f"Läuft: {url}", COLOR_OK
            except Exception as exc:
                msg, color = f"Fehler: {exc}", COLOR_STOP
            self._ui_queue.put(lambda: (self.stream_btn.configure(state="normal"),
                                        self.stream_label.configure(text=msg, text_color=color)))

        threading.Thread(target=start, daemon=True).start()

    # ==================================================================
    # Periodische Updates
    # ==================================================================
    def _tick(self) -> None:
        while True:
            try:
                self._ui_queue.get_nowait()()
            except queue.Empty:
                break
            except Exception:
                log.exception("UI-Callback fehlgeschlagen")
        mon = self.engine.monitor
        if not self.cfg.master_active:
            self.state_pill.configure(text="BYPASS", fg_color=COLOR_BYPASS)
        elif mon.state is State.SPEAKING:
            self.state_pill.configure(
                text="SPRACHE" if mon.active_trigger == "Mikrofon" else "SOUND",
                fg_color=COLOR_SPEAKING)
        else:
            self.state_pill.configure(text="IDLE", fg_color=COLOR_IDLE)
        self.meter.set(min(1.0, mon.trigger_peak * 4))
        trig = f" · {mon.active_trigger}" if mon.state is State.SPEAKING and mon.active_trigger else ""
        self.meter_label.configure(text=f"Trigger-Peak {mon.trigger_peak:.3f}{trig}")
        mic = getattr(mon, "mic", None)
        if mic is not None:
            self.mic_bar.set(min(1.0, mic.peak * 4))
            if mic.error:
                self.mic_info.configure(text=mic.error[:70], text_color=COLOR_STOP)
            elif not self.cfg.mic_enabled:
                self.mic_info.configure(text="aus", text_color="gray")
            elif mic.speaking:
                self.mic_info.configure(text="spricht", text_color=COLOR_SPEAKING)
            elif mic.in_use:
                self.mic_info.configure(text="Aufnahme: " + ", ".join(mic.users)[:70],
                                        text_color=COLOR_OK)
            else:
                self.mic_info.configure(text="frei", text_color="gray")
        self._update_apps(mon.process_peaks)
        self._update_log()
        self.after(100, self._tick)

    def _slow_tick(self) -> None:
        self._update_groups()
        self._update_stream_label()
        self.after(1000, self._slow_tick)

    def _update_apps(self, peaks: dict[str, float]) -> None:
        names = set(peaks) | set(self.cfg.trigger_apps) | (LOCAL_MUSIC_APPS & set(peaks))
        names -= {"system", "audiodg.exe"}
        if set(self._app_rows) != names:
            for row in self._app_rows.values():
                for w in row["widgets"]:
                    w.destroy()
            self._app_rows.clear()
            for i, name in enumerate(sorted(names)):
                self._app_rows[name] = self._make_app_row(i, name)
        for name, row in self._app_rows.items():
            p = peaks.get(name)
            row["bar"].set(min(1.0, (p or 0.0) * 4))
            if p is None:
                row["info"].configure(text="nicht aktiv")
            else:
                row["info"].configure(text=f"{p:.3f}")

    def _make_app_row(self, i: int, name: str) -> dict:
        f = self.apps_frame
        if name in NEVER_TRIGGER:
            chk = ctk.CTkLabel(f, text=f"♫ {name}", anchor="w")
            chk.grid(row=i, column=0, sticky="w", padx=4, pady=2)
        else:
            var = tk.BooleanVar(value=name in self.cfg.trigger_apps)
            chk = ctk.CTkCheckBox(f, text=name, variable=var,
                                  command=lambda n=name, v=var: self._app_toggled(n, v))
            chk.grid(row=i, column=0, sticky="w", padx=4, pady=2)
        bar = ctk.CTkProgressBar(f, height=8)
        bar.set(0)
        bar.grid(row=i, column=1, sticky="ew", padx=8)
        info = ctk.CTkLabel(f, text="", width=70, text_color="gray", font=ctk.CTkFont(size=11))
        info.grid(row=i, column=2, sticky="e", padx=4)
        entf = ctk.CTkButton(f, text="×", width=24, height=20, font=ctk.CTkFont(size=12),
                             fg_color="transparent", hover_color=("#e5e5e5", "#2a2d2e"),
                             text_color=("gray25", "gray80"),
                             command=lambda n=name: self._remove_app(n))
        entf.grid(row=i, column=3, sticky="e", padx=(2, 2))
        return {"widgets": (chk, bar, info, entf), "bar": bar, "info": info}

    def _update_groups(self) -> None:
        groups = self.engine.sonos.groups()
        signature = tuple((g.uid, g.label, len(g.pairs)) for g in groups) + (
            self.cfg.sonos_all_groups, self.engine.discovering and not groups)
        if signature != self._group_signature:
            self._group_signature = signature
            for row in self._group_rows.values():
                row["frame"].destroy()
            self._group_rows.clear()
            self.groups_empty.pack_forget()
            if not groups:
                if self.engine.discovering:
                    self.groups_empty.configure(text="Suche Sonos-Geräte …")
                else:
                    self.groups_empty.configure(text="Keine Sonos-Gruppen gefunden.\n"
                                                     "Gleiches WLAN? Firewall? → ⟳ Topologie")
                self.groups_empty.pack(pady=20)
            for g in groups:
                fr = ctk.CTkFrame(self.groups_frame, fg_color="transparent")
                fr.pack(fill="x", pady=2)
                checked = self.cfg.sonos_all_groups or g.uid in self.cfg.sonos_groups
                var = tk.BooleanVar(value=checked)
                ctk.CTkCheckBox(fr, text=g.label, variable=var,
                                command=lambda u=g.uid, v=var: self._group_toggled(u, v)).pack(anchor="w")
                pair_widgets = {}
                for pair in g.pairs:
                    pair_lbl = ctk.CTkLabel(fr, text="Paar: " + self._pair_line(pair),
                                            text_color="#8a8f98",
                                            font=ctk.CTkFont(size=11), anchor="w")
                    pair_lbl.pack(anchor="w", padx=28)
                    laut = ctk.CTkFrame(fr, fg_color="transparent")
                    laut.pack(fill="x", padx=28, pady=(1, 0))
                    ctk.CTkLabel(laut, text="Lautstärke", font=ctk.CTkFont(size=11)).pack(side="left")
                    p_slider = ctk.CTkSlider(laut, from_=0, to=100, number_of_steps=100, width=130)
                    p_slider.set(0)
                    p_slider.pack(side="left", padx=6)
                    p_lbl = ctk.CTkLabel(laut, text="", text_color="gray", font=ctk.CTkFont(size=11))
                    p_lbl.pack(side="left", padx=6)
                    bal = ctk.CTkFrame(fr, fg_color="transparent")
                    bal.pack(fill="x", padx=28, pady=(1, 0))
                    ctk.CTkLabel(bal, text="Balance", font=ctk.CTkFont(size=11)).pack(side="left")
                    slider = ctk.CTkSlider(bal, from_=0, to=100, number_of_steps=100, width=170,
                                           command=lambda v, u=g.uid, k=pair.key:
                                           self._balance_live(u, k, v))
                    slider.set(50)
                    slider.pack(side="left", padx=6)

                    w = {"slider": slider, "bal_lbl": None, "dragging": False, "base": None,
                         "vol_slider": p_slider, "vol_lbl": p_lbl, "vol_drag": False,
                         "pair_lbl": pair_lbl}

                    def _bal_press(_e, ww=w, u=g.uid, k=pair.key):
                        # Basiswerte des Paars merken: Balance rechnet darauf, nicht auf
                        # den (im Sekundentakt) nachlaufenden Poller-Werten
                        ww["dragging"] = True
                        ww["base"] = None
                        gr = next((x for x in self.engine.sonos.groups() if x.uid == u), None)
                        pr = next((p for p in (gr.pairs if gr else []) if p.key == k), None)
                        if pr:
                            vols = {mm.side: mm.volume for mm in pr.members
                                    if mm.volume is not None}
                            if vols.get("L") is not None and vols.get("R") is not None:
                                ww["base"] = (vols["L"], vols["R"])

                    slider.bind("<ButtonPress-1>", _bal_press)
                    slider.bind("<ButtonRelease-1>",
                                lambda _e, u=g.uid, k=pair.key: self._balance_changed(u, k))
                    p_slider.bind("<ButtonPress-1>", lambda _e, ww=w: ww.update(vol_drag=True))
                    p_slider.bind("<ButtonRelease-1>",
                                  lambda _e, u=g.uid, k=pair.key: self._pair_volume_changed(u, k))
                    bal_lbl = ctk.CTkLabel(bal, text="", text_color="gray", font=ctk.CTkFont(size=11))
                    bal_lbl.pack(side="left", padx=6)
                    w["bal_lbl"] = bal_lbl
                    mitte = ctk.CTkButton(bal, text="Mitte", width=52, height=22,
                                          font=ctk.CTkFont(size=11),
                                          command=lambda u=g.uid, k=pair.key:
                                          self._balance_center(u, k))
                    mitte.pack(side="left", padx=(6, 0))
                    buttons = ctk.CTkFrame(fr, fg_color="transparent")
                    buttons.pack(fill="x", padx=28, pady=(1, 0))
                    ctk.CTkButton(buttons, text="Nur links hören", width=110, height=22,
                                  font=ctk.CTkFont(size=11),
                                  command=lambda u=g.uid, k=pair.key: self._test_side(u, k, "L")
                                  ).pack(side="left")
                    ctk.CTkButton(buttons, text="Nur rechts hören", width=110, height=22,
                                  font=ctk.CTkFont(size=11),
                                  command=lambda u=g.uid, k=pair.key: self._test_side(u, k, "R")
                                  ).pack(side="left", padx=6)
                    ctk.CTkButton(buttons, text="L blinken", width=70, height=22,
                                  font=ctk.CTkFont(size=11),
                                  command=lambda u=g.uid, k=pair.key: self._blink_side(u, k, "L")
                                  ).pack(side="left", padx=(18, 0))
                    ctk.CTkButton(buttons, text="R blinken", width=70, height=22,
                                  font=ctk.CTkFont(size=11),
                                  command=lambda u=g.uid, k=pair.key: self._blink_side(u, k, "R")
                                  ).pack(side="left", padx=6)
                    pair_widgets[pair.key] = w
                status = ctk.CTkLabel(fr, text="", text_color="gray", font=ctk.CTkFont(size=11), anchor="w")
                status.pack(anchor="w", padx=28)
                self._group_rows[g.uid] = {"frame": fr, "status": status, **pair_widgets}
            labels = [g.label for g in groups] or ["–"]
            self.stream_menu.configure(values=labels)
            if self.stream_group_var.get() not in labels:
                self.stream_group_var.set(labels[0])
        vols_all = [g.volume for g in groups if g.volume is not None]
        if vols_all and not self._total_vol_drag:
            avg_vol = int(round(sum(vols_all) / len(vols_all)))
            self.total_vol_slider.set(avg_vol)
            self.total_vol_lbl.configure(text=f"{avg_vol} %")
        elif not vols_all and not self._total_vol_drag:
            self.total_vol_lbl.configure(text="– %")

        is_playing = any(g.transport_state in ("PLAYING", "TRANSITIONING") for g in groups)
        self.play_pause_btn.configure(
            text="⏸ Pause" if is_playing else "▶ Start",
            fg_color=("#d97724", "#c4681b") if is_playing else ("#2e8b57", "#236b43"),
            hover_color=("#b5611b", "#9e5314") if is_playing else ("#246e45", "#1b5233"),
        )

        tracks = [g.current_track for g in groups if getattr(g, "current_track", "")]
        if tracks:
            anzeige = tracks[0] if len(tracks[0]) <= 54 else tracks[0][:51] + "…"
            self.now_playing_lbl.configure(text=f"♫  {anzeige}")
        elif is_playing:
            self.now_playing_lbl.configure(text="♫  Wiedergabe läuft")
        else:
            self.now_playing_lbl.configure(text="♫  Kein Song aktiv")

        art_urls = [g.album_art_url for g in groups if getattr(g, "album_art_url", "")]
        self._update_album_art(art_urls[0] if art_urls else "")

        for g in groups:
            row = self._group_rows.get(g.uid)
            if not row:
                continue
            parts = [STATE_LABELS.get(g.transport_state, g.transport_state.lower())]
            if g.volume is not None:
                parts.append(f"Lautstärke {g.volume}")
            if getattr(g, "current_track", ""):
                kurz = g.current_track if len(g.current_track) <= 45 else g.current_track[:42] + "…"
                parts.append(f"♫ {kurz}")
            if g.ducked:
                parts.append("▼ gedimmt")
            if g.paused_by_us:
                parts.append("⏸ von uns pausiert")
            if g.uid == self.engine.stream_uid:
                parts.append("♫ PC-Stream")
            if len(g.member_names) > 1:
                parts.append(" + ".join(g.member_names))
            row["status"].configure(text=" · ".join(parts),
                                    text_color=COLOR_SPEAKING if g.ducked or g.paused_by_us else "gray")
            for pair in g.pairs:
                w = row.get(pair.key)
                if w is None:
                    continue
                neu = "Paar: " + self._pair_line(pair)
                if w["pair_lbl"].cget("text") != neu:
                    w["pair_lbl"].configure(text=neu)   # Akkustand aktualisieren
                vols = {m.side: m.volume for m in pair.members if m.volume is not None}
                if (vols.get("L") is not None and vols.get("R") is not None
                        and not w.get("dragging")):
                    w["slider"].set(50 + max(-50, min(50, (vols["R"] - vols["L"]) // 2)))
                    w["bal_lbl"].configure(text=f"L {vols['L']} · R {vols['R']}")
                master = {m.side: m.master for m in pair.members if m.master is not None}
                if (master.get("L") is not None and master.get("R") is not None
                        and not w.get("vol_drag")):
                    links, rechts = master["L"], master["R"]
                    w["vol_slider"].set(int(round((links + rechts) / 2)))
                    w["vol_lbl"].configure(
                        text=f"{links} %" if links == rechts else f"L {links} · R {rechts}")

    def _update_stream_label(self) -> None:
        self.stream_toggle.configure(text=self._stream_toggle_text())
        s = self.engine.stream
        if s.running:
            self.stream_btn.configure(text="■ Stream stoppen", fg_color=COLOR_STOP, hover_color=COLOR_STOP_HOVER)
            self.stream_label.configure(
                text=f"Läuft · {s.capture_info} · Clients: {s.client_count}", text_color=COLOR_OK)
        else:
            self.stream_btn.configure(text="▶ Stream starten", fg_color=("#3a7ebf", "#1f538d"),
                                      hover_color=("#325882", "#14375e"))
            if self.stream_label.cget("text").startswith("Läuft"):
                self.stream_label.configure(text="Aus", text_color="gray")

    def _update_log(self) -> None:
        events = self.engine.events
        if len(events) == self._event_count and self._event_count < events.maxlen:
            return
        self._event_count = len(events)
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("end", "\n".join(list(events)[-50:]))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # ==================================================================
    # Tray
    # ==================================================================
    def _setup_tray(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw
        except Exception:
            log.info("pystray/Pillow nicht verfügbar – kein Tray-Icon")
            return
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((4, 4, 60, 60), fill=(232, 131, 58, 255))
        d.polygon([(22, 18), (22, 46), (46, 32)], fill="white")
        self._pystray = pystray

        def post(fn):
            return lambda *_: self._ui_queue.put(fn)

        menu = pystray.Menu(
            pystray.MenuItem("Dashboard öffnen", post(self._show), default=True),
            pystray.MenuItem("Master aktiv", post(self._tray_toggle_master),
                             checked=lambda _i: self.cfg.master_active),
            pystray.MenuItem("Sonos Sofort-Stopp", post(self._emergency_stop)),
            pystray.MenuItem("Start / Pause (Pause-Taste)", post(self._media_key_pause)),
            pystray.MenuItem("Nächster Song", post(self._next_track)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Beenden", post(self._quit)),
        )
        self._tray = pystray.Icon("sonosmusicdrop", img, "SonosMusicDrop", menu)
        self._tray.run_detached()

    def _update_tray_menu(self) -> None:
        if self._tray:
            self._tray.update_menu()

    # ==================================================================
    # Taskleisten-Hover-Buttons + Funktionstaste "Pause"
    # ==================================================================
    def _setup_win_media(self) -> None:
        """Taskleisten-Vorschau-Buttons (⏮ ⏯ ⏹ ⏭) und globale Pause-Taste aktivieren."""
        from .win_media_controls import GlobalPauseHotkey, TaskbarThumbBar

        try:
            self._thumbbar = TaskbarThumbBar(
                self, on_prev=self._prev_track, on_play_pause=self._media_key_pause,
                on_stop=self._emergency_stop, on_next=self._next_track)
            self._thumbbar.attach()
        except Exception:
            log.exception("Taskleisten-Buttons nicht verfügbar")
        try:
            # Hotkey-Thread -> Aufruf über die UI-Queue in den Tk-Thread holen
            self._pause_hotkey = GlobalPauseHotkey(
                lambda: self._ui_queue.put(self._media_key_pause))
            self._pause_hotkey.start()
        except Exception:
            log.exception("Pause-Taste nicht registrierbar")

    def _media_key_pause(self) -> None:
        """Pause-Taste / Taskleisten-⏯: nur Sonos, mit YouTube-Schutz (siehe Engine)."""
        try:
            self.engine.media_key_pause()
        except Exception:
            log.exception("Pause-Taste fehlgeschlagen")

    def _tray_toggle_master(self) -> None:
        self.master_var.set(not self.cfg.master_active)
        self._toggle_master()

    def _show(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def _on_close(self) -> None:
        if self._tray and not self._quitting:
            self.withdraw()  # in den Tray minimieren, Ducking läuft weiter
        else:
            self._quit()

    def _quit(self) -> None:
        self._quitting = True
        if getattr(self, "_pause_hotkey", None) is not None:
            self._pause_hotkey.stop()
        if self._tray:
            try:
                self._tray.stop()
            except Exception:
                pass
        self.quit()
        self.destroy()
