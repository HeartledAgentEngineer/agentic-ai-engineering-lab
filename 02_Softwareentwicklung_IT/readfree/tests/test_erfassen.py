"""Markierung holen: UIA zuerst, Kopier-Rückfall mit Wiederherstellung.

Die Zwischenablage ist hier immer eine Attrappe; alle Texte sind erfunden.
"""
import pytest

import erfassen
from erfassen import UiaErgebnis

CF_UNICODETEXT = 13
CF_DIB = 8
CF_BITMAP = 2
EIGENES_FORMAT = 0xC123


def utf16(text):
    return (text + '\0').encode('utf-16-le')


class FakeAblage:
    """Verhält sich wie die Windows-Zwischenablage; die Sequenznummer zählt mit."""

    def __init__(self, inhalt=None, oeffnen_klappt=True):
        self.inhalt = dict(inhalt or {})
        self.nummer = 100
        self.offen = False
        self.oeffnen_klappt = oeffnen_klappt
        self.nach_oeffnen = None

    def OpenClipboard(self):
        if not self.oeffnen_klappt:
            return False
        self.offen = True
        if self.nach_oeffnen:
            self.nach_oeffnen()
        return True

    def CloseClipboard(self):
        self.offen = False
        return True

    def EmptyClipboard(self):
        assert self.offen
        self.inhalt = {}
        self.nummer += 1
        return True

    def EnumClipboardFormats(self, vorher):
        formate = list(self.inhalt)
        if vorher == 0:
            return formate[0] if formate else 0
        stelle = formate.index(vorher) + 1
        return formate[stelle] if stelle < len(formate) else 0

    def GetClipboardSequenceNumber(self):
        return self.nummer

    def lese(self, fmt, limit):
        assert self.offen
        return self.inhalt[fmt]

    def setze(self, fmt, daten):
        assert self.offen
        self.inhalt[fmt] = daten
        self.nummer += 1
        return True

    def kopiere_von_aussen(self, text):
        self.inhalt = {CF_UNICODETEXT: utf16(text)}
        self.nummer += 5


def kopierer(ablage, klasse='Notepad', prozess='notepad.exe', bei_druck=None, frist=0.05):
    gedrueckt = []

    def druecke(kombination):
        gedrueckt.append(kombination)
        if bei_druck:
            bei_druck()

    k = erfassen.Kopierer(lambda: ablage, druecke, lambda: (klasse, prozess), frist=frist, ruhe=0.0)
    return k, gedrueckt


VORHER = {CF_UNICODETEXT: utf16('Alter Inhalt'), CF_DIB: b'BILDDATEN', EIGENES_FORMAT: b'\x01\x02'}


def test_kopie_liefert_text_und_stellt_alle_formate_wieder_her():
    ablage = FakeAblage(VORHER)
    k, gedrueckt = kopierer(ablage, bei_druck=lambda: ablage.kopiere_von_aussen('Markierter Satz'))
    auswahl = k.hole()
    assert auswahl.text == 'Markierter Satz' and auswahl.quelle == 'kopie'
    assert gedrueckt == ['strg_c']
    assert ablage.inhalt == VORHER
    assert not ablage.offen


def test_leere_ablage_ist_danach_wieder_leer():
    ablage = FakeAblage({})
    k, _ = kopierer(ablage, bei_druck=lambda: ablage.kopiere_von_aussen('Markierter Satz'))
    assert k.hole().text == 'Markierter Satz'
    assert ablage.inhalt == {}


def test_keine_markierung_laesst_die_ablage_unberuehrt():
    ablage = FakeAblage(VORHER)
    k, _ = kopierer(ablage)
    nummer = ablage.nummer
    auswahl = k.hole()
    assert auswahl.text == '' and auswahl.grund == 'keine'
    assert ablage.inhalt == VORHER and ablage.nummer == nummer


def test_unvollstaendige_sicherung_kopiert_gar_nicht():
    ablage = FakeAblage({CF_BITMAP: b'nur-gdi'})
    k, gedrueckt = kopierer(ablage, bei_druck=lambda: pytest.fail('darf nicht drücken'))
    auswahl = k.hole()
    assert auswahl.grund == 'sicherung' and gedrueckt == []
    assert ablage.inhalt == {CF_BITMAP: b'nur-gdi'}


def test_belegte_ablage_kopiert_gar_nicht():
    ablage = FakeAblage(VORHER, oeffnen_klappt=False)
    k, gedrueckt = kopierer(ablage)
    assert k.hole().grund == 'sicherung' and gedrueckt == []


def test_kopie_in_mehreren_schueben_wird_gelesen_und_zurueckgestellt():
    """Gemessen an WPF: Leeren und Schließen zählen die Nummer getrennt hoch."""
    ablage = FakeAblage(VORHER)
    aufrufe = []

    def nach_oeffnen():
        aufrufe.append(1)
        if len(aufrufe) == 2:      # Der zweite Schub kommt, bevor wir öffnen konnten.
            ablage.kopiere_von_aussen('Markierter Satz')

    ablage.nach_oeffnen = nach_oeffnen
    k, _ = kopierer(ablage, bei_druck=lambda: ablage.kopiere_von_aussen('Erster Schub'))
    assert k.hole().text == 'Markierter Satz'
    assert ablage.inhalt == VORHER


def besitz_kopierer(ablage, ziel, besitzer, bei_druck):
    k = erfassen.Kopierer(lambda: ablage, lambda _kombi: bei_druck(), lambda: ('Notepad', 'notepad.exe'),
                          frist=0.05, ruhe=0.0, vordergrund_pid=lambda: ziel, besitzer_pid=lambda: besitzer)
    return k


def test_einmalige_fremde_kopie_bleibt_liegen_und_wird_nicht_gelesen():
    ablage = FakeAblage(VORHER)
    k = besitz_kopierer(ablage, 111, 222, lambda: ablage.kopiere_von_aussen('Von anderer App'))
    auswahl = k.hole()
    assert auswahl.text == '' and auswahl.grund == 'keine'
    assert ablage.inhalt == {CF_UNICODETEXT: utf16('Von anderer App')}
    assert not ablage.offen


def test_kopie_des_vordergrundprogramms_wird_zurueckgestellt():
    ablage = FakeAblage(VORHER)
    k = besitz_kopierer(ablage, 111, 111, lambda: ablage.kopiere_von_aussen('Markierter Satz'))
    assert k.hole().text == 'Markierter Satz'
    assert ablage.inhalt == VORHER


@pytest.mark.parametrize('ziel, besitzer', [(None, 222), (111, None), (None, None)])
def test_unbekannter_besitz_gilt_als_eigene_kopie(ziel, besitzer):
    ablage = FakeAblage(VORHER)
    k = besitz_kopierer(ablage, ziel, besitzer, lambda: ablage.kopiere_von_aussen('Markierter Satz'))
    assert k.hole().text == 'Markierter Satz'
    assert ablage.inhalt == VORHER


def test_lesefehler_stellt_trotzdem_zurueck():
    class KaputteAblage(FakeAblage):
        def lese(self, fmt, limit):
            if self.inhalt.get(CF_UNICODETEXT) == utf16('Markierter Satz'):
                raise OSError('Lesefehler')
            return super().lese(fmt, limit)

    ablage = KaputteAblage(VORHER)
    k, _ = kopierer(ablage, bei_druck=lambda: ablage.kopiere_von_aussen('Markierter Satz'))
    assert k.hole().grund == 'keine'
    assert ablage.inhalt == VORHER and not ablage.offen


def test_laufend_fremdes_kopieren_bleibt_liegen():
    ablage = FakeAblage(VORHER)
    aufrufe = []

    def nach_oeffnen():
        aufrufe.append(1)
        if len(aufrufe) >= 2:      # Die Nummer kommt nie zur Ruhe.
            ablage.kopiere_von_aussen(f'Von anderer App {len(aufrufe)}')

    ablage.nach_oeffnen = nach_oeffnen
    k, _ = kopierer(ablage, bei_druck=lambda: ablage.kopiere_von_aussen('Markierter Satz'))
    auswahl = k.hole()
    assert auswahl.text == ''
    assert erfassen.text_aus_bytes(ablage.inhalt[CF_UNICODETEXT]).startswith('Von anderer App')
    assert not ablage.offen


def test_kopie_ohne_textformat_gilt_als_keine_markierung_und_wird_zurueckgestellt():
    ablage = FakeAblage(VORHER)

    def nur_bild():
        ablage.inhalt = {CF_DIB: b'ANDERES-BILD'}
        ablage.nummer += 1

    k, _ = kopierer(ablage, bei_druck=nur_bild)
    assert k.hole().grund == 'keine'
    assert ablage.inhalt == VORHER


@pytest.mark.parametrize('klasse, prozess, erwartet', [
    ('ConsoleWindowClass', 'cmd.exe', 'strg_einfg'),
    ('CASCADIA_HOSTING_WINDOW_CLASS', 'WindowsTerminal.exe', 'strg_einfg'),
    ('mintty', 'mintty.exe', 'strg_einfg'),
    ('Chrome_WidgetWin_1', 'Code.exe', 'strg_einfg'),
    ('Chrome_WidgetWin_1', 'code.EXE', 'strg_einfg'),
    ('Chrome_WidgetWin_1', 'Cursor.exe', 'strg_einfg'),
    ('Chrome_WidgetWin_1', 'comet.exe', 'strg_c'),
    ('Notepad', 'notepad.exe', 'strg_c'),
])
def test_terminals_bekommen_strg_einfg(klasse, prozess, erwartet):
    assert erfassen.kopierbefehl(klasse, prozess) == erwartet


# ── Reihenfolge UIA → Kopie ──────────────────────────────────────────────────

class ZaehlKopierer:
    def __init__(self):
        self.aufrufe = 0

    def hole(self):
        self.aufrufe += 1
        return erfassen.Auswahl('Aus der Kopie', quelle='kopie')


def test_uia_treffer_braucht_keine_kopie():
    k = ZaehlKopierer()
    auswahl = erfassen.erfasse(lambda: UiaErgebnis(text='Aus UIA', rechteck=(1, 2, 3, 4)), k)
    assert auswahl.text == 'Aus UIA' and auswahl.quelle == 'uia' and auswahl.rechteck == (1, 2, 3, 4)
    assert k.aufrufe == 0


def test_passwortfeld_bricht_ohne_rueckfall_ab():
    k = ZaehlKopierer()
    auswahl = erfassen.erfasse(lambda: UiaErgebnis(passwort=True), k)
    assert auswahl.text == '' and auswahl.grund == 'passwort'
    assert k.aufrufe == 0


@pytest.mark.parametrize('ergebnis', [None, UiaErgebnis(text='   ')])
def test_leeres_uia_faellt_auf_kopie_zurueck(ergebnis):
    k = ZaehlKopierer()
    assert erfassen.erfasse(lambda: ergebnis, k).text == 'Aus der Kopie'
    assert k.aufrufe == 1


def test_uia_ausnahme_faellt_auf_kopie_zurueck():
    def kaputt():
        raise OSError('com')

    k = ZaehlKopierer()
    assert erfassen.erfasse(kaputt, k).text == 'Aus der Kopie'


def test_zeitgrenze_liefert_none_bei_haenger():
    import threading
    halt = threading.Event()
    try:
        assert erfassen.mit_zeitgrenze(lambda: halt.wait(5), 0.02) is None
    finally:
        halt.set()


def test_zeitgrenze_liefert_ergebnis():
    assert erfassen.mit_zeitgrenze(lambda: 'ok', 1.0) == 'ok'


# ── Rechteck und Warten auf die Tasten ───────────────────────────────────────

def test_rechteck_umfasst_alle_zeilen():
    assert erfassen.rechteck_aus((10, 20, 100, 15, 5, 40, 50, 15)) == (5, 20, 105, 35)


@pytest.mark.parametrize('leer', [None, (), (1, 2, 3)])
def test_rechteck_ohne_daten(leer):
    assert erfassen.rechteck_aus(leer) is None


def test_tasten_losgelassen():
    zustaende = iter([True, True, False])
    assert erfassen.warte_auf_losgelassen(lambda: next(zustaende), frist=1.0, takt=0.0)


def test_tasten_bleiben_gedrueckt():
    assert not erfassen.warte_auf_losgelassen(lambda: True, frist=0.02, takt=0.001)



def test_originalstellen_unterscheiden_wiederholte_woerter_und_zeilenumbrueche():
    from erfassen import _originalstellen

    assert _originalstellen('Eins\r\nEins zwei', ['Eins', 'Eins zwei']) == [
        [0, 1, 2, 3], [6, 7, 8, 9, None, 11, 12, 13, 14],
    ]
    assert _originalstellen('Original', ['Ein anderer Text']) == []


class Auswahlbereich:
    def __init__(self, app, start, ende):
        self.app, self.start, self.ende = app, start, ende

    def Clone(self):
        return Auswahlbereich(self.app, self.start, self.ende)

    def GetText(self, grenze):
        return self.app.text[self.start:self.ende]

    def MoveEndpointByRange(self, a, anderer, b):
        stelle = anderer.start if b == 0 else anderer.ende
        if a == 0:
            self.start = stelle
        else:
            self.ende = stelle

    def MoveEndpointByUnit(self, a, einheit, anzahl):
        assert a == 1 and einheit == 0
        self.ende = max(self.start, min(len(self.app.text), self.ende + anzahl))

    def Compare(self, anderer):
        return self.app is anderer.app and (self.start, self.ende) == (anderer.start, anderer.ende)

    def Select(self):
        self.app.auswahl = self.Clone()


class TextApp:
    text = 'Eins zwei Eins drei'

    def __init__(self):
        self.auswahl = Auswahlbereich(self, 0, len(self.text))

    def GetSelection(self):
        return self

    Length = 1

    def GetElement(self, index):
        assert index == 0
        return self.auswahl.Clone()


def test_originalauswahl_markiert_das_richtige_wort_und_raeumt_eigene_auswahl_auf():
    from erfassen import Originalauswahl

    app = TextApp()
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(10, 14)
    assert (app.auswahl.start, app.auswahl.ende) == (10, 14)
    markierung._aufheben()
    assert (app.auswahl.start, app.auswahl.ende) == (14, 14)


def test_originalauswahl_respektiert_fokuswechsel_und_neue_auswahl():
    from erfassen import Originalauswahl

    app = TextApp()
    fokus = [True]
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: fokus[0])
    assert markierung._wort_setzen(0, 4)
    fokus[0] = False
    assert not markierung._wort_setzen(5, 9)
    assert (app.auswahl.start, app.auswahl.ende) == (0, 4)
    fokus[0] = True
    app.auswahl = Auswahlbereich(app, 15, 19)
    markierung._aufheben()
    assert (app.auswahl.start, app.auswahl.ende) == (15, 19)


def starte_mit_verlustmelder(monkeypatch, fokus, bloecke):
    import contextlib
    import threading

    import erfassen

    monkeypatch.setattr(erfassen, '_uia_com', contextlib.nullcontext)
    monkeypatch.setattr(erfassen, 'UIA_PRUEFTAKT', 0.01)
    app = TextApp()
    markierung = erfassen.Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: fokus[0])
    gemeldet = threading.Event()
    markierung.bei_verlust = gemeldet.set
    markierung.starten(bloecke)
    return markierung, gemeldet


def test_fensterwechsel_wird_auch_ohne_neues_wort_gemeldet(monkeypatch):
    fokus = [True]
    markierung, gemeldet = starte_mit_verlustmelder(monkeypatch, fokus, [TextApp.text])
    assert not gemeldet.wait(0.05)
    fokus[0] = False
    assert gemeldet.wait(2)
    markierung.schliessen(warten=True)


def test_nicht_zuordenbarer_text_wird_sofort_gemeldet(monkeypatch):
    _, gemeldet = starte_mit_verlustmelder(monkeypatch, [True], ['Ein anderer Text'])
    assert gemeldet.is_set()


def test_schliessen_meldet_keinen_verlust(monkeypatch):
    markierung, gemeldet = starte_mit_verlustmelder(monkeypatch, [True], [TextApp.text])
    markierung.schliessen(warten=True)
    assert not gemeldet.is_set()


@pytest.mark.parametrize('original, bloecke', [
    ('• Erster Punkt\n• Zweiter Punkt', ['Erster Punkt', 'Zweiter Punkt']),
    ('Menue | Start', ['Menue Start']),
    ('Silben\u00adtrennung hier.', ['Silbentrennung hier.']),
    ('Kapitel #3 und a*b.', ['Kapitel 3 und a b.']),
    ('Siehe [Doku](https://example.org/doku) dort.', ['Siehe Doku dort.']),
])
def test_entfernte_sonderzeichen_brechen_die_zuordnung_nicht(original, bloecke):
    from erfassen import _originalstellen

    stellen = _originalstellen(original, bloecke)
    assert stellen
    for block, orte in zip(bloecke, stellen):
        assert ''.join(original[o] for o in orte if o is not None) == ''.join(block.split())


def test_ganz_anderer_text_wird_nicht_zugeordnet():
    from erfassen import _originalstellen

    assert _originalstellen('Original ohne Bezug', ['Voellig anderer Inhalt']) == []


def test_leere_auswahlmeldung_nach_dem_ersten_wort_ist_kein_fremdeingriff():
    from erfassen import Originalauswahl

    class ChromeApp(TextApp):
        leer = False

        @property
        def Length(self):
            return 0 if self.leer else 1

    app = ChromeApp()
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(0, 4)
    app.leer = True   # Chrome: nach dem ersten Markieren "keine Auswahl"
    assert markierung._wort_setzen(5, 9)
    assert (app.auswahl.start, app.auswahl.ende) == (5, 9)
