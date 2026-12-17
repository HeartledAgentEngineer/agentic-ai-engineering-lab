"""Kleines schwebendes Fenster nahe der Markierung: Absatz-Sprünge, Pause/Weiter, Stopp.

Normalerweise ist es eine kompakte Leiste (das Wort wird im Originalprogramm markiert). Geht das
nicht, zeigt `textfeld_zeigen` den gerade gelesenen Absatz; das gesprochene Wort ist
hervorgehoben und wandert mit, Gesprochenes ist gedimmt. Das Fenster lässt sich mit der Maus
verschieben, auch auf einen anderen Bildschirm.

Das Fenster nimmt der Anwendung nie den Fokus (`WS_EX_NOACTIVATE`), deshalb sind
die Knöpfe Beschriftungen mit Klick-Bindung statt Schaltflächen. tkinter läuft im
Hauptfaden; andere Fäden reichen Aufträge über eine Warteschlange herein.
"""
from __future__ import annotations

import ctypes
import queue

import kern

ABSTAND = 8
MAUS_ABSTAND = 24
HINWEIS_MS = 3000
TEXT_ZEICHEN = 52      # Breite des Textfelds in Zeichen
TEXT_ZEILEN_MAX = 6
HINTERGRUND = '#1e1f24'
TEXTFELD = '#272930'
TEXTFARBE = '#ffffff'
GESPROCHEN = '#7d8190'
WORT_HINTERGRUND = '#f5c542'
WORT_VORDERGRUND = '#16171b'
KNOPF = '#3a3c44'
KNOPF_HOVER = '#555863'
POPUP_RAHMEN = '#4b4e5a'


def position(rechteck, maus, breite, hoehe, bereich) -> tuple[int, int]:
    """Unter der Markierung, bei Platzmangel darüber; sonst am Mauszeiger."""
    links, oben, rechts, unten = bereich
    if rechteck is not None:
        x, y_oben, _, h = rechteck
        y = y_oben + h + ABSTAND
        if y + hoehe > unten:
            y = y_oben - ABSTAND - hoehe
    else:
        x, y = maus[0], maus[1] + MAUS_ABSTAND
    x = max(links, min(x, rechts - breite))
    y = max(oben, min(y, unten - hoehe))
    return int(x), int(y)


def verschoben(fenster, maus_start, maus_jetzt, breite, hoehe, bereich) -> tuple[int, int]:
    """Neue Fensterposition beim Ziehen: um die Mausbewegung versetzt, im sichtbaren Bereich."""
    links, oben, rechts, unten = bereich
    x = fenster[0] + maus_jetzt[0] - maus_start[0]
    y = fenster[1] + maus_jetzt[1] - maus_start[1]
    return int(max(links, min(x, rechts - breite))), int(max(oben, min(y, unten - hoehe)))


def _arbeitsbereich(x: int, y: int) -> tuple[int, int, int, int]:
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                    ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]

    user32 = ctypes.WinDLL('user32')
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
    monitor = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)
    info = MonitorInfo()
    info.cbSize = ctypes.sizeof(MonitorInfo)
    user32.GetMonitorInfoW(monitor, ctypes.byref(info))
    r = info.rcWork
    return r.left, r.top, r.right, r.bottom


class Anzeige:
    """Fadensicher: alle öffentlichen Methoden stellen nur Aufträge ein."""

    sprecher = 'Klaus'   # Name der aktiven Stimme; Tray und Leisten-Dropdown halten ihn synchron.

    def __init__(self, bei_pause, bei_stopp, bei_zurueck=None, bei_vor=None,
                 stimmen=None, bei_stimme=None):
        self._auftraege: queue.Queue = queue.Queue()
        self._bei_pause = bei_pause
        self._bei_stopp = bei_stopp
        self._bei_zurueck = bei_zurueck or (lambda: None)
        self._bei_vor = bei_vor or (lambda: None)
        self._stimmen = list(stimmen) if stimmen else []   # [(kennung, anzeige, beschriftung), ...]
        self._bei_stimme = bei_stimme or (lambda _kennung: None)
        self._stimme_kennung = self._stimmen[0][0] if self._stimmen else 'klaus'
        self._stimmen_popup = None
        self._knopf_stimme = None
        self._hinweis_timer = None
        self._rechteck = None
        self._verschoben = None        # (x, y) nach dem Ziehen; gilt bis zum Neustart
        self._ziehen = None            # (Fensterposition, Mausposition) beim Ziehen
        self._texte: list[str] = []
        self._absatz_stelle: dict[int, int] = {}
        self._versaetze: list[int] = []
        self._bloecke: list[str] = []
        self._absaetze: list[int] = []
        self._absatz_aktuell = None
        self._block_aktuell = 0
        self._anteil = 0.0
        self._textmodus = False
        self._absatz_im_feld = None
        self._status_text = ''

    # Von beliebigen Fäden aufrufbar
    def stimme_setzen(self, anzeige: str, kennung: str | None = None):
        """Aktualisiert die angezeigte Stimme (z. B. nach Wechsel über das Tray-Menü)."""
        self.sprecher = anzeige
        self._auftraege.put(('stimme_setzen', anzeige, kennung))

    def start(self, rechteck):
        self._auftraege.put(('start', rechteck))

    def text_setzen(self, bloecke, absaetze):
        """Blöcke und ihre Absatznummern der neuen Sitzung (für Textfeld und Markierung)."""
        self._auftraege.put(('text_setzen', list(bloecke), list(absaetze)))

    def textfeld_zeigen(self):
        """Ab jetzt steht der Text im Fenster (Markierung im Original nicht möglich)."""
        self._auftraege.put(('textfeld_zeigen',))

    def fortschritt(self, nummer, gesamt):
        self._auftraege.put(('fortschritt', nummer, gesamt))

    def position(self, nummer, anteil):
        self._auftraege.put(('position', nummer, anteil))

    def pause(self, pausiert):
        self._auftraege.put(('pause', pausiert))

    def verbergen(self):
        self._auftraege.put(('verbergen',))

    def hinweis(self, text, rechteck=None):
        self._auftraege.put(('hinweis', text, rechteck))

    def beenden(self):
        self._auftraege.put(('beenden',))

    # Nur im Hauptfaden
    def laufen(self):
        self._aufbauen()
        self.root.after(30, self._abarbeiten)
        self.root.mainloop()

    def _aufbauen(self):
        import tkinter as tk

        self.root = root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        root.attributes('-topmost', True)
        root.configure(bg=HINTERGRUND)
        self._rahmen = tk.Frame(root, bg=HINTERGRUND, padx=10, pady=7)
        self._rahmen.pack()
        self._zeile = tk.Frame(self._rahmen, bg=HINTERGRUND)
        self._zeile.pack(fill='x')
        if self._stimmen:
            self._knopf_stimme = tk.Label(
                self._zeile, text=f'{self.sprecher} ▾', bg=KNOPF, fg=TEXTFARBE,
                padx=9, pady=3, font=('Segoe UI', 9, 'bold'), cursor='hand2')
            self._knopf_stimme.bind('<Button-1>', self._stimmen_menue_umschalten)
            self._knopf_stimme.bind('<Enter>', lambda _e: self._knopf_stimme.configure(bg=KNOPF_HOVER))
            self._knopf_stimme.bind('<Leave>', lambda _e: self._knopf_stimme.configure(bg=KNOPF))
            self._knopf_stimme.pack(side='left', padx=(0, 8))
        status_breite = 18 if self._stimmen else 26
        self._status = tk.Label(self._zeile, text='', bg=HINTERGRUND, fg=TEXTFARBE,
                                font=('Segoe UI', 10), anchor='w', width=status_breite)
        self._status.pack(side='left', padx=(0, 10))
        self._knopf_zurueck = self._knopf('⏮', self._bei_zurueck, symbol=True)
        self._knopf_pause = self._knopf('Pause', self._bei_pause)
        self._knopf_vor = self._knopf('⏭', self._bei_vor, symbol=True)
        self._knopf_stopp = self._knopf('Stopp', self._bei_stopp)
        self._knoepfe_alle = (self._knopf_zurueck, self._knopf_pause, self._knopf_vor, self._knopf_stopp)
        self._text = tk.Text(
            self._rahmen, width=TEXT_ZEICHEN, height=2, wrap='word', bg=TEXTFELD, fg=TEXTFARBE,
            font=('Segoe UI', 11), relief='flat', borderwidth=0, highlightthickness=0,
            padx=8, pady=6, cursor='fleur', takefocus=0, state='disabled', spacing3=2)
        self._text.tag_configure('gesprochen', foreground=GESPROCHEN)
        self._text.tag_configure('wort', background=WORT_HINTERGRUND, foreground=WORT_VORDERGRUND)
        for griff in (self._rahmen, self._zeile, self._status, self._text):
            self._ziehbar(griff)
        root.update_idletasks()
        self._nicht_aktivierbar()

    def _ziehbar(self, griff):
        """Ziehen mit der linken Maustaste verschiebt das Fenster; Knöpfe behalten ihren Klick."""
        griff.bind('<ButtonPress-1>', self._ziehen_beginn)
        griff.bind('<B1-Motion>', self._ziehen_weiter)
        griff.bind('<ButtonRelease-1>', self._ziehen_ende)

    def _ziehen_beginn(self, ereignis):
        self._stimmen_menue_schliessen()
        self._ziehen = ((self.root.winfo_x(), self.root.winfo_y()), (ereignis.x_root, ereignis.y_root))
        return 'break'

    def _stimmen_menue_schliessen(self):
        if self._stimmen_popup is not None:
            try:
                self._stimmen_popup.destroy()
            except Exception:
                pass
            self._stimmen_popup = None

    def _stimmen_menue_umschalten(self, _ereignis=None):
        if self._stimmen_popup is not None:
            self._stimmen_menue_schliessen()
            return 'break'
        if not self._stimmen or self._knopf_stimme is None:
            return 'break'
        import tkinter as tk

        popup = tk.Toplevel(self.root)
        popup.withdraw()
        popup.overrideredirect(True)
        popup.attributes('-topmost', True)
        popup.configure(bg=POPUP_RAHMEN, padx=1, pady=1)
        innen = tk.Frame(popup, bg=HINTERGRUND, padx=4, pady=4)
        innen.pack()
        for kennung, anzeige, beschriftung in self._stimmen:
            aktiv = kennung == self._stimme_kennung
            text = f'● {beschriftung}' if aktiv else f'   {beschriftung}'
            eintrag = tk.Label(
                innen, text=text, bg=HINTERGRUND, fg=TEXTFARBE, anchor='w',
                padx=8, pady=4, font=('Segoe UI', 9, 'bold' if aktiv else 'normal'), cursor='hand2')
            eintrag.bind('<Enter>', lambda _e, w=eintrag: w.configure(bg=KNOPF_HOVER))
            eintrag.bind('<Leave>', lambda _e, w=eintrag: w.configure(bg=HINTERGRUND))
            eintrag.bind('<Button-1>', lambda _e, k=kennung, a=anzeige: self._stimme_waehlen(k, a))
            eintrag.pack(fill='x')
        popup.update_idletasks()
        bx = self._knopf_stimme.winfo_rootx()
        by = self._knopf_stimme.winfo_rooty()
        bh = self._knopf_stimme.winfo_height()
        pw, ph = popup.winfo_reqwidth(), popup.winfo_reqheight()
        links, oben, rechts, unten = _arbeitsbereich(bx, by)
        px = max(links, min(bx, rechts - pw))
        py = by + bh + 4
        if py + ph > unten:
            py = max(oben, by - ph - 4)
        popup.geometry(f'+{int(px)}+{int(py)}')
        popup.deiconify()
        popup.attributes('-topmost', True)
        self._nicht_aktivierbar(popup)
        self._stimmen_popup = popup
        return 'break'

    def _stimme_waehlen(self, kennung: str, anzeige: str):
        self._stimmen_menue_schliessen()
        self._stimme_setzen(anzeige, kennung)
        self._bei_stimme(kennung)
        return 'break'

    def _stimme_setzen(self, anzeige: str, kennung: str | None = None):
        self._stimmen_menue_schliessen()
        self.sprecher = anzeige
        if kennung is not None:
            self._stimme_kennung = kennung
        if self._knopf_stimme is not None:
            self._knopf_stimme.configure(text=f'{anzeige} ▾')

    def _ziehen_ende(self, _ereignis):
        self._ziehen = None
        return 'break'

    def _ziehen_weiter(self, ereignis):
        if self._ziehen is None:
            return 'break'
        fenster, maus = self._ziehen
        x, y = verschoben(fenster, maus, (ereignis.x_root, ereignis.y_root),
                          self.root.winfo_width(), self.root.winfo_height(),
                          _arbeitsbereich(ereignis.x_root, ereignis.y_root))
        self._verschoben = (x, y)
        self.root.geometry(f'+{x}+{y}')
        return 'break'

    def _knopf(self, text, aktion, symbol=False):
        import tkinter as tk

        schrift = ('Segoe UI Symbol', 10) if symbol else ('Segoe UI', 9, 'bold')
        knopf = tk.Label(self._zeile, text=text, bg=KNOPF, fg=TEXTFARBE, padx=10 if not symbol else 8,
                         pady=3, font=schrift, cursor='hand2')
        knopf.bind('<Button-1>', lambda _ereignis: (self._stimmen_menue_schliessen(), aktion()))
        knopf.bind('<Enter>', lambda _ereignis: knopf.configure(bg=KNOPF_HOVER))
        knopf.bind('<Leave>', lambda _ereignis: knopf.configure(bg=KNOPF))
        knopf.pack(side='left', padx=(4, 0))
        return knopf

    def _nicht_aktivierbar(self, fenster=None):
        from ctypes import wintypes

        GWL_EXSTYLE = -20
        WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = 0x08000000, 0x00000080
        ziel = fenster or self.root
        user32 = ctypes.WinDLL('user32')
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        hwnd = user32.GetParent(ziel.winfo_id()) or ziel.winfo_id()
        stil = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, stil | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)

    def _abarbeiten(self):
        try:
            while True:
                auftrag = self._auftraege.get_nowait()
                if auftrag[0] == 'beenden':
                    self._stimmen_menue_schliessen()
                    self.root.destroy()
                    return
                getattr(self, '_' + auftrag[0])(*auftrag[1:])
        except queue.Empty:
            pass
        self.root.after(30, self._abarbeiten)

    def _hinweis_abbrechen(self):
        if self._hinweis_timer is not None:
            self.root.after_cancel(self._hinweis_timer)
            self._hinweis_timer = None

    def _knoepfe(self, sichtbar):
        if self._knopf_stimme is not None:
            if sichtbar:
                self._knopf_stimme.pack(side='left', before=self._status, padx=(0, 8))
            else:
                self._knopf_stimme.pack_forget()
        for knopf in self._knoepfe_alle:
            if sichtbar:
                knopf.pack(side='left', padx=(4, 0))
            else:
                knopf.pack_forget()

    def _textfeld(self, sichtbar):
        if sichtbar:
            self._text.pack(fill='x', pady=(6, 0))
        else:
            self._text.pack_forget()

    def _zeigen(self, rechteck):
        """Setzt das Fenster nahe der Markierung, oder an die Stelle, an die es gezogen wurde."""
        root = self.root
        root.update_idletasks()
        breite, hoehe = root.winfo_reqwidth(), root.winfo_reqheight()
        if self._verschoben is not None:
            anker = self._verschoben
            bereich = _arbeitsbereich(*anker)
            x, y = verschoben(anker, (0, 0), (0, 0), breite, hoehe, bereich)
        else:
            maus = root.winfo_pointerxy()
            anker = (rechteck[0], rechteck[1]) if rechteck else maus
            x, y = position(rechteck, maus, breite, hoehe, _arbeitsbereich(*anker))
        root.geometry(f'+{x}+{y}')
        root.deiconify()
        root.attributes('-topmost', True)

    def _start(self, rechteck):
        self._hinweis_abbrechen()
        self._stimmen_menue_schliessen()
        self._rechteck = rechteck
        self._texte, self._bloecke, self._absaetze = [], [], []
        self._absatz_aktuell = None
        self._absatz_im_feld = None
        self._block_aktuell = 0
        self._anteil = 0.0
        self._textmodus = False
        self._knoepfe(True)
        self._textfeld(False)
        self._knopf_pause.configure(text='Pause')
        self._status.configure(width=18 if self._stimmen else 26)
        self._setze_status('Setzt an …' if self._stimmen else f'{self.sprecher} setzt an …')
        self._zeigen(rechteck)

    def _text_setzen(self, bloecke, absaetze):
        self._bloecke, self._absaetze = bloecke, absaetze
        self._texte, self._absatz_stelle, self._versaetze = kern.baue_absatztexte(bloecke, absaetze)
        self._absatz_aktuell = None
        self._absatz_im_feld = None

    def _textfeld_zeigen(self):
        if not self._texte:
            return
        self._textmodus = True
        self._feld_nachziehen()

    def _feld_nachziehen(self):
        """Zeigt Absatz und Wort des laufenden Blocks, auch beim Umschalten mitten im Lesen."""
        if not self._textmodus or not (0 <= self._block_aktuell < len(self._absaetze)):
            return
        absatz = self._absaetze[self._block_aktuell]
        if absatz != self._absatz_im_feld:
            self._absatz_anzeigen(absatz)
        self._markiere(self._block_aktuell, self._anteil)

    def _setze_status(self, text):
        self._status_text = text
        self._status.configure(text=text)

    def _absatz_zeile(self):
        if not self._texte or self._absatz_aktuell is None:
            return ''
        return f'Absatz {self._absatz_stelle[self._absatz_aktuell] + 1} von {len(self._texte)}'

    def _absatz_anzeigen(self, absatz):
        """Schreibt den Absatz ins Textfeld und passt Höhe und Fensterlage an."""
        self._absatz_im_feld = absatz
        text = self._texte[self._absatz_stelle[absatz]]
        feld = self._text
        feld.configure(state='normal')
        feld.delete('1.0', 'end')
        feld.insert('1.0', text)
        feld.configure(state='disabled')
        self._textfeld(True)
        self.root.update_idletasks()
        try:
            zeilen = int(feld.count('1.0', 'end-1c', 'displaylines')[0]) + 1
        except Exception:   # Ältere Tk-Fassungen kennen `count` nicht.
            zeilen = len(text) // TEXT_ZEICHEN + 2
        feld.configure(height=min(TEXT_ZEILEN_MAX, max(2, zeilen)))
        self._zeigen(self._rechteck)

    def _markiere(self, index, anteil):
        if not (0 <= index < len(self._bloecke)) or self._absatz_im_feld is None:
            return
        anfang, ende = kern.wort_bereich(self._bloecke[index], anteil)
        versatz = self._versaetze[index]
        feld = self._text
        feld.tag_remove('gesprochen', '1.0', 'end')
        feld.tag_remove('wort', '1.0', 'end')
        feld.tag_add('gesprochen', '1.0', f'1.0+{versatz + anfang}c')
        feld.tag_add('wort', f'1.0+{versatz + anfang}c', f'1.0+{versatz + ende}c')
        feld.see(f'1.0+{versatz + anfang}c')

    def _fortschritt(self, nummer, gesamt):
        index = nummer - 1
        self._block_aktuell = index
        self._anteil = 0.0
        if self._bloecke and 0 <= index < len(self._absaetze):
            self._absatz_aktuell = self._absaetze[index]
            self._feld_nachziehen()
            zeile = self._absatz_zeile()
            self._setze_status(zeile if self._stimmen else f'{self.sprecher} liest · {zeile}')
        else:
            self._setze_status(f'Block {nummer} von {gesamt}' if self._stimmen else f'{self.sprecher} liest: Block {nummer} von {gesamt}')

    def _position(self, nummer, anteil):
        if nummer - 1 == self._block_aktuell:
            self._anteil = anteil
            if self._textmodus:
                self._markiere(nummer - 1, anteil)

    def _pause(self, pausiert):
        self._knopf_pause.configure(text='Weiter' if pausiert else 'Pause')
        if pausiert:
            zeile = self._absatz_zeile()
            self._setze_status(f'Pausiert · {zeile}' if zeile else 'Pausiert')
        elif self._bloecke:
            zeile = self._absatz_zeile()
            self._setze_status(zeile if self._stimmen else f'{self.sprecher} liest · {zeile}')

    def _verbergen(self):
        self._hinweis_abbrechen()
        self._stimmen_menue_schliessen()
        self.root.withdraw()

    def _hinweis(self, text, rechteck):
        self._hinweis_abbrechen()
        self._stimmen_menue_schliessen()
        self._knoepfe(False)
        self._textmodus = False
        self._textfeld(False)
        self._rechteck = rechteck
        self._status.configure(width=0)
        self._setze_status(text)
        self._zeigen(rechteck)
        self._hinweis_timer = self.root.after(HINWEIS_MS, self._verbergen)
