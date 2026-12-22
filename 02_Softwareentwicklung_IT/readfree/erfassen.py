"""Die Markierung des Vordergrundfensters holen.

Zuerst UI Automation (liest die Auswahl, ohne die Zwischenablage zu berühren).
Nur wenn das nichts liefert: Kopierbefehl senden, Zwischenablage vorher vollständig
sichern und danach zurückschreiben. Die Sicherung nutzt das erprobte Modul aus
typeFREE. Windows-Aufrufe werden erst bei Benutzung geladen; die Tests reichen
Attrappen hinein und berühren die echte Zwischenablage nie.
"""
from __future__ import annotations

import ctypes
import logging
import difflib
import pathlib
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

from kern import Auswahl, wort_bereich

try:
    import zwischenablage
except ImportError:   # Start aus dem Repo: das Modul liegt bei typeFREE.
    _hier = pathlib.Path(__file__).resolve().parents
    sys.path[:0] = [str(_hier[2] / '02_Softwareentwicklung_IT' / 'typeFREE' / 'windows'),
                    str(_hier[1] / 'typefree' / 'windows')]   # Layout des Portfolios
    import zwischenablage

log = logging.getLogger('readfree')

CF_UNICODETEXT = 13
UIA_ZEITGRENZE = 0.8
ELTERN_STUFEN = 20

# Dort bricht Strg+C ohne Auswahl ein laufendes Programm ab; Strg+Einfg kopiert nur.
TERMINAL_KLASSEN = frozenset({
    'consolewindowclass', 'cascadia_hosting_window_class', 'mintty', 'putty', 'virtualconsoleclass',
})
TERMINAL_PROZESSE = frozenset({
    'code.exe', 'code - insiders.exe', 'cursor.exe', 'windsurf.exe', 'antigravity.exe',
    'claude.exe', 'codex.exe', 'hermes.exe', 'windowsterminal.exe', 'wezterm-gui.exe', 'alacritty.exe',
})


# Hier gehört das Fenster einem anderen Prozess als die kopierten Daten.
HILFSPROZESS_KLASSEN = frozenset({'ApplicationFrameWindow', 'ConsoleWindowClass'})


def kopierbefehl(klasse: str, prozess: str) -> str:
    if klasse.lower() in TERMINAL_KLASSEN or prozess.lower() in TERMINAL_PROZESSE:
        return 'strg_einfg'
    return 'strg_c'


def text_aus_bytes(daten: bytes) -> str:
    text = daten.decode('utf-16-le', errors='replace')
    return text.split('\0', 1)[0]


class Kopierer:
    """Kopierbefehl mit Sicherung und Wiederherstellung.

    `api_fabrik` liefert je Durchgang eine frische API (die echte gehört zu einem
    Öffnen/Schließen). Gehört die neue Ablage einem anderen Prozess als dem
    Vordergrundfenster oder kommt sie nicht zur Ruhe, hat jemand anders kopiert:
    Dann bleibt sie, wie sie ist. Ist der Besitz unbekannt, gilt die Kopie als unsere.
    """

    def __init__(self, api_fabrik, druecke, fenster_info, frist=0.5, ruhe=0.04,
                 vordergrund_pid=lambda: None, besitzer_pid=lambda: None):
        self._vordergrund_pid = vordergrund_pid
        self._besitzer_pid = besitzer_pid
        self._api_fabrik = api_fabrik
        self._druecke = druecke
        self._fenster_info = fenster_info
        self._frist = frist
        self._ruhe = ruhe

    def hole(self) -> Auswahl:
        api = self._api_fabrik()
        if not zwischenablage._oeffnen(api):
            return Auswahl('', grund='sicherung')
        try:
            sicherung = zwischenablage._sichern(api)
        finally:
            api.CloseClipboard()
        if not sicherung.vollstaendig:
            log.info('Zwischenablage nicht sicherbar: kein Kopierbefehl')
            return Auswahl('', grund='sicherung')

        vorher = api.GetClipboardSequenceNumber()
        ziel_pid = self._vordergrund_pid()
        self._druecke(kopierbefehl(*self._fenster_info()))
        if not self._warte_auf_kopie(api, vorher):
            return Auswahl('', grund='keine')
        return self._lesen_und_zurueckgeben(sicherung, ziel_pid)

    def _warte_auf_kopie(self, api, vorher) -> bool:
        ende = time.monotonic() + self._frist
        while time.monotonic() < ende:
            if api.GetClipboardSequenceNumber() != vorher:
                return True
            time.sleep(0.01)
        return api.GetClipboardSequenceNumber() != vorher

    def _ruhig_oeffnen(self):
        """Öffnet erst, wenn die Kopie fertig ist; gibt die offene API oder None zurück.

        Programme schreiben in mehreren Schüben, und Leeren und Schließen zählen die
        Nummer getrennt hoch (gemessen: über 20 ms verteilt, mit Lücke). Fertig ist
        die Kopie, wenn zwei Öffnungen nacheinander dieselbe Nummer sehen: Solange
        ein Programm schreibt, ist die Zwischenablage für uns gesperrt.
        """
        ende = time.monotonic() + self._frist
        letzte = None
        while True:
            api = self._api_fabrik()
            if zwischenablage._oeffnen(api):
                nummer = api.GetClipboardSequenceNumber()
                if nummer == letzte:
                    return api
                api.CloseClipboard()
                letzte = nummer
            if time.monotonic() >= ende:
                return None
            if self._ruhe:
                time.sleep(self._ruhe)

    def _ist_fremd(self, ziel_pid) -> bool:
        """Die Nummer sagt nicht, wer kopiert hat; der Besitzer der Ablage schon."""
        besitzer = self._besitzer_pid()
        return ziel_pid is not None and besitzer is not None and besitzer != ziel_pid

    def _lesen_und_zurueckgeben(self, sicherung, ziel_pid=None) -> Auswahl:
        api = self._ruhig_oeffnen()
        if api is None:
            log.warning('Zwischenablage kam nicht zur Ruhe: bleibt, wie sie ist')
            return Auswahl('', grund='keine')
        try:
            if self._ist_fremd(ziel_pid):
                log.warning('Kopie gehört einem anderen Programm: bleibt liegen')
                return Auswahl('', grund='keine')
            try:
                text = self._text_lesen(api)
            except Exception as fehler:   # Die Rückgabe darf daran nicht scheitern.
                log.warning('Kopierter Text nicht lesbar: %s', type(fehler).__name__)
                text = ''
            if not zwischenablage._zurueckschreiben(api, sicherung):
                log.warning('Zwischenablage nicht vollständig zurückgeschrieben')
        finally:
            api.CloseClipboard()
        return Auswahl(text, quelle='kopie') if text.strip() else Auswahl('', grund='keine')

    @staticmethod
    def _text_lesen(api) -> str:
        fmt = api.EnumClipboardFormats(0)
        while fmt:
            if fmt == CF_UNICODETEXT:
                return text_aus_bytes(api.lese(CF_UNICODETEXT, zwischenablage.MAX_GESAMT_BYTES))
            fmt = api.EnumClipboardFormats(fmt)
        return ''


@dataclass
class UiaErgebnis:
    text: str = ''
    rechteck: tuple | None = None
    passwort: bool = False
    originalauswahl: Originalauswahl | None = None


def erfasse(uia_lesen, kopierer) -> Auswahl:
    try:
        ergebnis = uia_lesen()
    except Exception as fehler:
        log.info('UI Automation fehlgeschlagen: %s', type(fehler).__name__)
        ergebnis = None
    if ergebnis is not None:
        if ergebnis.passwort:
            return Auswahl('', grund='passwort')
        if ergebnis.text.strip():
            return Auswahl(ergebnis.text, ergebnis.rechteck, 'uia',
                           originalauswahl=ergebnis.originalauswahl)
    return kopierer.hole()


def mit_zeitgrenze(funktion, sekunden):
    """UI Automation kann in fremden Programmen hängen: nie länger darauf warten."""
    ablage = []
    fehler = []

    def lauf():
        try:
            ablage.append(funktion())
        except Exception as ausnahme:
            fehler.append(ausnahme)

    faden = threading.Thread(target=lauf, name='uia-lesen', daemon=True)
    faden.start()
    faden.join(sekunden)
    if fehler:
        raise fehler[0]
    return ablage[0] if ablage else None


def rechteck_aus(werte) -> tuple | None:
    """Fasst die Zeilen-Rechtecke (x, y, b, h, …) zu einem umschließenden zusammen."""
    if not werte or len(werte) < 4:
        return None
    links, oben, rechts, unten = None, None, None, None
    for stelle in range(0, len(werte) - 3, 4):
        x, y, breite, hoehe = werte[stelle:stelle + 4]
        links = x if links is None else min(links, x)
        oben = y if oben is None else min(oben, y)
        rechts = x + breite if rechts is None else max(rechts, x + breite)
        unten = y + hoehe if unten is None else max(unten, y + hoehe)
    return (links, oben, rechts - links, unten - oben)


def warte_auf_losgelassen(unten, frist=0.8, takt=0.01) -> bool:
    ende = time.monotonic() + frist
    while unten():
        if time.monotonic() >= ende:
            return False
        time.sleep(takt)
    return True


# ── Echte Windows-Anbindung (in den Tests nicht geladen) ─────────────────────

UIA_TEXT_PATTERN = 10014
_UIA_CLSID = '{ff48dba4-60ef-4201-aa87-54103eef594e}'
VK_MENU, VK_SHIFT, VK_CONTROL, VK_INSERT, VK_C, VK_OEM_3 = 0x12, 0x10, 0x11, 0x2D, 0x43, 0xC0
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x1, 0x2
PROCESS_QUERY_LIMITED = 0x1000
MODIFIKATOR_TASTEN = (VK_MENU, VK_CONTROL, VK_SHIFT, VK_OEM_3)   # AltGr meldet Strg + Alt.


def uia_vorbereiten() -> None:
    """Lädt comtypes im Mehrfaden-Modus; erzeugt beim ersten Mal die Typbibliothek."""
    sys.coinit_flags = 0   # COINIT_MULTITHREADED, muss vor dem Import stehen.
    import comtypes.client
    comtypes.client.GetModule('UIAutomationCore.dll')


START, ENDE, ZEICHEN = 0, 1, 0
ZUORDNUNG_MINDESTENS = 0.95
UIA_PRUEFTAKT = 0.3   # s: so oft wird auch ohne neues Wort geprüft, ob das Textfeld noch aktiv ist
SELECT_NACHLAUF = 0.6   # s: so lange darf Chrome nach Select() noch die vorige eigene Auswahl melden


@contextmanager
def _uia_com():
    import comtypes

    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def _vordergrundfenster():
    from ctypes import wintypes

    vordergrund = ctypes.windll.user32.GetForegroundWindow
    vordergrund.restype = wintypes.HWND
    return vordergrund()


def _originalstellen(original, bloecke):
    """Ordnet die Zeichen der Wiedergabeblöcke dem unveränderten Quelltext zu.

    Die Vorlese-Aufbereitung streicht Zeichen (Aufzählungspunkte, `|`, `#`, Link-Adressen,
    unsichtbare Trennstriche). Sie werden hier übersprungen; einzelne Zeichen ohne Gegenstück
    bleiben None. Passt weniger als `ZUORDNUNG_MINDESTENS` des Gesprochenen, gibt es keine
    Zuordnung: dann ist es ein anderer Text.
    """
    stellen = [i for i, zeichen in enumerate(original) if not zeichen.isspace()]
    gesprochen = ''.join(zeichen for block in bloecke for zeichen in block if not zeichen.isspace())
    quelle = ''.join(original[i] for i in stellen)
    orte = [None] * len(gesprochen)
    treffer = 0
    vergleich = difflib.SequenceMatcher(None, gesprochen, quelle, autojunk=False)
    for hier, dort, laenge in vergleich.get_matching_blocks():
        orte[hier:hier + laenge] = stellen[dort:dort + laenge]
        treffer += laenge
    if not gesprochen or treffer < len(gesprochen) * ZUORDNUNG_MINDESTENS:
        return []
    folge = iter(orte)
    return [[None if zeichen.isspace() else next(folge) for zeichen in block] for block in bloecke]


class Originalauswahl:
    """Verwendet nur die native Auswahl im ursprünglich fokussierten Textfeld.

    Kann sie nicht (mehr) markieren (nicht unterstützt, anderes Fenster, neue Auswahl), ruft
    sie einmal `bei_verlust` auf; readFREE zeigt den Text dann in der eigenen Leiste.
    """

    def __init__(self, muster, bereich, text, ist_fokus, uhr=time.monotonic, sichtbereich=None):
        self._muster = muster
        self._bereich = bereich
        self._text = text
        self._ist_fokus = ist_fokus
        self._uhr = uhr
        self._sichtbereich = sichtbereich
        self._gesetzt = None
        self._gesetzt_spanne = None
        self._vorherig = None
        self._vorherig_spanne = None
        self._gesetzt_zeit = 0.0
        self._abbruchgrund = ''
        self._bloecke = ()
        self._stellen = []
        self._zustand = threading.Condition()
        self._naechstes = None
        self._geschlossen = False
        self._faden = None
        self.bei_verlust = None
        self._verlust_gemeldet = False

    def starten(self, bloecke):
        self._bloecke = tuple(bloecke)
        self._stellen = _originalstellen(self._text, bloecke)
        if self._stellen:
            self._faden = threading.Thread(target=self._laufen, name='uia-auswahl', daemon=True)
            self._faden.start()
        else:
            self._verloren('Text nicht zuzuordnen')

    def _verloren(self, grund):
        with self._zustand:
            if self._geschlossen or self._verlust_gemeldet:
                return
            self._verlust_gemeldet = True
        log.info('Markierung im Original nicht möglich: %s', grund)
        if self.bei_verlust is not None:
            try:
                self.bei_verlust()
            except Exception as fehler:
                log.debug('Rückfall ins Fenster fehlgeschlagen: %s', type(fehler).__name__)

    def markiere(self, nummer, anteil):
        if not 1 <= nummer <= len(self._bloecke):
            return
        with self._zustand:
            if not self._geschlossen:
                self._naechstes = (nummer, anteil)
                self._zustand.notify()

    def _wort_spanne(self, nummer, anteil):
        if not 1 <= nummer <= len(self._stellen):
            return None
        index = nummer - 1
        anfang, ende = wort_bereich(self._bloecke[index], anteil)
        if anfang >= ende:
            return None
        stellen = [ort for ort in self._stellen[index][anfang:ende] if ort is not None]
        if not stellen:
            return None
        return stellen[0], stellen[-1] + 1

    def schliessen(self, warten=False):
        with self._zustand:
            self._geschlossen = True
            self._zustand.notify()
        if warten and self._faden is not None:
            self._faden.join(UIA_ZEITGRENZE)

    def ist_eigene_auswahl(self, andere):
        with self._zustand:
            gesetzt = self._gesetzt
            spanne = self._gesetzt_spanne
        if gesetzt is None or andere is None:
            return False

        def vergleiche():
            with _uia_com():
                return self._ist_fokus() and self._bereich_entspricht(gesetzt, spanne, andere._bereich)

        try:
            return bool(mit_zeitgrenze(vergleiche, UIA_ZEITGRENZE))
        except Exception as fehler:
            log.debug('Originalauswahl nicht vergleichbar: %s', type(fehler).__name__)
            return False

    def _laufen(self):
        try:
            with _uia_com():
                zuletzt = None
                while True:
                    with self._zustand:
                        self._zustand.wait_for(
                            lambda: self._geschlossen or self._naechstes is not None, UIA_PRUEFTAKT)
                        if self._geschlossen:
                            break
                        naechstes, self._naechstes = self._naechstes, None
                    if naechstes is None:   # Kein neues Wort, etwa in der Pause
                        passt = self._auswahl_passt(self._gesetzt if self._gesetzt is not None else self._bereich)
                    else:
                        if not self._text_angleichen():
                            passt = False
                        else:
                            spanne = self._wort_spanne(*naechstes)
                            if spanne is None or spanne == zuletzt:
                                continue
                            passt = self._wort_setzen(*spanne)
                            zuletzt = spanne
                    if not passt:
                        self._verloren(self._abbruchgrund or 'auswahl_verloren')
                        with self._zustand:
                            self._zustand.wait_for(lambda: self._geschlossen)
                        break
                self._aufheben()
        except Exception as fehler:
            self._verloren(type(fehler).__name__)

    def _text_angleichen(self) -> bool:
        """Gleicht kleine DOM-/UI-Änderungen (z. B. ein-/ausgeblendete Badges in Antigravity)
        durch Neu-Zuordnung ab, solange der Text noch >= 95 % übereinstimmt."""
        bereich_text = self._bereich.GetText(-1)
        if bereich_text == self._text:
            return True
        if self._bloecke:
            neue_stellen = _originalstellen(bereich_text, self._bloecke)
            if neue_stellen:
                alt_wort = (self._text[self._gesetzt_spanne[0]:self._gesetzt_spanne[1]]
                            if self._gesetzt_spanne is not None else None)
                self._text = bereich_text
                self._stellen = neue_stellen
                neu_gesetzt = None
                if alt_wort is not None:
                    try:
                        aktuell = self._muster.GetSelection()
                        if aktuell and aktuell.Length == 1 and aktuell.GetElement(0).GetText(-1) == alt_wort:
                            neu_gesetzt = aktuell.GetElement(0)
                    except Exception:
                        pass
                with self._zustand:
                    if neu_gesetzt is not None:
                        self._gesetzt = neu_gesetzt
                    self._gesetzt_spanne = None
                    self._vorherig = None
                    self._vorherig_spanne = None
                return True
        self._abbruchgrund = f'bereich_geaendert(alt={len(self._text)},neu={len(bereich_text)})'
        return False

    def _worttext_passt(self, text, anfang, ende):
        """Manche Browser liefern am Absatzrand ein zusätzliches Umbruchzeichen."""
        if anfang and self._text[anfang - 1] in '\r\n':
            text = text.lstrip('\r\n')
        if self._text[ende:ende + 1] in ('\r', '\n'):
            text = text.rstrip('\r\n')
        return text == self._text[anfang:ende].replace('\r\n', '\n')

    def _spanne_passt(self, bereich, spanne) -> bool:
        """Prüft die exakte Textspanne relativ zu `self._bereich` (fängt normalisierte
        Endpunkte von Chromium am Zeilen- oder Absatzumbruch sowie kurz am eigenen
        Wortrand kollabierte Bereiche mit Länge 0 ab, wo `Compare()` False liefert)."""
        if spanne is None:
            return False
        anfang, ende = spanne
        try:
            ist_text = bereich.GetText(-1).replace('\r\n', '\n')
            vor = self._bereich.Clone()
            vor.MoveEndpointByRange(ENDE, bereich, START)
            vor_norm = vor.GetText(-1).replace('\r\n', '\n').rstrip('\n')
            anfang_norm = self._text[:anfang].replace('\r\n', '\n').rstrip('\n')
            if ist_text == '':
                ende_norm = self._text[:ende].replace('\r\n', '\n').rstrip('\n')
                return vor_norm == anfang_norm or vor_norm == ende_norm
            if not self._worttext_passt(ist_text, anfang, ende):
                return False
            if vor_norm != anfang_norm:
                return False
            bis_ende = self._bereich.Clone()
            bis_ende.MoveEndpointByRange(ENDE, bereich, ENDE)
            return bis_ende.GetText(-1).replace('\r\n', '\n') == self._text[:ende].replace('\r\n', '\n')
        except Exception:
            return False

    def _bereich_entspricht(self, erwartet, spanne, aktuell) -> bool:
        if erwartet.Compare(aktuell):
            return True
        return self._spanne_passt(aktuell, spanne)

    def _auswahl_passt(self, erwartet, spanne=None, erlaube_vorherig=True):
        if not self._ist_fokus():
            self._abbruchgrund = getattr(self._ist_fokus, 'grund', '') or 'fokus'
            return False
        aktuell = self._muster.GetSelection()
        if not aktuell or aktuell.Length == 0:
            # Chrome meldet nach dem ersten Markieren "keine Auswahl", obwohl das Wort markiert
            # ist. Eine neue Auswahl des Nutzers liefert dagegen einen Bereich (beim Klick angenommen).
            return True
        if aktuell.Length != 1:
            self._abbruchgrund = f'auswahl_laenge={aktuell.Length}'
            return False
        element = aktuell.GetElement(0)
        if spanne is None:
            if erwartet is self._gesetzt:
                spanne = self._gesetzt_spanne
            elif erwartet is self._bereich:
                spanne = (0, len(self._text))
        if erwartet.Compare(element):
            return True
        if self._spanne_passt(element, spanne):
            if erwartet is self._gesetzt:
                with self._zustand:
                    self._gesetzt = element
            return True
        if (erlaube_vorherig and self._vorherig is not None
                and self._uhr() - self._gesetzt_zeit <= SELECT_NACHLAUF):
            if self._bereich_entspricht(self._vorherig, self._vorherig_spanne, element):
                return True
        try:
            sel_len = len(element.GetText(-1))
        except Exception:
            sel_len = -1
        erw_len = (spanne[1] - spanne[0]) if spanne is not None else -1
        self._abbruchgrund = f'auswahl_anders(erw_len={erw_len},sel_len={sel_len})'
        return False

    def _praefix(self, offset):
        bereich = self._bereich.Clone()
        bereich.MoveEndpointByRange(ENDE, bereich, START)
        erwartet = self._text[:offset]
        erwartet_ohne_umbruch = erwartet.rstrip('\r\n') if erwartet.endswith(('\n', '\r')) else None
        rand_treffer = None
        schritt = offset
        gesehen = set()
        while schritt:
            bereich.MoveEndpointByUnit(ENDE, ZEICHEN, schritt)
            text = bereich.GetText(-1)
            if text == erwartet:
                return bereich
            if erwartet_ohne_umbruch is not None and text == erwartet_ohne_umbruch:
                rand_treffer = bereich.Clone()
            if text in gesehen or not (erwartet.startswith(text) or text.startswith(erwartet)):
                return rand_treffer
            gesehen.add(text)
            schritt = offset - len(text)
        return bereich

    def _sichtbar_machen(self, wort, erster_aufruf: bool) -> None:
        """Scrollt beim ersten Wort zurück an den Markierungsanfang und sonst nur, wenn das Wort
        außerhalb des sichtbaren Textbereichs liegt."""
        if not hasattr(wort, 'ScrollIntoView'):
            return
        muss_scrollen = erster_aufruf
        if not muss_scrollen:
            try:
                rechteck = rechteck_aus(wort.GetBoundingRectangles() or ()) if hasattr(wort, 'GetBoundingRectangles') else None
                if rechteck is None:
                    muss_scrollen = hasattr(wort, 'GetBoundingRectangles')
                elif self._sichtbereich is not None:
                    beh = self._sichtbereich()
                    if beh is not None:
                        _, bt, _, bb = beh
                        _, wy, _, wh = rechteck
                        muss_scrollen = wy < bt or wy + wh > bb
            except Exception:
                muss_scrollen = False
        if muss_scrollen:
            try:
                wort.ScrollIntoView(True)
            except Exception:
                pass

    def _wort_setzen(self, anfang, ende):
        erster_aufruf = self._gesetzt is None
        if not self._text_angleichen():
            return False
        erwartet = self._gesetzt if self._gesetzt is not None else self._bereich
        erwartet_spanne = self._gesetzt_spanne if self._gesetzt is not None else (0, len(self._text))
        if not self._auswahl_passt(erwartet, erwartet_spanne):
            return False
        start, wort = self._praefix(anfang), self._praefix(ende)
        if start is None or wort is None:
            self._abbruchgrund = f'praefix(anfang={anfang},ende={ende},start={start is not None},wort={wort is not None})'
            return False
        wort.MoveEndpointByRange(START, start, ENDE)
        wort_text = wort.GetText(-1)
        if not self._worttext_passt(wort_text.replace('\r\n', '\n'), anfang, ende):
            self._abbruchgrund = f'wort_text_anders(erw={ende - anfang},ist={len(wort_text)})'
            return False
        if self._geschlossen:
            self._abbruchgrund = 'geschlossen'
            return False
        if not self._auswahl_passt(erwartet, erwartet_spanne):
            return False
        self._sichtbar_machen(wort, erster_aufruf)
        wort.Select()
        with self._zustand:
            self._vorherig = erwartet
            self._vorherig_spanne = erwartet_spanne
            self._gesetzt = wort
            self._gesetzt_spanne = (anfang, ende)
            self._gesetzt_zeit = self._uhr()
        return True

    def _aufheben(self):
        gesetzt = self._gesetzt
        if gesetzt is not None and self._auswahl_passt(gesetzt, erlaube_vorherig=False):
            leer = self._gesetzt.Clone()
            leer.MoveEndpointByRange(START, leer, ENDE)
            leer.Select()


def _suche_textauswahl(fokus, pruefer, text_interface, ist_fokus_fabrik, sichtbereich_fabrik=None) -> UiaErgebnis:
    """Sucht ausgehend vom Fokuselement nach oben ein TextPattern mit nicht-leerer Auswahl."""
    element = fokus
    for _ in range(ELTERN_STUFEN + 1):
        muster = element.GetCurrentPattern(UIA_TEXT_PATTERN)
        if muster:
            sichtbereich = sichtbereich_fabrik(element) if sichtbereich_fabrik is not None else None
            ergebnis = _auswahl_lesen(
                muster.QueryInterface(text_interface),
                ist_fokus_fabrik(element),
                sichtbereich=sichtbereich,
            )
            if ergebnis.text.strip():
                return ergebnis
        element = pruefer.GetParentElement(element)
        if not element:
            break
    return UiaErgebnis()


def _uia_lesen_roh() -> UiaErgebnis:
    import comtypes.client
    from comtypes.gen import UIAutomationClient as uiac

    with _uia_com():
        uia = comtypes.client.CreateObject(_UIA_CLSID, interface=uiac.IUIAutomation)
        hwnd = _vordergrundfenster()
        fokus = uia.GetFocusedElement()
        if not fokus:
            return UiaErgebnis()
        if fokus.CurrentIsPassword:
            return UiaErgebnis(passwort=True)

        pruefer = uia.ControlViewWalker

        def ist_fokus_fuer(text_element):
            def ist_fokus():
                if hwnd != _vordergrundfenster():
                    ist_fokus.grund = 'fokus_fenster'
                    return False
                aktuell = uia.GetFocusedElement()
                if not aktuell:
                    ist_fokus.grund = 'fokus_element'
                    return False
                if uia.CompareElements(fokus, aktuell) or uia.CompareElements(text_element, aktuell):
                    ist_fokus.grund = ''
                    return True
                # In Browser-/Electron-Dokumenten wandert der Elementfokus beim Markieren teils
                # zwischen Kindknoten desselben TextPattern-Containers.
                knoten = aktuell
                for _ in range(ELTERN_STUFEN):
                    knoten = pruefer.GetParentElement(knoten)
                    if not knoten:
                        break
                    if uia.CompareElements(text_element, knoten):
                        ist_fokus.grund = ''
                        return True
                ist_fokus.grund = 'fokus_element'
                return False
            ist_fokus.grund = ''
            return ist_fokus

        def sichtbereich_fuer(text_element):
            def sichtbereich():
                try:
                    r = text_element.CurrentBoundingRectangle
                    if r.right > r.left and r.bottom > r.top:
                        return (r.left, r.top, r.right, r.bottom)
                except Exception:
                    return None
                return None
            return sichtbereich

        return _suche_textauswahl(fokus, pruefer, uiac.IUIAutomationTextPattern, ist_fokus_fuer, sichtbereich_fuer)


def _auswahl_lesen(muster, ist_fokus=None, sichtbereich=None) -> UiaErgebnis:
    bereiche = muster.GetSelection()
    if not bereiche:
        return UiaErgebnis()
    texte, rechtecke = [], []
    for stelle in range(bereiche.Length):
        bereich = bereiche.GetElement(stelle)
        texte.append(bereich.GetText(-1))
        rechtecke.extend(bereich.GetBoundingRectangles() or ())
    text = '\n'.join(t for t in texte if t)
    originalauswahl = None
    if text.strip() and ist_fokus is not None and bereiche.Length == 1:
        try:
            if muster.SupportedTextSelection:
                originalauswahl = Originalauswahl(muster, bereich, text, ist_fokus, sichtbereich=sichtbereich)
        except Exception as fehler:
            log.debug('Originalauswahl nicht verfügbar: %s', type(fehler).__name__)
    return UiaErgebnis(text=text, rechteck=rechteck_aus(rechtecke), originalauswahl=originalauswahl)


def uia_lesen() -> UiaErgebnis | None:
    return mit_zeitgrenze(_uia_lesen_roh, UIA_ZEITGRENZE)


def _taste(vk, loslassen=False, erweitert=False) -> None:
    flags = (KEYEVENTF_KEYUP if loslassen else 0) | (KEYEVENTF_EXTENDEDKEY if erweitert else 0)
    ctypes.windll.user32.keybd_event(vk, 0, flags, 0)


def druecke(kombination: str) -> None:
    einfg = kombination == 'strg_einfg'
    vk = VK_INSERT if einfg else VK_C
    _taste(VK_CONTROL)
    _taste(vk, erweitert=einfg)
    _taste(vk, loslassen=True, erweitert=einfg)
    _taste(VK_CONTROL, loslassen=True)


def fenster_info() -> tuple[str, str]:
    """(Fensterklasse, Prozessname) des Vordergrundfensters."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    hwnd = user32.GetForegroundWindow()
    klasse = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, klasse, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    prozess = ''
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED, False, pid.value)
    if handle:
        pfad = ctypes.create_unicode_buffer(1024)
        laenge = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, pfad, ctypes.byref(laenge)):
            prozess = pfad.value.rsplit('\\', 1)[-1]
        kernel32.CloseHandle(handle)
    return klasse.value, prozess


def _pid_von(hwnd) -> int | None:
    from ctypes import wintypes

    if not hwnd:
        return None
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def vordergrund_pid() -> int | None:
    """Prozess des Vordergrundfensters; None, wo ein Hilfsprozess die Ablage besitzt."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    klasse, _ = fenster_info()
    if klasse in HILFSPROZESS_KLASSEN:
        return None
    return _pid_von(user32.GetForegroundWindow())


def besitzer_pid() -> int | None:
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.GetClipboardOwner.restype = wintypes.HWND
    return _pid_von(user32.GetClipboardOwner())


def tasten_unten() -> bool:
    abfrage = ctypes.windll.user32.GetAsyncKeyState
    return any(abfrage(vk) & 0x8000 for vk in MODIFIKATOR_TASTEN)


class WartenderKopierer:
    """Sendet den Kopierbefehl erst, wenn alle Tasten der Kombination oben sind."""

    def __init__(self, kopierer, unten=tasten_unten):
        self._kopierer = kopierer
        self._unten = unten

    def hole(self) -> Auswahl:
        if not warte_auf_losgelassen(self._unten):
            return Auswahl('', grund='tasten')
        return self._kopierer.hole()


def echter_erfasser():
    kopierer = WartenderKopierer(Kopierer(
        zwischenablage.standard_api, druecke, fenster_info,
        vordergrund_pid=vordergrund_pid, besitzer_pid=besitzer_pid))
    return lambda: erfasse(uia_lesen, kopierer)
