"""Reine Logik des Vorlesers: Stückeln, Umschalten, blockweise Ausgabe.

Kein Windows-Aufruf und kein Netz: Spieler, Sprachsynthese und Anzeige kommen von
außen herein. Logzeilen enthalten nie markierten Text, nur Längen und Fehlerarten.
"""
from __future__ import annotations

import enum
import itertools
import logging
import math
import queue
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

log = logging.getLogger('readfree')

ERST_MAX = 150
FOLGE_MAX = 280
ZURUECK_FRIST = 2.0   # Sekunden: ⏮ springt danach erst zum Anfang, dann zum vorigen Absatz
_ANSI_RE = re.compile(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_-])')
ABKUERZUNGEN = (
    'z. B.', 'z.B.', 'd. h.', 'd.h.', 'bzw.', 'usw.', 'ca.', 'Dr.', 'Prof.',
    'Nr.', 'vs.', 'vgl.', 'inkl.', 'evtl.', 'e.g.', 'i.e.', 'etc.', 'Abb.', 'Tab.',
)
HINWEISE = {
    'passwort': 'Passwortfelder werden nicht vorgelesen.',
    'sicherung': 'Zwischenablage ließ sich nicht sichern, deshalb nichts kopiert.',
    'tasten': 'Bitte die Tasten loslassen und noch einmal drücken.',
}
HINWEIS_STANDARD = 'Keine Markierung gefunden.'


class Meldung(Exception):
    """Fehler, dessen Text dem Nutzer gezeigt werden darf (enthält nie Inhalte)."""


class Aktion(enum.Enum):
    STARTEN = 'starten'
    STOPPEN = 'stoppen'
    ERSETZEN = 'ersetzen'
    HINWEIS = 'hinweis'


@dataclass
class Auswahl:
    text: str
    rechteck: tuple | None = None
    quelle: str = ''
    grund: str = ''
    originalauswahl: object | None = None


@dataclass(frozen=True)
class VorleseAufwand:
    """Deterministische Zeichen-, Block- und optionale Kostenschätzung vor dem TTS-Aufruf."""

    roh_zeichen: int
    normalisierte_zeichen: int
    tts_zeichen: int
    bloecke: int
    erster_block_zeichen: int
    geschaetzte_kosten_usd: float | None = None


def bereinige_vorlesetext(text: str) -> str:
    """Entfernt ANSI-Sequenzen, Steuer- und unsichtbare Formatzeichen vor der Ausgabe."""
    ohne_ansi = _ANSI_RE.sub('', text)
    mit_lf = (
        ohne_ansi.replace('\r\n', '\n')
        .replace('\r', '\n')
        .replace('\u0085', '\n')
        .replace('\u2028', '\n')
        .replace('\u2029', '\n')
    )
    gefiltert: list[str] = []
    for ch in mit_lf:
        if ch == '\n':
            gefiltert.append('\n')
        elif ch in ('\t', '\v', '\f') or unicodedata.category(ch) == 'Zs':
            gefiltert.append(' ')
        elif unicodedata.category(ch).startswith('C'):
            continue
        else:
            gefiltert.append(ch)
    zeilen = [' '.join(zeile.split()) for zeile in ''.join(gefiltert).splitlines()]
    return '\n'.join(zeile for zeile in zeilen if zeile)


def normalisiere(text: str) -> str:
    return ' '.join(bereinige_vorlesetext(text).split())


def entscheide(laeuft: bool, aktueller_text: str, auswahl: str) -> Aktion:
    neu = normalisiere(auswahl)
    if not laeuft:
        return Aktion.STARTEN if neu else Aktion.HINWEIS
    if not neu or neu == normalisiere(aktueller_text):
        return Aktion.STOPPEN
    return Aktion.ERSETZEN


def _wortweise(text: str, grenze: int) -> list[str]:
    """Teilt an Wortgrenzen; ein einzelnes überlanges Wort wird hart geteilt."""
    teile, laufend = [], ''
    for wort in text.split(' '):
        while len(wort) > grenze:
            if laufend:
                teile.append(laufend)
                laufend = ''
            teile.append(wort[:grenze])
            wort = wort[grenze:]
        if laufend and len(laufend) + 1 + len(wort) > grenze:
            teile.append(laufend)
            laufend = wort
        else:
            laufend = f'{laufend} {wort}' if laufend else wort
    if laufend:
        teile.append(laufend)
    return teile


def _einheiten_je_absatz(text: str, folge_max: int) -> list[list[str]]:
    """Je Absatz (Zeile) die Sätze; Überlanges zuerst an Satzzeichen, dann an Wortgrenzen geteilt."""
    geschuetzt = bereinige_vorlesetext(text)
    for nummer, kuerzel in enumerate(ABKUERZUNGEN):
        geschuetzt = geschuetzt.replace(kuerzel, f'\x00{nummer}\x00')

    absaetze: list[list[str]] = []
    for absatz in filter(str.strip, geschuetzt.splitlines()):
        einheiten: list[str] = []
        for satz in re.split(r'(?<=[.!?])\s+', absatz.strip()):
            for nummer, kuerzel in enumerate(ABKUERZUNGEN):
                satz = satz.replace(f'\x00{nummer}\x00', kuerzel)
            satz = satz.strip()
            if not satz:
                continue
            if len(satz) <= folge_max:
                einheiten.append(satz)
                continue
            for teil in re.split(r'(?<=[,;:])\s+', satz):
                einheiten.extend(_wortweise(teil.strip(), folge_max))
        if einheiten:
            absaetze.append(einheiten)
    return absaetze


def _einheiten(text: str, folge_max: int) -> list[str]:
    """Alle Sätze hintereinander, ohne Absatzgrenzen."""
    return [einheit for absatz in _einheiten_je_absatz(text, folge_max) for einheit in absatz]


def stueckeln(text: str, erst_max: int = ERST_MAX, folge_max: int = FOLGE_MAX) -> list[str]:
    """Teilt in Blöcke; der erste ist kurz, damit Klaus schnell anfängt."""
    if erst_max < 1 or folge_max < 1:
        raise ValueError('erst_max und folge_max muessen >= 1 sein.')
    einheiten = _einheiten(text, folge_max)
    if einheiten and len(einheiten[0]) > erst_max:
        anfang = _wortweise(einheiten[0], erst_max)[0]
        rest = einheiten[0][len(anfang):].strip()
        einheiten[0:1] = [anfang] + ([rest] if rest else [])

    bloecke: list[str] = []
    laufend, grenze = '', erst_max
    for einheit in einheiten:
        if laufend and len(laufend) + 1 + len(einheit) > grenze:
            bloecke.append(laufend)
            laufend, grenze = einheit, folge_max
        else:
            laufend = f'{laufend} {einheit}' if laufend else einheit
        if len(laufend) >= grenze:
            bloecke.append(laufend)
            laufend, grenze = '', folge_max
    if laufend:
        bloecke.append(laufend)
    return bloecke


class Block(NamedTuple):
    text: str
    absatz: int   # Nummer des Absatzes (ab 0), zu dem der Block gehört


def stueckeln_absaetze(text: str, erst_max: int = ERST_MAX, folge_max: int = FOLGE_MAX) -> list[Block]:
    """Wie `stueckeln`, aber kein Block reicht über eine Absatzgrenze; jeder trägt seine Absatznummer.

    Der erste Block des ganzen Textes bleibt kurz, damit Klaus schnell anfängt.
    """
    if erst_max < 1 or folge_max < 1:
        raise ValueError('erst_max und folge_max muessen >= 1 sein.')
    absaetze = _einheiten_je_absatz(text, folge_max)
    if absaetze and len(absaetze[0][0]) > erst_max:
        anfang = _wortweise(absaetze[0][0], erst_max)[0]
        rest = absaetze[0][0][len(anfang):].strip()
        absaetze[0][0:1] = [anfang] + ([rest] if rest else [])

    bloecke: list[Block] = []
    grenze = erst_max
    for nummer, einheiten in enumerate(absaetze):
        laufend = ''
        for einheit in einheiten:
            if laufend and len(laufend) + 1 + len(einheit) > grenze:
                bloecke.append(Block(laufend, nummer))
                laufend, grenze = einheit, folge_max
            else:
                laufend = f'{laufend} {einheit}' if laufend else einheit
            if len(laufend) >= grenze:
                bloecke.append(Block(laufend, nummer))
                laufend, grenze = '', folge_max
        if laufend:
            bloecke.append(Block(laufend, nummer))
            grenze = folge_max
    return bloecke


def wort_bereich(text: str, anteil: float) -> tuple[int, int]:
    """Zeichenbereich (Anfang, Ende) des Wortes, das bei `anteil` (0 bis 1) des Blocks gesprochen wird.

    Die Sprachsynthese liefert keine Wortzeiten, deshalb wird gewichtet geschätzt: Länge des
    Wortes plus Pause nach Satz- und Komma-Zeichen.
    """
    woerter = [(t.start(), t.end(), t.group()) for t in re.finditer(r'\S+', text)]
    if not woerter:
        return 0, 0
    gewichte = []
    for _, _, wort in woerter:
        pause = 4 if wort[-1] in '.!?' else 2 if wort[-1] in ',;:' else 0
        gewichte.append(len(wort) + 1 + pause)
    ziel = min(max(anteil, 0.0), 1.0) * sum(gewichte)
    summe = 0.0
    for (anfang, ende, _), gewicht in zip(woerter, gewichte):
        summe += gewicht
        if summe >= ziel:
            return anfang, ende
    return woerter[-1][0], woerter[-1][1]


def baue_absatztexte(bloecke, absaetze):
    """Gesprochener Text je Absatz und Startversatz jedes Blocks darin.

    Rückgabe: (Absatztexte in Reihenfolge, Absatznummer -> Position in dieser Liste,
    Versatz je Block im Absatztext). Der Text ist genau das, was gesprochen wird.
    """
    texte: list[str] = []
    stelle: dict[int, int] = {}
    versaetze: list[int] = []
    for block, absatz in zip(bloecke, absaetze):
        if absatz not in stelle:
            stelle[absatz] = len(texte)
            texte.append(block)
            versaetze.append(0)
        else:
            versaetze.append(len(texte[stelle[absatz]]) + 1)
            texte[stelle[absatz]] += ' ' + block
    return texte, stelle, versaetze


def schaetze_vorlese_aufwand(
    text: str,
    *,
    erst_max: int = ERST_MAX,
    folge_max: int = FOLGE_MAX,
    preis_pro_1m_zeichen_usd: float | None = None,
) -> VorleseAufwand:
    """Bestimmt Zeichen-, Blockzahlen und optional die geschätzten TTS-Kosten in USD."""
    if preis_pro_1m_zeichen_usd is not None:
        if (
            isinstance(preis_pro_1m_zeichen_usd, bool)
            or not math.isfinite(preis_pro_1m_zeichen_usd)
            or preis_pro_1m_zeichen_usd < 0
        ):
            raise ValueError('preis_pro_1m_zeichen_usd muss endlich und >= 0 sein.')
    norm = normalisiere(text)
    bloecke = stueckeln(text, erst_max=erst_max, folge_max=folge_max)
    tts_zeichen = sum(len(block) for block in bloecke)
    erster_block_zeichen = len(bloecke[0]) if bloecke else 0
    kosten = (
        None
        if preis_pro_1m_zeichen_usd is None
        else (tts_zeichen * preis_pro_1m_zeichen_usd / 1_000_000)
    )
    return VorleseAufwand(
        roh_zeichen=len(text),
        normalisierte_zeichen=len(norm),
        tts_zeichen=tts_zeichen,
        bloecke=len(bloecke),
        erster_block_zeichen=erster_block_zeichen,
        geschaetzte_kosten_usd=kosten,
    )


_nummern = itertools.count(1)


class Sitzung:
    """Eine Vorlese-Ausgabe: ein Faden holt Blöcke, einer spielt sie.

    Das Audio der Sitzung bleibt bis zu ihrem Ende im Ordner, damit Zurückspringen sofort
    und ohne neue Kosten geht. Geholt wird nur im Fenster ab dem aktuellen Block: außer dem
    laufenden liegen höchstens `vorlauf` Blöcke bereit. Ein Stopp fordert nichts mehr an, ein
    gerade laufender Aufruf wird verworfen. Alle Spieler-Aufrufe laufen im Wiedergabe-Faden
    (MCI ist fadengebunden).

    `absaetze` gibt je Block die Absatznummer an (nicht fallend); `springen` wechselt
    zwischen Absätzen. Fehlt es, ist jeder Block ein eigener Absatz.

    Meldungen an `melde(art, nummer, gesamt)`: 'block' (Block `nummer` beginnt), 'pause',
    'weiter', 'position' (`gesamt` ist dann der Anteil 0 bis 1 des laufenden Blocks, nur wenn
    der Spieler `anteil()` kennt) und zum Schluss 'ende', 'gestoppt' oder 'fehler'.
    """

    def __init__(self, bloecke, erzeuge, spieler_fabrik, ordner, melde=None,
                 vorlauf=2, takt=0.05, von_aussen_gestoppt=None, endung='mp3',
                 absaetze=None, uhr=time.monotonic, zurueck_frist=ZURUECK_FRIST,
                 tts_quelle=None):
        self.bloecke = list(bloecke)
        self.absaetze = list(absaetze) if absaetze is not None else list(range(len(self.bloecke)))
        if len(self.absaetze) != len(self.bloecke):
            raise ValueError('absaetze braucht je Block einen Eintrag.')
        self.endung = endung   # Klaus liefert MP3, die Google-Stimmen WAV
        self._erzeuge = erzeuge
        self._tts_quelle = tts_quelle   # optional: liefert je neuem Absatz (erzeuge, endung)
        self._absatz_tts: dict[int, tuple] = {}
        self._spieler_fabrik = spieler_fabrik
        self._ordner = Path(ordner)
        self._melde = melde or (lambda *_: None)
        self._takt = takt
        self._vorlauf = vorlauf
        self._uhr = uhr
        self._zurueck_frist = zurueck_frist
        self._von_aussen = von_aussen_gestoppt or (lambda: False)
        self._kennung = f'sitzung{next(_nummern)}'
        self._zustand = threading.Condition()
        self._audio: dict[int, Path] = {}   # Blockindex -> erzeugte Datei
        self._aktuell = 0                   # Blockindex, der läuft oder als Nächster dran ist
        self._sprung = False                # Ein Sprung unterbricht den laufenden Block
        self._absatz_zeit = 0.0             # gespielte Sekunden im laufenden Absatz
        self._holer_kaputt = False
        self._stopp = threading.Event()
        self._pause = threading.Event()
        self._erledigt = threading.Event()
        self.fehler: BaseException | None = None

    @property
    def laeuft(self) -> bool:
        return not self._erledigt.is_set()

    @property
    def pausiert(self) -> bool:
        return self._pause.is_set()

    def starten(self) -> None:
        threading.Thread(target=self._holen, name='klaus-holen', daemon=True).start()
        threading.Thread(target=self._wiedergeben, name='klaus-spielen', daemon=True).start()

    def stoppen(self) -> None:
        self._stopp.set()

    def pause_umschalten(self) -> None:
        if self._pause.is_set():
            self._pause.clear()
        else:
            self._pause.set()

    def warten(self, frist=None) -> bool:
        return self._erledigt.wait(frist)

    def absatz_anfang(self, index: int) -> int:
        """Index des ersten Blocks des Absatzes, zu dem Block `index` gehört."""
        while index > 0 and self.absaetze[index - 1] == self.absaetze[index]:
            index -= 1
        return index

    def springen(self, richtung: int) -> bool:
        """+1: zum nächsten Absatz. -1: zum Anfang des laufenden Absatzes, bei erneutem Druck
        kurz danach (`zurueck_frist`) zum vorigen. Am Ende gibt es kein Weiter (False)."""
        with self._zustand:
            if not self.bloecke or self._erledigt.is_set() or self._stopp.is_set():
                return False
            aktuell = min(self._aktuell, len(self.bloecke) - 1)
            anfang = self.absatz_anfang(aktuell)
            if richtung > 0:
                ziel = next((i for i in range(aktuell + 1, len(self.bloecke))
                             if self.absaetze[i] != self.absaetze[aktuell]), None)
                if ziel is None:
                    return False
            elif aktuell > anfang or self._absatz_zeit > self._zurueck_frist or anfang == 0:
                ziel = anfang
            else:
                ziel = self.absatz_anfang(anfang - 1)
            self._aktuell = ziel
            self._absatz_zeit = 0.0
            self._sprung = True
            self._zustand.notify_all()
        log.info('Sprung %+d: Block %d', richtung, ziel + 1)
        return True

    def _naechster_fehlender(self):
        ende = min(self._aktuell + self._vorlauf + 1, len(self.bloecke))
        return next((i for i in range(self._aktuell, ende) if i not in self._audio), None)

    def _holen(self) -> None:
        try:
            while True:
                with self._zustand:
                    while True:
                        if self._stopp.is_set() or self._erledigt.is_set():
                            return
                        index = self._naechster_fehlender()
                        if index is not None:
                            break
                        self._zustand.wait(self._takt)
                absatz = self.absaetze[index]
                if self._tts_quelle is not None:
                    erzeuge_fn, endung = self._absatz_tts.get(absatz, (None, None))
                    if erzeuge_fn is None:
                        erzeuge_fn, endung = self._tts_quelle()
                        self._absatz_tts[absatz] = (erzeuge_fn, endung)
                else:
                    erzeuge_fn, endung = self._erzeuge, self.endung
                daten = erzeuge_fn(self.bloecke[index])
                if self._stopp.is_set():
                    return
                pfad = self._ordner / f'{self._kennung}_{index + 1:04d}.{endung}'
                pfad.write_bytes(daten)
                with self._zustand:
                    self._audio[index] = pfad
                    self._zustand.notify_all()
        except (Exception, SystemExit) as fehler:
            self.fehler = fehler
            log.warning('Block nicht erzeugt: %s', type(fehler).__name__)
            with self._zustand:
                self._holer_kaputt = True
                self._zustand.notify_all()
        finally:
            if self._stopp.is_set():
                self._aufraeumen()

    def _wiedergeben(self) -> None:
        art = 'ende'
        try:
            spieler = self._spieler_fabrik()
            while not self._stopp_noetig():
                with self._zustand:
                    index = self._aktuell
                    if index >= len(self.bloecke):
                        break
                    pfad = self._audio.get(index)
                    if pfad is None:
                        if self._holer_kaputt:
                            break
                        self._zustand.wait(self._takt)
                        continue
                    self._sprung = False
                if self._spielen(spieler, index, pfad):
                    with self._zustand:
                        if self._aktuell == index and not self._sprung:
                            self._aktuell = index + 1
                            if index + 1 < len(self.bloecke) and self.absaetze[index + 1] != self.absaetze[index]:
                                self._absatz_zeit = 0.0
                            self._zustand.notify_all()
        except Exception as fehler:
            self.fehler = fehler
            log.warning('Wiedergabe fehlgeschlagen: %s', type(fehler).__name__)
        if self._stopp.is_set():
            art = 'gestoppt'
        elif self.fehler is not None:
            art = 'fehler'
            self._stopp.set()
        self._aufraeumen()
        self._erledigt.set()
        self._melde(art, 0, len(self.bloecke))

    def _stopp_noetig(self) -> bool:
        if not self._stopp.is_set() and self._von_aussen():
            self._stopp.set()
        return self._stopp.is_set()

    def _spielen(self, spieler, index, pfad) -> bool:
        """Spielt Block `index`; True, wenn er bis zum Ende lief (nicht durch Stopp oder Sprung)."""
        nummer = index + 1
        spieler.oeffnen(pfad)
        try:
            gestartet = False
            if self._pause.is_set():
                self._melde('block', nummer, len(self.bloecke))
                self._melde('pause', nummer, len(self.bloecke))
                pausiert = True
            else:
                spieler.spielen()
                gestartet = True
                self._melde('block', nummer, len(self.bloecke))
                pausiert = False
            zeigt_anteil = hasattr(spieler, 'anteil')
            letzte, gemeldet = self._uhr(), -1.0
            while True:
                if self._stopp_noetig():
                    if gestartet:
                        spieler.stoppen()
                    return False
                if self._sprung:
                    if gestartet:
                        spieler.stoppen()
                    return False
                if self._pause.is_set() != pausiert:
                    pausiert = not pausiert
                    if pausiert:
                        if gestartet:
                            spieler.pausieren()
                    elif gestartet:
                        spieler.fortsetzen()
                    else:
                        spieler.spielen()
                        gestartet = True
                    self._melde('pause' if pausiert else 'weiter', nummer, len(self.bloecke))
                jetzt = self._uhr()
                if not pausiert:
                    with self._zustand:
                        self._absatz_zeit += jetzt - letzte
                    if not spieler.laeuft():
                        return True
                    if zeigt_anteil:
                        anteil = spieler.anteil()
                        if anteil is not None and abs(anteil - gemeldet) >= 0.005:
                            gemeldet = anteil
                            self._melde('position', nummer, anteil)
                letzte = jetzt
                time.sleep(self._takt)
        finally:
            spieler.schliessen()

    def _aufraeumen(self) -> None:
        for pfad in self._ordner.glob(f'{self._kennung}_*.*'):
            try:
                pfad.unlink(missing_ok=True)
            except OSError:
                pass   # Bleibt höchstens bis zum nächsten Start liegen.


class Vorleser:
    """Setzt den Tastendruck in Starten, Stoppen oder Ersetzen um."""

    def __init__(self, erfasse, vorbereiten, sitzung_fabrik, anzeige):
        self._erfasse = erfasse
        self._vorbereiten = vorbereiten
        self._sitzung_fabrik = sitzung_fabrik
        self._anzeige = anzeige
        self._sitzung = None
        self._text = ''
        self._originalauswahl = None
        self._sperre = threading.Lock()

    @property
    def laeuft(self) -> bool:
        return self._sitzung is not None and self._sitzung.laeuft

    def tastendruck(self) -> None:
        if not self._sperre.acquire(blocking=False):
            return   # Die vorige Erfassung läuft noch.
        try:
            self._verarbeite_druck()
        except Meldung as meldung:
            log.info('Hinweis gezeigt: %s', type(meldung).__name__)
            self._anzeige.hinweis(str(meldung))
        except Exception as fehler:
            log.warning('Tastendruck fehlgeschlagen: %s', type(fehler).__name__)
            self.stoppen()   # Sonst bliebe eine beim Druck pausierte Ausgabe stumm stehen.
            self._anzeige.hinweis('Vorlesen ist fehlgeschlagen.')
        finally:
            self._sperre.release()

    def _verarbeite_druck(self) -> None:
        sitzung = self._sitzung if self.laeuft else None
        if sitzung is not None and not sitzung.pausiert:
            sitzung.pause_umschalten()   # Sofort still, auch wenn die Erfassung dauert.
        auswahl = self._erfasse()
        markierung = self._originalauswahl
        if sitzung is not None and markierung is not None and markierung.ist_eigene_auswahl(auswahl.originalauswahl):
            aktion = Aktion.STOPPEN
        else:
            aktion = entscheide(sitzung is not None, self._text, auswahl.text)
        log.info('Tastendruck: %s, %d Zeichen, Quelle %s',
                 aktion.value, len(auswahl.text), auswahl.quelle or auswahl.grund or '-')
        if aktion is Aktion.HINWEIS:
            self._anzeige.hinweis(HINWEISE.get(auswahl.grund, HINWEIS_STANDARD), auswahl.rechteck)
        elif aktion is Aktion.STOPPEN:
            self.stoppen()
        else:
            if sitzung is not None:
                sitzung.stoppen()
                self._sitzung = None
                self._originalauswahl = None
                if markierung is not None:
                    markierung.schliessen()
            self._starten(auswahl)

    def _starten(self, auswahl: Auswahl) -> None:
        teile = stueckeln_absaetze(self._vorbereiten(auswahl.text))
        bloecke = [teil.text for teil in teile]
        absaetze = [teil.absatz for teil in teile]
        if not bloecke:
            self._anzeige.verbergen()
            self._anzeige.hinweis(HINWEIS_STANDARD, auswahl.rechteck)
            return
        halter = {}
        markierung = auswahl.originalauswahl

        def melde(art, nummer, gesamt):
            self._ereignis(halter.get('sitzung'), art, nummer, gesamt, markierung)

        sitzung = self._sitzung_fabrik(bloecke, melde)
        if hasattr(sitzung, 'absaetze'):
            sitzung.absaetze = absaetze   # Die Fabrik kennt nur Blöcke; die Absätze kommen danach.
        halter['sitzung'] = sitzung
        self._sitzung = sitzung
        self._text = auswahl.text
        self._originalauswahl = markierung
        log.info('Vorlesen startet: %d Zeichen, %d Blöcke', len(auswahl.text), len(bloecke))
        self._anzeige.start(auswahl.rechteck)
        if hasattr(self._anzeige, 'text_setzen'):
            self._anzeige.text_setzen(bloecke, absaetze)
        if markierung is None:
            self._text_ins_fenster()
        else:
            markierung.bei_verlust = lambda: self._rueckfall(markierung)
            markierung.starten(bloecke)
        sitzung.starten()

    def _text_ins_fenster(self) -> None:
        if hasattr(self._anzeige, 'textfeld_zeigen'):
            self._anzeige.textfeld_zeigen()

    def _rueckfall(self, markierung) -> None:
        """Die Markierung im Originalprogramm geht nicht (mehr): Text in der Leiste zeigen."""
        if self._originalauswahl is markierung:
            log.info('Text wird im Fenster gezeigt')
            self._text_ins_fenster()

    def _ereignis(self, sitzung, art, nummer, gesamt, markierung=None) -> None:
        if sitzung is not self._sitzung:
            return   # Eine ersetzte Sitzung darf die neue Anzeige nicht schließen.
        if markierung is not None:
            if art == 'block':
                markierung.markiere(nummer, 0.0)
            elif art == 'position':
                markierung.markiere(nummer, gesamt)
            elif art in ('ende', 'gestoppt', 'fehler'):
                markierung.schliessen()
                if self._originalauswahl is markierung:
                    self._originalauswahl = None
        if art == 'block':
            self._anzeige.fortschritt(nummer, gesamt)
        elif art == 'position':
            if hasattr(self._anzeige, 'position'):
                self._anzeige.position(nummer, gesamt)   # gesamt ist hier der Anteil des Blocks
        elif art in ('pause', 'weiter'):
            self._anzeige.pause(art == 'pause')
        elif art == 'fehler':
            self._sitzung = None
            self._anzeige.hinweis('Die Stimme konnte nicht weiterlesen.')
        else:
            self._sitzung = None
            self._anzeige.verbergen()

    def stoppen(self, warte_markierung=False) -> None:
        sitzung, self._sitzung = self._sitzung, None
        markierung, self._originalauswahl = self._originalauswahl, None
        if sitzung is not None:
            sitzung.stoppen()
        if markierung is not None:
            markierung.schliessen(warten=warte_markierung)
        self._anzeige.verbergen()

    def pause_umschalten(self) -> None:
        if self.laeuft:
            self._sitzung.pause_umschalten()

    def springen(self, richtung: int) -> None:
        """+1 nächster Absatz, -1 Anfang des Absatzes bzw. vorheriger Absatz."""
        sitzung = self._sitzung
        if sitzung is not None and sitzung.laeuft:
            sitzung.springen(richtung)
