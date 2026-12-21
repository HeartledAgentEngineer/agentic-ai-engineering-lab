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

    def GetBoundingRectangles(self):
        return ()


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


def test_normalisierter_zeilenumbruch_endpunkt_bricht_verfolgen_nicht_ab():
    """Chrome liefert nach Select() am Anfang von Zeile 2 oft Compare()==False trotz gleicher Spanne."""
    from erfassen import Originalauswahl

    class NormalisierenderBereich(Auswahlbereich):
        def __init__(self, app, start, ende, kanonisch=False):
            super().__init__(app, start, ende)
            self.kanonisch = kanonisch

        def Clone(self):
            return NormalisierenderBereich(self.app, self.start, self.ende, self.kanonisch)

        def Compare(self, anderer):
            return super().Compare(anderer) and self.kanonisch == getattr(anderer, 'kanonisch', False)

        def Select(self):
            # Ab Zeile 2 normalisiert Chromium den Start-Endpunkt: neuer kanonischer Bereich.
            self.app.auswahl = NormalisierenderBereich(
                self.app, self.start, self.ende, kanonisch=self.start >= 13)

    class MehrzeilenApp(TextApp):
        text = 'Erste Zeile.\nZweite Zeile.'

        def __init__(self):
            self.auswahl = NormalisierenderBereich(self, 0, len(self.text), kanonisch=False)

    app = MehrzeilenApp()
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(0, 5)     # 'Erste' (Zeile 1)
    assert markierung._wort_setzen(6, 12)    # 'Zeile.' (Zeile 1)
    assert markierung._wort_setzen(13, 19)   # 'Zweite' (1. Wort Zeile 2 -> kanonisch normalisiert)
    assert not markierung._gesetzt.Compare(app.auswahl) or app.auswahl.GetText(-1) == 'Zweite'
    # Nachfolge-Wort auf Zeile 2 darf nicht am Compare()==False scheitern:
    assert markierung._wort_setzen(20, 26)   # 'Zeile.' (2. Wort Zeile 2)
    assert (app.auswahl.start, app.auswahl.ende) == (20, 26)
    # Eigene normalisierte Auswahl wird auch beim Aufheben erkannt:
    markierung._aufheben()
    assert (app.auswahl.start, app.auswahl.ende) == (26, 26)


def test_gleiches_wort_an_anderer_stelle_bleibt_fremde_auswahl():
    from erfassen import Originalauswahl

    class WiederholteZeilenApp(TextApp):
        text = 'Zweite Zeile.\nZweite Zeile.'

    app = WiederholteZeilenApp()
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(14, 20)   # 'Zweite' auf Zeile 2
    # Nutzer markiert das gleiche Wort 'Zweite' auf Zeile 1 -> muss als Fremdeingriff gelten.
    app.auswahl = Auswahlbereich(app, 0, 6)
    assert not markierung._wort_setzen(21, 27)
    assert (app.auswahl.start, app.auswahl.ende) == (0, 6)


def test_verzoegertes_select_mit_voriger_eigener_auswahl_bricht_nicht_ab():
    """Asynchrones Chrome-Select() meldet kurz noch das vorige eigene Wort, danach erst das neue."""
    from erfassen import Originalauswahl

    class VerzoegerteApp(TextApp):
        text = 'Erste Zeile.\nZweite Zeile.'

        def __init__(self):
            super().__init__()
            self.verzoegern = False

        def setze_auswahl(self, bereich):
            if not self.verzoegern:
                self.auswahl = bereich.Clone()

    class VerzoegerterBereich(Auswahlbereich):
        def Clone(self):
            return VerzoegerterBereich(self.app, self.start, self.ende)

        def Select(self):
            self.app.setze_auswahl(self)

    zeit = [10.0]
    app = VerzoegerteApp()
    app.auswahl = VerzoegerterBereich(app, 0, len(app.text))
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True, uhr=lambda: zeit[0])
    assert markierung._wort_setzen(0, 5)     # 'Erste' sofort wirksam

    # Bei 'Zweite' hinkt Chrome-GetSelection() kurz hinterher und meldet noch 'Erste'.
    app.verzoegern = True
    assert markierung._wort_setzen(13, 19)   # 'Zweite' angefordert, GetSelection liefert noch 'Erste'
    zeit[0] = 10.15                          # innerhalb Nachlauffrist
    assert markierung._auswahl_passt(markierung._gesetzt)
    app.verzoegern = False
    assert markierung._wort_setzen(20, 26)   # 'Zeile.' klappt nahtlos

    # Nach Ablauf der Nachlauffrist gilt eine fremde/alte Auswahl wieder als Nutzer-Eingriff:
    app.verzoegern = True
    assert markierung._wort_setzen(6, 12)    # GetSelection meldet noch 'Zeile.'
    zeit[0] = 12.0                           # weit außerhalb Nachlauffrist
    assert not markierung._auswahl_passt(markierung._gesetzt)


def test_fremde_auswahl_waehrend_nachlauf_wird_sofort_erkannt():
    from erfassen import Originalauswahl

    zeit = [10.0]
    app = TextApp()
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True, uhr=lambda: zeit[0])
    assert markierung._wort_setzen(0, 4)
    # Nutzer wählt sofort ein ganz anderes Wort aus -> auch innerhalb Nachlauf sofort False.
    app.auswahl = Auswahlbereich(app, 15, 19)
    zeit[0] = 10.05
    assert not markierung._auswahl_passt(markierung._gesetzt)


def test_ist_eigene_auswahl_erkennt_normalisierten_bereich_auf_zeile_2(monkeypatch):
    import contextlib
    import erfassen

    monkeypatch.setattr(erfassen, '_uia_com', contextlib.nullcontext)

    class NormalisierenderBereich(Auswahlbereich):
        def __init__(self, app, start, ende, kanonisch=False):
            super().__init__(app, start, ende)
            self.kanonisch = kanonisch

        def Clone(self):
            return NormalisierenderBereich(self.app, self.start, self.ende, self.kanonisch)

        def Compare(self, anderer):
            return super().Compare(anderer) and self.kanonisch == getattr(anderer, 'kanonisch', False)

        def Select(self):
            self.app.auswahl = NormalisierenderBereich(
                self.app, self.start, self.ende, kanonisch=self.start >= 13)

    class MehrzeilenApp(TextApp):
        text = 'Erste Zeile.\nZweite Zeile.'

        def __init__(self):
            self.auswahl = NormalisierenderBereich(self, 0, len(self.text), kanonisch=False)

    app = MehrzeilenApp()
    markierung = erfassen.Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(13, 19)
    andere = erfassen.Originalauswahl(app, app.auswahl.Clone(), app.auswahl.GetText(-1), lambda: True)
    assert markierung.ist_eigene_auswahl(andere)


def test_abbruchgrund_nennt_technische_ursache_ohne_textinhalt():
    from erfassen import Originalauswahl

    app = TextApp()
    app.text = 'GeheimesWort anderes'
    app.auswahl = Auswahlbereich(app, 0, len(app.text))
    fokus = [True]
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: fokus[0])
    assert markierung._wort_setzen(0, 12)

    app.auswahl = Auswahlbereich(app, 13, 20)
    assert not markierung._wort_setzen(13, 20)
    assert markierung._abbruchgrund.startswith('auswahl_anders(')
    assert 'GeheimesWort' not in markierung._abbruchgrund
    assert 'anderes' not in markierung._abbruchgrund

    fokus[0] = False
    assert not markierung._auswahl_passt(markierung._gesetzt)
    assert markierung._abbruchgrund == 'fokus'


def test_scroll_into_view_beim_ersten_wort_und_ausserhalb_sichtbereich():
    """Beim Start (nach langem Runterscrollen) wird zum ersten Wort hochgescrollt;
    sichtbare Folgewörter springen nicht; Wörter außerhalb des Sichtbereichs scrollen nach."""
    from erfassen import Originalauswahl

    scrolls = []

    class ScrollBereich(Auswahlbereich):
        def __init__(self, app, start, ende, rechtecke=None):
            super().__init__(app, start, ende)
            self._rechtecke = rechtecke

        def Clone(self):
            return ScrollBereich(self.app, self.start, self.ende, self._rechtecke)

        def GetBoundingRectangles(self):
            return self.app.wort_rechteck(self.start, self.ende)

        def ScrollIntoView(self, oben):
            scrolls.append((self.start, self.ende, bool(oben)))

    class ScrollApp(TextApp):
        text = 'Eins zwei drei vier'

        def __init__(self):
            self.auswahl = ScrollBereich(self, 0, len(self.text))

        def wort_rechteck(self, start, ende):
            if start == 0:
                return (10, -200, 40, 20)   # oberhalb (Nutzer hat beim Markieren runtergescrollt)
            if start == 5:
                return (10, 50, 40, 20)     # sichtbar im Fenster [0..300]
            if start == 10:
                return (10, 340, 40, 20)    # unterhalb des Sichtbereichs
            return ()                       # gar nicht sichtbar (off-screen)

    app = ScrollApp()
    markierung = Originalauswahl(
        app, app.auswahl.Clone(), app.text, lambda: True,
        sichtbereich=lambda: (0, 0, 500, 300),
    )
    assert markierung._wort_setzen(0, 4)    # erstes Wort -> immer nach oben scrollen
    assert scrolls == [(0, 4, True)]
    assert markierung._wort_setzen(5, 9)    # sichtbar -> kein unnötiges Springen
    assert scrolls == [(0, 4, True)]
    assert markierung._wort_setzen(10, 14)  # unterhalb -> nachscrollen
    assert scrolls == [(0, 4, True), (10, 14, True)]
    assert markierung._wort_setzen(15, 19)  # leeres Rechteck (off-screen) -> nachscrollen
    assert scrolls == [(0, 4, True), (10, 14, True), (15, 19, True)]


def test_scroll_into_view_fehler_bricht_markierung_nicht_ab():
    from erfassen import Originalauswahl

    class KaputterScrollBereich(Auswahlbereich):
        def Clone(self):
            return KaputterScrollBereich(self.app, self.start, self.ende)

        def ScrollIntoView(self, _oben):
            raise OSError('E_NOTIMPL')

    app = TextApp()
    app.auswahl = KaputterScrollBereich(app, 0, len(app.text))
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(0, 4)
    assert (app.auswahl.start, app.auswahl.ende) == (0, 4)


def test_spanne_passt_auch_wenn_zeilenumbruch_im_praefix_wegfaellt():
    """Zwischen zwei HTML-Blöcken (<p>) liefert Chromium im Präfix bis START teils kein \\n."""
    from erfassen import Originalauswahl

    class BlockUmbruchBereich(Auswahlbereich):
        def __init__(self, app, start, ende, kanonisch=False):
            super().__init__(app, start, ende)
            self.kanonisch = kanonisch

        def Clone(self):
            return BlockUmbruchBereich(self.app, self.start, self.ende, self.kanonisch)

        def GetText(self, grenze):
            text = super().GetText(grenze)
            # Simuliert Chromium: Präfix bis Block-Start (0..13) verliert das abschließende \n.
            if self.start == 0 and self.ende == 13 and text.endswith('\n'):
                return text[:-1]
            return text

        def Compare(self, anderer):
            return super().Compare(anderer) and self.kanonisch == getattr(anderer, 'kanonisch', False)

        def Select(self):
            self.app.auswahl = BlockUmbruchBereich(
                self.app, self.start, self.ende, kanonisch=self.start >= 13)

    class BlockApp(TextApp):
        text = 'Erste Zeile.\nZweite Zeile.'

        def __init__(self):
            self.auswahl = BlockUmbruchBereich(self, 0, len(self.text), kanonisch=False)

    app = BlockApp()
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(13, 19)   # 'Zweite' auf Zeile 2
    assert markierung._auswahl_passt(markierung._gesetzt)
    assert markierung._wort_setzen(20, 26)   # 'Zeile.' auf Zeile 2 klappt weiter


def test_elternsuche_findet_textpattern_auch_tief_verschachtelt_und_ueberspringt_leeres():
    """Electron/Antigravity verschachtelt Elemente > 5 Ebenen tief; leere Kind-Patterns werden übersprungen."""
    import erfassen

    class FakeElement:
        def __init__(self, elter=None, muster=None):
            self.elter = elter
            self._muster = muster

        def GetCurrentPattern(self, pattern_id):
            return self._muster if pattern_id == erfassen.UIA_TEXT_PATTERN else None

    class FakeMuster:
        def __init__(self, text):
            self._text = text
            self.SupportedTextSelection = 1

        def QueryInterface(self, _iface):
            return self

        def GetSelection(self):
            if not self._text:
                return type('Leer', (), {'Length': 0})()
            app = TextApp()
            app.text = self._text
            app.auswahl = Auswahlbereich(app, 0, len(self._text))
            return app

    class FakePruefer:
        def GetParentElement(self, el):
            return el.elter

    dokument = FakeElement(elter=None, muster=FakeMuster('Tief verschachtelter Text'))
    # 9 Zwischenebenen (> altes ELTERN_STUFEN=5), plus ein Kind mit leerem TextPattern
    aktuell = dokument
    for _ in range(9):
        aktuell = FakeElement(elter=aktuell)
    kind_mit_leerem_pattern = FakeElement(elter=aktuell, muster=FakeMuster(''))

    ergebnis = erfassen._suche_textauswahl(
        kind_mit_leerem_pattern, FakePruefer(), text_interface=object(),
        ist_fokus_fabrik=lambda _el: (lambda: True),
        sichtbereich_fabrik=lambda _el: (lambda: None),
    )
    assert ergebnis.text == 'Tief verschachtelter Text'
    assert ergebnis.originalauswahl is not None


def test_kleine_dom_aenderung_im_bereich_ordnet_stellen_neu_zu_statt_abzubrechen():
    """Live-Befund Antigravity: `bereich_geaendert(alt=2028,neu=2024)` bei UI-Nachrendern."""
    from erfassen import Originalauswahl

    app = TextApp()
    app.text = '• Erster Satz mit mehreren Woertern zum Testen.\nZweiter Satz mit weiteren Woertern danach.'
    app.auswahl = Auswahlbereich(app, 0, len(app.text))
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    markierung._bloecke = (
        'Erster Satz mit mehreren Woertern zum Testen.',
        'Zweiter Satz mit weiteren Woertern danach.',
    )
    markierung._stellen = __import__('erfassen')._originalstellen(markierung._text, markierung._bloecke)
    assert markierung._wort_setzen(2, 8)   # 'Erster'

    # UI entfernt z. B. das führende '• ' (2 Zeichen weniger -> wie alt=2028, neu=2024):
    app.text = 'Erster Satz mit mehreren Woertern zum Testen.\nZweiter Satz mit weiteren Woertern danach.'
    app.auswahl = Auswahlbereich(app, 0, 6)   # 'Erster' liegt nun auf 0..6
    markierung._bereich = Auswahlbereich(app, 0, len(app.text))
    assert markierung._wort_setzen(7, 11)   # 'Satz' nach Neu-Zuordnung klappt weiter
    assert app.auswahl.GetText(-1) == 'Satz'


def test_kollabierter_caret_am_eigenen_wortrand_bricht_nicht_ab_aber_fremdklick_schon():
    """Live-Befund Chrome: `auswahl_anders(erw_len=10,sel_len=0)` bei kurz kollabiertem Range."""
    from erfassen import Originalauswahl

    zeit = [10.0]
    app = TextApp()
    app.text = 'Erste Zeile.\nZweite Zeile.'
    app.auswahl = Auswahlbereich(app, 0, len(app.text))
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True, uhr=lambda: zeit[0])
    assert markierung._wort_setzen(13, 19)   # 'Zweite'

    # Chrome kollabiert den Range am Start/Ende des eigenen Wortes (sel_len=0):
    app.auswahl = Auswahlbereich(app, 13, 13)
    zeit[0] = 10.5
    assert markierung._auswahl_passt(markierung._gesetzt)

    # Nutzer klickt dagegen an eine ganz andere Stelle (Offset 3, sel_len=0) -> Fremdklick!
    app.auswahl = Auswahlbereich(app, 3, 3)
    zeit[0] = 12.0
    assert not markierung._auswahl_passt(markierung._gesetzt)



def test_originalauswahl_toleriert_absatzumbruch_vor_dem_wort():
    from erfassen import Originalauswahl

    class BrowserBereich(Auswahlbereich):
        def Clone(self):
            return BrowserBereich(self.app, self.start, self.ende)

        def GetText(self, grenze):
            text = super().GetText(grenze)
            if text and self.start and self.app.text[self.start - 1] == '\n':
                return '\n' + text
            return text

    app = TextApp()
    app.text = 'Eins.\n\nA geht weiter.'
    app.auswahl = BrowserBereich(app, 0, len(app.text))
    markierung = Originalauswahl(app, app.auswahl.Clone(), app.text, lambda: True)
    assert markierung._wort_setzen(0, 5)
    assert markierung._wort_setzen(7, 8)
    assert (app.auswahl.start, app.auswahl.ende) == (7, 8)
    assert markierung._wort_setzen(9, 13)
